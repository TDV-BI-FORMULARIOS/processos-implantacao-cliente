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
from estilo import bloco_usuario_lateral, linha_cartoes, titulo_secao

TODOS = "Todos"


def tela(usuario: dict) -> None:
    bloco_usuario_lateral(usuario)
    visual.cabecalho("Acompanhamento", "Onde cada implantação está e quem está segurando.",
                     key="voltar_acompanhamento")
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

    titulo_secao("Cliente × setor (% concluído)", "Passe o mouse numa célula para ver os números.")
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
        st.success("Nenhum item atrasado.")
        return
    presentes = [s for s in regras.SETORES_ATA if s in set(atrasados["setor"])]
    c1, _ = st.columns([1.2, 2.8])
    setor = c1.selectbox("Setor", [TODOS] + presentes, key="ac_atr_setor")
    linhas = atrasados if setor == TODOS else atrasados[atrasados["setor"] == setor]
    linhas = linhas.sort_values(["dias_atraso", "cliente", "item"], ascending=[False, True, True])
    visual.tabela(
        [("Cliente", ""), ("Setor", ""), ("Item", "n"), ("Ação", "w"), ("Responsável", ""), ("Status", ""),
         ("Prazo", ""), ("Dias de atraso", "n")],
        [[visual.esc(x["cliente"]), visual.esc(x["setor"]), str(int(x["item"])), visual.esc(x["acao"]),
          visual.esc(x["responsavel"]) or visual.ro("—"), visual.pill_situacao(x["status"]),
          visual.data(x["prazo"]), visual.pill(int(x["dias_atraso"]), "atraso")]
         for x in linhas.to_dict("records")])
    baixar_excel(tabela_ata.para_excel(linhas), tabela_ata.ROTULOS_EXCEL, "ATA_itens_atrasados",
                 key="ac_excel_atrasados", aba="Atrasados")


def por_setor(itens: pd.DataFrame) -> None:
    r = regras.ordenar_setores(regras.resumo(itens, ["setor"]))
    if r.empty:
        st.info("Nenhum item.")
        return
    visual.tabela(
        [("Setor", ""), ("Itens", "n"), ("Concluídos", "n"), ("Em aberto", "n"), ("Atrasados", "n"),
         ("Não se aplica", "n"), ("Concluído", "")],
        [[visual.esc(x["setor"]), str(int(x["itens"])), str(int(x["concluidos"])), str(int(x["abertos"])),
          visual.atrasados(x["atrasados"]),
          str(int(x["nao_se_aplica"])) if x["nao_se_aplica"] else visual.ro("—"),
          visual.barra(x["pct"]) if x["itens"] else visual.ro("não se aplica")]
         for x in r.to_dict("records")])


def por_implantacao(res: pd.DataFrame) -> None:
    r = res.sort_values(["prazo_ata", "cliente"], na_position="last")
    linhas = []
    for x in r.to_dict("records"):
        na_etapa = "" if pd.isna(x["dias_na_etapa"]) else f"{int(x['dias_na_etapa'])} dias"
        linhas.append([
            f"<b>{visual.esc(x['cliente'])}</b>",
            visual.pill_etapa(x["etapa"]) + (f' <span class="ata-ro">· {na_etapa}</span>' if na_etapa else ""),
            visual.data(x["data_inicio"], visual.dias_texto(x["dias_para_inicio"])),
            visual.data(x["prazo_ata"]),
            visual.barra(x["pct"]) if x["montada"] else visual.ro("ATA não montada"),
            visual.atrasados(x["atrasados"]) if x["montada"] else visual.ro("—"),
            str(int(x["abertos"])) if x["montada"] else visual.ro("—"),
        ])
    visual.tabela([("Cliente", ""), ("Etapa", ""), ("Início previsto", ""), ("Prazo da ATA", ""),
                   ("Concluído", ""), ("Atrasados", "n"), ("Em aberto", "n")], linhas,
                  nota="O tempo de cada etapa já passada não é guardado; só desde quando está na atual.")
