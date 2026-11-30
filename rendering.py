import html
import re
import textwrap
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from transformation import (
    ORDEM_MODALIDADES,
    AllergyCardData,
    DiagnosticCardData,
    DocumentData,
    MedicationTimelineData,
    PatientData,
    ProblemCardData,
    ProcedureTimelineData,
)

COR_PROCEDIMENTO = "#9dbcf0"  # períodos (barras)
COR_PROCEDIMENTO_PONTO = "#1f4e99"  # data única ou sem término (losangos)

FUSO = ZoneInfo("America/Sao_Paulo")

CORES_MEDICAMENTO = {
    "Em uso": "#e0b020",
    "Planejado": "#3b7dd8",
    "Encerrado": "#8a8f98",
    "Interrompido": "#c0504d",
    "Em pausa": "#9b7fd1",
    "Situação desconhecida": "#c4c7cc",
}

CORES_DIAGNOSTICO = {
    "Ativo": "#e0b020",
    "Inativo": "#8a8f98",
    "Resolvido": "#2e9e5b",
}

VERSAO = "1.0.0"

FONTE_API = "api"
FONTE_JSON = "json"

MSG_INDISPONIVEL = (
    "Informação indisponível. A origem não trouxe dados nesta seção, "
    "o que não significa ausência clínica."
)

