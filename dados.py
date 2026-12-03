"""Leitura das tabelas do painel já no formato das telas, e o caminho de volta.

A ata_implantacao_cliente tem colunas em MAIÚSCULAS e com espaço ("DATA
TERMINO"); elas ficaram assim para não quebrar quem já lê a tabela. Aqui elas
viram minúsculas na leitura e voltam ao nome do banco na gravação: o resto do
app não precisa saber disso.
"""

import pandas as pd

import banco
import regras
from comum import garantir_colunas, texto

# coluna no banco -> coluna nas telas
ITEM_BANCO = {
    "id": "id", "implantacao_id": "implantacao_id", "CLIENTE": "cliente", "ITEM": "item",
    "SETOR": "setor", "ASSUNTO": "assunto", "ACAO": "acao", "RESPONSAVEL": "responsavel",
    "DATA TRATATIVA": "data_tratativa", "DATA TERMINO": "data_termino",
    "DATA CONCLUSAO": "data_conclusao", "STATUS": "status", "OBSERVACAO": "observacao",
}
PARA_BANCO = {tela: banco_ for banco_, tela in ITEM_BANCO.items()}
COLUNAS_ITEM = list(ITEM_BANCO.values())

COLUNAS_IMPLANTACAO = [
    "id", "cliente", "razao_social", "cnpj", "tipo_cliente", "data_inicio", "prazo_ata", "etapa",
    "etapa_desde", "modelo_versao", "ticket_movidesk", "contato_cliente", "observacao",
    "criado_em", "criado_por", "atualizado_em", "atualizado_por",
]
DATAS_IMPLANTACAO = ["data_inicio", "prazo_ata", "etapa_desde"]


def para_banco(dados: dict) -> dict:
    """Chaves das telas -> colunas da ata_implantacao_cliente."""
    return {PARA_BANCO.get(chave, chave): valor for chave, valor in dados.items()}


def implantacoes() -> pd.DataFrame:
    """Todas as implantações, em ordem de cliente."""
    df = banco.listar(banco.IMPLANTACAO)
    df = garantir_colunas(df, COLUNAS_IMPLANTACAO) if not df.empty else pd.DataFrame(columns=COLUNAS_IMPLANTACAO)
    df = df[COLUNAS_IMPLANTACAO].copy()
    for coluna in DATAS_IMPLANTACAO:
        df[coluna] = pd.to_datetime(df[coluna], errors="coerce")
    if not df.empty:
        df["id"] = df["id"].astype(int)
    return df.sort_values("cliente", key=lambda s: s.map(lambda v: (texto(v) or "").casefold())).reset_index(drop=True)


def itens(implantacoes_df: pd.DataFrame | None = None) -> pd.DataFrame:
    """Todos os itens ligados a uma implantação, com prazo, situação e dias de atraso.

    Linha sem implantacao_id (solta, de antes do painel) não entra: não tem
    cliente cadastrado nem prazo da ATA.
    """
    impl = implantacoes() if implantacoes_df is None else implantacoes_df
    bruto = banco.listar(banco.ITEM)
    if bruto.empty:
        df = pd.DataFrame(columns=COLUNAS_ITEM)
    else:
        df = garantir_colunas(bruto.rename(columns=ITEM_BANCO), COLUNAS_ITEM)[COLUNAS_ITEM].copy()
    df = df[df["implantacao_id"].notna()].copy()
    for coluna in regras.DATAS_ITEM:
        df[coluna] = pd.to_datetime(df[coluna], errors="coerce")
    if not df.empty:
        df["id"] = df["id"].astype(int)
        df["implantacao_id"] = df["implantacao_id"].astype(int)
        df["item"] = df["item"].astype(int)
    df = df.sort_values(["implantacao_id", "item"]).reset_index(drop=True)
    if not df.empty and not impl.empty:  # o nome que vale é o da implantação
        df["cliente"] = df["implantacao_id"].map(impl.set_index("id")["cliente"]).fillna(df["cliente"])
    return regras.enriquecer(df, impl)


COLUNAS_EVIDENCIA = ["id", "item_id", "implantacao_id", "bucket", "status_anterior", "status_novo", "arquivos",
                     "nomes_arquivos", "enviado_em", "enviado_por", "enviado_por_nome"]


def evidencias() -> pd.DataFrame:
    """As trocas de status com evidência, mais recentes primeiro. enviado_em já em horário de Brasília."""
    df = banco.listar(banco.EVIDENCIA)
    df = garantir_colunas(df, COLUNAS_EVIDENCIA) if not df.empty else pd.DataFrame(columns=COLUNAS_EVIDENCIA)
    df = df[COLUNAS_EVIDENCIA].copy()
    if df.empty:
        return df
    df["id"] = df["id"].astype(int)
    df["item_id"] = df["item_id"].astype(int)
    df["implantacao_id"] = df["implantacao_id"].astype(int)
    df["enviado_em"] = (pd.to_datetime(df["enviado_em"], utc=True, errors="coerce")
                        .dt.tz_convert("America/Sao_Paulo").dt.tz_localize(None))
    for coluna in ("arquivos", "nomes_arquivos"):
        df[coluna] = df[coluna].map(lambda v: list(v) if isinstance(v, (list, tuple)) else [])
    return df.sort_values("enviado_em", ascending=False).reset_index(drop=True)


def implantacao(implantacao_id: int) -> dict | None:
    df = implantacoes()
    linha = df[df["id"] == int(implantacao_id)]
    return None if linha.empty else linha.iloc[0].to_dict()
