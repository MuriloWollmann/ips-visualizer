import streamlit as st
from transformation import IpsVisualizationMapper
from rendering import (
    render_allergies,
    render_diagnostic_results,
    render_medications,
    render_problems,
    render_procedures,
)

st.set_page_config(page_title="IPS Visualizer")
st.title("IPS Visualizer")

raw_json = st.text_area("Cole aqui o Bundle IPS em JSON", height=200)

if st.button("Processar JSON") and raw_json:
    try:
        mapper = IpsVisualizationMapper(raw_json)
    except Exception as erro:
        st.error(f"Não foi possível processar o documento: {erro}")
    else:
        st.subheader("Alergias e intolerâncias")
        render_allergies(mapper.map_allergies())

        st.subheader("Sumário de medicamentos")
        render_medications(mapper.map_medications())

        st.subheader("Lista de problemas")
        render_problems(mapper.map_problems())

        st.subheader("Resultados de diagnósticos")
        render_diagnostic_results(mapper.map_diagnostic_results())

        st.subheader("Histórico de procedimentos")
        render_procedures(mapper.map_procedures())