TEXTO_SOBRE = """
*Versão {versao}*

**O que é esta ferramenta**

O IPS Visualizer foi desenvolvido para visualizar documentos *International Patient Summary* (IPS) gerados a partir de dados da plataforma ClickPalm. O IPS é um resumo clínico padronizado, em formato FHIR; a ferramenta mostra o conteúdo organizado por seção, com gráficos e cartões. Ela apresenta o que o documento traz: não altera, não corrige e não interpreta clinicamente os dados.

**Créditos**

Ferramenta desenvolvida por **Murilo Antonio Wollmann** como parte do Trabalho de Conclusão de Curso em Ciência da Computação da Universidade de Santa Cruz do Sul (UNISC), em 2026, sob orientação da Profa. Dra. Daniela Duarte da Silva Bagatini. O trabalho, intitulado *Representação visual do International Patient Summary (IPS) estruturado em FHIR*, foi realizado no contexto da plataforma ClickPalm.

**Fonte dos dados**

O documento pode ser obtido pelas opções do seletor no topo da página, que são a consulta à API da plataforma ClickPalm, a partir do ID do paciente na ClickPalm ou do CPF, informados na tela, e a colagem direta do documento em formato JSON. A consulta à API só fica disponível quando o acesso foi configurado no computador onde a ferramenta roda; sem isso, o campo aparece desabilitado e a colagem de JSON continua funcionando. A consulta é feita no momento do pedido, e o documento não é guardado.

Os dados exibidos são os que a plataforma de origem registra e disponibiliza; a ferramenta não os complementa.

**Como funciona o acesso à API da ClickPalm**

A consulta pela API depende de um pré-cadastro junto à ClickPalm: sem ele, a ferramenta não consegue consultar a plataforma, e só a colagem de JSON fica disponível. O procedimento, em linhas gerais, é este:

1. **Acesso cadastrado na ClickPalm.** O acesso da aplicação à API é cadastrado na ClickPalm. As credenciais desse acesso (o identificador do cliente e a chave privada) são configuradas no computador onde a ferramenta roda, fora do código, e a chave privada nunca fica no repositório.
2. **Pedido de liberação.** O pedido de liberação de acesso é feito no portal da API FHIR da ClickPalm (fhir.homolog.clickpalm.com.br/portal), com a organização, a finalidade e o prazo desejado. O e-mail do solicitante é confirmado por um código, e a equipe da ClickPalm analisa o pedido e informa a decisão por e-mail. O andamento pode ser acompanhado nesse mesmo portal com o número de protocolo e o código de acompanhamento.
3. **Consulta.** Com o acesso configurado, a ferramenta se autentica na API e solicita o resumo do paciente conforme a opção escolhida na tela: pelo ID do paciente, que é o número do paciente na ClickPalm (campo pessoa_id), ou pelo CPF. O CPF é enviado no corpo do pedido, sem aparecer no endereço, e a ferramenta não o guarda; é a API que confere se ele é válido, e ela responde que não encontrou o paciente quando o CPF não existe. O documento vem do prontuário do paciente na ClickPalm.

O cadastro e o pedido de liberação são feitos junto à ClickPalm, no portal da API; esta ferramenta não os realiza. A busca por CPF depende de o acesso cadastrado na ClickPalm permitir essa consulta. O efeito da aprovação do pedido sobre o acesso a cada paciente depende de confirmação com a plataforma. Se a API recusar o acesso ou não encontrar o registro, a ferramenta explica o motivo em uma mensagem.

**Como usar**

1. Escolha a fonte dos dados no seletor do topo da página.
2. Conforme a fonte escolhida, informe o documento IPS (por exemplo, colando o JSON na caixa de texto) ou os dados pedidos na tela, e confirme no botão da tela.
3. Leia o resumo e as seções. Para ver outro documento, processe-o: o conteúdo anterior é substituído.

Se o documento não puder ser lido, a ferramenta avisa e deixa os detalhes técnicos disponíveis, recolhidos.

**O que você vê**

- **Resumo no topo:** quantos registros existem em cada seção. O traço "—" indica que não há informação disponível naquela seção.
- **Seções:** clique no título para recolher ou expandir. Itens com datas aparecem em linhas do tempo (medicamentos, diagnósticos e procedimentos); os demais (alergias e lista de problemas), em post-its coloridos pela situação: amarelo para ativo, cinza para inativo e verde para resolvido. Logo acima do resumo fica o nome do paciente, quando o documento o traz (os demais dados, como idade, CPF, contato e endereço, ficam recolhidos em \"Dados do paciente\"), e uma linha sobre a origem (API ou JSON colado) e a data de geração do documento.
- **Detalhes:** nos gráficos, passe o mouse sobre uma barra ou marcador para ver mais informações do item. Nos diagnósticos, que aparecem somente na linha do tempo, isso mostra a descrição, o estadiamento, as datas e a observação.
- **Alergias:** cada alergia é um post-it e mostra a data de início e, quando o documento informa que a alergia não foi confirmada, o aviso "Não confirmada".
- **Registros sem data:** itens sem data não entram no gráfico e aparecem em uma lista logo abaixo dele.
- **Situação:** a situação de cada item (por exemplo, em uso ou encerrado) vem do próprio documento. As cores seguem o mesmo padrão em todo o app: amarelo para ativo ou em uso, azul para planejado, lilás para em pausa, vermelho para interrompido, cinza para encerrado ou inativo e verde para resolvido. A linha tracejada cinza escura marca "hoje". O texto da situação sempre acompanha a cor.
- **Ordem:** alergias, medicamentos, diagnósticos e procedimentos aparecem em ordem cronológica, do início mais antigo ao mais recente, com os itens sem data no fim. Na lista de problemas, os ativos vêm primeiro. Períodos muito curtos ganham uma largura mínima no gráfico para continuarem visíveis; as datas exatas estão na tabela e ao passar o mouse.
- **Mesmo diagnóstico mais de uma vez:** se o mesmo CID aparece mais de uma vez no documento (por exemplo, uma recidiva), cada registro é uma barra própria, na mesma linha do gráfico, e uma linha própria na tabela do PDF. O mesmo vale para um medicamento retomado depois de interrompido.
- **Procedimentos:** períodos aparecem como barras azuis, e datas únicas ou sem término como losangos azul-escuros.

**"Informação indisponível"**

Significa que o documento não trouxe dados naquela seção. Isso **não** indica que o paciente não tenha o registro (por exemplo, que não tenha alergias): apenas que a informação não está disponível na origem.

**Observações**

Cada seção tem um campo para registrar uma observação, com um nome opcional. A observação aparece com o nome informado (ou "Observação do Usuário"), junto da data e da hora em que foi adicionada, e pode ser editada ou removida a qualquer momento. Uma observação editada é identificada como tal, e a data e a hora mostradas passam a ser as da última edição.

As observações são suas: não fazem parte do documento clínico e não são enviadas à ClickPalm nem a outro sistema. Elas existem apenas durante a sessão de uso e são descartadas ao processar outro documento ou ao fechar ou recarregar a página.

**PDF do resumo**

Depois de processar um documento, é possível gerar um PDF de uma página com o cabeçalho, o resumo com a contagem de registros, todas as seções, os gráficos, os detalhes de cada item em tabelas e as observações, e então baixá-lo.

- O nome e a idade do paciente só entram no PDF se você marcar, separadamente, as opções "Incluir nome do paciente no PDF" e "Incluir idade do paciente no PDF". Uma terceira opção, "Incluir demais dados do paciente" (disponível quando o nome é incluído), acrescenta nascimento, sexo, CPF, identificador, contatos e endereço. Todas vêm desmarcadas.
- O campo obrigatório "Finalidade do PDF" (consulta, encaminhamento, segunda opinião, continuidade do cuidado ou outra, com texto livre de até 120 caracteres) acrescenta uma linha "Finalidade" ao cabeçalho do PDF. O PDF só pode ser gerado depois de informá-la, e o campo começa vazio a cada documento processado.
- O PDF mostra o estado do momento em que foi gerado. Se você alterar as observações ou essa opção depois, gere o PDF de novo.
- Se você incluir dados pessoais no PDF, trate o arquivo conforme as regras de proteção de dados aplicáveis (LGPD).

**Privacidade**

Esta versão não grava o documento nem as observações em arquivo ou banco de dados: o conteúdo fica disponível apenas durante a sessão de uso. Na consulta à API, a ferramenta lê o documento diretamente da ClickPalm e não guarda uma cópia.

**Importante**

A ferramenta é um apoio à leitura. Ela não substitui o documento original nem o julgamento clínico, e a completude das informações depende do que a plataforma de origem registra.
"""

