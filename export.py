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
    figura_medicamentos,
    figura_procedimentos,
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
        situacao = ["Sem registro de alergia" if a.is_absence else a.status for a in itens]
        linhas.append(_linha_tabela(
            ["Alergia", "Situação"], [[a.name for a in itens], situacao], [4, 2], largura_util
        ))
    linhas += _linhas_observacoes(notas, largura_util)
    return _secao("Alergias e intolerâncias", linhas)


def _secao_problemas(itens, notas, largura_util):
    linhas = []
    if not itens:
        linhas.append(_linha_mensagem(largura_util))
    else:
        linhas.append(_linha_tabela(
            ["Problema"], [[p.name for p in itens]], [1], largura_util
        ))
    linhas += _linhas_observacoes(notas, largura_util)
    return _secao("Lista de problemas", linhas)


def _secao_diagnosticos(itens, notas, largura_util):
    linhas = []
    if not itens:
        linhas.append(_linha_mensagem(largura_util))
    else:
        linhas.append(_linha_tabela(
            ["CID", "Descrição", "Estadiamento", "Início", "Observação"],
            [
                [d.cid_code for d in itens],
                [d.description for d in itens],
                [d.staging or "–" for d in itens],
                [d.onset_date or "–" for d in itens],
                [d.note or "–" for d in itens],
            ],
            [1, 3, 2, 1.3, 3.5],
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
            line=dict(color="#d64545", dash="dash", width=1),
        )
    except Exception:
        pass  # detalhe decorativo: não pode impedir a exportação


def gerar_imagem(dados, observacoes, identificacao="") -> bytes:
    agora = datetime.now(FUSO)
    hoje = agora.date()
    identificacao = identificacao.strip()[:120]
    tem_tempo = (
        any(m.start for m in dados["medicamentos"])
        or any(p.start for p in dados["procedimentos"])
    )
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
                line=dict(color="#d64545", dash="dash", width=1),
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

    contagens = " · ".join(f"{rotulo} {valor}" for rotulo, valor in [
        ("Medicamentos", _contagem(dados["medicamentos"])),
        ("Alergias", _contagem(dados["alergias"], sum(1 for a in dados["alergias"] if not a.is_absence))),
        ("Problemas", _contagem(dados["problemas"])),
        ("Diagnósticos", _contagem(dados["diagnosticos"])),
        ("Procedimentos", _contagem(dados["procedimentos"])),
    ])

    extra = 28 if identificacao else 0
    margem_topo = MARGEM_TOPO + extra

    def y_px(px):
        return 1 + px / area  # px acima do topo da área dos blocos

    cabecalho = [(150 + extra, "<b>IPS Visualizer — resumo clínico</b>", 24, "#222")]
    if identificacao:
        texto_id = html.escape(identificacao, quote=False)
        cabecalho.append((146, f"<b>Identificação:</b> {texto_id}", 14, "#222"))
    cabecalho += [
        (118, contagens, 14, "#444"),
        (92, f"Gerado em {agora:%d/%m/%Y às %H:%M}", 12, "#777"),
    ]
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
    rodape = "Documento IPS processado pelo IPS Visualizer."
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
    return fig.to_image(format="png", scale=2)


# ---------- interface ----------

def render_export(dados):
    st.divider()
    observacoes = st.session_state.get("observacoes", {})
    identificacao = st.text_input(
        "Identificação na imagem (opcional)",
        key="identificacao_exportacao",
        max_chars=120,
        placeholder="Ex.: nome do paciente ou número do prontuário",
    ).strip()

    if st.button("Gerar imagem completa", icon=":material/image:"):
        with st.spinner("Gerando a imagem..."):
            try:
                png = gerar_imagem(dados, observacoes, identificacao)
            except Exception as erro:
                st.session_state.pop("imagem_exportada", None)
                texto = str(erro)
                if "chrome" in texto.lower() or "kaleido" in texto.lower():
                    st.error(
                        "Não foi possível gerar a imagem. A exportação precisa do "
                        "Google Chrome instalado no computador."
                    )
                else:
                    st.error(
                        f"Não foi possível gerar a imagem: {type(erro).__name__}: {texto[:300]}"
                    )
                with st.expander("Detalhes técnicos"):
                    st.code(traceback.format_exc())
            else:
                st.session_state["imagem_exportada"] = {
                    "png": png,
                    "observacoes": copy.deepcopy(observacoes),
                    "identificacao": identificacao,
                }

    guardada = st.session_state.get("imagem_exportada")
    if guardada:
        if (
            guardada["observacoes"] == observacoes
            and guardada.get("identificacao", "") == identificacao
        ):
            st.download_button(
                "Baixar imagem completa (com observações)",
                data=guardada["png"],
                file_name=f"resumo-ips-{datetime.now(FUSO):%Y%m%d-%H%M}.png",
                mime="image/png",
                icon=":material/download:",
            )
        else:
            st.caption(
                "As observações ou a identificação mudaram depois da última imagem gerada. "
                "Gere a imagem de novo para incluí-las."
            )