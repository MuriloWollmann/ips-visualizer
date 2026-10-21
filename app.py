import streamlit as st
from export import render_export
from transformation import IpsVisualizationMapper
from rendering import (
    render_allergies,
    render_diagnostic_results,
    render_help,
    render_medications,
    render_observations,
    render_problems,
    render_procedures,
    render_summary,
)

st.set_page_config(page_title="IPS Visualizer")

topo, ajuda = st.columns([5, 1], vertical_alignment="center")
with topo:
    st.title("IPS Visualizer")
    st.caption("Visualização de documentos IPS em FHIR")
with ajuda:
    render_help()

fonte = st.segmented_control(
    "Fonte dos dados",
    ["Buscar via API", "Colar JSON"],
    default="Colar JSON",
    required=True,
    label_visibility="collapsed",
)

if fonte == "Buscar via API":
    st.text_input("ID do paciente", disabled=True)
    st.button("Gerar visualização", disabled=True)
    st.caption("A busca via API ainda não está disponível. Use a opção Colar JSON.")
else:
    raw_json = st.text_area("Cole aqui o Bundle IPS em JSON", height=200)

    if st.button("Processar JSON"):
        if not raw_json.strip():
            st.warning("Cole um documento IPS em JSON antes de processar.")
        else:
            try:
                mapper = IpsVisualizationMapper(raw_json)
                novos_dados = {
                    "alergias": mapper.map_allergies(),
                    "medicamentos": mapper.map_medications(),
                    "problemas": mapper.map_problems(),
                    "diagnosticos": mapper.map_diagnostic_results(),
                    "procedimentos": mapper.map_procedures(),
                }
            except Exception as erro:
                st.session_state.pop("dados", None)
                st.session_state["observacoes"] = {}
                st.session_state.pop("imagem_exportada", None)
                st.session_state.pop("identificacao_exportacao", None)
                st.error(
                    "Não foi possível processar o documento. Verifique se o conteúdo "
                    "colado é um Bundle IPS em JSON válido."
                )
                with st.expander("Detalhes técnicos"):
                    st.code(str(erro))
            else:
                st.session_state["dados"] = novos_dados
                st.session_state["observacoes"] = {}
                st.session_state.pop("imagem_exportada", None)
                st.session_state.pop("identificacao_exportacao", None)

dados = st.session_state.get("dados")
if dados:
    if not any(dados.values()):
        st.info("Informação indisponível em todas as seções deste documento.")
    else:
        render_summary(
            dados["alergias"],
            dados["medicamentos"],
            dados["problemas"],
            dados["diagnosticos"],
            dados["procedimentos"],
        )

        with st.expander("Sumário de medicamentos", expanded=True):
            render_medications(dados["medicamentos"])
            render_observations("medicamentos")

        with st.expander("Alergias e intolerâncias", expanded=True):
            render_allergies(dados["alergias"])
            render_observations("alergias")

        with st.expander("Lista de problemas", expanded=True):
            render_problems(dados["problemas"])
            render_observations("problemas")

        with st.expander("Resultados de diagnósticos", expanded=True):
            render_diagnostic_results(dados["diagnosticos"])
            render_observations("diagnosticos")

        with st.expander("Histórico de procedimentos", expanded=True):
            render_procedures(dados["procedimentos"])
            render_observations("procedimentos")

        render_export(dados)