@st.dialog("Sobre o IPS Visualizer")
def _mostrar_sobre():
    st.markdown(TEXTO_SOBRE.replace("{versao}", VERSAO))


def render_help():
    if st.button("Sobre", icon=":material/help:", width="stretch"):
        _mostrar_sobre()


def texto_paciente(paciente: PatientData | None) -> str | None:
    if paciente is None:
        return None
    if paciente.age is None:
        return paciente.name
    return f"{paciente.name} · {paciente.age} {'ano' if paciente.age == 1 else 'anos'}"


def texto_documento(documento: DocumentData | None, fonte: str | None) -> str | None:
    """Linha discreta sobre a origem do documento (API ou JSON colado)."""
    gerado = documento.generated_at if documento else None
    data = gerado.astimezone(FUSO).strftime("%d/%m/%Y %H:%M") if gerado else None
    if fonte == FONTE_API:
        texto = "Documento gerado pela API da ClickPalm"
    elif fonte == FONTE_JSON:
        texto = "Documento fornecido em JSON"
        if data:
            texto += ", gerado"
    else:
        return None
    if data:
        texto += f" em {data}"
    return texto


def texto_resumo(dados) -> str:
    """Contagens por seção, em uma linha (usada no fim do PDF)."""
    alergias = dados["alergias"]
    itens = [
        ("Medicamentos", _contagem(dados["medicamentos"])),
        ("Alergias", _contagem(alergias, sum(1 for a in alergias if not a.is_absence))),
        ("Problemas", _contagem(dados["problemas"])),
        ("Diagnósticos", _contagem(dados["diagnosticos"])),
        ("Procedimentos", _contagem(dados["procedimentos"])),
    ]
    return " · ".join(f"{rotulo}: {valor}" for rotulo, valor in itens)


def _grupos_dados_paciente(paciente: PatientData | None) -> list[list[str]]:
    """Dados do paciente além de nome e idade: [dados pessoais, contato e endereço]."""
    if paciente is None:
        return []
    pessoais = []
    if paciente.birth_date:
        pessoais.append(f"Nascimento: {paciente.birth_date}")
    if paciente.gender:
        pessoais.append(f"Sexo: {paciente.gender}")
    pessoais += [f"{rotulo}: {valor}" for rotulo, valor in paciente.identifiers]
    contato = [f"{rotulo}: {valor}" for rotulo, valor in paciente.contacts]
    if paciente.address:
        contato.append(f"Endereço: {paciente.address}")
    return [grupo for grupo in (pessoais, contato) if grupo]


