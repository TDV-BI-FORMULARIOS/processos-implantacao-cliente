"""O visual das telas internas, igual ao mockup das telas (telas.html, junto do
desenho do painel): fundo cinza com a tela num cartão branco, título escuro,
tabelas leves com etiquetas coloridas e barras, abas sublinhadas.

O estilo.py (cópia do Treinamentos) continua dando a base e o menu; o CSS
daqui vem depois e muda só as telas internas. As tabelas de consulta são
HTML (st.markdown): a grade do st.dataframe não aceita etiqueta nem barra
com o número do lado. A tabela editável continua sendo o st.data_editor.
"""

import html

import pandas as pd
import streamlit as st

import acesso
import estilo
import regras
from comum import fmt_data

LARANJA = "#E4610A"

CSS = """
<style>
/* ---- base: a do telas.html ---- */
.stApp { background:#F6F6F7 !important; }
.stApp *:not([data-testid="stIconMaterial"]):not(code):not(pre) {
    font-family:"Segoe UI", system-ui, -apple-system, Roboto, Arial, sans-serif !important;
}
.stApp [data-testid="stMainBlockContainer"] {
    background:#FFFFFF; border:1px solid #ECECEC; border-radius:12px;
    padding:20px 28px 36px !important; margin:2.4rem auto 2rem; max-width:1240px;
}
.stApp .stMarkdown p, .stApp .stMarkdown li { color:#1F2937; }
/* blocos que só injetam CSS não ocupam espaço (senão cada um soma o gap no topo) */
.stApp [data-testid="stElementContainer"]:has(style):not(:has(p, table, span, img)) { display:none; }
.stApp [data-testid="stCaptionContainer"], .stApp [data-testid="stCaptionContainer"] p {
    color:#6B7280 !important; font-size:.8rem !important;
}
.stApp label, .stApp [data-testid="stWidgetLabel"] p {
    color:#6B7280 !important; font-size:.78rem !important; font-weight:600 !important; letter-spacing:0 !important;
}
.stApp [data-baseweb="input"], .stApp [data-baseweb="select"] > div, .stApp [data-baseweb="textarea"] {
    border-color:#D9D9D9 !important; border-radius:7px !important;
}
.stApp [data-testid="stDataFrame"], .stApp [data-testid="stExpander"] { border-color:#ECECEC !important; }
.stApp hr { border-color:#ECECEC !important; }

/* ---- cabeçalho da tela ---- */
.ata-quem { display:inline-block; font-size:.75rem; font-weight:700; color:#E4610A;
            background:#FFF1E6; padding:3px 10px; border-radius:999px; }
.ata-h1 { font-size:1.55rem; font-weight:700; color:#1F2937; margin:0; line-height:1.25; }
.stApp p.ata-sub, .ata-sub { color:#6B7280 !important; margin:4px 0 10px !important; font-size:.9rem; }
.ata-sub b { color:#1F2937; }

/* botão de texto (voltar, nome do cliente na lista) */
.stApp div[data-testid="stButton"] button[kind="tertiary"] {
    background:transparent !important; border:none !important; padding:0 !important;
    min-height:0 !important; color:#6B7280 !important; font-weight:500 !important; font-size:.85rem !important;
}
.stApp div[data-testid="stButton"] button[kind="tertiary"]:hover {
    background:transparent !important; color:#E4610A !important;
}

/* ---- títulos de seção, cartões, abas ---- */
.stApp .dv-secao { margin:18px 0 6px; }
.stApp .dv-secao-titulo { font-size:1.1rem !important; font-weight:700 !important; color:#1F2937 !important; }
.stApp .dv-secao-nota { font-size:.85rem !important; color:#6B7280 !important; margin-top:2px !important; }

.stApp .dv-kpi { background:#FFFFFF !important; border:1px solid #ECECEC !important; border-radius:10px;
                 padding:12px 14px; min-height:0; gap:0; }
.stApp .dv-kpi strong { order:-1; font-size:1.6rem; font-weight:800; color:#1F2937 !important; line-height:1.2; }
.stApp .dv-kpi-rotulo { text-transform:none; letter-spacing:0; font-size:.82rem !important;
                        font-weight:400; color:#6B7280 !important; }
.stApp .dv-kpi-nota { font-size:.74rem !important; color:#9CA3AF !important; }
.stApp .dv-kpi.vermelho strong { color:#B91C1C !important; }
.stApp .dv-kpi.laranja strong { color:#B45309 !important; }
.stApp .dv-kpi.verde strong { color:#15803D !important; }

.stApp [data-testid="stTabs"] [data-baseweb="tab-list"] { gap:18px; border-bottom:1px solid #ECECEC; }
.stApp [data-testid="stTabs"] [data-baseweb="tab"],
.stApp [data-testid="stTabs"] [aria-selected="true"] {
    background:transparent !important; border:none !important; border-radius:0 !important;
    padding:7px 0 !important; font-size:.92rem !important;
}
.stApp [data-testid="stTabs"] [data-baseweb="tab"] p { color:#6B7280; font-weight:600; }
.stApp [data-testid="stTabs"] [aria-selected="true"] p { color:#E4610A !important; }

/* seletor de aba feito com st.radio (fica na mesma aba depois de Salvar) */
[class*="st-key-ata_abas"] [role="radiogroup"] { gap:18px !important; border-bottom:1px solid #ECECEC; width:100%; }
[class*="st-key-ata_abas"] [role="radiogroup"] label { padding:7px 0 5px !important; margin:0 !important;
                                      border-bottom:2px solid transparent; cursor:pointer; }
/* esconde só a bolinha do rádio: o bloco sem o texto. Não usar "primeiro div do label": no
   Streamlit 1.5x novo (o do Cloud) o primeiro div guarda a bolinha E o texto, e as abas somem. */
[class*="st-key-ata_abas"] [role="radiogroup"] label div:not([data-testid="stMarkdownContainer"]):not(:has([data-testid="stMarkdownContainer"])):not([data-testid="stMarkdownContainer"] *) { display:none !important; }
[class*="st-key-ata_abas"] [role="radiogroup"] label p { font-size:.92rem !important; font-weight:600 !important;
                                        color:#6B7280 !important; }
[class*="st-key-ata_abas"] [role="radiogroup"] label:has(input:checked) { border-bottom-color:#E4610A; }
[class*="st-key-ata_abas"] [role="radiogroup"] label:has(input:checked) p { color:#E4610A !important; }

/* ---- tabelas ---- */
.ata-scroll { overflow-x:auto; border:1px solid #ECECEC; border-radius:8px; background:#FFFFFF; margin:2px 0 4px; }
.stApp table.ata-t { border-collapse:collapse; width:100%; font-size:.86rem; margin:0; border:none; }
.stApp table.ata-t th, .stApp table.ata-t td {
    border:none; border-bottom:1px solid #ECECEC; padding:7px 10px; text-align:left;
    vertical-align:middle; color:#1F2937; background:#FFFFFF;
}
.stApp table.ata-t tbody tr:last-child td { border-bottom:none; }
.stApp table.ata-t th { background:#FAFAFA; color:#6B7280; font-weight:600; font-size:.78rem; white-space:nowrap; }
.stApp table.ata-t .n { text-align:right; }
/* texto curto não quebra; só a coluna marcada "w" (Ação, Arquivo) quebra */
.stApp table.ata-t td { white-space:nowrap; }
.stApp table.ata-t td.w { white-space:normal; min-width:160px; }
.stApp table.ata-t a { color:#E4610A; font-weight:600; text-decoration:none; }
.stApp table.ata-t a:hover { text-decoration:underline; }
/* tabela comprida: rola por dentro, com o cabeçalho parado; a linha escolhida fica laranja-clara */
.ata-scroll.alta { overflow-y:auto; }
.stApp .ata-scroll.alta table.ata-t thead th { position:sticky; top:0; z-index:1; }
.stApp table.ata-t tr.sel td { background:#FFF4EA; }
.stApp table.ata-t tr.sel td:first-child { box-shadow:inset 3px 0 0 #E4610A; }
/* o item escolhido no formulário */
.ata-item { border:1px solid #ECECEC; border-radius:8px; background:#FAFAFA; padding:12px 14px; margin:2px 0 8px; }
.ata-item .ata-item-topo { font-size:.78rem; color:#6B7280; display:flex; flex-wrap:wrap; gap:6px 12px; align-items:center; }
.ata-item .ata-item-acao { font-size:.95rem; color:#1F2937; font-weight:600; margin:6px 0 0; }
.ata-ro { color:#6B7280; }
.ata-pct { display:flex; align-items:center; gap:8px; }
.ata-bar { height:8px; background:#EEEEEE; border-radius:4px; min-width:80px; flex:1; overflow:hidden; }
.ata-bar i { display:block; height:100%; background:#E4610A; }
.ata-pct span { color:#6B7280; font-size:.8rem; min-width:34px; text-align:right; }
.ata-pill { display:inline-block; padding:2px 9px; border-radius:999px; font-size:.76rem;
            font-weight:700; white-space:nowrap; }
.ata-pill.ok { background:#DCFCE7; color:#15803D; } .ata-pill.atraso { background:#FEE2E2; color:#B91C1C; }
.ata-pill.and { background:#FEF3C7; color:#B45309; } .ata-pill.ni { background:#EEF2FF; color:#4338CA; }
.ata-pill.na { background:#F3F4F6; color:#6B7280; } .ata-pill.etapa { background:#FFF1E6; color:#E4610A; }
.stApp .ata-nota, .stApp .stMarkdown p.ata-nota { font-size:.8rem; color:#6B7280; margin:6px 0 0; }

/* lista de implantações: linhas com o nome clicável (st.columns por linha) */
.st-key-imp_tabela { border:1px solid #ECECEC; border-radius:8px; overflow:hidden; }
.st-key-imp_tabela > div, .st-key-imp_tabela [data-testid="stLayoutWrapper"],
[class*="st-key-imp_linha_"], .st-key-imp_tabela_cab { flex:0 0 auto !important; min-height:auto !important; }
.st-key-imp_tabela [data-testid="stHorizontalBlock"] { align-items:center; }
.st-key-imp_tabela [data-testid="stMarkdown"], .st-key-imp_tabela [data-testid="stMarkdownContainer"],
.st-key-imp_tabela [data-testid="stButton"] { margin-bottom:0 !important; }
.st-key-imp_tabela [data-testid="stHorizontalBlock"] { gap:12px !important; }
.st-key-imp_tabela .ata-td { white-space:nowrap; }
.st-key-imp_tabela .ata-ro { white-space:nowrap; }
.st-key-imp_tabela_cab { background:#FAFAFA; padding:8px 10px; }
.ata-th { color:#6B7280; font-weight:600; font-size:.78rem; white-space:nowrap; }
.ata-td { font-size:.86rem; color:#1F2937; }
/* cada linha fica sozinha no próprio wrapper, então :last-child não serve: a borda vai em cima */
[class*="st-key-imp_linha_"] { border-top:1px solid #ECECEC; padding:9px 10px; position:relative; }
[class*="st-key-imp_linha_"]:hover { background:#FFF8F2; }
[class*="st-key-imp_linha_"] * { position:static !important; }
/* a linha inteira abre a implantação: o botão do nome cobre a linha */
[class*="st-key-imp_linha_"] button[kind="tertiary"]::after { content:""; position:absolute; inset:0; }
.stApp [class*="st-key-imp_linha_"] div[data-testid="stButton"] button[kind="tertiary"] {
    color:#1F2937 !important; font-weight:700 !important; font-size:.88rem !important;
    text-align:left; justify-content:flex-start;
}
.stApp [class*="st-key-imp_linha_"] div[data-testid="stButton"] button[kind="tertiary"] * { white-space:normal !important; font-weight:700 !important; font-size:.88rem !important; }
.stApp [class*="st-key-imp_linha_"]:hover div[data-testid="stButton"] button[kind="tertiary"] { color:#E4610A !important; }

/* ---- etapas em linha ---- */
.dv-etapas { display:flex; margin:14px 0 4px; overflow-x:auto; }
.dv-etapa { flex:1; min-width:104px; text-align:center; position:relative; padding-top:30px;
            font-size:.8rem; color:#1F2937; }
.dv-etapa::before { content:""; position:absolute; top:12px; left:0; right:0; height:3px; background:#E5E7EB; }
.dv-etapa:first-child::before { left:50%; } .dv-etapa:last-child::before { right:50%; }
.dv-etapa i { position:absolute; top:4px; left:50%; transform:translateX(-50%); width:19px; height:19px;
              border-radius:50%; background:#E5E7EB; border:3px solid #FFFFFF; box-shadow:0 0 0 1px #E5E7EB; }
.dv-etapa.feita::before, .dv-etapa.feita i { background:#E4610A; }
.dv-etapa.atual i { background:#FFFFFF; box-shadow:0 0 0 3px #E4610A; }
.dv-etapa.atual::before { background:linear-gradient(90deg,#E4610A 50%,#E5E7EB 50%); }
.dv-etapa b { display:block; font-weight:600; } .dv-etapa span { color:#6B7280; font-size:.74rem; }
.dv-etapas.cancelada .dv-etapa { opacity:.45; }

/* ---- matriz cliente × setor ---- */
.stApp table.dv-mx { border-collapse:collapse; width:100%; font-size:.82rem; margin:0; border:none; }
.stApp table.dv-mx th, .stApp table.dv-mx td { border:none; border-bottom:1px solid #ECECEC; padding:6px 4px;
                                               text-align:center; background:#FFFFFF; }
.stApp table.dv-mx th { color:#6B7280; font-weight:600; font-size:.76rem; white-space:nowrap; background:#FAFAFA; }
.stApp table.dv-mx td:first-child, .stApp table.dv-mx th:first-child { text-align:left; padding-left:10px; white-space:nowrap; }
.dv-c { display:inline-block; min-width:44px; padding:4px 0; border-radius:6px; font-weight:700; font-size:.78rem; }
.dv-c.ok { background:#DCFCE7; color:#15803D; } .dv-c.meio { background:#FEF3C7; color:#B45309; }
.dv-c.atraso { background:#FEE2E2; color:#B91C1C; } .dv-c.na { background:#F3F4F6; color:#9CA3AF; }
.dv-legenda { display:flex; gap:14px; flex-wrap:wrap; font-size:.78rem; color:#6B7280; margin-top:8px; }
.dv-legenda span { display:inline-flex; gap:6px; align-items:center; }
.dv-legenda i { width:14px; height:14px; border-radius:4px; display:inline-block; }
</style>
"""

