"""Usuários — o Admin do setor cadastra, edita e retira a equipe (trein_usuario).

Cópia da tela do Treinamentos, com a lista FECHADA de setores da ATA
(regras.SETORES): aqui não se cria área nova. O nome cadastrado é o que
aparece como opção de RESPONSÁVEL nos itens.

A tabela é a mesma do Treinamentos: quem entra num setor aqui também passa a
entrar lá, com essa área. Ninguém altera nem retira o próprio acesso, para o
setor não ficar sem Admin por engano. Vale a partir do próximo login.
"""

import re

import pandas as pd
import streamlit as st

import acesso
import banco
from comum import garantir_colunas, guardar_msg, mostrar_erros, render_msg, texto
from estilo import bloco_usuario_lateral, cabecalho_tela, linha_cartoes, titulo_secao

DOMINIO = "@dellavolpe.com.br"
COLUNAS = ["id", "email", "nome", "area", "controle", "criado_em", "criado_por"]
MSG = "us_msg"


def tela(usuario: dict) -> None:
    cabecalho_tela("👥 USUÁRIOS",
                   "Quem preenche a ATA em cada setor. A pessoa entra com a conta Microsoft da empresa.",
                   "usuarios")
    bloco_usuario_lateral(usuario)
    render_msg(MSG)
    setores = acesso.admin_de()
    if not setores:
        st.warning("Só o Admin do setor usa esta tela.")
        return

    c1, _ = st.columns([1.5, 3])
    setor = c1.selectbox("SETOR", setores, key="us_setor", disabled=len(setores) == 1)
    equipe = carregar()
    equipe = equipe[equipe["area"] == setor].sort_values("nome", key=lambda s: s.fillna("").str.casefold())

    admins = int((equipe["controle"] == acesso.ADMIN).sum())
    linha_cartoes([
        ("Pessoas no setor", f"{len(equipe)}", "neutro" if len(equipe) else "laranja",
         setor if len(equipe) else "ninguém para ser responsável"),
        ("Admins", f"{admins}", "verde" if admins else "laranja",
         "cadastram a equipe" if admins else "o setor ainda não tem Admin"),
        ("Usuários", f"{len(equipe) - admins}", "neutro", "preenchem as linhas do setor"),
    ])
    adicionar(setor, equipe, usuario)
    lista_equipe(setor, equipe, usuario)


def carregar() -> pd.DataFrame:
    try:
        df = banco.listar(banco.USUARIO)
    except Exception as erro:
        st.error(f"Não foi possível ler {banco.USUARIO}: {erro}")
        df = pd.DataFrame()
    return garantir_colunas(df, COLUNAS) if not df.empty else pd.DataFrame(columns=COLUNAS)


def email_digitado(valor) -> str:
    """'Fulano.Silva' -> 'fulano.silva@dellavolpe.com.br': o domínio entra sozinho."""
    email = (texto(valor) or "").lower().replace(" ", "")
    return f"{email}{DOMINIO}" if email and "@" not in email else email


def pode_mexer(setor: str) -> bool:
    """Confere de novo na hora de gravar: Admin só mexe no setor em que é Admin (o geral, em qualquer um)."""
    if setor in acesso.admin_de():
        return True
    st.error("Você não é Admin deste setor.")
    return False


def adicionar(setor: str, equipe: pd.DataFrame, usuario: dict) -> None:
    v = st.session_state.setdefault("us_v", 0)  # avança a cada inclusão: limpa os campos
    titulo_secao("➕ Adicionar pessoa",
                 f"Ela passa a preencher as linhas de {setor} e a aparecer como opção de responsável.")
    c1, c2, c3 = st.columns([2, 2, 1])
    with c1:
        nome = st.text_input("NOME", key=f"us_nome_{v}",
                             help="Como vai aparecer no RESPONSÁVEL dos itens.")
    with c2:
        email = st.text_input("E-MAIL", key=f"us_email_{v}", placeholder=f"nome.sobrenome{DOMINIO}",
                              help=f"Pode digitar só o começo: o {DOMINIO} entra sozinho.")
    with c3:
        controle = st.selectbox("CONTROLE", acesso.CONTROLES, key=f"us_controle_{v}",
                                help="Usuario: preenche a ATA. Admin: também cadastra a equipe do setor.")
    if not st.button("➕ Adicionar à equipe", type="primary", key=f"us_add_{v}"):
        return

    email = email_digitado(email)
    erros = []
    if not texto(nome):
        erros.append("Informe o nome.")
    elif texto(nome).casefold() in set(equipe["nome"].fillna("").map(lambda n: (texto(n) or "").casefold())):
        erros.append(f"Já existe alguém chamado {texto(nome)} em {setor}: use o nome completo para não "
                     "confundir o responsável.")
    if not email:
        erros.append("Informe o e-mail.")
    elif not re.fullmatch(r"[a-z0-9._%+-]+" + re.escape(DOMINIO), email):
        erros.append(f"O e-mail precisa ser da empresa ({DOMINIO}).")
    elif email in set(equipe["email"].fillna("").str.strip().str.lower()):
        erros.append(f"{email} já está em {setor}.")
    if erros:
        mostrar_erros(erros, "Corrija antes de adicionar:")
        return
    if not pode_mexer(setor):
        return
    ok, msg = banco.inserir(banco.USUARIO, [{
        "email": email, "nome": texto(nome), "area": setor, "controle": controle, "criado_por": usuario["email"],
    }])
    if not ok:
        st.error(msg)  # os campos continuam preenchidos para tentar de novo
        return
    guardar_msg(MSG, "success", f"{texto(nome)} entrou em {setor} como {controle}. "
                                "O acesso vale a partir do próximo login dela.")
    st.session_state["us_v"] += 1
    st.rerun()