def linhas_dados_paciente(paciente: PatientData | None) -> list[str]:
    """Os mesmos dados em até duas linhas de texto (usadas no PDF)."""
    return [" · ".join(grupo) for grupo in _grupos_dados_paciente(paciente)]


def render_contexto(paciente: PatientData | None, documento: DocumentData | None, fonte: str | None):
    if paciente is not None and paciente.name:
        st.markdown(f"**Paciente:** {paciente.name}")
        grupos = _grupos_dados_paciente(paciente)
        if paciente.age is not None:
            idade = f"Idade: {paciente.age} {'ano' if paciente.age == 1 else 'anos'}"
            grupos = [[idade] + grupos[0]] + grupos[1:] if grupos else [[idade]]
        if grupos:
            with st.expander("Dados do paciente"):
                for grupo in grupos:
                    for item in grupo:
                        st.markdown(f"- {_escapar_markdown(item)}")
    doc = texto_documento(documento, fonte)
    if doc:
        st.caption(doc)


def _contagem(itens, valor=None):
    if not itens:
        return "—"
    return len(itens) if valor is None else valor


def render_summary(alergias, medicamentos, problemas, diagnosticos, procedimentos):
    contagens = [
        ("Medicamentos", _contagem(medicamentos)),
        ("Alergias", _contagem(alergias, sum(1 for a in alergias if not a.is_absence))),
        ("Problemas", _contagem(problemas)),
        ("Diagnósticos", _contagem(diagnosticos)),
        ("Procedimentos", _contagem(procedimentos)),
    ]
    colunas = st.columns(len(contagens))
    for coluna, (rotulo, valor) in zip(colunas, contagens):
        with coluna:
            st.metric(rotulo, valor, border=True)


def _escapar_markdown(texto: str) -> str:
    return re.sub(r"([\\`*_{}\[\]()#+\-.!|>~$])", r"\\\1", texto)


def render_observations(secao: str):
    notas = st.session_state.setdefault("observacoes", {}).setdefault(secao, [])
    chave_edicao = f"editando_{secao}"
    em_edicao = st.session_state.get(chave_edicao)
    if em_edicao is not None and em_edicao >= len(notas):
        em_edicao = None
        st.session_state.pop(chave_edicao, None)

    for i, nota in enumerate(notas):
        if i == em_edicao:
            _formulario_edicao(secao, i, nota, chave_edicao)
            continue
        autor = nota.get("autor") or "Observação do Usuário"
        data_hora = nota.get("data_hora") or nota.get("data", "")
        if nota.get("editada"):
            data_hora += ", editada"
        col_texto, col_editar, col_remover = st.columns([9, 1, 1], vertical_alignment="center")
        with col_texto:
            st.markdown(
                f"*“{_escapar_markdown(nota['texto'])}”* "
                f"— {_escapar_markdown(autor)} ({data_hora})"
            )
        with col_editar:
            if st.button(
                "", key=f"editar_{secao}_{i}",
                icon=":material/edit:", help="Editar observação",
            ):
                st.session_state[chave_edicao] = i
                st.rerun()
        with col_remover:
            if st.button(
                "", key=f"remover_{secao}_{i}",
                icon=":material/delete:", help="Remover observação",
            ):
                notas.pop(i)
                st.session_state.pop(chave_edicao, None)
                st.rerun()

    with st.form(key=f"form_obs_{secao}", clear_on_submit=True, border=False):
        col_texto, col_nome = st.columns([3, 1])
        with col_texto:
            texto = st.text_input(
                "Observação",
                placeholder="Adicionar observação sobre esta seção...",
                label_visibility="collapsed",
            )
        with col_nome:
            nome = st.text_input(
                "Nome",
                value=st.session_state.get("nome_usuario", ""),
                placeholder="Seu nome (opcional)",
                label_visibility="collapsed",
            )
        enviado = st.form_submit_button("Adicionar", icon=":material/note_add:")
    if enviado and texto.strip():
        st.session_state["nome_usuario"] = nome.strip()
        notas.append({
            "texto": texto.strip(),
            "autor": nome.strip(),
            "data_hora": datetime.now(FUSO).strftime("%d/%m/%Y %H:%M"),
        })
        st.rerun()