CLASSE_SITUACAO = {
    regras.ATRASADO: "atraso", regras.CONCLUIDO: "ok", regras.EM_ANDAMENTO: "and",
    regras.NAO_INICIADO: "ni", regras.NAO_SE_APLICA: "na",
}


def injetar_css() -> None:
    st.markdown(CSS, unsafe_allow_html=True)


# ---------------------------------------------------------------------
# Cabeçalho
# ---------------------------------------------------------------------

def cabecalho(titulo: str, sub: str = "", *, key: str, voltar: str = "Menu",
              ao_voltar=estilo.ir_para, args=("menu",)) -> None:
    """Voltar + quem acessa, o título e uma linha de explicação (`sub` já vem em HTML escapado)."""
    st.markdown(estilo.CSS_INTERNO, unsafe_allow_html=True)
    injetar_css()
    with st.container(horizontal=True, horizontal_alignment="distribute", vertical_alignment="center"):
        st.button(f"← {voltar}", type="tertiary", key=key, on_click=ao_voltar, args=args)
        st.markdown(f'<span class="ata-quem">Acesso: {esc(acesso.descricao())}</span>', unsafe_allow_html=True)
    st.markdown(f'<div class="ata-h1">{esc(titulo)}</div>' + (f'<p class="ata-sub">{sub}</p>' if sub else ""),
                unsafe_allow_html=True)


