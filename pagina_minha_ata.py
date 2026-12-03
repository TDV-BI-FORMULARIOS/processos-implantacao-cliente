"""Minha ATA — cada setor preenche as linhas dele, uma implantação por vez.

Quem é de um setor só vê o próprio setor. Planejamento - Processos e o admin
escolhem qualquer setor (inclusive o Cliente, que Processos preenche).
Implantação cancelada não aparece; Em operação aparece enquanto o setor tiver
item em aberto nela.
"""

import pandas as pd
import streamlit as st

import acesso
import dados
import regras
import tabela_ata
import visual
from comum import fmt_data, render_msg
from estilo import bloco_usuario_lateral, cabecalho_tela, linha_cartoes, titulo_secao

MSG = "ma_msg"


def setor_padrao(setores: list) -> int:
    meus = [s for s in acesso.perfil()["setores"] if s in setores]
    return setores.index(meus[0]) if meus else 0


def rotulo(r: pd.Series) -> str:
    partes = [f"{r['cliente']} — {int(r['concluidos'])} de {int(r['itens'])} concluídos"]
    if r["atrasados"]:
        partes.append(f"🔴 {int(r['atrasados'])} atrasado(s)")
    elif r["terminou"]:
        partes.append("✅ setor concluído")
    return " · ".join(partes)


def tela(usuario: dict) -> None:
    cabecalho_tela("📝 MINHA ATA",
                   "As linhas do seu setor em cada implantação: responsável, datas, status e observação.",
                   "minha_ata")
    bloco_usuario_lateral(usuario)
    visual.injetar_css()
    render_msg(MSG)
    setores = acesso.setores_que_edita()
    if not setores:
        st.warning("Seu usuário não está em nenhum setor da ATA.")
        return

    imps = dados.implantacoes()
    itens = dados.itens(imps)
    validas = imps[imps["etapa"] != regras.CANCELADA]
    itens = itens[itens["implantacao_id"].isin(validas["id"])]

    c1, c2 = st.columns([1.2, 2.8])
    setor = c1.selectbox("SETOR", setores, index=setor_padrao(setores), key="ma_setor",
                         disabled=len(setores) == 1)
    do_setor = itens[itens["setor"] == setor]
    # Em operação só fica na lista se o setor ainda tem item em aberto nela
    r = regras.resumo(do_setor, ["implantacao_id"]).rename(columns={"implantacao_id": "id"})
    r = r.merge(validas[["id", "cliente", "etapa", "prazo_ata", "data_inicio"]], on="id")
    r = r[(r["etapa"] != regras.EM_OPERACAO) | (r["abertos"] > 0)]
    if r.empty:
        c2.selectbox("IMPLANTAÇÃO", ["—"], disabled=True, key="ma_imp_vazio")
        st.info(f"Nenhuma implantação em andamento tem itens de {setor}.")
        return
    r = r.sort_values(["terminou", "prazo_ata", "cliente"], na_position="last").reset_index(drop=True)

    abertos, atrasados = int(r["abertos"].sum()), int(r["atrasados"].sum())
    validos = int(r["itens"].sum())
    linha_cartoes([
        ("Implantações", f"{len(r)}", "neutro", f"com itens de {setor}"),
        ("Itens em aberto", f"{abertos}", "laranja" if abertos else "verde", "não iniciados ou em andamento"),
        ("Atrasados", f"{atrasados}", "vermelho" if atrasados else "verde", "prazo vencido, em aberto"),
        ("Concluído", f"{r['concluidos'].sum() / validos * 100:.0f}%" if validos else "—", "neutro",
         "do setor, em todas as implantações"),
    ])

    rotulos = {int(x["id"]): rotulo(x) for _, x in r.iterrows()}
    with c2:
        escolha = st.selectbox("IMPLANTAÇÃO", list(rotulos), format_func=rotulos.get,
                               key=f"ma_imp_{regras.SETORES_ATA.index(setor)}")
    imp = r[r["id"] == escolha].iloc[0]
    linhas = do_setor[do_setor["implantacao_id"] == escolha]

    titulo_secao(f"{imp['cliente']} · {setor}",
                 f"Etapa: {imp['etapa']} · prazo da ATA {fmt_data(imp['prazo_ata']) or 'não definido'}"
                 + (f" · início da operação {fmt_data(imp['data_inicio'])}" if fmt_data(imp["data_inicio"]) else ""))
    if imp["terminou"]:
        st.success(f"✅ Setor concluído nesta implantação: as {int(imp['total'])} linhas estão Concluído "
                   "ou Não se aplica.")
    else:
        st.caption(f"Faltam {int(imp['abertos'])} de {int(imp['total'])} itens.")
    so_abertos = st.toggle("Mostrar só os itens em aberto", key="ma_so_abertos")
    if so_abertos:
        linhas = linhas[linhas["status"].isin(regras.ABERTOS)]
    tabela_ata.editor(linhas, f"ma_tab_{escolha}_{regras.SETORES_ATA.index(setor)}_{int(so_abertos)}",
                      usuario, MSG, setor_unico=setor)

    with st.expander(f"Resumo de {setor} em todas as implantações"):
        st.dataframe(pd.DataFrame({
            "cliente": r["cliente"], "etapa": r["etapa"], "prazo": r["prazo_ata"],
            "itens": r["itens"], "concluidos": r["concluidos"], "atrasados": r["atrasados"], "pct": r["pct"],
        }), hide_index=True, width="stretch", column_config={
            "cliente": "CLIENTE", "etapa": "ETAPA",
            "prazo": st.column_config.DateColumn("PRAZO DA ATA", format="DD/MM/YYYY"),
            "itens": st.column_config.NumberColumn("ITENS", format="%d"),
            "concluidos": st.column_config.NumberColumn("CONCLUÍDOS", format="%d"),
            "atrasados": st.column_config.NumberColumn("ATRASADOS", format="%d"),
            "pct": st.column_config.ProgressColumn("CONCLUÍDO", min_value=0, max_value=100, format="%.0f%%"),
        })
