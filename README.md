<div align="center">

# IPS Visualizer

**Visualização automatizada de documentos _International Patient Summary_ (IPS) estruturados em HL7 FHIR.**

Transforma o Bundle JSON do IPS em linhas do tempo, post-its coloridos e um PDF de página única, legíveis por médicos, equipes de TI e pacientes.

![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![Streamlit](https://img.shields.io/badge/Streamlit-1.65-FF4B4B?logo=streamlit&logoColor=white)
![FHIR](https://img.shields.io/badge/HL7%20FHIR-R4B-E8590C)
![IPS IG](https://img.shields.io/badge/IPS%20IG-2.0.1-0B7285)
![Plotly](https://img.shields.io/badge/Plotly-7.1-3F4F75?logo=plotly&logoColor=white)
![Versão](https://img.shields.io/badge/vers%C3%A3o-1.0.0-2E9E5B)
![Status](https://img.shields.io/badge/status-TCC%20conclu%C3%ADdo-3B7DD8)

</div>

---

## Sumário

- [Sobre o projeto](#sobre-o-projeto)
- [Funcionalidades](#funcionalidades)
- [Demonstração](#demonstração)
- [Como cada seção é representada](#como-cada-seção-é-representada)
- [Arquitetura](#arquitetura)
- [Tecnologias](#tecnologias)
- [Começando](#começando)
- [Configuração da API da ClickPalm](#configuração-da-api-da-clickpalm)
- [Como usar](#como-usar)
- [Documentos de teste](#documentos-de-teste)
- [Validação](#validação)
- [Estrutura do repositório](#estrutura-do-repositório)
- [Privacidade e segurança](#privacidade-e-segurança)
- [Limitações](#limitações)
- [Trabalhos futuros](#trabalhos-futuros)
- [Como citar](#como-citar)
- [Autoria](#autoria)
- [Licença](#licença)

---

## Sobre o projeto

Os dados clínicos de um paciente costumam ficar fragmentados entre sistemas, cada um com seus formatos. O **HL7 FHIR** se consolidou como padrão de troca, e o **International Patient Summary (IPS)**, norma **ISO 27269**, define o conjunto mínimo de informações clínicas essenciais para o cuidado não planejado. O problema é que o IPS é um **Bundle em JSON**: lê-lo diretamente é difícil para o médico, para a equipe de TI e para o paciente, sobretudo em sistemas sem suporte nativo ao padrão.

O **IPS Visualizer** responde à pergunta: _como automatizar a geração de representações visuais do IPS estruturado em FHIR, facilitando a compreensão das informações?_

A ferramenta recebe um documento IPS (colado em JSON ou obtido da API da plataforma **ClickPalm**) e o apresenta organizado por seção, com a técnica visual adequada a cada tipo de dado. Ela **apresenta o que o documento traz**: não altera, não corrige e não interpreta clinicamente os dados.

> Projeto desenvolvido como Trabalho de Conclusão de Curso em Ciência da Computação da **UNISC** (2026), com o título _Representação visual do International Patient Summary (IPS) estruturado em FHIR_, sob orientação da Profa. Dra. Daniela Duarte da Silva Bagatini, no contexto da plataforma ClickPalm.

## Funcionalidades

- **Duas fontes de dados:** busca na API FHIR da ClickPalm (por ID do paciente ou por CPF) ou colagem direta do Bundle IPS em JSON.
- **Cinco seções do IPS**, na mesma ordem da ClickPalm: medicamentos, alergias, lista de problemas, resultados de diagnósticos e histórico de procedimentos.
- **Técnica visual por natureza do dado:** linhas do tempo (Plotly) para dados temporais e post-its coloridos para dados categóricos.
- **Resumo no topo** com a contagem de registros por seção.
- **Cores padronizadas por situação**, sempre acompanhadas do texto da situação (não dependem só da cor).
- **Observações por seção**, com nome opcional, data e hora da última edição; podem ser editadas e removidas.
- **Exportação em PDF de página única**, com finalidade obrigatória e inclusão opcional de nome, idade e demais dados do paciente.
- **Tratamento de erros amigável:** mensagem simples, com os detalhes técnicos recolhidos.
- **Distinção entre vazio e ausência:** seções sem dados mostram _"Informação indisponível"_, o que não significa ausência clínica.
- **Funciona localmente**, sem banco de dados, sem telemetria e sem guardar o documento.

## Demonstração

| Tela inicial | Resumo e linhas do tempo |
|:---:|:---:|
| ![Tela inicial](docs/img/tela-inicial.png) | ![Linhas do tempo](docs/img/linhas-do-tempo.png) |

| Post-its de alergias e problemas | PDF exportado |
|:---:|:---:|
| ![Post-its](docs/img/post-its.png) | ![PDF](docs/img/pdf-exportado.png) |

## Como cada seção é representada

Cada seção do IPS tem uma natureza de dado, e é ela que define o componente visual.

| Seção | Recurso FHIR de origem | Natureza do dado | Componente visual |
|---|---|---|---|
| Sumário de medicamentos | `MedicationStatement` | Temporal (duração) | Barras na linha do tempo; mostram o uso simultâneo |
| Alergias e intolerâncias | `AllergyIntolerance` | Categórica (sem data de fim) | Post-its coloridos pela situação |
| Lista de problemas | `Condition` | Categórica (texto livre) | Post-its coloridos pela situação |
| Resultados de diagnósticos | `Condition` com CID-10 | Temporal (duração) | Barras na linha do tempo, uma linha por CID; estadiamento e observação no detalhe |
| Histórico de procedimentos | `Procedure` | Temporal (duração e data única) | Barras e losangos, uma raia por modalidade |

Problemas e diagnósticos vêm do mesmo recurso (`Condition`) e são separados pela seção da `Composition` que lista a condição (`11348-0`) e, na falta dela, pelo código CID-10. As modalidades de procedimento são identificadas por códigos SNOMED CT: cirurgia (`387713003`), quimioterapia (`367336001`), imunoterapia (`76334006`), radioterapia (`33195004`) e hormonioterapia (`169413002`); o restante vai para _Outros procedimentos_.

**Cores por situação**

| Cor | Significado |
|---|---|
| 🟨 Amarelo | Ativo / em uso |
| 🟩 Verde | Resolvido |
| ⬜ Cinza | Inativo / encerrado |
| 🟦 Azul | Planejado |
| 🟪 Lilás | Em pausa |
| 🟥 Vermelho | Interrompido |

Quando um item não tem data de fim, a barra só se estende até "hoje" se a situação indica que ele segue em curso; caso contrário, o término aparece como _"não informado"_. Uma linha tracejada marca a data atual.

## Arquitetura

A aplicação é organizada em três camadas, com responsabilidades separadas, e o módulo principal (`app.py`, executado pelo Streamlit) orquestra a chamada delas a cada requisição.

```mermaid
flowchart TD
    U([Usuário]) --> APP[app.py<br/>Orquestração · Streamlit]

    subgraph EXT [Camada de extração · extraction.py]
        direction TB
        API[ClickPalmClient<br/>SMART backend services]
        COLAR[Colar JSON]
    end

    subgraph TRA [Camada de transformação · transformation.py]
        MAP[IpsVisualizationMapper<br/>normaliza · faz o parsing · mapeia por seção]
    end

    subgraph REN [Camada de renderização · rendering.py · export.py]
        TL[Linhas do tempo<br/>Plotly]
        PI[Post-its<br/>HTML e CSS]
        PDF[PDF de página única<br/>Plotly + kaleido]
    end

    CP[(API FHIR<br/>ClickPalm)] --> API
    APP --> EXT
    API --> MAP
    COLAR --> MAP
    MAP -- dataclasses --> TL
    MAP -- dataclasses --> PI
    TL --> PDF
    PI --> PDF
```

**Camada de extração.** Só **obtém** o documento e devolve o JSON bruto, sem interpretá-lo. Entra na API como _serviço de backend SMART_: assina um JWT (`client_assertion`) com a chave privada, troca-o por um token de acesso de 5 minutos (`client_credentials`) e consulta o resumo do paciente. O token é reutilizado enquanto válido e renovado quando necessário, e o limite de requisições informado pela API é respeitado. Falhas (configuração ausente, rede indisponível, credenciais recusadas, paciente não encontrado, limite de requisições) viram mensagens em linguagem simples.

**Camada de transformação.** A classe `IpsVisualizationMapper` trabalha em três etapas: (1) **normaliza** a narrativa textual (`text` com `status` e `div`) de cada recurso; (2) faz o **parsing** do Bundle com `fhir.resources` (R4B), uma verificação **estrutural**; (3) **mapeia cada seção**, com um método por seção (responsabilidade única), e entrega _dataclasses_ à renderização, uma por componente visual.

**Camada de renderização.** Funções que consomem as dataclasses e desenham o componente: figuras Plotly para as seções temporais, HTML/CSS para os post-its e, na exportação, uma figura Plotly única, de página única, em que os post-its viram tabelas.

> A validação do Bundle na aplicação é **estrutural**. A conformidade ao perfil `Bundle-uv-ips` foi verificada à parte, com o HL7 FHIR Validator, e não faz parte do processamento em tempo real.

## Tecnologias

| Categoria | Ferramenta | Versão |
|---|---|---|
| Linguagem | Python | 3.12 |
| Interface web | Streamlit | 1.65.0 |
| Modelos FHIR | fhir.resources (subpacote `R4B`) | 8.3.0 |
| Gráficos | Plotly | 7.1.0 |
| Exportação de figuras | kaleido | 1.4.0 |
| Dados tabulares | pandas | 3.0.6 |
| Cliente HTTP | requests | 2.34.2 |
| Autenticação | PyJWT | 2.15.1 |
| Criptografia | cryptography | 50.0.2 |

O subpacote `R4B` é usado porque `fhir.resources` deixou de oferecer o R4 original a partir da versão 7.0.0. A compatibilidade foi confirmada com o documento de exemplo oficial do IPS Implementation Guide e com os documentos de teste deste repositório.

## Começando

### Pré-requisitos

- **Python 3.12**
- **Google Chrome** instalado, necessário ao kaleido para gerar o PDF
- Git

### Instalação

```bash
# 1. Clone o repositório
git clone https://github.com/MuriloWollmann/ips-visualizer.git
cd ips-visualizer

# 2. Crie e ative um ambiente virtual
python -m venv .venv
source .venv/bin/activate        # Linux/macOS
.venv\Scripts\activate           # Windows (PowerShell/CMD)

# 3. Instale as dependências
pip install -r requirements.txt
```

### Execução

```bash
streamlit run app.py
```

A aplicação abre em `http://localhost:8501`. Por segurança, ela é configurada para atender **apenas ao endereço local** e com a coleta de estatísticas de uso desativada (`.streamlit/config.toml`).

Sem configurar a API, tudo funciona com a opção **Colar JSON**. Para testar, use os documentos da pasta [`json-teste/`](json-teste).

## Configuração da API da ClickPalm

A opção **Buscar via API** só é habilitada quando o acesso está configurado no computador onde a aplicação roda. Caso contrário, o campo aparece desabilitado com uma mensagem explicativa, e a colagem de JSON continua disponível.

### 1. Pré-cadastro

A consulta depende de um pré-cadastro junto à ClickPalm:

1. O acesso da aplicação à API é cadastrado na ClickPalm (identificador do cliente e chave pública correspondente à sua chave privada).
2. A liberação do acesso é solicitada no [portal da API FHIR da ClickPalm](https://fhir.homolog.clickpalm.com.br/portal) (ambiente de homologação), informando organização, finalidade e prazo. O e-mail é confirmado por código, a equipe analisa o pedido e a decisão chega por e-mail; o andamento é acompanhado pelo número de protocolo.
3. Aprovado o acesso, configure as credenciais abaixo.

### 2. Credenciais

Crie o arquivo `.streamlit/secrets.toml` (já ignorado pelo Git) **ou** defina variáveis de ambiente com os mesmos nomes:

```toml
CLICKPALM_BASE_URL = "https://<endereço-da-api>"
CLICKPALM_CLIENT_ID = "<identificador-do-cliente>"
CLICKPALM_PRIVATE_KEY_PATH = "caminho/para/chave-privada.pem"
```

| Variável | Obrigatória | Descrição |
|---|:---:|---|
| `CLICKPALM_BASE_URL` | Sim | Endereço base da API. Exige HTTPS (HTTP só é aceito para o endereço local). |
| `CLICKPALM_CLIENT_ID` | Sim | Identificador do cliente cadastrado na ClickPalm. |
| `CLICKPALM_PRIVATE_KEY_PATH` | Sim | Caminho do arquivo da chave privada. |
| `CLICKPALM_KID` | Não | Força um `kid` específico. Por padrão, é calculado da chave (impressão digital, RFC 7638). |
| `CLICKPALM_CPF_SYSTEM` | Não | Sistema do CPF no parâmetro `identifier`. Padrão: `https://saude.gov.br/fhir/sid/cpf`. |

A chave privada deve estar em **PKCS8**, **RSA** (assinatura `RS384`) ou **EC P-384** (`ES384`); o algoritmo é detectado automaticamente. **A chave nunca deve entrar no repositório**: `*.pem`, `*.key` e `.streamlit/secrets.toml` já estão no `.gitignore`.

### 3. Testando o acesso

Para conferir o login e as credenciais sem abrir o app, com o ambiente virtual ativo:

```bash
python testar_api.py
```

O script lê `.streamlit/secrets.toml`, faz a descoberta SMART e o login e **não imprime a chave nem o token**.

### 4. Como as consultas são feitas

| Busca | Requisição |
|---|---|
| Por **ID do paciente** (`pessoa_id` na ClickPalm) | `GET /fhir/Patient/{id}/$summary` |
| Por **CPF** | `POST /fhir/Patient/$summary`, com o CPF no parâmetro `identifier` **no corpo** |

O CPF vai no corpo da requisição, o que o mantém fora da URL e dos registros de acesso; a aplicação só remove a pontuação e confere os 11 dígitos, e a verificação dos dígitos verificadores é feita pela API. O token de acesso dura 5 minutos e os escopos pedidos são de leitura e busca de sistema para os tipos de recurso consumidos (`Patient`, `Composition`, `AllergyIntolerance`, `Condition`, `MedicationStatement`, `Procedure` e `Observation`).

## Como usar

1. Escolha a **fonte dos dados** no seletor do topo: _Buscar via API_ ou _Colar JSON_.
2. Informe o ID do paciente (ou o CPF), ou cole o Bundle IPS em JSON, e confirme.
3. Leia o **resumo** e as **seções**. Clique no título de uma seção para recolhê-la ou expandi-la; nos gráficos, passe o mouse sobre uma barra ou marcador para ver os detalhes do item.
4. Se quiser, adicione **observações** a cada seção (com nome opcional). Elas ficam só na sessão.
5. Para exportar, escolha o que incluir sobre o paciente, informe a **finalidade do PDF** (obrigatória) e clique em **Gerar PDF completo**; depois, baixe o arquivo.

O botão **Sobre**, no canto superior, abre o guia completo de uso dentro da própria aplicação.

## Documentos de teste

A pasta [`json-teste/`](json-teste) reúne documentos IPS **sintéticos** (nenhum dado de paciente real), usados na validação da solução.

| Arquivo | Finalidade |
|---|---|
| `D1_documento_base.json` | Documento-base, fornecido pela equipe da ClickPalm; os demais foram elaborados a partir dele |
| `D2_tratamento_em_andamento.json` | Tratamento em andamento |
| `D3_dados_incompletos.json` | Dados incompletos, com lacunas inseridas de propósito |
| `D4_historico_longo.json` | Histórico longo, com muitos registros |
| `D5_secoes_sem_dados.json` | Seções sem dados |
| `D6_sem_registro_de_alergia.json` | Sem registro de alergia |
| `D7_sem_dados.json` | Documento sem dados clínicos |
| `D8_sem_campo_entry.json` | Robustez: Bundle sem o campo `entry` |
| `D9_narrativa_sem_div.json` | Robustez: narrativa sem o subcampo `div` |
| `D10_json_nao_bundle.json` | Robustez: JSON que não é um Bundle |
| `D11_status_nao_reconhecidos.json` | Robustez: status não reconhecidos |
| `ips_hl7.json` | Exemplo oficial do IPS Implementation Guide |

D2 a D7 são documentos válidos, com quantidades e situações de dados diferentes. D8 a D11 são de robustez e foram usados apenas nos testes funcionais.

## Validação

A solução foi validada em quatro frentes, descritas no trabalho:

| Frente | Resultado |
|---|---|
| **Testes funcionais** | 17 casos, incluindo a API em homologação (por ID e por CPF); revelaram 11 defeitos, todos corrigidos |
| **Caixa-preta** (tela × documento original, D1 a D7) | Nenhuma divergência |
| **Conformidade** (HL7 FHIR Validator, D1 a D7) | 16 erros, 60 avisos e 190 informações no total. O erro recorrente é o texto de exibição do SNOMED CT `33195004` (radioterapia), vindo do documento de origem; no D1 corrigido, passou sem erros. Os erros do D3 vêm de lacunas inseridas de propósito |
| **Usabilidade** | Teste remoto com uma médica mastologista: 7 tarefas e questionário de satisfação; 6 tarefas sem ajuda e 1 com ajuda; satisfação média de 4,7 (escala de 1 a 5). Resultado exploratório, sem pretensão de generalização |

## Estrutura do repositório

```text
ips-visualizer/
├── app.py                 # Orquestração e interface (Streamlit)
├── extraction.py          # Camada de extração: cliente da API da ClickPalm
├── transformation.py      # Camada de transformação: IpsVisualizationMapper e dataclasses
├── rendering.py           # Camada de renderização: linhas do tempo, post-its, textos
├── export.py              # Exportação do PDF de página única
├── testar_api.py          # Script para testar o login na API sem abrir o app
├── json-teste/            # Documentos IPS sintéticos (D1 a D11 e exemplo oficial)
├── .streamlit/
│   └── config.toml        # Servidor local, sem coleta de estatísticas, tema
├── requirements.txt
└── README.md
```

## Privacidade e segurança

- **Nenhum dado é gravado.** A aplicação não usa arquivo nem banco de dados: o documento e as observações existem apenas durante a sessão e são descartados ao processar outro documento ou ao fechar a página.
- **Execução local.** O servidor atende apenas a `localhost`, e a coleta de estatísticas de uso está desativada.
- **Segredos fora do código.** A chave privada e as credenciais ficam fora do repositório.
- **CPF fora da URL.** Na busca por CPF, o identificador vai no corpo da requisição e não é guardado.
- **PDF sem identificação por padrão.** Nome, idade e demais dados do paciente só entram no PDF se marcados, e vêm desmarcados.
- **LGPD.** Se o PDF incluir dados pessoais, trate o arquivo conforme as regras de proteção de dados aplicáveis.

> Os documentos desta ferramenta são um apoio à leitura. Ela não substitui o documento original nem o julgamento clínico, e a completude das informações depende do que a plataforma de origem registra.

## Limitações

- Não há dados reais: a API foi verificada apenas em **homologação**, com um paciente de teste.
- A usabilidade foi avaliada com **um participante**, com vínculo institucional, em teste remoto.
- A conformidade ao perfil do IPS foi verificada **pontualmente**, com o HL7 FHIR Validator, e não é incorporada à aplicação.
- O documento obtido da API ficou fora do teste caixa-preta e do validador.
- Nos dados de origem, o estadiamento TNM e o tipo de tratamento vêm em texto livre.
- Sinais vitais estão fora do escopo.

## Trabalhos futuros

- Ampliar a avaliação de usabilidade, com mais participantes e outros perfis (equipe de TI e pacientes), com operação direta.
- Ampliar o uso da API (outros pacientes e produção), aplicando caixa-preta e validador ao documento recebido.
- Incorporar a verificação de conformidade ao perfil do IPS à aplicação.
- Estender a ferramenta a outras seções e especialidades.
- Estruturar o estadiamento TNM e o tipo de tratamento.
- Implementar as melhorias identificadas na avaliação de usabilidade: painel de dados do paciente evidentemente expansível, indicação explícita de procedimentos sem data de fim e fonte maior.

## Como citar

O texto completo do trabalho está disponível em [`docs/TCC.pdf`](docs/TCC.pdf).

> WOLLMANN, Murilo Antonio. **Representação visual do International Patient Summary (IPS) estruturado em FHIR**. 2026. Trabalho de Conclusão de Curso (Graduação em Ciência da Computação) – Universidade de Santa Cruz do Sul, Santa Cruz do Sul, 2026.

## Autoria

**Murilo Antonio Wollmann**, Ciência da Computação, Universidade de Santa Cruz do Sul (UNISC).
Orientadora: **Profa. Dra. Daniela Duarte da Silva Bagatini**.
Desenvolvido no contexto da plataforma **ClickPalm**.

## Licença

Este repositório ainda não possui licença definida: até que uma seja adicionada, todos os direitos são reservados ao autor.