# ---------------------------------------------------------------------
# Pedaços de tabela (devolvem HTML)
# ---------------------------------------------------------------------

def esc(valor) -> str:
    return "" if regras.vazio(valor) else html.escape(str(valor))


def ro(valor) -> str:
    """Texto cinza (dado secundário)."""
    return f'<span class="ata-ro">{esc(valor)}</span>' if not regras.vazio(valor) else ""


def pill(texto, classe: str = "etapa") -> str:
    return f'<span class="ata-pill {classe}">{esc(texto)}</span>' if not regras.vazio(texto) else ""


def pill_etapa(etapa) -> str:
    classe = {regras.EM_OPERACAO: "ok", regras.CANCELADA: "na"}.get(etapa, "etapa")
    return pill(etapa, classe)


def pill_situacao(situacao, dias_atraso=0) -> str:
    texto = situacao
    if situacao == regras.ATRASADO and not regras.vazio(dias_atraso) and dias_atraso:
        texto = f"{situacao} · {int(dias_atraso)} d"
    return pill(texto, CLASSE_SITUACAO.get(situacao, "na"))


def atrasados(n) -> str:
    """Número de atrasados: etiqueta vermelha quando tem."""
    if regras.vazio(n):
        return ro("—")
    return pill(int(n), "atraso") if int(n) else "0"


