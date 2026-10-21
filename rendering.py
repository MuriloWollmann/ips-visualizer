import re
from datetime import date, timedelta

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

Esta ferramenta organiza um documento *International Patient Summary* (IPS), \
em formato FHIR, em uma visão por seção clínica.

- **Sumário de medicamentos:** linha do tempo; a linha vermelha tracejada marca o dia de hoje.
- **Alergias e intolerâncias:** cartões com o status de cada registro.
- **Lista de problemas:** condições de saúde registradas.
- **Resultados de diagnósticos:** diagnósticos com código CID, estadiamento e observações.
- **Histórico de procedimentos:** linha do tempo por modalidade de tratamento.

**Status:** 🔴 ativo · 🟡 inativo · 🟢 resolvido · ⚪ sem registro de alergia

Os dados são processados durante a sessão e não são gravados em arquivo ou banco de dados.
"""

@st.dialog("Sobre o IPS Visualizer")
def _mostrar_sobre():
    st.markdown(TEXTO_SOBRE)


def render_help():
    if st.button("Sobre", icon=":material/help:", width="stretch"):
        _mostrar_sobre()


def render_summary(alergias, medicamentos, problemas, diagnosticos, procedimentos):
    contagens = [
        ("Medicamentos", len(medicamentos)),
        ("Alergias", sum(1 for a in alergias if not a.is_absence)),
        ("Problemas", len(problemas)),
        ("Diagnósticos", len(diagnosticos)),
        ("Procedimentos", len(procedimentos)),
    ]
    colunas = st.columns(len(contagens))
    for coluna, (rotulo, valor) in zip(colunas, contagens):
        with coluna:
            st.metric(rotulo, valor, border=True)


def _escapar_markdown(texto: str) -> str:
    return re.sub(r"([\\`*_{}\[\]()#+\-.!|>~$])", r"\\\1", texto)


def render_observations(secao: str):
    notas = st.session_state.setdefault("observacoes", {}).setdefault(secao, [])

    for i, nota in enumerate(notas):
        col_texto, col_remover = st.columns([9, 1], vertical_alignment="center")
        with col_texto:
            st.markdown(
                f"*“{_escapar_markdown(nota['texto'])}”* "
                f"— Observação do Usuário ({nota['data']})"
            )
        with col_remover:
            if st.button(
                "", key=f"remover_{secao}_{i}",
                icon=":material/delete:", help="Remover observação",
            ):
                notas.pop(i)
                st.rerun()

    with st.form(key=f"form_obs_{secao}", clear_on_submit=True, border=False):
        texto = st.text_input(
            "Observação",
            placeholder="Adicionar observação sobre esta seção...",
            label_visibility="collapsed",
        )
        enviado = st.form_submit_button("Adicionar", icon=":material/note_add:")
    if enviado and texto.strip():
        notas.append({"texto": texto.strip(), "data": date.today().strftime("%d/%m/%Y")})
        st.rerun()

def _selo_status(status: str) -> str:
    if status == "Ativo":
        return "🔴 Ativo"
    if status == "Inativo":
        return "🟡 Inativo"
    return "🟢 Resolvido"


def render_allergies(cartoes: list[AllergyCardData]):
    if not cartoes:
        st.info("Nenhuma alergia registrada.")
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
        st.info("Nenhum problema registrado.")
        return

    colunas = st.columns(min(len(cartoes), 4))
    for i, cartao in enumerate(cartoes):
        with colunas[i % len(colunas)]:
            st.markdown(f"**{cartao.name}**")
            st.caption(_selo_status(cartao.status))


def render_diagnostic_results(cartoes: list[DiagnosticCardData]):
    if not cartoes:
        st.info("Nenhum resultado de diagnóstico registrado.")
        return

    for cartao in cartoes:
        with st.container(border=True):
            st.markdown(f"**{cartao.cid_code} — {cartao.description}**")
            st.caption(_selo_status(cartao.status))
            st.markdown(f"**Estadiamento:** {cartao.staging or '–'}")
            st.markdown(f"**Data de início:** {cartao.onset_date or '–'}")
            st.markdown(f"**Observação:** {cartao.note or '–'}")


def render_medications(itens: list[MedicationTimelineData]):
    if not itens:
        st.info("Nenhum medicamento registrado.")
        return

    com_data = [m for m in itens if m.start is not None]
    sem_data = [m for m in itens if m.start is None]
    hoje = date.today()

    if com_data:
        linhas = []
        for m in com_data:
            em_uso = m.end is None
            fim = m.end or hoje
            if fim <= m.start:
                fim = m.start + timedelta(days=1)
            linhas.append({
                "Medicamento": m.name,
                "Início": pd.Timestamp(m.start),
                "Fim": pd.Timestamp(fim),
                "Situação": "Em uso" if em_uso else "Encerrado",
                "Posologia": m.dosage or "–",
                "InícioTxt": m.start.strftime("%d/%m/%Y"),
                "FimTxt": "em uso" if em_uso else m.end.strftime("%d/%m/%Y"),
            })
        df = pd.DataFrame(linhas)

        fig = px.timeline(
            df,
            x_start="Início",
            x_end="Fim",
            y="Medicamento",
            color="Situação",
            color_discrete_map={"Em uso": "#2e9e5b", "Encerrado": "#8a8f98"},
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
        st.plotly_chart(fig)

    if sem_data:
        st.caption("Registros sem data")
        for m in sem_data:
            texto = f"- **{m.name}**"
            if m.dosage:
                texto += f" — {m.dosage}"
            st.markdown(texto)


def render_procedures(itens: list[ProcedureTimelineData]):
    if not itens:
        st.info("Nenhum procedimento registrado.")
        return

    com_data = [p for p in itens if p.start is not None]
    sem_data = [p for p in itens if p.start is None]
    hoje = date.today()

    if com_data:
        periodos = [p for p in com_data if p.is_period]
        pontuais = [p for p in com_data if not p.is_period]
        presentes = {p.modality for p in com_data}
        raias = [m for m in ORDEM_MODALIDADES if m in presentes]
        modelo_hover = (
            "<b>%{customdata[0]}</b><br>%{customdata[1]}"
            "<br>%{customdata[2]}<extra></extra>"
        )

        fig = go.Figure()
        if periodos:
            fig.add_trace(go.Bar(
                y=[p.modality for p in periodos],
                base=[pd.Timestamp(p.start) for p in periodos],
                x=[max(((p.end or hoje) - p.start).days, 1) * 86_400_000 for p in periodos],
                orientation="h",
                marker_color=COR_PROCEDIMENTO,
                name="Período",
                customdata=[
                    [
                        p.description,
                        f"{p.start.strftime('%d/%m/%Y')} → "
                        f"{p.end.strftime('%d/%m/%Y') if p.end else 'em andamento'}",
                        p.note or "–",
                    ]
                    for p in periodos
                ],
                hovertemplate=modelo_hover,
            ))
        if pontuais:
            fig.add_trace(go.Scatter(
                y=[p.modality for p in pontuais],
                x=[pd.Timestamp(p.start) for p in pontuais],
                mode="markers",
                marker=dict(symbol="diamond", size=14, color=COR_PROCEDIMENTO),
                name="Data única",
                customdata=[
                    [p.description, p.start.strftime("%d/%m/%Y"), p.note or "–"]
                    for p in pontuais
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
        st.plotly_chart(fig)

    if sem_data:
        st.caption("Registros sem data")
        for p in sem_data:
            texto = f"- **{p.modality}** — {p.description}"
            if p.note:
                texto += f" ({p.note})"
            st.markdown(texto)