def _formulario_edicao(secao: str, i: int, nota: dict, chave_edicao: str):
    """Formulário para alterar o texto e o nome de uma observação já salva."""
    with st.form(key=f"form_edicao_{secao}_{i}", border=False):
        col_texto, col_nome = st.columns([3, 1])
        with col_texto:
            texto = st.text_input(
                "Editar observação",
                value=nota["texto"],
                label_visibility="collapsed",
            )
        with col_nome:
            nome = st.text_input(
                "Nome",
                value=nota.get("autor", ""),
                placeholder="Seu nome (opcional)",
                label_visibility="collapsed",
            )
        col_salvar, col_cancelar, _ = st.columns([1, 1, 3])
        salvar = col_salvar.form_submit_button("Salvar", icon=":material/check:")
        cancelar = col_cancelar.form_submit_button("Cancelar", icon=":material/close:")
    if cancelar:
        st.session_state.pop(chave_edicao, None)
        st.rerun()
    if salvar:
        if not texto.strip():
            st.warning("A observação não pode ficar vazia. Para apagá-la, use o botão de remover.")
        else:
            novo_texto, novo_autor = texto.strip(), nome.strip()
            if novo_texto != nota["texto"] or novo_autor != nota.get("autor", ""):
                nota["texto"] = novo_texto
                nota["autor"] = novo_autor
                nota["editada"] = True
                nota["data_hora"] = datetime.now(FUSO).strftime("%d/%m/%Y %H:%M")
                st.session_state["nome_usuario"] = novo_autor
            st.session_state.pop(chave_edicao, None)
            st.rerun()


def _selo_status(status: str) -> str:
    if status == "Ativo":
        return "🟡 Ativo"
    if status == "Inativo":
        return "⚪ Inativo"
    return "🟢 Resolvido"


# Cores dos post-its: (fundo, borda) por situação. A cor reforça o selo de texto, não o substitui.
CORES_POSTIT = {
    "Ativo": ("#FFF1A8", "#D9B800"),
    "Inativo": ("#E4E4E4", "#A8A8A8"),
    "Resolvido": ("#CFEFCB", "#6FB86A"),
    "Ausencia": ("#F6F6F6", "#BDBDBD"),
}

_CSS_POSTITS = (
    "<style>"
    ".postits{display:grid;grid-template-columns:repeat(auto-fill,minmax(190px,1fr));gap:14px;margin:4px 0 8px}"
    ".postit{padding:12px 14px;border-radius:3px 3px 14px 3px;color:#262626;"
    "box-shadow:2px 3px 6px rgba(0,0,0,.22);border-left:5px solid;line-height:1.35}"
    ".postit-titulo{font-weight:700;font-size:1rem;margin-bottom:6px;overflow-wrap:anywhere}"
    ".postit-linha{font-size:.85rem}"
    "</style>"
)


def _postit(titulo: str, linhas: list[str], cor: str, tracejado: bool = False) -> str:
    fundo, borda = CORES_POSTIT[cor]
    estilo = f"background:{fundo};border-left-color:{borda};"
    if tracejado:
        estilo += f"border:1px dashed {borda};"
    corpo = "".join(f'<div class="postit-linha">{html.escape(l)}</div>' for l in linhas)
    return f'<div class="postit" style="{estilo}"><div class="postit-titulo">{html.escape(titulo)}</div>{corpo}</div>'


def _mostrar_postits(postits: list[str]):
    st.markdown(_CSS_POSTITS + '<div class="postits">' + "".join(postits) + "</div>", unsafe_allow_html=True)


