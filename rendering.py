import streamlit as st
from transformation import AllergyCardData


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
            elif cartao.status == "Ativo":
                st.caption("🔴 Ativo")
            elif cartao.status == "Inativo":
                st.caption("🟡 Inativo")
            else:
                st.caption("🟢 Resolvido")