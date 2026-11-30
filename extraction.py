"""Obtenção do documento IPS na API FHIR da ClickPalm.

O aplicativo entra na API como serviço de backend SMART: assina um JWT (client_assertion)
com a chave privada, troca-o por um token de 5 minutos (client_credentials, escopo
sistema, por tipo de recurso) e pede o resumo do paciente: por ID (GET /fhir/Patient/{id}/$summary)
ou por CPF (POST /fhir/Patient/$summary com o parâmetro identifier, que mantém o CPF fora da URL).

Esta camada só obtém o documento: devolve o JSON bruto, sem interpretar o conteúdo.
"""
import base64
import json
import os
import re
import time
import uuid
from dataclasses import dataclass
from urllib.parse import urlparse

import jwt
import requests
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, rsa

# Escopos explícitos, os mesmos da collection do ClickPalm: o cadastro da instituição
# pode não aceitar o curinga system/*.rs.
ESCOPO = (
    "system/Patient.rs system/Composition.rs system/AllergyIntolerance.rs "
    "system/Condition.rs system/MedicationStatement.rs system/Procedure.rs "
    "system/Observation.rs"
)
TIMEOUT_TOKEN = 10
TIMEOUT_FHIR = 30
VALIDADE_ASSERTION = 120  # segundos; a API aceita no máximo 300
MARGEM_TOKEN = 30  # pede outro token 30 s antes de vencer
CACHE_DESCOBERTA = 300
MAX_TENTATIVAS = 3
ESPERA_MAXIMA = 10  # limite do Retry-After que o aplicativo aceita esperar
BLOQUEIO_CREDENCIAIS = 60  # após invalid_client, não tenta de novo por este tempo

VARIAVEIS = (
    "CLICKPALM_BASE_URL",
    "CLICKPALM_CLIENT_ID",
    "CLICKPALM_PRIVATE_KEY_PATH",
)
# Opcional (CLICKPALM_KID): se ausente, o kid é calculado da chave (impressão digital RFC 7638).

_ID_PACIENTE = re.compile(r"[1-9][0-9]{0,9}")
# Sistema do CPF no parâmetro identifier; pode ser outro na instância (CLICKPALM_CPF_SYSTEM).
SISTEMA_CPF = "https://saude.gov.br/fhir/sid/cpf"


class ErroApi(Exception):
    """Falha ao obter o documento, com mensagem para o usuário e detalhes técnicos."""

    def __init__(self, mensagem: str, detalhes: str = ""):
        super().__init__(mensagem)
        self.mensagem = mensagem
        self.detalhes = detalhes


@dataclass(frozen=True)
class ConfigApi:
    base_url: str
    client_id: str
    kid: str  # vazio = calculado da chave
    caminho_chave: str
    sistema_cpf: str = SISTEMA_CPF


def carregar_configuracao(*fontes) -> tuple["ConfigApi | None", list[str]]:
    """Lê a configuração das fontes (a primeira que tiver o valor vence) e do ambiente.

    Devolve (configuração, variáveis que faltam). Sem todas as variáveis, a
    configuração é None e a busca via API fica indisponível.
    """
    valores = {}
    for nome in VARIAVEIS:
        valor = ""
        for fonte in (*fontes, os.environ):
            try:
                candidato = fonte.get(nome) if fonte is not None else None
            except Exception:  # st.secrets sem arquivo de segredos
                candidato = None
            if candidato and str(candidato).strip():
                valor = str(candidato).strip()
                break
        valores[nome] = valor
    faltando = [n for n, v in valores.items() if not v]
    if faltando:
        return None, faltando
    kid = ""
    for fonte in (*fontes, os.environ):
        try:
            candidato = fonte.get("CLICKPALM_KID") if fonte is not None else None
        except Exception:
            candidato = None
        if candidato and str(candidato).strip():
            kid = str(candidato).strip()
            break
    sistema_cpf = SISTEMA_CPF
    for fonte in (*fontes, os.environ):
        try:
            candidato = fonte.get("CLICKPALM_CPF_SYSTEM") if fonte is not None else None
        except Exception:
            candidato = None
        if candidato and str(candidato).strip():
            sistema_cpf = str(candidato).strip()
            break
    return ConfigApi(
        base_url=valores["CLICKPALM_BASE_URL"].rstrip("/"),
        client_id=valores["CLICKPALM_CLIENT_ID"],
        kid=kid,
        caminho_chave=valores["CLICKPALM_PRIVATE_KEY_PATH"],
        sistema_cpf=sistema_cpf,
    ), []


