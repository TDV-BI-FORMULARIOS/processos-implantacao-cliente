"""A tabela editável dos itens da ATA.

Usada na Minha ATA (as linhas de um setor) e no detalhe da implantação
(todas as linhas, para Processos). Salvar grava só as linhas que mudaram,
depois de aplicar as regras de apoio (regras.aplicar_regras).

Troca de status pede evidência (evidencia.py): assim que uma linha muda de
status na tabela, aparece embaixo um campo de anexo para aquele item, e o
Salvar só grava quando todo item que mudou de status tem arquivo.
"""

from itertools import zip_longest
from pathlib import Path

import pandas as pd
import streamlit as st

import acesso
import banco
import dados
import evidencia
import regras
import visual
from comum import guardar_msg, mostrar_erros, texto
from estilo import titulo_secao

ORDEM = ["item", "setor", "assunto", "acao", "responsavel", "data_tratativa", "data_termino",
         "data_conclusao", "status", "evidencias", "situacao", "prazo", "observacao"]
SO_LEITURA = ["id", "item", "setor", "assunto", "acao", "evidencias", "situacao", "prazo"]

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
            "Responsável", options=opcoes, width="medium",
            help="Pessoas do setor cadastradas na tela Usuários.")
    return st.column_config.TextColumn("Responsável", width="medium", max_chars=120)


def editor(itens: pd.DataFrame, chave: str, usuario: dict, msg: str,
           setor_unico: str | None = None, mostrar_setor: bool = False) -> None:
    """`itens` = linhas de dados.itens() (já com prazo e situação), já filtradas."""
    if itens.empty:
        st.info("Nenhum item com esses filtros.")
        return
    base = itens.reset_index(drop=True)
    ev = dados.evidencias()
    contagem = ev.groupby("item_id").size() if not ev.empty else pd.Series(dtype=int)
    tabela = base[["id"] + [c for c in ORDEM if c not in ("situacao", "evidencias")]].copy()
    tabela.insert(tabela.columns.get_loc("prazo"), "situacao",
                  [visual.rotulo_situacao(s, d) for s, d in zip(base["situacao"], base["dias_atraso"])])
    tabela.insert(tabela.columns.get_loc("situacao"), "evidencias",
                  base["id"].map(contagem).fillna(0).astype(int))

    versao = st.session_state.setdefault(f"{chave}_v", 0)
    editado = st.data_editor(
        tabela, key=f"{chave}_{versao}", hide_index=True, width="stretch", num_rows="fixed",
        column_order=[c for c in ORDEM if mostrar_setor or c != "setor"],
        disabled=SO_LEITURA,
        column_config={
            "id": None,
            "item": st.column_config.NumberColumn("Item", format="%d", width="small"),
            "setor": st.column_config.TextColumn("Setor", width="small"),
            "assunto": st.column_config.TextColumn("Assunto", width="small"),
            "acao": st.column_config.TextColumn("Ação", width="large"),
            "responsavel": coluna_responsavel(tabela, setor_unico),
            "data_tratativa": st.column_config.DateColumn("Tratativa", format="DD/MM/YYYY"),
            "data_termino": st.column_config.DateColumn(
                "Término", format="DD/MM/YYYY", help="Sem término, o item vence no prazo da ATA."),
            "data_conclusao": st.column_config.DateColumn("Conclusão", format="DD/MM/YYYY"),
            "status": st.column_config.SelectboxColumn(
                "Status", options=regras.STATUS, required=True,
                help="Trocar o status pede uma evidência (PDF ou foto), anexada embaixo da tabela."),
            "evidencias": st.column_config.NumberColumn(
                "📎", format="%d", width="small", help="Evidências já enviadas para o item (lista embaixo)."),
            "situacao": st.column_config.TextColumn(
                "Situação", help="Calculada: Atrasado quando o prazo passou e o item não está "
                                 "Concluído nem Não se aplica."),
            "prazo": st.column_config.DateColumn("Prazo", format="DD/MM/YYYY"),
            "observacao": st.column_config.TextColumn("Observação", width="medium", max_chars=1000),
        },
    )
    st.caption("Fundo branco = editável. Concluído sem data de conclusão grava a data de hoje; "
               "data de conclusão preenchida com o status em aberto vira Concluído. "
               "Toda troca de status pede evidência.")
    pendentes = trocas(tabela, editado, base, regras.hoje().date())
    arquivos = campos_evidencia(pendentes, base, f"{chave}_{versao}")
    if st.button("Salvar", type="primary", key=f"{chave}_salvar_{versao}"):
        salvar(tabela, editado, base, chave, usuario, msg, arquivos)
    lista_evidencias(base, ev)


