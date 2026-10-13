import streamlit as st
from transformation import IpsVisualizationMapper
from rendering import render_allergies

st.set_page_config(page_title="IPS Visualizer")
st.title("IPS Visualizer")

raw_json = st.text_area("Cole aqui o Bundle IPS em JSON", height=200)

if st.button("Processar JSON") and raw_json:
    try:
        mapper = IpsVisualizationMapper(raw_json)
    except Exception as erro:
        st.error(f"Não foi possível processar o documento: {erro}")
    else:
        alergias = mapper.map_allergies()
        st.subheader("Alergias e intolerâncias")
        render_allergies(alergias)