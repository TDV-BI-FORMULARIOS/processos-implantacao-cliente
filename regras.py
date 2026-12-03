"""Regras do painel da ATA — sem Streamlit, para dar para testar sozinhas.

Prazo e situação de cada item, percentuais, montagem da ATA a partir do modelo
e o que mudou numa tabela editada. As páginas só mostram e gravam.

Nomes de coluna aqui são os das telas (minúsculas). O dados.py traduz para as
colunas da ata_implantacao_cliente, que continuam em MAIÚSCULAS no banco.
"""

import re
from datetime import date, datetime
from pathlib import Path

import pandas as pd

PASTA_MODELO = Path(__file__).resolve().parent / "modelo"
MODELO_VERSAO = "2026-2027"

# ---------------------------------------------------------------------
# Setores: o nome é o mesmo da area na trein_usuario. Ordem das telas.
# ---------------------------------------------------------------------
PROCESSOS = "Planejamento - Processos"
SETORES = [
    PROCESSOS, "Comercial", "Pricing", "Faturamento", "Jurídico - Cadastro",
    "Planejamento - Custos", "Operacional - CRC", "Operacional - GGO", "Operacional - SLA",
    "RH", "Segurança do Trabalho", "T.I",
]
CLIENTE = "Cliente"  # não é área de ninguém: quem preenche é Processos
SETORES_ATA = SETORES + [CLIENTE]
SIGLAS = {
    PROCESSOS: "Proc.", "Comercial": "Com.", "Pricing": "Pric.", "Faturamento": "Fat.",
    "Jurídico - Cadastro": "Jur.", "Planejamento - Custos": "Custos", "Operacional - CRC": "CRC",
    "Operacional - GGO": "GGO", "Operacional - SLA": "SLA", "RH": "RH",
    "Segurança do Trabalho": "Seg.T", "T.I": "T.I", CLIENTE: "Cliente",
}

# ---------------------------------------------------------------------
# Etapas da implantação (mesma lista do check do 01_implantacao_cliente.sql)
# ---------------------------------------------------------------------
ETAPAS = ["Abertura", "Preenchimento da ATA", "Kick-offs", "Documentação", "Treinamento",
          "Comunicado", "Em operação"]
ABERTURA, PREENCHIMENTO, EM_OPERACAO = ETAPAS[0], ETAPAS[1], ETAPAS[-1]
CANCELADA = "Cancelada"
ENCERRADAS = {EM_OPERACAO, CANCELADA}

# ---------------------------------------------------------------------
# Status do item (mesma lista do check do 02_ata_implantacao_cliente.sql)
# ---------------------------------------------------------------------
NAO_INICIADO, EM_ANDAMENTO, CONCLUIDO, NAO_SE_APLICA = (
    "Não iniciado", "Em Andamento", "Concluído", "Não se aplica")
STATUS = [NAO_INICIADO, EM_ANDAMENTO, CONCLUIDO, NAO_SE_APLICA]
ABERTOS = {NAO_INICIADO, EM_ANDAMENTO}
FECHADOS = {CONCLUIDO, NAO_SE_APLICA}
ATRASADO = "Atrasado"  # calculado, nunca gravado

# Trocar o status para um destes pede evidência (arquivo). Hoje: todos.
EXIGE_EVIDENCIA = set(STATUS)

EDITAVEIS = ["responsavel", "data_tratativa", "data_termino", "data_conclusao", "status", "observacao"]
DATAS_ITEM = ["data_tratativa", "data_termino", "data_conclusao"]


def hoje() -> pd.Timestamp:
    """Hoje em Brasília, à meia-noite. O servidor roda em UTC: às 22h daqui já seria amanhã."""
    return pd.Timestamp.now(tz="America/Sao_Paulo").tz_localize(None).normalize()


# ---------------------------------------------------------------------
# Valores
# ---------------------------------------------------------------------

def vazio(valor) -> bool:
    if valor is None:
        return True
    if isinstance(valor, str):
        return not valor.strip()
    try:
        return bool(pd.isna(valor))
    except (TypeError, ValueError):
        return False


def normalizar(valor):
    """Forma única para comparar e gravar: vazio = None, data = date, texto sem espaço sobrando."""
    if vazio(valor):
        return None
    if isinstance(valor, (pd.Timestamp, datetime)):
        return valor.date()
    if isinstance(valor, date):
        return valor
    if isinstance(valor, str):
        return re.sub(r"\s+", " ", valor).strip()
    if hasattr(valor, "item"):  # escalares numpy
        return valor.item()
    return valor


def so_digitos(valor) -> str:
    return re.sub(r"\D", "", "" if vazio(valor) else str(valor))


def cnpj_valido(cnpj: str) -> bool:
    if not re.fullmatch(r"\d{14}", cnpj or "") or cnpj == cnpj[0] * 14:
        return False
    for tamanho in (12, 13):
        pesos = list(range(tamanho - 7, 1, -1)) + list(range(9, 1, -1))
        soma = sum(int(d) * p for d, p in zip(cnpj[:tamanho], pesos))
        digito = 0 if soma % 11 < 2 else 11 - soma % 11
        if digito != int(cnpj[tamanho]):
            return False
    return True


