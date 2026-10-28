import re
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
    MedicationTimelineData,
    ProblemCardData,
    ProcedureTimelineData,
)

COR_PROCEDIMENTO = "#3b7dd8"

FUSO = ZoneInfo("America/Sao_Paulo")

CORES_MEDICAMENTO = {
    "Em uso": "#2e9e5b",
    "Planejado": "#3b7dd8",
    "Encerrado": "#8a8f98",
    "Interrompido": "#c0504d",
    "Em pausa": "#d9a441",
    "Situação desconhecida": "#c4c7cc",
}

MSG_INDISPONIVEL = (
    "Informação indisponível. A origem não trouxe dados nesta seção, "
    "o que não significa ausência clínica."
)

TEXTO_SOBRE = """
**O que é esta ferramenta**

O IPS Visualizer foi desenvolvido para visualizar documentos *International Patient Summary* (IPS) gerados a partir de dados da plataforma ClickPalm. O IPS é um resumo clínico padronizado, em formato FHIR; a ferramenta mostra o conteúdo organizado por seção, com gráficos e cartões. Ela apresenta o que o documento traz: não altera, não corrige e não interpreta clinicamente os dados.

**Fonte dos dados**

O documento pode ser obtido pelas opções do seletor no topo da página, que são a consulta à plataforma ClickPalm e a colagem direta do documento em formato JSON. A disponibilidade de cada opção aparece no próprio seletor.

Os dados exibidos são os que a plataforma de origem registra e disponibiliza; a ferramenta não os complementa.

**Como usar**

1. Escolha a fonte dos dados no seletor do topo da página.
2. Conforme a fonte escolhida, informe o documento IPS (por exemplo, colando o JSON na caixa de texto) ou os dados pedidos na tela, e confirme no botão da tela.
3. Leia o resumo e as seções. Para ver outro documento, processe-o: o conteúdo anterior é substituído.

Se o documento não puder ser lido, a ferramenta avisa e deixa os detalhes técnicos disponíveis, recolhidos.

**O que você vê**

- **Resumo no topo:** quantos registros existem em cada seção. O traço "—" indica que não há informação disponível naquela seção.
- **Seções:** clique no título para recolher ou expandir. Itens com datas aparecem em linhas do tempo; os demais, em cartões.
- **Detalhes:** nos gráficos, passe o mouse sobre uma barra ou marcador para ver mais informações do item.
- **Registros sem data:** itens sem data não entram no gráfico e aparecem em uma lista logo abaixo dele.
- **Situação:** a situação de cada item (por exemplo, em uso ou encerrado) vem do próprio documento.

**"Informação indisponível"**

Significa que o documento não trouxe dados naquela seção. Isso **não** indica que o paciente não tenha o registro (por exemplo, que não tenha alergias): apenas que a informação não está disponível na origem.

**Observações**

Cada seção tem um campo para registrar uma observação, com um nome opcional. A observação aparece com o nome informado (ou "Observação do Usuário"), junto da data e da hora em que foi adicionada, e pode ser editada ou removida a qualquer momento. Uma observação editada é identificada como tal, e a data e a hora mostradas continuam sendo as do primeiro registro.

As observações são suas: não fazem parte do documento clínico e não são enviadas à ClickPalm nem a outro sistema. Elas existem apenas durante a sessão de uso e são descartadas ao processar outro documento ou ao fechar ou recarregar a página.

**Imagem do resumo**

Depois de processar um documento, é possível gerar uma imagem com todas as seções, os gráficos, os detalhes em forma de texto e as observações, e então baixá-la.

- A identificação é um campo opcional e livre: o que você digitar aparece no cabeçalho da imagem. A ferramenta não identifica o paciente por conta própria.
- A imagem mostra o estado do momento em que foi gerada. Se você alterar as observações ou a identificação depois, gere a imagem de novo.
- Se você incluir dados pessoais na imagem, trate o arquivo conforme as regras de proteção de dados aplicáveis (LGPD).

**Privacidade**

Esta versão não grava o documento nem as observações em arquivo ou banco de dados: o conteúdo fica disponível apenas durante a sessão de uso.

**Importante**

A ferramenta é um apoio à leitura. Ela não substitui o documento original nem o julgamento clínico, e a completude das informações depende do que a plataforma de origem registra.
"""

@st.dialog("Sobre o IPS Visualizer")
def _mostrar_sobre():
    st.markdown(TEXTO_SOBRE)


def render_help():
    if st.button("Sobre", icon=":material/help:", width="stretch"):
        _mostrar_sobre()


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
                st.session_state["nome_usuario"] = novo_autor
            st.session_state.pop(chave_edicao, None)
            st.rerun()


def _selo_status(status: str) -> str:
    if status == "Ativo":
        return "🔴 Ativo"
    if status == "Inativo":
        return "🟡 Inativo"
    return "🟢 Resolvido"


def _selo_condicao(status: str) -> str | None:
    # Condition.clinicalStatus chega sempre "active" nesta API: só mostra se houver informação
    return None if status == "Ativo" else _selo_status(status)


def render_allergies(cartoes: list[AllergyCardData]):
    if not cartoes:
        st.info(MSG_INDISPONIVEL)
        return

    colunas = st.columns(min(len(cartoes), 4))
    for i, cartao in enumerate(cartoes):
        with colunas[i % len(colunas)]:
            st.markdown(f"**{cartao.name}**")
            if cartao.is_absence:
                st.caption("⚪ Sem registro de alergia")
            else:
                st.caption(_selo_status(cartao.status))


def render_problems(cartoes: list[ProblemCardData]):
    if not cartoes:
        st.info(MSG_INDISPONIVEL)
        return

    colunas = st.columns(min(len(cartoes), 4))
    for i, cartao in enumerate(cartoes):
        with colunas[i % len(colunas)]:
            st.markdown(f"**{cartao.name}**")
            selo = _selo_condicao(cartao.status)
            if selo:
                st.caption(selo)


def render_diagnostic_results(cartoes: list[DiagnosticCardData]):
    if not cartoes:
        st.info(MSG_INDISPONIVEL)
        return

    for cartao in cartoes:
        with st.container(border=True):
            st.markdown(f"**{cartao.cid_code} — {cartao.description}**")
            selo = _selo_condicao(cartao.status)
            if selo:
                st.caption(selo)
            st.markdown(f"**Estadiamento:** {cartao.staging or '–'}")
            st.markdown(f"**Data de início:** {cartao.onset_date or '–'}")
            st.markdown(f"**Observação:** {cartao.note or '–'}")


def figura_medicamentos(itens: list[MedicationTimelineData]):
    """Figura da linha do tempo de medicamentos (None se nenhum tem data)."""
    com_data = [m for m in itens if m.start is not None]
    if not com_data:
        return None
    hoje = date.today()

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
        if fim <= m.start:
            fim = m.start + timedelta(days=1)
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
        line=dict(color="#d64545", dash="dash", width=1),
    )
    fig.add_annotation(
        x=pd.Timestamp(hoje), y=1, yref="paper",
        text="hoje", showarrow=False, yanchor="bottom",
        font=dict(color="#d64545"),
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
            x=[max(((p.end or hoje) - p.start).days, 1) * 86_400_000 for p in barras],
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
            marker=dict(symbol="diamond", size=14, color=COR_PROCEDIMENTO),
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
        line=dict(color="#d64545", dash="dash", width=1),
    )
    fig.add_annotation(
        x=pd.Timestamp(hoje), y=1, yref="paper",
        text="hoje", showarrow=False, yanchor="bottom",
        font=dict(color="#d64545"),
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