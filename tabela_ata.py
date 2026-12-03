"""Os itens da ATA: tabela só de leitura + formulário de um item por vez.

Usado na Minha ATA (as linhas de um setor) e no detalhe da implantação
(todas as linhas, para Processos). A pessoa escolhe o ITEM, muda status,
datas, responsável e observação, e Salvar grava só aquele item, depois das
regras de apoio (regras.aplicar_regras).

Troca de status pede evidência (evidencia.py): se o status vai mudar, pela
escolha ou pelas regras de apoio, aparece o campo de anexo, e o Salvar só
grava com arquivo. Embaixo ficam as evidências só do item escolhido.

baixar_ata: a ATA da implantação em Excel (Andamento por setor, Itens e
Evidências), só com as linhas que a pessoa pode ver (os setores dela;
Processos e admin, todos).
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
from comum import VAZIO, XLSX, fmt_data, guardar_msg, mostrar_erros, para_data, planilha_abas, render_msg, texto
from estilo import titulo_secao

ROTULOS_EXCEL = {
    "cliente": "CLIENTE", "item": "ITEM", "setor": "SETOR", "assunto": "ASSUNTO", "acao": "AÇÃO",
    "responsavel": "RESPONSÁVEL", "data_tratativa": "DATA TRATATIVA", "data_termino": "DATA TÉRMINO",
    "data_conclusao": "DATA CONCLUSÃO", "status": "STATUS", "situacao": "SITUAÇÃO", "prazo": "PRAZO",
    "dias_atraso": "DIAS DE ATRASO", "evidencias": "EVIDÊNCIAS", "observacao": "OBSERVAÇÃO",
}
ROTULOS_ANDAMENTO = {
    "setor": "SETOR", "responsavel": "RESPONSÁVEL", "total": "LINHAS", "itens": "ITENS (SEM NÃO SE APLICA)",
    "concluidos": "CONCLUÍDOS", "abertos": "EM ABERTO", "atrasados": "ATRASADOS",
    "nao_se_aplica": "NÃO SE APLICA", "pct": "% CONCLUÍDO", "terminou": "TERMINOU?",
}
ROTULOS_EVIDENCIA = {
    "enviado_em": "QUANDO", "item": "ITEM", "setor": "SETOR", "status_anterior": "STATUS ANTERIOR",
    "status_novo": "STATUS NOVO", "quem": "ENVIADO POR", "arquivos": "ARQUIVOS",
}
ALTURA_TABELA = 430


# ---------------------------------------------------------------------
# Tela: tabela + formulário do item + evidências do item
# ---------------------------------------------------------------------

def editor(itens: pd.DataFrame, chave: str, usuario: dict, mostrar_setor: bool = False) -> None:
    """`itens` = linhas de dados.itens() (já com prazo e situação), já filtradas."""
    if itens.empty:
        st.info("Nenhum item com esses filtros.")
        return
    base = itens.reset_index(drop=True)
    ev = dados.evidencias()
    contagem = ev.groupby("item_id").size() if not ev.empty else pd.Series(dtype=int)
    rotulos = {int(r["id"]): rotulo_item(r, mostrar_setor) for r in base.to_dict("records")}

    chave_item = f"{chave}_item"
    if st.session_state.get(chave_item) not in rotulos:  # filtro mudou: o item saiu da lista
        st.session_state.pop(chave_item, None)
    escolhido = st.session_state.get(chave_item, next(iter(rotulos)))

    tabela_itens(base, contagem, mostrar_setor, escolhido)
    titulo_secao("Editar item", "Escolha o item, mude o que precisar e clique em Salvar item. "
                                "Trocar o status pede uma evidência (PDF ou foto).")
    rid = st.selectbox("Item", list(rotulos), format_func=rotulos.get, key=chave_item,
                       help="Dá para digitar o número ou parte do texto para achar o item.")
    formulario(base, int(rid), chave, usuario)
    evidencias_do_item(base, ev, int(rid))


def rotulo_item(r: dict, mostrar_setor: bool) -> str:
    """Só o que não muda ao salvar: se o texto da opção muda, o Streamlit recria o seletor
    e ele volta para o primeiro item. Status e prazo ficam na tabela."""
    acao = texto(r["acao"]) or ""
    acao = acao[:80] + ("…" if len(acao) > 80 else "")
    partes = [f"Item {int(r['item'])}"] + ([r["setor"]] if mostrar_setor else [])
    return " · ".join(partes + [acao])


def tabela_itens(base: pd.DataFrame, contagem: pd.Series, mostrar_setor: bool, escolhido: int) -> None:
    cabeca = ([("Item", "n")] + ([("Setor", "")] if mostrar_setor else [])
              + [("Assunto", "w"), ("Ação", "w"), ("Responsável", ""), ("Tratativa", ""), ("Término", ""),
                 ("Conclusão", ""), ("Status", ""), ("Prazo", ""), ("📎", "n")])
    linhas, destaque = [], None
    for i, r in enumerate(base.to_dict("records")):
        if int(r["id"]) == escolhido:
            destaque = i
        prazo = visual.data(r["prazo"])
        if r["situacao"] == regras.ATRASADO:
            prazo += " " + visual.pill(f"{int(r['dias_atraso'])} d", "atraso")
        n_ev = int(contagem.get(r["id"], 0))
        linhas.append(
            [str(int(r["item"]))] + ([visual.esc(r["setor"])] if mostrar_setor else [])
            + [visual.esc(r["assunto"]), visual.esc(r["acao"]), visual.esc(r["responsavel"]) or visual.ro("—"),
               visual.data(r["data_tratativa"]), visual.data(r["data_termino"]), visual.data(r["data_conclusao"]),
               visual.pill_situacao(r["status"]), prazo, str(n_ev) if n_ev else visual.ro("—")])
    visual.tabela(cabeca, linhas, destaque=destaque, altura=ALTURA_TABELA,
                  nota="Linha em laranja = item escolhido no formulário. Sem término, o item vence no "
                       "prazo da ATA. 📎 = evidências enviadas.")


def formulario(base: pd.DataFrame, rid: int, chave: str, usuario: dict) -> None:
    linha = base[base["id"] == rid].iloc[0].to_dict()
    v = st.session_state.setdefault(f"{chave}_v", 0)
    k = f"{chave}_{rid}_{v}"  # versão nova depois de salvar: campos voltam com o que gravou
    pode = acesso.pode_editar(linha["setor"])
    msg = f"{chave}_msg"

    topo = [f"<b>Item {int(linha['item'])}</b>", visual.esc(linha["setor"]), visual.esc(linha["assunto"]),
            "prazo " + (fmt_data(linha["prazo"]) or "—"),
            visual.pill_situacao(linha["situacao"], linha["dias_atraso"])]
    st.markdown(f'<div class="ata-item"><div class="ata-item-topo">{" · ".join(t for t in topo if t)}</div>'
                f'<p class="ata-item-acao">{visual.esc(linha["acao"])}</p></div>', unsafe_allow_html=True)
    if not pode:
        st.caption(f"Só leitura: você não preenche o setor {linha['setor']}.")

    status_atual = linha["status"] if linha["status"] in regras.STATUS else regras.NAO_INICIADO
    c1, c2, c3, c4 = st.columns(4)
    status = c1.selectbox("Status", regras.STATUS, index=regras.STATUS.index(status_atual),
                          key=f"{k}_status", disabled=not pode)
    tratativa = c2.date_input("Data de tratativa", value=para_data(linha["data_tratativa"]), format="DD/MM/YYYY",
                              key=f"{k}_tratativa", disabled=not pode)
    termino = c3.date_input("Data de término", value=para_data(linha["data_termino"]), format="DD/MM/YYYY",
                            key=f"{k}_termino", disabled=not pode,
                            help="Sem término, o item vence no prazo da ATA.")
    conclusao = c4.date_input("Data de conclusão", value=para_data(linha["data_conclusao"]), format="DD/MM/YYYY",
                              key=f"{k}_conclusao", disabled=not pode,
                              help="Concluído sem data grava hoje. Data preenchida com o status em aberto "
                                   "vira Concluído.")
    c1, c2 = st.columns([1, 3])
    with c1:
        responsavel = campo_responsavel(linha, k, pode)
    observacao = c2.text_input("Observação", value=texto(linha["observacao"]) or "", key=f"{k}_obs",
                               max_chars=1000, disabled=not pode)

    novos = {"status": status, "data_tratativa": tratativa, "data_termino": termino,
             "data_conclusao": conclusao, "responsavel": responsavel, "observacao": observacao}
    dif = {c: regras.normalizar(n) for c, n in novos.items()
           if regras.normalizar(n) != regras.normalizar(linha[c])}
    dia = regras.hoje().date()
    final, erros = regras.aplicar_regras(linha, dif, dia) if dif else ({}, [])
    troca = regras.troca_de_status(linha, final) if dif else None
    avisos = avisos_automaticos(dif, final)
    if avisos:
        st.caption("Ao salvar: " + "; ".join(avisos) + ".")

    anexos = []
    if troca:
        de, para = troca
        titulo_secao("📎 Evidência da troca de status",
                     f"O status vai de <b>{visual.esc(de or '—')}</b> para <b>{visual.esc(para)}</b>. "
                     "Anexe pelo menos um arquivo (PDF ou foto); sem ele o Salvar não grava.")
        anexos = evidencia.campo("Evidência", key=f"{k}_ev") or []

    render_msg(msg)
    if st.button("Salvar item", type="primary", key=f"{k}_salvar", disabled=not pode):
        salvar_item(base, linha, dif, final, erros, troca, anexos, chave, usuario)


def campo_responsavel(linha: dict, k: str, pode: bool):
    """Setor da casa: lista com as pessoas dele (tela Usuários). Cliente: texto livre (o contato)."""
    atual = texto(linha["responsavel"])
    if linha["setor"] == regras.CLIENTE:
        return st.text_input("Responsável", value=atual or "", key=f"{k}_resp", max_chars=120, disabled=not pode)
    pessoas = sorted(set(acesso.pessoas_da_area(linha["setor"])) | ({atual} if atual else set()), key=str.casefold)
    opcoes = [VAZIO] + pessoas
    escolha = st.selectbox("Responsável", opcoes, index=opcoes.index(atual) if atual in opcoes else 0,
                           key=f"{k}_resp", disabled=not pode,
                           help="Pessoas do setor cadastradas na tela Usuários.")
    return None if escolha == VAZIO else escolha


def avisos_automaticos(dif: dict, final: dict) -> list:
    """O que as regras de apoio vão mudar além do que a pessoa escolheu."""
    avisos = []
    if "status" in final and final["status"] != dif.get("status"):
        avisos.append(f"o status vira {final['status']} (a data de conclusão foi preenchida)")
    if "data_conclusao" in final and final["data_conclusao"] != dif.get("data_conclusao", "∅"):
        avisos.append(f"a data de conclusão fica {fmt_data(final['data_conclusao'])}" if final["data_conclusao"]
                      else "a data de conclusão é apagada (o item foi reaberto)")
    return avisos


def salvar_item(base: pd.DataFrame, linha: dict, dif: dict, final: dict, erros: list, troca, anexos: list,
                chave: str, usuario: dict) -> None:
    n = int(linha["item"])
    if not dif:
        st.info("Nada mudou neste item.")
        return
    if not acesso.pode_editar(linha["setor"]):  # confere de novo na hora de gravar
        st.error(f"Você não preenche o setor {linha['setor']}.")
        return
    erros = list(erros)
    if troca:
        if not anexos:
            erros.append(f"anexe a evidência da troca de status ({troca[0] or '—'} → {troca[1]})")
        erros += evidencia.problemas(anexos)
    if erros:
        mostrar_erros([f"Item {n}: {e}." for e in erros], "Nada foi gravado. Corrija:")
        return

    rid = int(linha["id"])
    gravados, _com_ev, falhas = gravar(base, {rid: final}, {rid: troca} if troca else {}, {rid: anexos}, usuario)
    if falhas:
        guardar_msg(f"{chave}_msg", "error", " · ".join(falhas))
    else:
        texto_msg = f"Item {n} gravado" + (f", com {len(anexos)} arquivo(s) de evidência." if troca else ".")
        guardar_msg(f"{chave}_msg", "success", texto_msg)
    if gravados:
        st.session_state[f"{chave}_v"] += 1  # campos novos, com o que foi gravado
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


def evidencias_do_item(base: pd.DataFrame, ev: pd.DataFrame, rid: int) -> None:
    """As evidências já enviadas só do item escolhido, com link para abrir cada arquivo."""
    n = int(base.loc[base["id"] == rid, "item"].iloc[0])
    do_item = ev[ev["item_id"] == rid] if not ev.empty else ev
    titulo_secao(f"📎 Evidências do item {n} ({len(do_item)})",
                 "Cada troca de status com os arquivos enviados. O link vale 1 hora; depois, recarregue a tela.")
    if do_item.empty:
        st.caption("Nenhuma evidência para este item ainda.")
        return
    linhas = []
    for r in do_item.itertuples():
        for caminho, nome in zip_longest(r.arquivos, r.nomes_arquivos):
            if not caminho:
                continue
            url = evidencia.link(r.bucket, caminho)
            abrir = (f'<a href="{visual.esc(url)}" target="_blank" rel="noopener">Abrir</a>'
                     if url else visual.ro("indisponível"))
            linhas.append([
                visual.esc(r.enviado_em.strftime("%d/%m/%Y %H:%M")) if not pd.isna(r.enviado_em) else "",
                f"{visual.esc(r.status_anterior) or '—'} → {visual.pill_situacao(r.status_novo)}",
                visual.esc(texto(r.enviado_por_nome) or r.enviado_por),
                visual.esc(nome or Path(caminho).name), abrir,
            ])
    visual.tabela([("Quando", ""), ("Troca de status", ""), ("Quem", ""), ("Arquivo", "w"), ("", "")], linhas)


# ---------------------------------------------------------------------
# Excel
# ---------------------------------------------------------------------

def para_excel(itens: pd.DataFrame) -> pd.DataFrame:
    """Os itens no formato da planilha da ATA, para o botão Baixar Excel."""
    return itens[[c for c in ROTULOS_EXCEL if c in itens.columns]].copy()


def visiveis(itens: pd.DataFrame) -> pd.DataFrame:
    """Só as linhas que a pessoa pode ver: as dos setores dela (Processos e admin: todas)."""
    return itens[itens["setor"].isin(acesso.setores_que_edita())]


def andamento(itens: pd.DataFrame) -> pd.DataFrame:
    """Uma linha por setor, mais o Total: contagens, % concluído e se terminou."""
    r = regras.ordenar_setores(regras.resumo(itens, ["setor"]))
    pessoas = itens.groupby("setor")["responsavel"].agg(
        lambda s: ", ".join(sorted({texto(v) for v in s if texto(v)}, key=str.casefold)))
    r.insert(1, "responsavel", r["setor"].map(pessoas))
    total = regras.resumo(itens.assign(_todos="Total"), ["_todos"]).rename(columns={"_todos": "setor"})
    r = pd.concat([r, total.assign(responsavel="")], ignore_index=True)
    r["pct"] = r["pct"].round(0)
    return r[list(ROTULOS_ANDAMENTO)]


def lista_evidencias_excel(itens: pd.DataFrame, ev: pd.DataFrame) -> pd.DataFrame:
    ev = ev[ev["item_id"].isin(itens["id"])] if not ev.empty else ev
    if ev.empty:
        return pd.DataFrame(columns=list(ROTULOS_EVIDENCIA))
    por_id = itens.set_index("id")
    return pd.DataFrame({
        "enviado_em": ev["enviado_em"],
        "item": ev["item_id"].map(por_id["item"]).astype(int),
        "setor": ev["item_id"].map(por_id["setor"]),
        "status_anterior": ev["status_anterior"],
        "status_novo": ev["status_novo"],
        "quem": [texto(n) or e for n, e in zip(ev["enviado_por_nome"], ev["enviado_por"])],
        "arquivos": [" | ".join(n or Path(c).name for c, n in zip_longest(cs, ns) if c)
                     for cs, ns in zip(ev["arquivos"], ev["nomes_arquivos"])],
    }).sort_values(["item", "enviado_em"]).reset_index(drop=True)


def planilha_ata(cliente: str, itens: pd.DataFrame, ev: pd.DataFrame) -> bytes:
    """A ATA em .xlsx, com 3 abas: Andamento (por setor), Itens e Evidências.
    `itens` já filtrado pelo acesso (visiveis). Sem Streamlit, para testar."""
    contagem = ev.groupby("item_id").size() if not ev.empty else pd.Series(dtype=int)
    linhas = itens.sort_values("item")
    linhas = linhas.assign(cliente=cliente, evidencias=linhas["id"].map(contagem).fillna(0).astype(int))
    return planilha_abas([
        ("Andamento", andamento(itens), ROTULOS_ANDAMENTO),
        ("Itens", para_excel(linhas), ROTULOS_EXCEL),
        ("Evidências", lista_evidencias_excel(itens, ev), ROTULOS_EVIDENCIA),
    ])


def baixar_ata(imp: dict, itens: pd.DataFrame, key: str) -> None:
    """Botão Baixar a ATA (Excel) da implantação, com as linhas que a pessoa pode ver."""
    linhas = visiveis(itens[itens["implantacao_id"] == imp["id"]])
    if linhas.empty:
        return
    nome = "".join(c if c.isalnum() else "_" for c in imp["cliente"])
    arquivo = f"ATA_{int(imp['id'])}_{nome}_{regras.hoje():%d-%m-%Y}.xlsx"
    st.download_button("Baixar a ATA (Excel)", planilha_ata(imp["cliente"], linhas, dados.evidencias()),
                       file_name=arquivo, mime=XLSX, key=key)
    setores = sorted(set(linhas["setor"]), key=regras.SETORES_ATA.index)
    alcance = ("todos os setores" if set(setores) >= set(itens.loc[itens["implantacao_id"] == imp["id"], "setor"])
               else "só " + ", ".join(setores) + " (o que o seu acesso vê)")
    st.caption(f"Abas Andamento (por setor), Itens e Evidências · {len(linhas)} linhas, {alcance}.")