def fmt_cnpj(cnpj) -> str:
    d = so_digitos(cnpj)
    return f"{d[:2]}.{d[2:5]}.{d[5:8]}/{d[8:12]}-{d[12:]}" if len(d) == 14 else d


# ---------------------------------------------------------------------
# Modelo (CSV no repositório)
# ---------------------------------------------------------------------

def arquivo_modelo(versao: str = MODELO_VERSAO) -> Path:
    return PASTA_MODELO / f"ata_modelo_{versao.replace('-', '_')}.csv"


def problemas_modelo(modelo: pd.DataFrame) -> list:
    erros = []
    fora = sorted(set(modelo["setor"]) - set(SETORES_ATA))
    if fora:
        erros.append(f"setor fora da lista do app: {', '.join(fora)}")
    repetidos = sorted(set(modelo.loc[modelo["item"].duplicated(), "item"]))
    if repetidos:
        erros.append(f"item repetido: {repetidos}")
    return erros


def carregar_modelo(versao: str = MODELO_VERSAO) -> pd.DataFrame:
    """Os itens do modelo (item, setor, assunto, acao, responsavel_padrao), em ordem de item.

    Para com erro se algum setor do CSV não estiver em SETORES_ATA: item com
    setor desconhecido não apareceria para ninguém.
    """
    modelo = pd.read_csv(arquivo_modelo(versao), sep=";", encoding="utf-8-sig", dtype=str,
                         keep_default_na=False)
    modelo["item"] = modelo["item"].astype(int)
    erros = problemas_modelo(modelo)
    if erros:
        raise ValueError(f"Modelo {versao} com problema: " + "; ".join(erros))
    return modelo.sort_values("item").reset_index(drop=True)


def itens_por_setor(modelo: pd.DataFrame) -> dict:
    return modelo.groupby("setor").size().to_dict()


def itens_para_montar(implantacao: dict, modelo: pd.DataFrame, responsaveis: dict,
                      existentes=()) -> list:
    """Linhas a inserir na ATA do cliente: os itens do modelo que ela ainda não tem.

    Montar de novo não duplica (e o índice único do banco também barra).
    `responsaveis` = {setor: nome}; o do Cliente é o contato no cliente.
    """
    ja = {int(i) for i in existentes}
    return [
        {
            "implantacao_id": int(implantacao["id"]),
            "cliente": implantacao["cliente"],
            "item": int(m["item"]),
            "setor": m["setor"],
            "assunto": normalizar(m["assunto"]),
            "acao": normalizar(m["acao"]),
            "responsavel": normalizar(responsaveis.get(m["setor"])),
            "status": NAO_INICIADO,
        }
        for m in modelo.to_dict("records")
        if int(m["item"]) not in ja
    ]


def responsaveis_atuais(itens: pd.DataFrame) -> dict:
    """{setor: responsável mais frequente} nos itens de uma implantação."""
    if itens.empty:
        return {}
    com_nome = itens[itens["responsavel"].map(lambda v: not vazio(v))]
    return {setor: grupo["responsavel"].mode().iloc[0] for setor, grupo in com_nome.groupby("setor")}


# ---------------------------------------------------------------------
# Prazo, situação e resumos
# ---------------------------------------------------------------------

def enriquecer(itens: pd.DataFrame, implantacoes: pd.DataFrame, dia: pd.Timestamp | None = None) -> pd.DataFrame:
    """Acrescenta prazo, situacao e dias_atraso.

    prazo = DATA TERMINO; sem ela, o prazo da ATA da implantação (RN-08).
    situacao = Atrasado quando o prazo passou e o item não está Concluído nem
    Não se aplica; senão, o próprio status.
    """
    dia = hoje() if dia is None else dia
    if itens.empty:
        return itens.assign(prazo=pd.Series(dtype="datetime64[ns]"), situacao=pd.Series(dtype=object),
                            dias_atraso=pd.Series(dtype=int))
    prazo_ata = itens["implantacao_id"].map(implantacoes.set_index("id")["prazo_ata"]) \
        if not implantacoes.empty else pd.Series(pd.NaT, index=itens.index)
    prazo = itens["data_termino"].fillna(pd.to_datetime(prazo_ata))
    atrasado = itens["status"].isin(ABERTOS) & prazo.notna() & (prazo < dia)
    situacao = itens["status"].where(~atrasado, ATRASADO)
    dias = (dia - prazo).dt.days.where(atrasado, 0).fillna(0).astype(int)
    return itens.assign(prazo=prazo, situacao=situacao, dias_atraso=dias)


COLUNAS_RESUMO = ["total", "itens", "concluidos", "atrasados", "nao_se_aplica", "abertos", "pct", "terminou"]