def render_allergies(cartoes: list[AllergyCardData]):
    if not cartoes:
        st.info(MSG_INDISPONIVEL)
        return

    postits = []
    for cartao in cartoes:
        if cartao.is_absence:
            postits.append(_postit(cartao.name, ["Sem registro de alergia"], "Ausencia", tracejado=True))
            continue
        linhas = [_selo_status(cartao.status)]
        if cartao.confirmation:
            linhas.append(f"⚠️ {cartao.confirmation}")
        if cartao.start_date:
            linhas.append(f"Início: {cartao.start_date}")
        postits.append(_postit(cartao.name, linhas, cartao.status))
    _mostrar_postits(postits)


def render_problems(cartoes: list[ProblemCardData]):
    if not cartoes:
        st.info(MSG_INDISPONIVEL)
        return

    postits = []
    for cartao in cartoes:
        postits.append(_postit(cartao.name, [_selo_status(cartao.status)], cartao.status))
    _mostrar_postits(postits)


def render_diagnostic_results(cartoes: list[DiagnosticCardData]):
    if not cartoes:
        st.info(MSG_INDISPONIVEL)
        return

    fig = figura_diagnosticos(cartoes)
    if fig is not None:
        st.plotly_chart(fig)

    sem_data = [c for c in cartoes if c.start is None]
    if sem_data:
        st.caption("Registros sem data de início")
        for c in sem_data:
            texto = f"- **{c.cid_code}** — {c.description}"
            if c.staging:
                texto += f" · {c.staging}"
            if c.note:
                texto += f" · {c.note}"
            st.markdown(texto)


def _fim_minimo(inicio: date, fim: date, janela: tuple[date, date]) -> date:
    """Garante que uma barra curta continue visível (cerca de 1,2% da janela do gráfico)."""
    minimo = max(1, round((janela[1] - janela[0]).days * 0.012))
    return max(fim, inicio + timedelta(days=minimo))


def _fim_diagnostico(c: DiagnosticCardData, hoje: date):
    """(data final da barra, texto do término) de um diagnóstico com início."""
    if c.end is not None:
        fim, texto = c.end, c.end.strftime("%d/%m/%Y")
    elif c.status == "Ativo":
        fim, texto = hoje, "em andamento"
    else:
        fim, texto = c.start, "não informado"
    if fim <= c.start:
        fim = c.start + timedelta(days=1)
    return fim, texto


def figura_diagnosticos(cartoes: list[DiagnosticCardData]):
    """Linha do tempo dos diagnósticos que têm data de início (None se nenhum tem)."""
    com_data = [c for c in cartoes if c.start is not None]
    if not com_data:
        return None
    hoje = date.today()
    janela = (min(c.start for c in com_data), max([hoje] + [c.end for c in com_data if c.end]))

    # o mesmo CID (ex.: recidiva) fica na mesma linha, com uma barra por registro
    rotulos = {}
    linhas = []
    for c in com_data:
        titulo = f"{c.cid_code} — {c.description}"
        if c.cid_code not in rotulos:
            rotulos[c.cid_code] = "<br>".join(textwrap.wrap(titulo, width=26)) or titulo
        rotulo = rotulos[c.cid_code]
        fim, fim_txt = _fim_diagnostico(c, hoje)
        fim = _fim_minimo(c.start, fim, janela)
        linhas.append({
            "Diagnóstico": rotulo,
            "Título": titulo,
            "Início": pd.Timestamp(c.start),
            "Fim": pd.Timestamp(fim),
            "Situação": c.status,
            "Descrição": c.description,
            "Estadiamento": c.staging or "–",
            "Observação": c.note or "–",
            "InícioTxt": c.start.strftime("%d/%m/%Y"),
            "FimTxt": fim_txt,
        })
    df = pd.DataFrame(linhas)

    fig = px.timeline(
        df,
        x_start="Início",
        x_end="Fim",
        y="Diagnóstico",
        color="Situação",
        color_discrete_map=CORES_DIAGNOSTICO,
        category_orders={"Diagnóstico": list(dict.fromkeys(df["Diagnóstico"]))[::-1]},
        custom_data=["Descrição", "Estadiamento", "InícioTxt", "FimTxt", "Observação", "Título"],
    )
    fig.update_traces(
        hovertemplate=(
            "<b>%{customdata[5]}</b><br>Estadiamento: %{customdata[1]}"
            "<br>Início: %{customdata[2]}<br>Término: %{customdata[3]}"
            "<br>Observação: %{customdata[4]}"
            "<extra></extra>"
        )
    )
    fig.update_yaxes(autorange="reversed", title=None)
    fig.update_xaxes(title=None, tickformat="%m/%Y")
    fig.add_shape(
        type="line",
        x0=pd.Timestamp(hoje), x1=pd.Timestamp(hoje),
        y0=0, y1=1, yref="paper",
        line=dict(color="#4a4f57", dash="dash", width=1),
    )
    fig.add_annotation(
        x=pd.Timestamp(hoje), y=1, yref="paper",
        text="hoje", showarrow=False, yanchor="bottom",
        font=dict(color="#4a4f57"),
    )
    fig.update_layout(
        height=120 + 40 * len(df) + 14 * sum(r.count('<br>') for r in df['Diagnóstico']),
        margin=dict(l=0, r=0, t=30, b=0),
        legend_title_text="",
    )
    return fig


