import copy
import html
import textwrap
import traceback
from datetime import datetime, timedelta

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

from rendering import (
    FUSO,
    _contagem,
    _txt_datas_procedimento,
    figura_diagnosticos,
    figura_medicamentos,
    figura_procedimentos,
    texto_documento,
    VERSAO,
    linhas_dados_paciente,
    texto_paciente,
    texto_resumo,
)

LARGURA = 1200
MARGEM_DIR = 24
MARGEM_TOPO = 190
MARGEM_BASE = 64
ESPACO = 36  # px entre blocos da mesma seção
ALTURA_SEPARADOR = 12  # bloco vazio extra entre seções
ALTURA_CABECALHO = 30
ALTURA_LINHA_MIN = 26
PX_POR_LINHA = 17
PX_POR_CARACTERE = 7.4

ESTILO_DADOS = dict(cabecalho="#eef0f3", celula="white", linha="#d0d4da")
ESTILO_OBSERVACAO = dict(cabecalho="#fbe9b0", celula="#fffaf0", linha="#e6c97a")
TITULO_OBSERVACOES = "Observações do usuário"

# propriedades do eixo que dependem da posição na figura de origem e não devem ser copiadas
EIXO_IGNORAR = {
    "anchor", "domain", "title", "matches", "overlaying",
    "scaleanchor", "scaleratio", "position", "side",
}


# ---------- tabelas ----------

def _celula(texto, largura_chars):
    linhas = textwrap.wrap(texto or "–", width=largura_chars) or ["–"]
    return "<br>".join(html.escape(linha, quote=False) for linha in linhas), len(linhas)


def _tabela(cabecalho, colunas, proporcoes, largura_util, estilo=ESTILO_DADOS):
    soma = sum(proporcoes)
    linhas_por_linha = [1] * len(colunas[0])
    formatadas = []
    for coluna, proporcao in zip(colunas, proporcoes):
        chars = max(10, int(largura_util * proporcao / soma / PX_POR_CARACTERE) - 3)
        coluna_fmt = []
        for i, texto in enumerate(coluna):
            fmt, n = _celula(texto, chars)
            coluna_fmt.append(fmt)
            linhas_por_linha[i] = max(linhas_por_linha[i], n)
        formatadas.append(coluna_fmt)

    altura = ALTURA_CABECALHO + 10 + sum(
        max(ALTURA_LINHA_MIN, PX_POR_LINHA * n + 12) for n in linhas_por_linha
    )
    tabela = go.Table(
        columnwidth=list(proporcoes),
        header=dict(
            values=[f"<b>{html.escape(c, quote=False)}</b>" for c in cabecalho],
            align="left", height=ALTURA_CABECALHO,
            fill_color=estilo["cabecalho"], line_color=estilo["linha"],
            font=dict(size=12, color="#222"),
        ),
        cells=dict(
            values=formatadas, align="left", height=ALTURA_LINHA_MIN,
            fill_color=estilo["celula"], line_color=estilo["linha"],
            font=dict(size=12, color="#222"),
        ),
    )
    return tabela, altura


def _linha_tabela(cabecalho, colunas, proporcoes, largura_util, estilo=ESTILO_DADOS):
    tabela, altura = _tabela(cabecalho, colunas, proporcoes, largura_util, estilo)
    return {"tipo": "table", "titulo": "", "altura": altura, "tracos": [tabela]}


def _linha_mensagem(largura_util):
    return _linha_tabela(
        ["Informação indisponível"],
        [["A origem não trouxe dados nesta seção; isso não significa ausência clínica."]],
        [1],
        largura_util,
    )


def _linhas_observacoes(notas, largura_util):
    if not notas:
        return []
    textos = [n["texto"] for n in notas]
    autores = [n.get("autor") or "Observação do Usuário" for n in notas]
    datas = [
        (n.get("data_hora") or n.get("data", "")) + (", editada" if n.get("editada") else "")
        for n in notas
    ]
    linha = _linha_tabela(
        ["Observação", "Autor", "Data e hora"],
        [textos, autores, datas],
        [6, 2, 2],
        largura_util,
        estilo=ESTILO_OBSERVACAO,
    )
    linha["titulo"] = TITULO_OBSERVACOES
    return [linha]


def _secao(titulo, linhas):
    if linhas:
        linhas[0]["titulo"] = f"<b>{titulo}</b>"
    return linhas


