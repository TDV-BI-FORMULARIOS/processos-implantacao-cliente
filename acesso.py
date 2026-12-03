"""Controle de acesso por SETOR — quem vê e preenche o quê.

  ADMINS_GERAIS (lista abaixo) ... tudo, e cadastra gente em qualquer setor
  trein_usuario .................. a MESMA tabela do Treinamentos: 1 linha por
                                   e-mail × área, com controle Usuario/Admin

Só contam as áreas que são setor da ATA (regras.SETORES). Quem só tem área do
Treinamentos (Qualidade, Infraestrutura...) não entra no painel.

  Planejamento - Processos ... vê tudo, cria implantação, monta a ATA, muda a
                               etapa e preenche qualquer item (inclusive os do
                               Cliente)
  outro setor ................ preenche só as linhas do seu setor; vê o
                               Acompanhamento
  controle = Admin ........... também cadastra a equipe do setor (Usuários)

Efeito no Treinamentos (a tabela é a mesma): quem for cadastrado aqui num setor
da ATA passa a entrar também lá, com essa área.

ATENÇÃO — este filtro é da APLICAÇÃO. O Supabase não sabe quem está logado
(o app usa a chave de serviço): quem tiver a URL e a chave lê tudo por fora.
"""

import pandas as pd
import streamlit as st

import banco
import regras
from comum import texto

# Veem e mexem em tudo, e cadastram gente em qualquer setor.
ADMINS_GERAIS = {
    "anderson.junior@dellavolpe.com.br",
}
ADMIN, USUARIO = "Admin", "Usuario"
CONTROLES = [USUARIO, ADMIN]
SEM_ACESSO = {"geral": False, "setores": [], "admin_de": []}


def usuarios() -> pd.DataFrame:
    """trein_usuario com e-mail e área limpos (só as linhas de setor da ATA)."""
    try:
        df = banco.listar(banco.USUARIO)
    except Exception as erro:
        st.error(f"Não foi possível ler {banco.USUARIO}: {erro}")
        return pd.DataFrame(columns=["id", "email", "nome", "area", "controle"])
    if df.empty:
        return pd.DataFrame(columns=["id", "email", "nome", "area", "controle"])
    df = df.copy()
    df["email"] = df["email"].map(lambda v: (texto(v) or "").lower())
    df["area"] = df["area"].map(lambda v: texto(v) or "")
    df["nome"] = df["nome"].map(lambda v: texto(v) or "")
    return df[df["area"].isin(regras.SETORES)]


def ordenar(setores) -> list:
    ordem = {s: i for i, s in enumerate(regras.SETORES_ATA)}
    return sorted(set(setores), key=lambda s: ordem.get(s, len(ordem)))


def carregar_perfil(email: str) -> dict:
    """{'geral', 'setores', 'admin_de'}. Calculado uma vez no login e guardado na sessão."""
    email = email.strip().lower()
    if email in {e.lower() for e in ADMINS_GERAIS}:
        return {"geral": True, "setores": [], "admin_de": []}
    df = usuarios()
    minhas = df[df["email"] == email]
    if minhas.empty:
        return dict(SEM_ACESSO)
    return {
        "geral": False,
        "setores": ordenar(minhas["area"]),
        "admin_de": ordenar(minhas.loc[minhas["controle"] == ADMIN, "area"]),
    }


def perfil() -> dict:
    return st.session_state.get("perfil", dict(SEM_ACESSO))


def e_geral() -> bool:
    return perfil()["geral"]


def e_processos() -> bool:
    """Admin geral ou alguém de Planejamento - Processos."""
    return e_geral() or regras.PROCESSOS in perfil()["setores"]


def setores_que_edita() -> list:
    """Setores cujas linhas a pessoa preenche. Processos e admin: todos, inclusive o Cliente."""
    return list(regras.SETORES_ATA) if e_processos() else list(perfil()["setores"])


def pode_editar(setor: str) -> bool:
    return setor in setores_que_edita()


def admin_de() -> list:
    """Setores em que a pessoa cadastra a equipe (tela Usuários)."""
    return list(regras.SETORES) if e_geral() else list(perfil()["admin_de"])


def tem_acesso() -> bool:
    return e_geral() or bool(perfil()["setores"])


def e_admin() -> bool:
    return bool(admin_de())


def descricao() -> str:
    if e_geral():
        return "tudo (admin geral)"
    if e_processos():
        return "todas as implantações (Processos)"
    return ", ".join(perfil()["setores"]) or "nenhum setor"


def pessoas_da_area(setor: str) -> list:
    """Nomes cadastrados no setor, em ordem alfabética: viram as opções de responsável."""
    df = usuarios()
    nomes = df.loc[df["area"] == setor, "nome"]
    return sorted({n for n in nomes if n}, key=str.casefold)


def email_de(nome: str, setor: str):
    df = usuarios()
    achou = df[(df["area"] == setor) & (df["nome"] == nome)]
    return None if achou.empty else achou.iloc[0]["email"]