def figura_medicamentos(itens: list[MedicationTimelineData]):
    """Figura da linha do tempo de medicamentos (None se nenhum tem data)."""
    com_data = [m for m in itens if m.start is not None]
    if not com_data:
        return None
    hoje = date.today()
    janela = (min(m.start for m in com_data), max([hoje] + [m.end for m in com_data if m.end]))

    linhas = []
    for m in com_data:
        if m.end is not None:
            fim = m.end
            fim_txt = m.end.strftime("%d/%m/%Y")
        elif m.situation == "Em uso":
            fim = hoje
            fim_txt = "em uso"
        else:
            fim = m.start
            fim_txt = "não informado"
        fim = _fim_minimo(m.start, fim, janela)
        linhas.append({
            "Medicamento": m.name,
            "Início": pd.Timestamp(m.start),
            "Fim": pd.Timestamp(fim),
            "Situação": m.situation,
            "Posologia": m.dosage or "–",
            "InícioTxt": m.start.strftime("%d/%m/%Y"),
            "FimTxt": fim_txt,
        })
    df = pd.DataFrame(linhas)

    fig = px.timeline(
        df,
        x_start="Início",
        x_end="Fim",
        y="Medicamento",
        color="Situação",
        color_discrete_map=CORES_MEDICAMENTO,
        category_orders={"Medicamento": list(dict.fromkeys(df["Medicamento"]))[::-1]},
        custom_data=["Posologia", "InícioTxt", "FimTxt"],
    )
    fig.update_traces(
        hovertemplate=(
            "<b>%{y}</b><br>Posologia: %{customdata[0]}"
            "<br>Início: %{customdata[1]}<br>Término: %{customdata[2]}"
            "<extra></extra>"
        )
    )
    fig.update_yaxes(autorange="reversed", title=None)
    fig.update_xaxes(title=None, tickformat="%m/%Y")
    fig.add_shape(
        type="line",
        x0=pd.Timestamp(hoje), x1=pd.Timestamp(hoje),
        y0=0, y1=1, yref="paper",
        line=dict(color="#4a4f57", dash="dash", width=1),
    )
    fig.add_annotation(
        x=pd.Timestamp(hoje), y=1, yref="paper",
        text="hoje", showarrow=False, yanchor="bottom",
        font=dict(color="#4a4f57"),
    )
    fig.update_layout(
        height=120 + 40 * len(df),
        margin=dict(l=0, r=0, t=30, b=0),
        legend_title_text="",
    )
    return fig


def render_medications(itens: list[MedicationTimelineData]):
    if not itens:
        st.info(MSG_INDISPONIVEL)
        return

    fig = figura_medicamentos(itens)
    if fig is not None:
        st.plotly_chart(fig)

    sem_data = [m for m in itens if m.start is None]
    if sem_data:
        st.caption("Registros sem data")
        for m in sem_data:
            texto = f"- **{m.name}**"
            if m.dosage:
                texto += f" — {m.dosage}"
            st.markdown(texto)


