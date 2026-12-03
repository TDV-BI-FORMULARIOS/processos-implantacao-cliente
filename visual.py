"""Pedaços visuais deste painel que o estilo.py (cópia do Treinamentos) não tem:
as etapas em linha, a matriz cliente × setor e o rótulo da situação.

Mesmo desenho do mockup das telas (telas.html, junto do desenho do painel).
"""

import html

import pandas as pd
import streamlit as st

import regras

LARANJA = "#E4610A"

CSS = """
<style>
.dv-etapas { display:flex; margin:10px 0 4px; overflow-x:auto; }
.dv-etapa { flex:1; min-width:104px; text-align:center; position:relative; padding-top:30px;
            font-size:.8rem; color:#2B2420; }
.dv-etapa::before { content:""; position:absolute; top:12px; left:0; right:0; height:3px; background:#E7E1DB; }
.dv-etapa:first-child::before { left:50%; } .dv-etapa:last-child::before { right:50%; }
.dv-etapa i { position:absolute; top:4px; left:50%; transform:translateX(-50%); width:19px; height:19px;
              border-radius:50%; background:#E7E1DB; border:3px solid #FAF7F4; box-shadow:0 0 0 1px #E7E1DB; }
.dv-etapa.feita::before, .dv-etapa.feita i { background:#E4610A; }
.dv-etapa.atual i { background:#fff; box-shadow:0 0 0 3px #E4610A; }
.dv-etapa.atual::before { background:linear-gradient(90deg,#E4610A 50%,#E7E1DB 50%); }
.dv-etapa b { display:block; font-weight:600; } .dv-etapa span { color:#7A6E66; font-size:.74rem; }
.dv-etapas.cancelada .dv-etapa { opacity:.45; }
table.dv-mx { border-collapse:collapse; width:100%; font-size:.82rem; }
table.dv-mx th, table.dv-mx td { border-bottom:1px solid #EFE8E1; padding:6px 4px; text-align:center; }
table.dv-mx th { color:#7A6E66; font-weight:600; font-size:.74rem; white-space:nowrap; background:#FFFFFF; }
table.dv-mx td:first-child, table.dv-mx th:first-child { text-align:left; padding-left:10px; white-space:nowrap; }
.dv-c { display:inline-block; min-width:44px; padding:3px 0; border-radius:6px; font-weight:700; font-size:.76rem; }
.dv-c.ok { background:#DCFCE7; color:#15803D; } .dv-c.meio { background:#FEF3C7; color:#B45309; }
.dv-c.atraso { background:#FEE2E2; color:#B91C1C; } .dv-c.na { background:#F3F4F6; color:#9CA3AF; }
.dv-legenda { display:flex; gap:14px; flex-wrap:wrap; font-size:.74rem; color:#7A6E66; margin-top:6px; }
.dv-legenda span { display:inline-flex; gap:6px; align-items:center; }
.dv-legenda i { width:12px; height:12px; border-radius:3px; display:inline-block; }
</style>
"""

ICONE_SITUACAO = {
    regras.ATRASADO: "🔴", regras.CONCLUIDO: "✅", regras.EM_ANDAMENTO: "🟡",
    regras.NAO_INICIADO: "⚪", regras.NAO_SE_APLICA: "➖",
}


def injetar_css() -> None:
    st.markdown(CSS, unsafe_allow_html=True)


def rotulo_situacao(situacao, dias_atraso=0) -> str:
    if regras.vazio(situacao):
        return ""
    texto = f"{ICONE_SITUACAO.get(situacao, '')} {situacao}".strip()
    if situacao == regras.ATRASADO and dias_atraso:
        texto += f" · {int(dias_atraso)} d"
    return texto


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
        f'<div style="overflow-x:auto;border:1px solid #EFE8E1;border-radius:8px;background:#fff">'
        f'<table class="dv-mx"><thead><tr><th>Cliente</th>{cabeca}</tr></thead>'
        f'<tbody>{"".join(linhas)}</tbody></table></div>'
        '<div class="dv-legenda">'
        '<span><i style="background:#DCFCE7"></i>100% concluído</span>'
        '<span><i style="background:#FEF3C7"></i>em aberto, no prazo</span>'
        '<span><i style="background:#FEE2E2"></i>tem item atrasado</span>'
        '<span><i style="background:#F3F4F6"></i>sem item (ou tudo Não se aplica)</span>'
        "</div>",
        unsafe_allow_html=True,
    )
