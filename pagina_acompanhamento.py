"""Acompanhamento — a visão de todos: matriz cliente × setor, setores e atrasados.

Só leitura. Todo mundo com acesso ao painel vê todas as implantações aqui
(quem preenche continua sendo só o setor dono da linha).
"""

import pandas as pd
import streamlit as st

import dados
import regras
import tabela_ata
import visual
from comum import baixar_excel, render_msg
from estilo import bloco_usuario_lateral, cabecalho_tela, linha_cartoes, titulo_secao

TODOS = "Todos"


def tela(usuario: dict) -> None:
    cabecalho_tela("📊 ACOMPANHAMENTO",
                   "Como está cada implantação, setor por setor, e o que está atrasado.", "acompanhamento")
    bloco_usuario_lateral(usuario)
    visual.injetar_css()
    render_msg("ac_msg")

    imps = dados.implantacoes()
    itens = dados.itens(imps)
    com_operacao = st.toggle("Incluir as que já estão Em operação", key="ac_operacao")
    fora = {regras.CANCELADA} if com_operacao else regras.ENCERRADAS
    validas = imps[~imps["etapa"].isin(fora)]
    itens = itens[itens["implantacao_id"].isin(validas["id"])]
    if validas.empty:
        st.info("Nenhuma implantação em andamento.")
        return

    res = regras.resumo_implantacoes(validas, itens)
    validos = int(res["itens"].sum())
    atrasados = itens[itens["situacao"] == regras.ATRASADO]
    setores_atraso = atrasados["setor"].nunique()
    linha_cartoes([
        ("Implantações", f"{len(validas)}", "neutro",
         f"{int((~res['montada']).sum())} sem ATA montada" if (~res["montada"]).any() else "todas com ATA montada"),
        ("Concluído", f"{res['concluidos'].sum() / validos * 100:.0f}%" if validos else "—", "neutro",
         f"{int(res['concluidos'].sum())} de {validos} itens"),
        ("Itens atrasados", f"{len(atrasados)}", "vermelho" if len(atrasados) else "verde",
         "prazo vencido, em aberto"),
        ("Setores com atraso", f"{setores_atraso}", "vermelho" if setores_atraso else "verde",
         f"de {len(regras.SETORES_ATA)}"),
    ])

    titulo_secao("Cliente × setor", "% concluído de cada setor em cada implantação. Passe o mouse para ver os números.")
    montadas = res[res["montada"]].sort_values(["prazo_ata", "cliente"], na_position="last")
    if montadas.empty:
        st.info("Nenhuma ATA montada ainda.")
    else:
        visual.matriz(regras.resumo(itens, ["cliente", "setor"]), montadas["cliente"].tolist())

    aba1, aba2, aba3 = st.tabs([f"Atrasados ({len(atrasados)})", "Por setor", "Por implantação"])
    with aba1:
        lista_atrasados(atrasados)
    with aba2:
        por_setor(itens)
    with aba3:
        por_implantacao(res)


def lista_atrasados(atrasados: pd.DataFrame) -> None:
    if atrasados.empty:
        st.success("Nenhum item atrasado. 🎉")
        return
    presentes = [s for s in regras.SETORES_ATA if s in set(atrasados["setor"])]
    setor = st.selectbox("SETOR", [TODOS] + presentes, key="ac_atr_setor")
    linhas = atrasados if setor == TODOS else atrasados[atrasados["setor"] == setor]
    linhas = linhas.sort_values(["dias_atraso", "cliente", "item"], ascending=[False, True, True])
    st.dataframe(linhas[["cliente", "setor", "item", "acao", "responsavel", "status", "prazo", "dias_atraso"]],
                 hide_index=True, width="stretch", column_config={
                     "cliente": "CLIENTE", "setor": "SETOR",
                     "item": st.column_config.NumberColumn("ITEM", format="%d"),
                     "acao": st.column_config.TextColumn("AÇÃO", width="large"),
                     "responsavel": "RESPONSÁVEL", "status": "STATUS",
                     "prazo": st.column_config.DateColumn("PRAZO", format="DD/MM/YYYY"),
                     "dias_atraso": st.column_config.NumberColumn("DIAS DE ATRASO", format="%d"),
                 })
    baixar_excel(tabela_ata.para_excel(linhas), tabela_ata.ROTULOS_EXCEL, "ATA_itens_atrasados",
                 key="ac_excel_atrasados", aba="Atrasados")


def por_setor(itens: pd.DataFrame) -> None:
    r = regras.ordenar_setores(regras.resumo(itens, ["setor"]))
    if r.empty:
        st.info("Nenhum item.")
        return
    st.dataframe(pd.DataFrame({
        "setor": r["setor"], "itens": r["itens"], "concluidos": r["concluidos"], "abertos": r["abertos"],
        "atrasados": r["atrasados"], "na": r["nao_se_aplica"], "pct": r["pct"],
    }), hide_index=True, width="stretch", column_config={
        "setor": "SETOR",
        "itens": st.column_config.NumberColumn("ITENS", format="%d"),
        "concluidos": st.column_config.NumberColumn("CONCLUÍDOS", format="%d"),
        "abertos": st.column_config.NumberColumn("EM ABERTO", format="%d"),
        "atrasados": st.column_config.NumberColumn("ATRASADOS", format="%d"),
        "na": st.column_config.NumberColumn("NÃO SE APLICA", format="%d"),
        "pct": st.column_config.ProgressColumn("CONCLUÍDO", min_value=0, max_value=100, format="%.0f%%"),
    })


def por_implantacao(res: pd.DataFrame) -> None:
    r = res.sort_values(["prazo_ata", "cliente"], na_position="last")
    st.dataframe(pd.DataFrame({
        "cliente": r["cliente"], "etapa": r["etapa"],
        "na_etapa": r["dias_na_etapa"].map(lambda d: "" if pd.isna(d) else f"{int(d)} dias"),
        "inicio": r["data_inicio"], "prazo": r["prazo_ata"],
        "pct": r["pct"], "atrasados": r["atrasados"], "abertos": r["abertos"],
    }), hide_index=True, width="stretch", column_config={
        "cliente": "CLIENTE", "etapa": "ETAPA", "na_etapa": "NA ETAPA HÁ",
        "inicio": st.column_config.DateColumn("INÍCIO PREVISTO", format="DD/MM/YYYY"),
        "prazo": st.column_config.DateColumn("PRAZO DA ATA", format="DD/MM/YYYY"),
        "pct": st.column_config.ProgressColumn("CONCLUÍDO", min_value=0, max_value=100, format="%.0f%%"),
        "atrasados": st.column_config.NumberColumn("ATRASADOS", format="%d"),
        "abertos": st.column_config.NumberColumn("EM ABERTO", format="%d"),
    })