def validar_id_paciente(texto: str) -> str:
    id_paciente = (texto or "").strip()
    if not _ID_PACIENTE.fullmatch(id_paciente):
        raise ErroApi(
            "Informe o ID do paciente na ClickPalm: apenas números, sem zeros à esquerda, com até 10 dígitos (não é o CPF)."
        )
    return id_paciente


def normalizar_cpf(texto: str) -> str:
    """Só os dígitos do CPF. A validade dos dígitos verificadores quem confere é a API."""
    cpf = re.sub(r"\D", "", texto or "")
    if len(cpf) != 11:
        raise ErroApi("Informe o CPF com 11 dígitos (pontos e traço são aceitos).")
    return cpf


def _b64url(dados: bytes) -> str:
    return base64.urlsafe_b64encode(dados).rstrip(b"=").decode()


def _inteiro(n: int) -> str:
    return _b64url(n.to_bytes((n.bit_length() + 7) // 8, "big"))


def _algoritmo_e_kid(chave_pem: bytes) -> tuple[str, str]:
    """Detecta o algoritmo (RS384 ou ES384) e calcula o kid (impressão digital, RFC 7638)."""
    publica = serialization.load_pem_private_key(chave_pem, password=None).public_key()
    if isinstance(publica, rsa.RSAPublicKey):
        n = publica.public_numbers()
        membros = {"e": _inteiro(n.e), "kty": "RSA", "n": _inteiro(n.n)}
        algoritmo = "RS384"
    elif isinstance(publica, ec.EllipticCurvePublicKey) and publica.curve.name == "secp384r1":
        n = publica.public_numbers()
        membros = {
            "crv": "P-384",
            "kty": "EC",
            "x": _b64url(n.x.to_bytes(48, "big")),
            "y": _b64url(n.y.to_bytes(48, "big")),
        }
        algoritmo = "ES384"
    else:
        raise ValueError("tipo de chave não suportado")
    texto = json.dumps(membros, separators=(",", ":"), sort_keys=True)
    digest = hashes.Hash(hashes.SHA256())
    digest.update(texto.encode())
    return algoritmo, _b64url(digest.finalize())


def _host_local(url: str) -> bool:
    return (urlparse(url).hostname or "") in ("localhost", "127.0.0.1", "::1")


def _origem(url: str) -> tuple:
    p = urlparse(url)
    return (p.scheme, p.hostname, p.port)


class ClickPalmClient:
    def __init__(self, config: ConfigApi, sessao=None):
        self.config = config
        self._http = sessao or requests
        self._descoberta_cache = None
        self._descoberta_expira = 0.0
        self._token_atual = None
        self._token_expira = 0.0
        self._bloqueado_ate = 0.0

    # ---------- descoberta e token ----------

    def _verificar_base(self):
        base = self.config.base_url
        esquema = urlparse(base).scheme
        if esquema not in ("http", "https") or not urlparse(base).hostname:
            raise ErroApi("O endereço da API (CLICKPALM_BASE_URL) não é válido.")
        if esquema != "https" and not _host_local(base):
            raise ErroApi(
                "O endereço da API precisa usar HTTPS (somente o endereço local pode usar HTTP)."
            )

    def _descoberta(self) -> dict:
        if self._descoberta_cache is not None and time.time() < self._descoberta_expira:
            return self._descoberta_cache
        self._verificar_base()
        url = f"{self.config.base_url}/fhir/.well-known/smart-configuration"
        try:
            resposta = self._http.get(url, timeout=TIMEOUT_TOKEN)
        except requests.RequestException as erro:
            raise ErroApi(
                "Não foi possível conectar à API da ClickPalm.", f"{type(erro).__name__}: {erro}"
            ) from erro
        if resposta.status_code != 200:
            raise ErroApi(
                "A API da ClickPalm não respondeu à descoberta de endereços.",
                self._detalhes(resposta),
            )
        try:
            dados = resposta.json()
            endpoint = dados["token_endpoint"]
        except (ValueError, KeyError, TypeError) as erro:
            raise ErroApi(
                "A resposta de descoberta da API não tem o formato esperado.", str(erro)
            ) from erro
        if _origem(endpoint) != _origem(self.config.base_url):
            raise ErroApi(
                "O endereço de autenticação informado pela API não corresponde ao endereço configurado.",
                f"token_endpoint={endpoint}",
            )
        self._descoberta_cache = dados
        self._descoberta_expira = time.time() + CACHE_DESCOBERTA
        return dados

    def _nova_assertion(self, endpoint_token: str) -> str:
        try:
            with open(self.config.caminho_chave, "rb") as arquivo:
                chave = arquivo.read()
        except OSError as erro:
            raise ErroApi(
                "Não foi possível ler o arquivo da chave privada (CLICKPALM_PRIVATE_KEY_PATH).",
                type(erro).__name__,
            ) from erro
        agora = int(time.time())
        claims = {
            "iss": self.config.client_id,
            "sub": self.config.client_id,
            "aud": endpoint_token,  # a URL exata do endpoint de token
            "iat": agora,
            "exp": agora + VALIDADE_ASSERTION,
            "jti": uuid.uuid4().hex,  # uso único: outro a cada chamada
        }
        try:
            algoritmo, kid_calculado = _algoritmo_e_kid(chave)
            return jwt.encode(
                claims,
                chave,
                algorithm=algoritmo,
                headers={"kid": self.config.kid or kid_calculado, "typ": "JWT"},
            )
        except Exception as erro:  # chave em formato inválido
            raise ErroApi(
                "A chave privada não está em um formato válido (esperado: PEM PKCS8, RSA ou EC P-384).",
                type(erro).__name__,
            ) from erro

    def _token(self) -> str:
        if self._token_atual and time.time() < self._token_expira - MARGEM_TOKEN:
            return self._token_atual
        if time.time() < self._bloqueado_ate:
            raise ErroApi(
                "As credenciais foram recusadas há pouco. Confira a configuração e aguarde "
                "um minuto antes de tentar de novo."
            )
        endpoint = self._descoberta()["token_endpoint"]
        for tentativa in range(MAX_TENTATIVAS):
            resposta = self._pedir_token(endpoint)
            if resposta.status_code == 200:
                try:
                    corpo = resposta.json()
                    self._token_atual = corpo["access_token"]
                    self._token_expira = time.time() + float(corpo.get("expires_in", 300))
                except (ValueError, KeyError, TypeError) as erro:
                    raise ErroApi(
                        "A API respondeu ao pedido de token em um formato inesperado.", str(erro)
                    ) from erro
                return self._token_atual
            if resposta.status_code in (429, 503) and tentativa < MAX_TENTATIVAS - 1:
                self._esperar(resposta)
                continue
            self._erro_token(resposta)
        raise ErroApi("Não foi possível obter autorização da API.")  # pragma: no cover

    def _pedir_token(self, endpoint: str):
        dados = {
            "grant_type": "client_credentials",
            "scope": ESCOPO,
            "client_assertion_type": "urn:ietf:params:oauth:client-assertion-type:jwt-bearer",
            "client_assertion": self._nova_assertion(endpoint),  # nova a cada tentativa
        }
        try:
            return self._http.post(endpoint, data=dados, timeout=TIMEOUT_TOKEN)
        except requests.RequestException as erro:
            raise ErroApi(
                "Não foi possível conectar à API da ClickPalm.", f"{type(erro).__name__}: {erro}"
            ) from erro

    def _erro_token(self, resposta):
        try:
            erro = (resposta.json() or {}).get("error", "")
        except ValueError:
            erro = ""
        detalhes = self._detalhes(resposta)
        if erro == "invalid_client":
            self._bloqueado_ate = time.time() + BLOQUEIO_CREDENCIAIS
            raise ErroApi(
                "A API não reconheceu as credenciais deste aplicativo. Confira o CLIENT_ID, "
                "o KID e a chave privada. Não repita a tentativa várias vezes: dez falhas "
                "seguidas bloqueiam o acesso por cinco minutos.",
                detalhes,
            )
        if erro in ("invalid_scope", "unauthorized_client"):
            raise ErroApi(
                "O cadastro deste aplicativo na API não permite o acesso de serviço "
                f"({ESCOPO}). Peça ao responsável pela API para conferir o cadastro.",
                detalhes,
            )
        if resposta.status_code in (429, 503):
            raise ErroApi(
                "A API está sobrecarregada ou indisponível no momento. Tente de novo em instantes.",
                detalhes,
            )
        raise ErroApi("Não foi possível obter autorização da API.", detalhes)

    # ---------- resumo do paciente ----------

    def buscar_resumo(self, id_paciente: str) -> str:
        """Devolve o JSON bruto do Bundle IPS (GET /fhir/Patient/{id}/$summary)."""
        id_paciente = validar_id_paciente(id_paciente)
        url = f"{self.config.base_url}/fhir/Patient/{id_paciente}/$summary"
        return self._obter_resumo(url, None, "id")

    def buscar_resumo_por_cpf(self, cpf: str) -> str:
        """Devolve o JSON bruto do Bundle IPS pelo CPF (POST /fhir/Patient/$summary).

        O CPF vai no corpo do pedido, não na URL, para não aparecer em logs de acesso.
        """
        cpf = normalizar_cpf(cpf)
        url = f"{self.config.base_url}/fhir/Patient/$summary"
        corpo = {
            "resourceType": "Parameters",
            "parameter": [
                {"name": "identifier", "valueString": f"{self.config.sistema_cpf}|{cpf}"}
            ],
        }
        return self._obter_resumo(url, corpo, "cpf")

    def _obter_resumo(self, url: str, corpo, alvo: str) -> str:
        renovou = False
        for tentativa in range(MAX_TENTATIVAS):
            resposta = self._get(url, self._token(), corpo)
            codigo = resposta.status_code
            if codigo == 200:
                return resposta.text
            if codigo == 401 and not renovou:
                self._token_atual = None  # vencido ou revogado: pede outro token uma vez
                renovou = True
                continue
            if codigo in (429, 503) and tentativa < MAX_TENTATIVAS - 1:
                self._esperar(resposta)
                continue
            self._erro_fhir(resposta, alvo)
        raise ErroApi("Não foi possível obter o documento da API.")  # pragma: no cover

    def _get(self, url: str, token: str, corpo=None):
        cabecalhos = {"Authorization": f"Bearer {token}", "Accept": "application/fhir+json"}
        try:
            if corpo is None:
                return self._http.get(url, headers=cabecalhos, timeout=TIMEOUT_FHIR)
            cabecalhos["Content-Type"] = "application/fhir+json"
            return self._http.post(
                url, headers=cabecalhos, data=json.dumps(corpo), timeout=TIMEOUT_FHIR
            )
        except requests.RequestException as erro:
            raise ErroApi(
                "Não foi possível conectar à API da ClickPalm.", f"{type(erro).__name__}: {erro}"
            ) from erro

    def _erro_fhir(self, resposta, alvo: str = "id"):
        codigo = resposta.status_code
        por_cpf = alvo == "cpf"
        mensagens = {
            400: "A API recusou o pedido. Confira o CPF informado (os dígitos verificadores precisam ser válidos)."
                 if por_cpf else "A API recusou o pedido. Confira o ID do paciente informado.",
            401: "A API não aceitou a autorização deste aplicativo. Tente de novo; se persistir, "
                 "confira a configuração.",
            403: "O acesso deste aplicativo não está liberado para esta consulta. Verifique o pré-cadastro e a liberação junto à ClickPalm.",
            404: "Nenhum paciente foi encontrado na API para o CPF informado."
                 if por_cpf else "Nada foi encontrado na API para o ID do paciente informado.",
            406: "A API não entrega o documento neste formato.",
            412: "Mais de um paciente corresponde ao CPF informado."
                 if por_cpf else "Mais de um registro corresponde ao ID do paciente informado.",
            429: "Limite de requisições da API atingido. Aguarde alguns segundos e tente de novo.",
            503: "A base clínica da ClickPalm está indisponível no momento. Tente de novo em instantes.",
        }
        mensagem = mensagens.get(
            codigo,
            "A API respondeu com um erro inesperado." if codigo >= 500
            else "Não foi possível obter o documento da API.",
        )
        raise ErroApi(mensagem, self._detalhes(resposta))

    # ---------- utilidades ----------

    def _esperar(self, resposta):
        try:
            segundos = int(resposta.headers.get("Retry-After", "5"))
        except ValueError:
            segundos = 5
        time.sleep(max(0, min(segundos, ESPERA_MAXIMA)))

    @staticmethod
    def _detalhes(resposta) -> str:
        """Resumo técnico da resposta: status, id da requisição e a mensagem do servidor."""
        partes = [f"HTTP {resposta.status_code}"]
        id_requisicao = resposta.headers.get("X-Request-ID")
        if id_requisicao:
            partes.append(f"X-Request-ID: {id_requisicao}")
        try:
            corpo = resposta.json()
        except ValueError:
            corpo = None
        if isinstance(corpo, dict):
            if corpo.get("resourceType") == "OperationOutcome":
                for item in corpo.get("issue", []):
                    texto = (item.get("details") or {}).get("text") or item.get("diagnostics")
                    partes.append(f"{item.get('code', '')}: {texto or ''}".strip(": "))
            elif corpo.get("error"):
                partes.append(f"{corpo['error']}: {corpo.get('error_description', '')}".strip(": "))
        return "\n".join(partes)