# ---------- seções ----------

def _fim_medicamento(m, hoje):
    if m.end is not None:
        fim, texto = m.end, m.end.strftime("%d/%m/%Y")
    elif m.situation == "Em uso":
        fim, texto = hoje, "em uso"
    else:
        fim, texto = m.start, "não informado"
    if fim <= m.start:
        fim = m.start + timedelta(days=1)
    return fim, texto


def _secao_medicamentos(itens, notas, hoje, largura_util):
    linhas = []
    if not itens:
        linhas.append(_linha_mensagem(largura_util))
    else:
        origem = figura_medicamentos(itens)
        if origem is not None:
            n_nomes = len({m.name for m in itens if m.start is not None})
            linhas.append({
                "tipo": "xy", "titulo": "", "altura": 50 + 36 * n_nomes, "origem": origem,
            })
        periodos = [
            "data não informada" if m.start is None
            else f"{m.start:%d/%m/%Y} → {_fim_medicamento(m, hoje)[1]}"
            for m in itens
        ]
        linhas.append(_linha_tabela(
            ["Medicamento", "Posologia", "Período", "Situação"],
            [
                [m.name for m in itens],
                [m.dosage or "–" for m in itens],
                periodos,
                [m.situation for m in itens],
            ],
            [3, 3, 2.4, 1.4],
            largura_util,
        ))
    linhas += _linhas_observacoes(notas, largura_util)
    return _secao("Sumário de medicamentos", linhas)


def _secao_alergias(itens, notas, largura_util):
    linhas = []
    if not itens:
        linhas.append(_linha_mensagem(largura_util))
    else:
        situacao = [
            "Sem registro de alergia" if a.is_absence
            else f"{a.status} · {a.confirmation.lower()}" if a.confirmation
            else a.status
            for a in itens
        ]
        linhas.append(_linha_tabela(
            ["Alergia", "Início", "Situação"],
            [[a.name for a in itens], [a.start_date or "–" for a in itens], situacao],
            [4, 1.5, 2.5],
            largura_util,
        ))
    linhas += _linhas_observacoes(notas, largura_util)
    return _secao("Alergias e intolerâncias", linhas)


def _secao_problemas(itens, notas, largura_util):
    linhas = []
    if not itens:
        linhas.append(_linha_mensagem(largura_util))
    else:
        linhas.append(_linha_tabela(
            ["Problema", "Situação"],
            [[p.name for p in itens], [p.status for p in itens]],
            [6, 2],
            largura_util,
        ))
    linhas += _linhas_observacoes(notas, largura_util)
    return _secao("Lista de problemas", linhas)


def _secao_diagnosticos(itens, notas, largura_util):
    linhas = []
    if not itens:
        linhas.append(_linha_mensagem(largura_util))
    else:
        origem = figura_diagnosticos(itens)
        if origem is not None:
            rotulos = {str(rotulo) for traco in origem.data for rotulo in traco.y}
            n_linhas = len(rotulos)
            quebras = sum(rotulo.count("<br>") for rotulo in rotulos)
            linhas.append({
                "tipo": "xy", "titulo": "", "altura": 50 + 36 * n_linhas + 14 * quebras,
                "origem": origem,
            })
        linhas.append(_linha_tabela(
            ["CID", "Descrição", "Estadiamento", "Início", "Fim", "Situação", "Observação"],
            [
                [d.cid_code for d in itens],
                [d.description for d in itens],
                [d.staging or "–" for d in itens],
                [d.onset_date or "–" for d in itens],
                [d.end_date or "–" for d in itens],
                [d.status for d in itens],
                [d.note or "–" for d in itens],
            ],
            [1, 3, 1.8, 1.3, 1.3, 1.2, 3],
            largura_util,
        ))
    linhas += _linhas_observacoes(notas, largura_util)
    return _secao("Resultados de diagnósticos", linhas)


def _secao_procedimentos(itens, notas, largura_util):
    linhas = []
    if not itens:
        linhas.append(_linha_mensagem(largura_util))
    else:
        origem = figura_procedimentos(itens)
        if origem is not None:
            n_raias = len({p.modality for p in itens if p.start is not None})
            linhas.append({
                "tipo": "xy", "titulo": "", "altura": 60 + 44 * n_raias, "origem": origem,
            })
        datas = [
            _txt_datas_procedimento(p) if p.start is not None
            else f"data não informada · {p.situation}"
            for p in itens
        ]
        linhas.append(_linha_tabela(
            ["Modalidade", "Descrição", "Datas e situação", "Observação"],
            [
                [p.modality for p in itens],
                [p.description for p in itens],
                datas,
                [p.note or "–" for p in itens],
            ],
            [1.6, 3, 3, 3],
            largura_util,
        ))
    linhas += _linhas_observacoes(notas, largura_util)
    return _secao("Histórico de procedimentos", linhas)


