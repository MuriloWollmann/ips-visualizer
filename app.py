import streamlit as st
from transformation import IpsVisualizationMapper
from rendering import (
    render_allergies,
    render_diagnostic_results,
    render_help,
    render_medications,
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

raw_json = st.text_area("Cole aqui o Bundle IPS em JSON", height=200)

if st.button("Processar JSON") and raw_json:
    try:
        mapper = IpsVisualizationMapper(raw_json)
    except Exception as erro:
        st.error(f"Não foi possível processar o documento: {erro}")
    else:
        alergias = mapper.map_allergies()
        medicamentos = mapper.map_medications()
        problemas = mapper.map_problems()
        diagnosticos = mapper.map_diagnostic_results()
        procedimentos = mapper.map_procedures()

        render_summary(alergias, medicamentos, problemas, procedimentos)

        with st.expander("Alergias e intolerâncias", expanded=True):
            render_allergies(alergias)

        with st.expander("Sumário de medicamentos", expanded=True):
            render_medications(medicamentos)

        with st.expander("Lista de problemas", expanded=True):
            render_problems(problemas)

        with st.expander("Resultados de diagnósticos", expanded=True):
            render_diagnostic_results(diagnosticos)

        with st.expander("Histórico de procedimentos", expanded=True):
            render_procedures(procedimentos)