def data_local(criado_em) -> str:
    try:
        return pd.to_datetime(criado_em, utc=True).tz_convert("America/Sao_Paulo").strftime("%d/%m/%Y")
    except Exception:
        return ""


def lista_equipe(setor: str, equipe: pd.DataFrame, usuario: dict) -> None:
    titulo_secao(f"Equipe de {setor}", "Selecione uma pessoa na tabela para mudar o controle ou retirá-la do setor.")
    if equipe.empty:
        st.info("Ninguém cadastrado neste setor ainda.")
        return
    tabela = equipe[["nome", "email", "controle", "criado_em", "criado_por"]].copy()
    tabela["criado_em"] = tabela["criado_em"].map(data_local)
    tabela = tabela.fillna("")
    versao = st.session_state.setdefault("us_tabela_v", 0)
    evento = st.dataframe(
        tabela, key=f"us_tabela_{setor}_{versao}", on_select="rerun", selection_mode="single-row",
        hide_index=True, width="stretch",
        column_config={"nome": "NOME", "email": "E-MAIL", "controle": "CONTROLE",
                       "criado_em": "CADASTRADO EM", "criado_por": "CADASTRADO POR"},
    )
    linhas = evento.selection.rows
    if linhas:
        st.divider()
        editar(equipe.iloc[linhas[0]], usuario)


def editar(reg: pd.Series, usuario: dict) -> None:
    rid = int(reg["id"])
    k = f"us_ed_{rid}_{st.session_state['us_tabela_v']}"
    titulo_secao(f"Editar: {texto(reg['nome']) or reg['email']}", f"{reg['email']} · {reg['area']}")
    if str(reg["email"]).strip().lower() == usuario["email"].strip().lower():
        st.info("Este é você. Para o setor não ficar sem Admin por engano, quem altera ou retira o seu "
                "acesso é outro Admin do setor ou o admin geral.")
        return

    c1, c2, _ = st.columns([2, 1, 2])
    with c1:
        nome = st.text_input("NOME", value=texto(reg["nome"]) or "", key=f"{k}_nome",
                             help="Trocar o nome não muda os itens que já estão com o nome antigo.")
    with c2:
        atual = reg["controle"] if reg["controle"] in acesso.CONTROLES else acesso.USUARIO
        controle = st.selectbox("CONTROLE", acesso.CONTROLES, index=acesso.CONTROLES.index(atual),
                                key=f"{k}_controle")
    confirmar = st.checkbox("Quero retirar esta pessoa do setor", key=f"{k}_confirma")
    b1, b2, _ = st.columns([1.4, 1.4, 3.5])
    salvar = b1.button("💾 Salvar alterações", type="primary", key=f"{k}_salvar")
    retirar = b2.button("🗑️ Retirar do setor", key=f"{k}_retirar", disabled=not confirmar)

    if salvar:
        if not texto(nome):
            mostrar_erros(["Informe o nome."])
            return
        if pode_mexer(reg["area"]):
            concluir(banco.atualizar(banco.USUARIO, rid, {"nome": texto(nome), "controle": controle}),
                     f"{texto(nome)} agora é {controle} em {reg['area']}.")
    if retirar and pode_mexer(reg["area"]):
        concluir(banco.excluir(banco.USUARIO, rid),
                 f"{texto(reg['nome']) or reg['email']} saiu de {reg['area']}. Os itens em que é responsável "
                 "continuam com o nome dela até alguém trocar.")


def concluir(resultado: tuple, mensagem: str) -> None:
    ok, msg = resultado
    if not ok:
        st.error(msg)
        return
    guardar_msg(MSG, "success", mensagem)
    st.session_state["us_tabela_v"] += 1  # limpa a seleção da tabela
    st.rerun()