# ---------- figura ----------

def _sem_posicao(eixo):
    return {k: v for k, v in eixo.to_plotly_json().items() if k not in EIXO_IGNORAR}


def _linha_hoje(fig, linha, hoje):
    try:
        subplot = fig.get_subplot(linha, 1)
        xref = subplot.xaxis.plotly_name.replace("axis", "")
        yref = subplot.yaxis.plotly_name.replace("axis", "") + " domain"
        ts = pd.Timestamp(hoje)
        fig.add_shape(
            type="line", x0=ts, x1=ts, y0=0, y1=1, xref=xref, yref=yref,
            line=dict(color="#4a4f57", dash="dash", width=1),
        )
    except Exception:
        pass  # detalhe decorativo: não pode impedir a exportação


def gerar_pdf(dados, observacoes, contexto=None) -> bytes:
    agora = datetime.now(FUSO)
    hoje = agora.date()
    tem_tempo = (
        any(m.start for m in dados["medicamentos"])
        or any(p.start for p in dados["procedimentos"])
        or any(d.start for d in dados["diagnosticos"])
    )
    contexto = contexto or {}
    margem_esq = 170 if tem_tempo else 24
    largura_util = LARGURA - margem_esq - MARGEM_DIR

    secoes = [
        _secao_medicamentos(dados["medicamentos"], observacoes.get("medicamentos", []), hoje, largura_util),
        _secao_alergias(dados["alergias"], observacoes.get("alergias", []), largura_util),
        _secao_problemas(dados["problemas"], observacoes.get("problemas", []), largura_util),
        _secao_diagnosticos(dados["diagnosticos"], observacoes.get("diagnosticos", []), largura_util),
        _secao_procedimentos(dados["procedimentos"], observacoes.get("procedimentos", []), largura_util),
    ]
    linhas = []
    for indice, secao in enumerate(secoes):
        if indice > 0:
            # bloco vazio que aumenta o espaço entre uma seção e a próxima
            linhas.append({
                "tipo": "xy", "titulo": "", "altura": ALTURA_SEPARADOR,
                "tracos": [], "vazio": True,
            })
        linhas.extend(secao)

    n = len(linhas)
    soma = sum(linha["altura"] for linha in linhas)
    area = soma + ESPACO * (n - 1)

    fig = make_subplots(
        rows=n, cols=1,
        specs=[[{"type": linha["tipo"]}] for linha in linhas],
        row_heights=[linha["altura"] / soma for linha in linhas],
        vertical_spacing=ESPACO / area,
        subplot_titles=[linha["titulo"] for linha in linhas],
    )
    fig.update_annotations(x=0, xanchor="left")

    def estilo(anotacao):
        if anotacao.text.startswith("<b>"):  # título de seção
            anotacao.update(font=dict(size=16, color="#222"))
        else:  # rótulo das observações do usuário
            anotacao.update(font=dict(size=13, color="#8a6d1d"))

    fig.for_each_annotation(estilo)

    legendas = {}
    indice_legenda = 0
    deslocamento = 0  # px do topo da área até o começo da linha atual
    for i, linha in enumerate(linhas, start=1):
        topo = 1 - deslocamento / area
        deslocamento += linha["altura"] + ESPACO

        if linha.get("vazio"):
            fig.update_xaxes(visible=False, row=i, col=1)
            fig.update_yaxes(visible=False, row=i, col=1)
        elif linha["tipo"] == "xy":
            # os traços e os eixos vêm da MESMA figura que o site mostra
            origem = linha["origem"]
            nome_legenda = "legend" if indice_legenda == 0 else f"legend{indice_legenda + 1}"
            indice_legenda += 1
            for traco in origem.data:
                traco.update(legend=nome_legenda)
                fig.add_trace(traco, row=i, col=1)
            fig.add_trace(go.Scatter(
                x=[None], y=[None], mode="lines",
                line=dict(color="#4a4f57", dash="dash", width=1),
                name="hoje", legend=nome_legenda, showlegend=True,
            ), row=i, col=1)
            legendas[nome_legenda] = dict(
                orientation="h", xref="paper", yref="paper",
                x=1, xanchor="right", y=topo, yanchor="bottom",
                bgcolor="rgba(0,0,0,0)", borderwidth=0, font=dict(size=12),
            )
            fig.update_xaxes(_sem_posicao(origem.layout.xaxis), row=i, col=1)
            fig.update_yaxes(_sem_posicao(origem.layout.yaxis), row=i, col=1)
            _linha_hoje(fig, i, hoje)
        else:
            for traco in linha["tracos"]:
                fig.add_trace(traco, row=i, col=1)

    paciente = contexto.get("paciente")
    linha_paciente = None
    if paciente is not None:
        idade = None
        if contexto.get("incluir_idade") and paciente.age is not None:
            idade = f"{paciente.age} {'ano' if paciente.age == 1 else 'anos'}"
        if contexto.get("incluir_nome"):
            linha_paciente = f"<b>Paciente:</b> {html.escape(paciente.name, quote=False)}"
            if idade:
                linha_paciente += f" · {idade}"
        elif idade:
            linha_paciente = f"<b>Idade:</b> {idade}"
    linha_doc = texto_documento(contexto.get("documento"), contexto.get("fonte"))
    # linhas opcionais do cabeçalho, de cima para baixo: (texto, tamanho, cor, altura da linha em px)
    opcionais = []
    if linha_paciente:
        opcionais.append((linha_paciente, 14, "#222", 28))
    if paciente is not None and contexto.get("detalhes_paciente"):
        for detalhe in linhas_dados_paciente(paciente):
            opcionais.append((html.escape(detalhe, quote=False), 12, "#444", 22))
    finalidade = (contexto.get("finalidade") or "").strip()
    if finalidade:
        opcionais.append((f"<b>Finalidade:</b> {html.escape(finalidade, quote=False)}", 14, "#222", 28))
    extra = sum(altura for *_, altura in opcionais)
    margem_topo = MARGEM_TOPO + extra

    def y_px(px):
        return 1 + px / area  # px acima do topo da área dos blocos

    rodape_topo = f"PDF gerado em {agora:%d/%m/%Y às %H:%M}"
    if linha_doc:
        rodape_topo = f"{linha_doc} · {rodape_topo}"
    cabecalho = [
        (92, html.escape(rodape_topo, quote=False), 12, "#777"),
        (118, f"<b>Resumo</b> — {texto_resumo(dados)}", 14, "#444"),
    ]
    topo_atual = 118
    for texto, tamanho, cor, altura in reversed(opcionais):
        topo_atual += altura
        cabecalho.append((topo_atual, texto, tamanho, cor))
    cabecalho.append((topo_atual + 32, "<b>IPS Visualizer — resumo clínico</b>", 24, "#222"))
    for px, texto, tamanho, cor in cabecalho:
        fig.add_annotation(
            xref="paper", yref="paper", x=0, y=y_px(px),
            xanchor="left", yanchor="bottom", text=texto, showarrow=False,
            font=dict(size=tamanho, color=cor),
        )
    fig.add_shape(
        type="line", xref="paper", yref="paper",
        x0=0, x1=1, y0=y_px(66), y1=y_px(66),
        line=dict(color="#d0d4da", width=1),
    )

    tem_notas = any(observacoes.get(chave) for chave in observacoes)
    rodape = f"Documento IPS processado pelo IPS Visualizer, versão {VERSAO}."
    if tem_notas:
        rodape += " Blocos em âmbar: observações do usuário, que não fazem parte do registro clínico de origem."
    fig.add_annotation(
        xref="paper", yref="paper", x=0, y=-18 / area,
        xanchor="left", yanchor="top", text=rodape, showarrow=False,
        font=dict(size=11, color="#777"),
    )

    fig.update_layout(
        width=LARGURA,
        height=area + margem_topo + MARGEM_BASE,
        margin=dict(l=margem_esq, r=MARGEM_DIR, t=margem_topo, b=MARGEM_BASE),
        paper_bgcolor="white",
        plot_bgcolor="white",
        font=dict(family="Arial, sans-serif", size=12, color="#222"),
        showlegend=True,
        barmode="overlay",
        **legendas,
    )
    return fig.to_image(format="pdf")


