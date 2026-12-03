"""Acesso ao Supabase. Toda leitura e gravação do app passa por aqui.

As páginas chamam banco.listar / banco.inserir / ... (e não importam as
funções soltas), para que tudo que toca o banco fique num lugar só.

A conexão usa o ConectionSupaBase do repositório Modulos, como os outros
apps da equipe. Cópia do banco.py do rh-treinamentos, com as tabelas deste
painel, inserir_um() (devolve a linha criada, com o id) e atualizar_filtro().
"""

import os
import sys
from datetime import date, datetime, time
from pathlib import Path

import pandas as pd
import streamlit as st

# SQL na pasta supabase/ (aplicado em 03/12/2026)
IMPLANTACAO = "implantacao_cliente"      # uma linha por cliente (cabeçalho da ATA)
ITEM = "ata_implantacao_cliente"         # os itens da ATA; colunas em MAIÚSCULAS (dados.py traduz)
USUARIO = "trein_usuario"                # a mesma do Treinamentos: e-mail × área × controle
EVIDENCIA = "ata_implantacao_evidencia"  # uma linha por troca de status, com os arquivos (MinIO)

# O PostgREST devolve no máximo 1000 linhas por requisição; acima disso a
# lista vinha cortada sem aviso. listar() pagina até acabar.
TAMANHO_PAGINA = 1000


def secret(*nomes):
    """Primeiro secret existente entre os nomes aceitos."""
    for nome in nomes:
        try:
            if nome in st.secrets:
                return st.secrets[nome]
        except Exception:  # sem secrets.toml
            pass
    return None


def credenciais():
    """(url, key) — mesmos nomes aceitos pelo Painel de Sustentabilidade."""
    url = secret("SUPABASE_URL", "supabase_url") or os.getenv("SUPABASE_URL")
    key = secret(
        "SUPABASE_KEY", "SUPABASE_ANON_KEY", "SUPABASE_SERVICE_KEY",
        "SUPABASE_SERVICE_ROLE_KEY", "supabase_key",
    ) or os.getenv("SUPABASE_KEY")
    return url, key


# ------------------------------------------------
# REPOSITÓRIO MODULOS (ConectionSupaBase)
# ------------------------------------------------
# Pacote compartilhado dos formulários, instalado pelo requirements.txt:
#   git+https://github.com/TDV-BI-FORMULARIOS/modulos.git@main
# Containers que já rodavam a versão antiga guardam o clone do
# DellaVolpe69/Modulos numa pasta "Modulos" ao lado do app. Ela fica na
# frente do pacote instalado e quebra o import. Se existir, é o clone
# antigo: apaga antes do import.
_modulos_antigo = Path(__file__).parent / "Modulos"
if _modulos_antigo.is_dir():
    import importlib
    import shutil
    shutil.rmtree(_modulos_antigo, ignore_errors=True)
    for _m in [m for m in sys.modules if m == "Modulos" or m.startswith("Modulos.")]:
        del sys.modules[_m]
    importlib.invalidate_caches()

# ConectionSupaBase lê SUPABASE_URL / SUPABASE_KEY de os.getenv() no nível
# do módulo, ou seja, NO MOMENTO DO IMPORT — e st.secrets não popula o
# ambiente. Por isso os secrets são publicados no ambiente ANTES do import.
_url, _key = credenciais()
if _url:
    os.environ["SUPABASE_URL"] = str(_url)
if _key:
    os.environ["SUPABASE_KEY"] = str(_key)

from Modulos import ConectionSupaBase  # noqa: E402


@st.cache_resource(show_spinner=False)
def conectar():
    """Um cliente por processo — conectar a cada rerun é desperdício."""
    return ConectionSupaBase.conexao()


def json_seguro(dados: dict) -> dict:
    """date/NaN/numpy não serializam em JSON; vazio vai como null, nunca 0."""
    saida = {}
    for chave, valor in dados.items():
        if valor is None or (not isinstance(valor, (str, list, dict)) and pd.isna(valor)):
            saida[chave] = None
        elif isinstance(valor, pd.Timestamp):
            saida[chave] = valor.date().isoformat()
        elif isinstance(valor, (datetime, date, time)):
            saida[chave] = valor.isoformat()
        elif hasattr(valor, "item"):  # escalares numpy/pandas
            saida[chave] = valor.item()
        else:
            saida[chave] = valor
    return saida


@st.cache_data(ttl=300, show_spinner=False)
def listar(tabela: str) -> pd.DataFrame:
    """Todas as linhas da tabela, mais recentes primeiro."""
    cliente = conectar()
    linhas, inicio = [], 0
    while True:
        resposta = (
            cliente.table(tabela)
            .select("*")
            .order("id", desc=True)
            .range(inicio, inicio + TAMANHO_PAGINA - 1)
            .execute()
        )
        lote = resposta.data or []
        linhas.extend(lote)
        if len(lote) < TAMANHO_PAGINA:
            break
        inicio += TAMANHO_PAGINA
    return pd.DataFrame(linhas)


def inserir(tabela: str, linhas: list) -> tuple:
    """Insere todas as linhas num único comando: ou grava tudo, ou nada."""
    try:
        conectar().table(tabela).insert([json_seguro(l) for l in linhas]).execute()
    except Exception as erro:
        return False, f"Não gravou: {erro}"
    listar.clear()
    return True, f"{len(linhas)} registro(s) gravado(s)."


def inserir_um(tabela: str, linha: dict) -> tuple:
    """Insere uma linha e devolve (ok, mensagem, linha gravada com o id)."""
    try:
        resposta = conectar().table(tabela).insert(json_seguro(linha)).execute()
    except Exception as erro:
        return False, f"Não gravou: {erro}", None
    listar.clear()
    criada = (resposta.data or [None])[0]
    if not criada:
        return False, "Não gravou: o banco não devolveu a linha criada.", None
    return True, "Registro gravado.", criada


def atualizar(tabela: str, id_registro, dados: dict) -> tuple:
    try:
        resposta = (
            conectar().table(tabela).update(json_seguro(dados)).eq("id", int(id_registro)).execute()
        )
    except Exception as erro:
        return False, f"Não alterou: {erro}"
    listar.clear()
    if not resposta.data:
        return False, f"Nenhuma linha alterada (registro #{id_registro} não encontrado)."
    return True, f"Registro #{id_registro} alterado."


def atualizar_filtro(tabela: str, filtros: dict, dados: dict) -> tuple:
    """Altera todas as linhas com coluna = valor em todos os filtros (ex.: implantação + setor)."""
    try:
        consulta = conectar().table(tabela).update(json_seguro(dados))
        for coluna, valor in filtros.items():
            consulta = consulta.eq(coluna, valor)
        resposta = consulta.execute()
    except Exception as erro:
        return False, f"Não alterou: {erro}"
    listar.clear()
    return True, f"{len(resposta.data or [])} registro(s) alterado(s)."


def excluir(tabela: str, id_registro) -> tuple:
    try:
        resposta = conectar().table(tabela).delete().eq("id", int(id_registro)).execute()
    except Exception as erro:
        return False, f"Não excluiu: {erro}"
    listar.clear()
    if not resposta.data:
        return False, f"Nada excluído (registro #{id_registro} não encontrado)."
    return True, f"Registro #{id_registro} excluído."