def resumo(itens: pd.DataFrame, por: list) -> pd.DataFrame:
    """Contagens por grupo. itens = sem os Não se aplica; pct = concluídos ÷ itens (vazio se 0 itens).

    terminou = todas as linhas Concluído ou Não se aplica.
    """
    if itens.empty:
        return pd.DataFrame(columns=por + COLUNAS_RESUMO)
    g = itens.assign(
        _valido=itens["status"] != NAO_SE_APLICA,
        _conc=itens["status"] == CONCLUIDO,
        _atr=itens["situacao"] == ATRASADO,
        _na=itens["status"] == NAO_SE_APLICA,
        _aberto=itens["status"].isin(ABERTOS),
    ).groupby(por, as_index=False).agg(
        total=("status", "size"), itens=("_valido", "sum"), concluidos=("_conc", "sum"),
        atrasados=("_atr", "sum"), nao_se_aplica=("_na", "sum"), abertos=("_aberto", "sum"),
    )
    g["pct"] = g["concluidos"] / g["itens"].where(g["itens"] > 0) * 100
    g["terminou"] = g["abertos"] == 0
    return g


def ordenar_setores(df: pd.DataFrame, coluna: str = "setor") -> pd.DataFrame:
    ordem = {s: i for i, s in enumerate(SETORES_ATA)}
    return df.sort_values(coluna, key=lambda s: s.map(ordem).fillna(len(ordem)))


def resumo_implantacoes(implantacoes: pd.DataFrame, itens: pd.DataFrame,
                        dia: pd.Timestamp | None = None) -> pd.DataFrame:
    """Uma linha por implantação, com as contagens dos itens e os dias (até o início, na etapa)."""
    dia = hoje() if dia is None else dia
    if implantacoes.empty:
        return implantacoes.assign(**{c: None for c in COLUNAS_RESUMO + ["montada", "dias_para_inicio",
                                                                          "dias_na_etapa"]})
    r = resumo(itens, ["implantacao_id"]).rename(columns={"implantacao_id": "id"})
    df = implantacoes.merge(r, on="id", how="left")
    for c in ["total", "itens", "concluidos", "atrasados", "nao_se_aplica", "abertos"]:
        df[c] = df[c].fillna(0).astype(int)
    df["montada"] = df["total"] > 0
    df["dias_para_inicio"] = (df["data_inicio"] - dia).dt.days
    df["dias_na_etapa"] = (dia - df["etapa_desde"]).dt.days
    return df


def proxima_etapa(etapa: str):
    if etapa not in ETAPAS or etapa == EM_OPERACAO:
        return None
    return ETAPAS[ETAPAS.index(etapa) + 1]


def etapa_anterior(etapa: str):
    if etapa not in ETAPAS or etapa == ABERTURA:
        return None
    return ETAPAS[ETAPAS.index(etapa) - 1]


# ---------------------------------------------------------------------
# Edição da tabela
# ---------------------------------------------------------------------

def mudancas(original: pd.DataFrame, editado: pd.DataFrame, colunas=EDITAVEIS) -> dict:
    """{id: {coluna: valor novo}} só das células que mudaram. As duas tabelas têm o mesmo índice."""
    saida = {}
    for indice in editado.index:
        dif = {}
        for coluna in colunas:
            novo, velho = normalizar(editado.at[indice, coluna]), normalizar(original.at[indice, coluna])
            if novo != velho:
                dif[coluna] = novo
        if dif:
            saida[int(original.at[indice, "id"])] = dif
    return saida


def aplicar_regras(atual: dict, dif: dict, dia: date) -> tuple:
    """Completa uma alteração com as regras de apoio e confere as datas. Devolve (alteração, erros).

    - Reabriu (status voltou para Não iniciado/Em Andamento) sem mexer na data de
      conclusão: a data de conclusão é apagada.
    - Preencheu a data de conclusão com o status em aberto: vira Concluído.
    - Concluído sem data de conclusão: a data vira hoje.
    """
    final = dict(dif)
    linha = {**{c: normalizar(atual.get(c)) for c in EDITAVEIS}, **dif}

    if "status" in dif and dif["status"] in ABERTOS and "data_conclusao" not in dif and linha["data_conclusao"]:
        final["data_conclusao"] = linha["data_conclusao"] = None
    elif "data_conclusao" in dif and dif["data_conclusao"] and linha["status"] in ABERTOS:
        final["status"] = linha["status"] = CONCLUIDO
    if linha["status"] == CONCLUIDO and not linha["data_conclusao"]:
        final["data_conclusao"] = linha["data_conclusao"] = dia

    erros = []
    if linha["data_conclusao"] and linha["data_conclusao"] > dia:
        erros.append("a data de conclusão está no futuro")
    if linha["data_tratativa"] and linha["data_termino"] and linha["data_termino"] < linha["data_tratativa"]:
        erros.append("o término está antes da tratativa")
    if linha["status"] not in STATUS:
        erros.append(f"status inválido: {linha['status']}")
    return final, erros


def troca_de_status(atual: dict, final: dict):
    """(de, para) se a alteração (já com as regras de apoio) muda o status; senão None.

    Conta também a troca feita pelas regras de apoio (ex.: preencheu a data de
    conclusão e o item virou Concluído): ela também pede evidência.
    """
    de, para = normalizar(atual.get("status")), final.get("status", normalizar(atual.get("status")))
    if para == de or para not in EXIGE_EVIDENCIA:
        return None
    return de, para