# ---------- interface ----------

OPCAO_OUTRA = "Outra"
OPCOES_FINALIDADE = [
    "Consulta",
    "Encaminhamento",
    "Segunda opinião",
    "Continuidade do cuidado",
    OPCAO_OUTRA,
]
MAX_FINALIDADE = 120


def render_export(dados, contexto=None):
    st.divider()
    contexto = contexto or {}
    observacoes = st.session_state.get("observacoes", {})
    tem_paciente = texto_paciente(contexto.get("paciente")) is not None
    incluir = False
    incluir_idade = False
    incluir_detalhes = False
    if tem_paciente:
        incluir = st.checkbox(
            "Incluir nome do paciente no PDF",
            key="incluir_paciente_imagem",
            help="Desmarcado, o PDF não traz dados que identifiquem o paciente.",
        )
        if contexto["paciente"].age is not None:
            incluir_idade = st.checkbox(
                "Incluir idade do paciente no PDF",
                key="incluir_idade_imagem",
            )
        if linhas_dados_paciente(contexto.get("paciente")):
            incluir_detalhes = st.checkbox(
                "Incluir demais dados do paciente (nascimento, sexo, CPF, contato e endereço)",
                key="incluir_dados_paciente",
                disabled=not incluir,
            ) and incluir
    opcao = st.selectbox(
        "Finalidade do PDF (obrigatória)",
        OPCOES_FINALIDADE,
        index=None,
        placeholder="Selecione a finalidade",
        key="finalidade_opcao",
        help=(
            "Indique para que este PDF será usado, por exemplo uma consulta ou um "
            "encaminhamento. É obrigatória para gerar o PDF. O texto aparece no "
            "cabeçalho do PDF, abaixo do paciente, e não na tela."
        ),
    )
    finalidade = ""
    if opcao == OPCAO_OUTRA:
        finalidade = st.text_input(
            "Descreva a finalidade",
            key="finalidade_outra",
            max_chars=MAX_FINALIDADE,
        ).strip()
    elif opcao:
        finalidade = opcao
    contexto_imagem = {
        **contexto,
        "incluir_nome": incluir,
        "incluir_idade": incluir_idade,
        "detalhes_paciente": incluir_detalhes,
        "finalidade": finalidade,
    }

    if st.button(
        "Gerar PDF completo",
        icon=":material/picture_as_pdf:",
        disabled=not finalidade,
        help=None if finalidade else "Informe a finalidade do PDF para gerá-lo.",
    ):
        with st.spinner("Gerando o PDF..."):
            try:
                pdf = gerar_pdf(dados, observacoes, contexto_imagem)
            except Exception as erro:
                st.session_state.pop("pdf_exportado", None)
                texto = str(erro)
                if "chrome" in texto.lower() or "kaleido" in texto.lower():
                    st.error(
                        "Não foi possível gerar o PDF. A exportação precisa do "
                        "Google Chrome instalado no computador."
                    )
                else:
                    st.error(
                        f"Não foi possível gerar o PDF: {type(erro).__name__}: {texto[:300]}"
                    )
                with st.expander("Detalhes técnicos"):
                    st.code(traceback.format_exc())
            else:
                st.session_state["pdf_exportado"] = {
                    "pdf": pdf,
                    "observacoes": copy.deepcopy(observacoes),
                    "incluir_paciente": incluir,
                    "incluir_idade": incluir_idade,
                    "incluir_detalhes": incluir_detalhes,
                    "finalidade": finalidade,
                }

    guardada = st.session_state.get("pdf_exportado")
    if guardada:
        if (
            guardada["observacoes"] == observacoes
            and guardada.get("incluir_paciente", False) == incluir
            and guardada.get("incluir_idade", False) == incluir_idade
            and guardada.get("incluir_detalhes", False) == incluir_detalhes
            and guardada.get("finalidade", "") == finalidade
        ):
            st.download_button(
                "Baixar PDF completo (com observações)",
                data=guardada["pdf"],
                file_name=f"resumo-ips-{datetime.now(FUSO):%Y%m%d-%H%M}.pdf",
                mime="application/pdf",
                icon=":material/download:",
            )
        else:
            st.caption(
                "As observações ou as opções do PDF mudaram depois do último "
                "PDF gerado. Gere o PDF de novo para incluí-las."
            )