def _eh_barra(p: ProcedureTimelineData) -> bool:
    return p.is_period and (p.end is not None or p.situation == "Em andamento")


def _txt_data(d: date) -> str:
    return d.strftime("%d/%m/%Y")


def _txt_datas_procedimento(p: ProcedureTimelineData) -> str:
    if p.is_period and p.end is not None:
        base = f"{_txt_data(p.start)} → {_txt_data(p.end)}"
    elif p.is_period and p.situation == "Em andamento":
        base = f"{_txt_data(p.start)} → em andamento"
    elif p.is_period:
        base = f"{_txt_data(p.start)} (término não informado)"
    else:
        base = _txt_data(p.start)
    return f"{base} · {p.situation}"


def figura_procedimentos(itens: list[ProcedureTimelineData]):
    """Figura das raias de procedimentos (None se nenhum tem data)."""
    com_data = [p for p in itens if p.start is not None]
    if not com_data:
        return None
    hoje = date.today()

    janela = (min(p.start for p in com_data), max([hoje] + [p.end for p in com_data if p.end]))
    barras = [p for p in com_data if _eh_barra(p)]
    pontos = [p for p in com_data if not _eh_barra(p)]
    presentes = {p.modality for p in com_data}
    raias = [m for m in ORDEM_MODALIDADES if m in presentes]
    modelo_hover = (
        "<b>%{customdata[0]}</b><br>%{customdata[1]}"
        "<br>%{customdata[2]}<extra></extra>"
    )

    fig = go.Figure()
    if barras:
        fig.add_trace(go.Bar(
            y=[p.modality for p in barras],
            base=[pd.Timestamp(p.start) for p in barras],
            x=[(_fim_minimo(p.start, p.end or hoje, janela) - p.start).days * 86_400_000 for p in barras],
            orientation="h",
            marker_color=COR_PROCEDIMENTO,
            name="Período",
            customdata=[
                [p.description, _txt_datas_procedimento(p), p.note or "–"]
                for p in barras
            ],
            hovertemplate=modelo_hover,
        ))
    if pontos:
        fig.add_trace(go.Scatter(
            y=[p.modality for p in pontos],
            x=[pd.Timestamp(p.start) for p in pontos],
            mode="markers",
            marker=dict(symbol="diamond", size=14, color=COR_PROCEDIMENTO_PONTO),
            name="Data única ou sem término",
            customdata=[
                [p.description, _txt_datas_procedimento(p), p.note or "–"]
                for p in pontos
            ],
            hovertemplate=modelo_hover,
        ))

    fig.update_xaxes(type="date", tickformat="%m/%Y", title=None)
    fig.update_yaxes(
        categoryorder="array", categoryarray=raias,
        autorange="reversed", title=None,
    )
    fig.add_shape(
        type="line",
        x0=pd.Timestamp(hoje), x1=pd.Timestamp(hoje),
        y0=0, y1=1, yref="paper",
        line=dict(color="#4a4f57", dash="dash", width=1),
    )
    fig.add_annotation(
        x=pd.Timestamp(hoje), y=1, yref="paper",
        text="hoje", showarrow=False, yanchor="bottom",
        font=dict(color="#4a4f57"),
    )
    fig.update_layout(
        height=150 + 50 * len(raias),
        margin=dict(l=0, r=0, t=30, b=0),
        legend=dict(orientation="h", y=-0.25),
    )
    return fig


def render_procedures(itens: list[ProcedureTimelineData]):
    if not itens:
        st.info(MSG_INDISPONIVEL)
        return

    fig = figura_procedimentos(itens)
    if fig is not None:
        st.plotly_chart(fig)

    sem_data = [p for p in itens if p.start is None]
    if sem_data:
        st.caption("Registros sem data")
        for p in sem_data:
            texto = f"- **{p.modality}** — {p.description}"
            if p.note:
                texto += f" ({p.note})"
            st.markdown(texto)