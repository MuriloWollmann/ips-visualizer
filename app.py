import streamlit as st
from export import render_export
from extraction import ClickPalmClient, ErroApi, carregar_configuracao, validar_id_paciente
from transformation import IpsVisualizationMapper
from rendering import (
    render_allergies,
    render_contexto,
    render_diagnostic_results,
    FONTE_API,
    VERSAO,
    FONTE_JSON,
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

def limpar_resultado():
    st.session_state["observacoes"] = {}
    st.session_state.pop("pdf_exportado", None)
    # a finalidade do PDF vale para o documento atual; um novo documento começa sem ela
    st.session_state.pop("finalidade_opcao", None)
    st.session_state.pop("finalidade_outra", None)


def processar_documento(raw_json: str, mensagem_erro: str, fonte: str, detalhes_extra: str = ""):
    """Interpreta o Bundle IPS e guarda o resultado. Qualquer falha limpa a visualização."""
    try:
        mapper = IpsVisualizationMapper(raw_json)
        novos_dados = {
            "alergias": mapper.map_allergies(),
            "medicamentos": mapper.map_medications(),
            "problemas": mapper.map_problems(),
            "diagnosticos": mapper.map_diagnostic_results(),
            "procedimentos": mapper.map_procedures(),
        }
        novo_contexto = {
            "paciente": mapper.map_patient(),
            "documento": mapper.map_document(),
            "fonte": fonte,
        }
    except Exception as erro:
        st.session_state.pop("dados", None)
        st.session_state.pop("contexto", None)
        limpar_resultado()
        st.error(mensagem_erro)
        with st.expander("Detalhes técnicos"):
            st.code(f"{detalhes_extra}{erro}")
    else:
        st.session_state["dados"] = novos_dados
        st.session_state["contexto"] = novo_contexto
        limpar_resultado()


fonte = st.segmented_control(
    "Fonte dos dados",
    ["Buscar via API", "Colar JSON"],
    default="Colar JSON",
    required=True,
    label_visibility="collapsed",
)

if fonte == "Buscar via API":
    configuracao, faltando = carregar_configuracao(st.secrets)
    if configuracao is None:
        st.radio("Buscar por", ["ID do paciente", "CPF"], horizontal=True, disabled=True)
        st.text_input("ID do paciente na ClickPalm", disabled=True)
        st.button("Gerar visualização", disabled=True)
        st.caption(
            "A busca via API não está configurada neste computador. "
            "Use a opção Colar JSON ou configure o acesso (consulte o README)."
        )
        with st.expander("Detalhes técnicos"):
            st.code("Configuração ausente: " + ", ".join(faltando))
    else:
        busca = st.radio("Buscar por", ["ID do paciente", "CPF"], horizontal=True)
        por_cpf = busca == "CPF"
        if por_cpf:
            valor = st.text_input(
                "CPF do paciente",
                max_chars=14,
                placeholder="Somente números",
                help=(
                    "CPF com 11 dígitos; pontos e traço são aceitos. Ele é enviado à API sem "
                    "aparecer no endereço e não é guardado pela ferramenta."
                ),
            )
        else:
            valor = st.text_input(
                "ID do paciente na ClickPalm",
                max_chars=10,
                placeholder="Somente números",
                help=(
                    "Número do paciente na ClickPalm (campo pessoa_id): apenas dígitos, "
                    "sem zeros à esquerda, com até 10 dígitos. Não é o CPF."
                ),
            )
        if st.button("Gerar visualização"):
            try:
                cliente = st.session_state.get("cliente_api")
                if cliente is None or cliente.config != configuracao:
                    cliente = ClickPalmClient(configuracao)
                    st.session_state["cliente_api"] = cliente
                with st.spinner("Buscando o documento na API..."):
                    if por_cpf:
                        documento = cliente.buscar_resumo_por_cpf(valor)
                    else:
                        documento = cliente.buscar_resumo(validar_id_paciente(valor))
            except ErroApi as erro:
                st.session_state.pop("dados", None)
                st.session_state.pop("contexto", None)
                limpar_resultado()
                st.error(erro.mensagem)
                if erro.detalhes:
                    with st.expander("Detalhes técnicos"):
                        st.code(erro.detalhes)
            else:
                processar_documento(
                    documento,
                    "O documento foi obtido da API, mas não foi possível processá-lo.",
                    FONTE_API,
                    "Falha ao interpretar o documento recebido da API.\n",
                )
else:
    raw_json = st.text_area("Cole aqui o Bundle IPS em JSON", height=200)

    if st.button("Processar JSON"):
        if not raw_json.strip():
            st.warning("Cole um documento IPS em JSON antes de processar.")
        else:
            processar_documento(
                raw_json,
                "Não foi possível processar o documento. Verifique se o conteúdo "
                "colado é um Bundle IPS em JSON válido.",
                FONTE_JSON,
            )

dados = st.session_state.get("dados")
contexto = st.session_state.get("contexto") or {}
if dados:
    render_contexto(contexto.get("paciente"), contexto.get("documento"), contexto.get("fonte"))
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

        render_export(dados, contexto)

st.divider()
st.caption(f"IPS Visualizer · versão {VERSAO}")