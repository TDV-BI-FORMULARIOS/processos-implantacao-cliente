"""A tabela editável dos itens da ATA.

Usada na Minha ATA (as linhas de um setor) e no detalhe da implantação
(todas as linhas, para Processos). Salvar grava só as linhas que mudaram,
depois de aplicar as regras de apoio (regras.aplicar_regras).
"""

import pandas as pd
import streamlit as st

import acesso
import banco
import dados
import regras
import visual
from comum import guardar_msg, mostrar_erros

ORDEM = ["item", "setor", "assunto", "acao", "responsavel", "data_tratativa", "data_termino",
         "data_conclusao", "status", "situacao", "prazo", "observacao"]
SO_LEITURA = ["id", "item", "setor", "assunto", "acao", "situacao", "prazo"]

ROTULOS_EXCEL = {
    "cliente": "CLIENTE", "item": "ITEM", "setor": "SETOR", "assunto": "ASSUNTO", "acao": "AÇÃO",
    "responsavel": "RESPONSÁVEL", "data_tratativa": "DATA TRATATIVA", "data_termino": "DATA TÉRMINO",
    "data_conclusao": "DATA CONCLUSÃO", "status": "STATUS", "situacao": "SITUAÇÃO", "prazo": "PRAZO",
    "dias_atraso": "DIAS DE ATRASO", "observacao": "OBSERVAÇÃO",
}


def coluna_responsavel(tabela: pd.DataFrame, setor_unico: str | None):
    """Um setor só (que não seja o Cliente): lista com as pessoas dele. Senão, texto livre."""
    if setor_unico and setor_unico != regras.CLIENTE:
        atuais = {v for v in tabela["responsavel"] if not regras.vazio(v)}
        opcoes = sorted(set(acesso.pessoas_da_area(setor_unico)) | atuais, key=str.casefold)
        return st.column_config.SelectboxColumn(
            "RESPONSÁVEL", options=opcoes, width="medium",
            help="Pessoas do setor cadastradas na tela Usuários.")
    return st.column_config.TextColumn("RESPONSÁVEL", width="medium", max_chars=120)


def editor(itens: pd.DataFrame, chave: str, usuario: dict, msg: str,
           setor_unico: str | None = None, mostrar_setor: bool = False) -> None:
    """`itens` = linhas de dados.itens() (já com prazo e situação), já filtradas."""
    if itens.empty:
        st.info("Nenhum item com esses filtros.")
        return
    base = itens.reset_index(drop=True)
    tabela = base[["id"] + [c for c in ORDEM if c != "situacao"]].copy()
    tabela.insert(tabela.columns.get_loc("prazo"), "situacao",
                  [visual.rotulo_situacao(s, d) for s, d in zip(base["situacao"], base["dias_atraso"])])

    versao = st.session_state.setdefault(f"{chave}_v", 0)
    editado = st.data_editor(
        tabela, key=f"{chave}_{versao}", hide_index=True, width="stretch", num_rows="fixed",
        column_order=[c for c in ORDEM if mostrar_setor or c != "setor"],
        disabled=SO_LEITURA,
        column_config={
            "id": None,
            "item": st.column_config.NumberColumn("ITEM", format="%d", width="small"),
            "setor": st.column_config.TextColumn("SETOR", width="small"),
            "assunto": st.column_config.TextColumn("ASSUNTO", width="small"),
            "acao": st.column_config.TextColumn("AÇÃO", width="large"),
            "responsavel": coluna_responsavel(tabela, setor_unico),
            "data_tratativa": st.column_config.DateColumn("TRATATIVA", format="DD/MM/YYYY"),
            "data_termino": st.column_config.DateColumn(
                "TÉRMINO", format="DD/MM/YYYY", help="Sem término, o item vence no prazo da ATA."),
            "data_conclusao": st.column_config.DateColumn("CONCLUSÃO", format="DD/MM/YYYY"),
            "status": st.column_config.SelectboxColumn("STATUS", options=regras.STATUS, required=True),
            "situacao": st.column_config.TextColumn(
                "SITUAÇÃO", help="Calculada: Atrasado quando o prazo passou e o item não está "
                                 "Concluído nem Não se aplica."),
            "prazo": st.column_config.DateColumn("PRAZO", format="DD/MM/YYYY"),
            "observacao": st.column_config.TextColumn("OBSERVAÇÃO", width="medium", max_chars=1000),
        },
    )
    st.caption("Fundo branco = editável. Concluído sem data de conclusão grava a data de hoje; "
               "data de conclusão preenchida com o status em aberto vira Concluído.")
    if st.button("💾 Salvar", type="primary", key=f"{chave}_salvar_{versao}"):
        salvar(tabela, editado, base, chave, usuario, msg)


def salvar(original: pd.DataFrame, editado: pd.DataFrame, base: pd.DataFrame, chave: str,
           usuario: dict, msg: str) -> None:
    alteracoes = regras.mudancas(original, editado)
    if not alteracoes:
        st.info("Nada mudou na tabela.")
        return
    dia = regras.hoje().date()
    por_id = base.set_index("id")
    finais, erros, automaticas = {}, [], 0
    for rid, dif in alteracoes.items():
        linha = por_id.loc[rid]
        if not acesso.pode_editar(linha["setor"]):  # confere de novo na hora de gravar
            erros.append(f"Item {linha['item']}: você não preenche o setor {linha['setor']}.")
            continue
        final, problemas = regras.aplicar_regras(linha.to_dict(), dif, dia)
        erros += [f"Item {linha['item']}: {p}." for p in problemas]
        automaticas += final != dif
        finais[rid] = final
    if erros:
        mostrar_erros(erros, "Nada foi gravado. Corrija:")
        return

    falhas = []
    for rid, final in finais.items():
        ok, resposta = banco.atualizar(banco.ITEM, rid, dados.para_banco(final))
        if not ok:
            falhas.append(f"Item {por_id.loc[rid, 'item']}: {resposta}")
    gravados = len(finais) - len(falhas)
    texto = f"{gravados} item(ns) gravado(s)."
    if automaticas:
        texto += f" Em {automaticas}, a data de conclusão ou o status foi ajustado pelas regras de apoio."
    if falhas:
        guardar_msg(msg, "error", texto + " Não gravaram: " + " · ".join(falhas))
    else:
        guardar_msg(msg, "success", texto)
    st.session_state[f"{chave}_v"] += 1  # tabela nova, sem as edições pendentes
    st.rerun()


def para_excel(itens: pd.DataFrame) -> pd.DataFrame:
    """Os itens no formato da planilha da ATA, para o botão Baixar Excel."""
    return itens[[c for c in ROTULOS_EXCEL if c in itens.columns]].copy()