def trocas(original: pd.DataFrame, editado: pd.DataFrame, base: pd.DataFrame, dia) -> dict:
    """{id: (de, para)} dos itens que mudam de status com as edições que estão na tabela agora."""
    por_id = base.set_index("id")
    saida = {}
    for rid, dif in regras.mudancas(original, editado).items():
        atual = por_id.loc[rid].to_dict()
        final, _erros = regras.aplicar_regras(atual, dif, dia)
        troca = regras.troca_de_status(atual, final)
        if troca:
            saida[rid] = troca
    return saida


def _md(valor: str) -> str:
    """Texto do modelo dentro de rótulo (que aceita markdown): R$ e * não viram fórmula nem negrito."""
    for c in "\\*_$`[]#":
        valor = valor.replace(c, "\\" + c)
    return valor


def campos_evidencia(pendentes: dict, base: pd.DataFrame, k: str) -> dict:
    """Um campo de anexo por item que mudou de status. Devolve {id: [arquivos]}."""
    if not pendentes:
        return {}
    por_id = base.set_index("id")
    titulo_secao("📎 Evidência da troca de status",
                 f"{len(pendentes)} item(ns) mudaram de status. Anexe pelo menos um arquivo (PDF ou foto) "
                 "para cada um; sem isso o Salvar não grava.")
    arquivos = {}
    for rid, (de, para) in pendentes.items():
        linha = por_id.loc[rid]
        acao = texto(linha["acao"]) or ""
        acao = acao[:80] + ("…" if len(acao) > 80 else "")
        rotulo = f"**Item {int(linha['item'])}** · {de or '—'} → **{para}** · {_md(acao)}"
        arquivos[rid] = evidencia.campo(rotulo, key=f"{k}_ev_{rid}") or []
    return arquivos


def salvar(original: pd.DataFrame, editado: pd.DataFrame, base: pd.DataFrame, chave: str,
           usuario: dict, msg: str, arquivos: dict) -> None:
    alteracoes = regras.mudancas(original, editado)
    if not alteracoes:
        st.info("Nada mudou na tabela.")
        return
    dia = regras.hoje().date()
    por_id = base.set_index("id")
    finais, trocas_, erros, automaticas = {}, {}, [], 0
    for rid, dif in alteracoes.items():
        linha = por_id.loc[rid]
        if not acesso.pode_editar(linha["setor"]):  # confere de novo na hora de gravar
            erros.append(f"Item {linha['item']}: você não preenche o setor {linha['setor']}.")
            continue
        final, problemas = regras.aplicar_regras(linha.to_dict(), dif, dia)
        erros += [f"Item {linha['item']}: {p}." for p in problemas]
        troca = regras.troca_de_status(linha.to_dict(), final)
        if troca:
            anexos = arquivos.get(rid) or []
            if not anexos:
                erros.append(f"Item {linha['item']}: anexe a evidência da troca de status "
                             f"({troca[0] or '—'} → {troca[1]}).")
            erros += [f"Item {linha['item']}: {p}." for p in evidencia.problemas(anexos)]
            trocas_[rid] = troca
        automaticas += final != dif
        finais[rid] = final
    if erros:
        mostrar_erros(erros, "Nada foi gravado. Corrija:")
        return

    gravados, com_evidencia, falhas = gravar(base, finais, trocas_, arquivos, usuario)
    texto_msg = f"{gravados} item(ns) gravado(s)" + (f", {com_evidencia} com evidência." if trocas_ else ".")
    if automaticas:
        texto_msg += f" Em {automaticas}, a data de conclusão ou o status foi ajustado pelas regras de apoio."
    if falhas:
        guardar_msg(msg, "error", texto_msg + " Não gravaram: " + " · ".join(falhas))
    else:
        guardar_msg(msg, "success", texto_msg)
    st.session_state[f"{chave}_v"] += 1  # tabela nova, sem as edições pendentes
    st.rerun()