def barra(pct, numero: bool = True) -> str:
    if regras.vazio(pct) or pd.isna(pct):
        return ro("—")
    p = max(0, min(100, int(round(float(pct)))))
    return (f'<div class="ata-pct"><div class="ata-bar"><i style="width:{p}%"></i></div>'
            + (f"<span>{p}%</span>" if numero else "") + "</div>")


def data(valor, junto: str = "") -> str:
    """'15/12/2026 · em 12 dias' (o complemento em cinza)."""
    txt = fmt_data(valor)
    if not txt:
        return ro("—")
    return esc(txt) + (f' <span class="ata-ro">· {esc(junto)}</span>' if junto else "")


def tabela(cabeca: list, linhas: list, nota: str = "", destaque: int | None = None,
           altura: int | None = None) -> None:
    """cabeca = [(rótulo, "n" número à direita, "w" texto longo que quebra, ou "")]; linhas = [[html da célula, ...]].

    destaque = posição da linha a pintar (a escolhida); altura = px máximos, rolando por dentro.
    """
    th = "".join(f'<th class="{c}">{esc(r)}</th>' for r, c in cabeca)
    corpo = "".join(
        ('<tr class="sel">' if i == destaque else "<tr>")
        + "".join(f'<td class="{c}">{v}</td>' for v, (_r, c) in zip(linha, cabeca)) + "</tr>"
        for i, linha in enumerate(linhas))
    caixa = (f'<div class="ata-scroll alta" style="max-height:{int(altura)}px">' if altura
             else '<div class="ata-scroll">')
    st.markdown(f'{caixa}<table class="ata-t"><thead><tr>{th}</tr></thead>'
                f"<tbody>{corpo}</tbody></table></div>"
                + (f'<p class="ata-nota">{nota}</p>' if nota else ""), unsafe_allow_html=True)