def gravar(base: pd.DataFrame, finais: dict, trocas_: dict, arquivos: dict, usuario: dict) -> tuple:
    """Grava item por item: primeiro a evidência (arquivos + linha), depois o item.

    Se o item não gravar, a evidência daquele item é desfeita (linha e arquivos).
    Devolve (itens gravados, quantos deles com evidência, [falhas]). Sem Streamlit, para testar.
    """
    por_id = base.set_index("id")
    gravados, com_evidencia, falhas = 0, 0, []
    for rid, final in finais.items():
        linha = {**por_id.loc[rid].to_dict(), "id": rid}
        desfazer = None
        if rid in trocas_:
            de, para = trocas_[rid]
            ok, resposta, desfazer = evidencia.registrar(linha, de, para, arquivos[rid], usuario)
            if not ok:
                falhas.append(f"Item {linha['item']}: evidência não gravou, item não alterado ({resposta})")
                continue
        ok, resposta = banco.atualizar(banco.ITEM, rid, dados.para_banco(final))
        if not ok:
            if desfazer:
                desfazer()
            falhas.append(f"Item {linha['item']}: {resposta}")
            continue
        gravados += 1
        com_evidencia += rid in trocas_
    return gravados, com_evidencia, falhas


def lista_evidencias(base: pd.DataFrame, ev: pd.DataFrame) -> None:
    """As evidências já enviadas para os itens da tabela, com link para abrir cada arquivo."""
    ev = ev[ev["item_id"].isin(base["id"])] if not ev.empty else ev
    with st.expander(f"📎 Evidências enviadas ({len(ev)})"):
        if ev.empty:
            st.caption("Nenhuma evidência para os itens desta tabela.")
            return
        por_id = base.set_index("id")
        linhas = []
        for r in ev.itertuples():
            item = por_id.loc[r.item_id]
            for caminho, nome in zip_longest(r.arquivos, r.nomes_arquivos):
                if not caminho:
                    continue
                url = evidencia.link(r.bucket, caminho)
                abrir = (f'<a href="{visual.esc(url)}" target="_blank" rel="noopener">Abrir</a>'
                         if url else visual.ro("indisponível"))
                linhas.append([
                    visual.esc(r.enviado_em.strftime("%d/%m/%Y %H:%M")) if not pd.isna(r.enviado_em) else "",
                    str(int(item["item"])), visual.esc(item["setor"]),
                    f"{visual.esc(r.status_anterior) or '—'} → {visual.pill_situacao(r.status_novo)}",
                    visual.esc(texto(r.enviado_por_nome) or r.enviado_por),
                    visual.esc(nome or Path(caminho).name), abrir,
                ])
        visual.tabela([("Quando", ""), ("Item", "n"), ("Setor", ""), ("Troca de status", ""), ("Quem", ""),
                       ("Arquivo", "w"), ("", "")], linhas,
                      nota="O link vale 1 hora; depois, recarregue a tela para gerar outro.")


def para_excel(itens: pd.DataFrame) -> pd.DataFrame:
    """Os itens no formato da planilha da ATA, para o botão Baixar Excel."""
    return itens[[c for c in ROTULOS_EXCEL if c in itens.columns]].copy()