# ---------------------------------------------------------------------
# Situação, dias, etapas e matriz
# ---------------------------------------------------------------------

def dias_texto(dias, futuro="em {n} dias", passado="há {n} dias", hoje="hoje") -> str:
    if regras.vazio(dias):
        return ""
    dias = int(dias)
    if dias == 0:
        return hoje
    return futuro.format(n=dias) if dias > 0 else passado.format(n=-dias)


def etapas(etapa: str, desde, dias_na_etapa) -> None:
    """As etapas em linha, com a atual destacada e há quantos dias está nela."""
    cancelada = etapa == regras.CANCELADA
    atual = regras.ETAPAS.index(etapa) if etapa in regras.ETAPAS else -1
    partes = []
    for i, nome in enumerate(regras.ETAPAS):
        if i < atual:
            classe, nota = "feita", "✓"
        elif i == atual:
            classe = "feita atual" if i else "atual"
            desde_txt = desde.strftime("%d/%m") if not regras.vazio(desde) else ""
            dias = 0 if regras.vazio(dias_na_etapa) else int(dias_na_etapa)  # hoje - desde
            nota = f"desde {desde_txt} · há {dias} dia{'s' if dias > 1 else ''}" if dias > 0 else "desde hoje"
        else:
            classe, nota = "", "—"
        partes.append(f'<div class="dv-etapa {classe}"><i></i><b>{html.escape(nome)}</b>'
                      f"<span>{html.escape(nota)}</span></div>")
    st.markdown(f'<div class="dv-etapas{" cancelada" if cancelada else ""}">{"".join(partes)}</div>',
                unsafe_allow_html=True)


def matriz(resumo_cs: pd.DataFrame, clientes: list) -> None:
    """Matriz cliente × setor com o % concluído de cada célula.

    resumo_cs = regras.resumo(itens, ["cliente", "setor"]). Vermelho se a célula
    tem item atrasado; verde se 100%; cinza se o setor não tem item válido.
    """
    cabeca = "".join(f"<th title='{html.escape(s)}'>{html.escape(regras.SIGLAS[s])}</th>"
                     for s in regras.SETORES_ATA)
    indice = {(r.cliente, r.setor): r for r in resumo_cs.itertuples()}
    linhas = []
    for cliente in clientes:
        celulas = []
        for setor in regras.SETORES_ATA:
            r = indice.get((cliente, setor))
            if r is None or not r.itens:
                celulas.append('<td><span class="dv-c na">n/a</span></td>')
                continue
            pct = int(round(r.pct)) if not pd.isna(r.pct) else 0
            classe = "atraso" if r.atrasados else ("ok" if pct == 100 else "meio")
            dica = f"{r.concluidos} de {r.itens} concluídos" + (f" · {r.atrasados} atrasado(s)" if r.atrasados else "")
            celulas.append(f'<td><span class="dv-c {classe}" title="{html.escape(dica)}">{pct}</span></td>')
        linhas.append(f"<tr><td><b>{html.escape(cliente)}</b></td>{''.join(celulas)}</tr>")
    st.markdown(
        f'<div class="ata-scroll"><table class="dv-mx"><thead><tr><th>Cliente</th>{cabeca}</tr></thead>'
        f'<tbody>{"".join(linhas)}</tbody></table></div>'
        '<div class="dv-legenda">'
        '<span><i style="background:#DCFCE7"></i>100% concluído</span>'
        '<span><i style="background:#FEF3C7"></i>em aberto, no prazo</span>'
        '<span><i style="background:#FEE2E2"></i>tem item atrasado</span>'
        '<span><i style="background:#F3F4F6"></i>sem item (ou tudo Não se aplica)</span>'
        "</div>",
        unsafe_allow_html=True,
    )
