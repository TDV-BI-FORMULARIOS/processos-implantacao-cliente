"""Evidência da troca de status dos itens da ATA: arquivos no MinIO, registro no Supabase.

Toda vez que o STATUS de um item muda (regras.EXIGE_EVIDENCIA), quem muda anexa
pelo menos um arquivo (PDF ou foto). Cada cliente tem o seu bucket, e dentro
dele uma pasta por setor (pedido de 03/12/2026):

  bucket  implantacao-<id>-<cliente>          ex.: implantacao-12-alimentos-beta
  objeto  <SETOR>/ITEM_<N>/<STATUS>-DD-MM-AAAA.pdf   (-2, -3… se já existir)

O bucket é criado na primeira evidência do cliente. O id vai no nome porque
dois clientes podem dar o mesmo nome de bucket ("Química Delta" e "Quimica
Delta"). Se o cliente for renomeado, continua o bucket que ele já usa (o da
primeira evidência), para não espalhar os arquivos de um cliente em dois.

Cada troca vira uma linha na ata_implantacao_evidencia (bucket, de, para,
caminhos, quem, quando). Nada é sobrescrito nem apagado: é o histórico do item.
Só se apaga o que acabou de subir quando a gravação no banco falha.

Credenciais (secrets): MINIO_ENDPOINT, MINIO_ACCESS_KEY, MINIO_SECRET_KEY,
MINIO_SECURE — as mesmas do Treinamentos. O módulo do Modulos lê de
st.secrets e conecta no import.
"""

import io
import re
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

import streamlit as st

import banco  # noqa: F401 — prepara o pacote Modulos antes do import abaixo
import Modulos.Minio.examples.MinIO as meu_minio
import dados
import regras

PREFIXO_BUCKET = "implantacao"  # agrupa os buckets dos clientes no MinIO, que é de todos os apps
TIPOS = ["pdf", "jpg", "jpeg", "png"]
LIMITE_MB = 20  # por arquivo; o mesmo valor está em .streamlit/config.toml (maxUploadSize)


def _manager():
    manager = getattr(meu_minio, "manager", None)
    if manager is None:
        raise RuntimeError(
            "MinIO indisponível. Confira MINIO_ENDPOINT, MINIO_ACCESS_KEY, MINIO_SECRET_KEY "
            "e MINIO_SECURE nos secrets e reinicie o app (a conexão é aberta só na inicialização)."
        )
    return manager


def nome_legivel(*partes) -> str:
    """'Química Delta', 'Concluído' -> 'QUIMICA_DELTA-CONCLUIDO': sem acento nem símbolo."""
    limpas = []
    for parte in partes:
        s = unicodedata.normalize("NFKD", str(parte or ""))
        s = "".join(c for c in s if not unicodedata.combining(c)).upper()
        limpas.append(re.sub(r"[^A-Z0-9]+", "_", s).strip("_")[:60].rstrip("_") or "SEM_NOME")
    return "-".join(limpas)


def nome_bucket(implantacao_id, cliente) -> str:
    """'implantacao-12-alimentos-beta': a regra de nome de bucket do MinIO/S3 — 3 a 63
    caracteres, só minúsculas, números e hífen, começando e terminando em letra ou número."""
    s = unicodedata.normalize("NFKD", str(cliente or ""))
    s = "".join(c for c in s if not unicodedata.combining(c)).lower()
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-") or "sem-nome"
    return f"{PREFIXO_BUCKET}-{int(implantacao_id)}-{s}"[:63].rstrip("-")


def bucket_do_cliente(implantacao_id, cliente) -> str:
    """O bucket que a implantação já usa; na primeira evidência, o nome novo."""
    ev = dados.evidencias()
    usados = ev.loc[ev["implantacao_id"] == int(implantacao_id), "bucket"].dropna() if not ev.empty else []
    return usados.iloc[-1] if len(usados) else nome_bucket(implantacao_id, cliente)  # iloc[-1] = a mais antiga


def pasta_item(setor, item) -> str:
    """Dentro do bucket do cliente: uma pasta por setor e, nela, uma por item."""
    return f"{nome_legivel(setor)}/ITEM_{int(item)}"


def problemas(arquivos: list) -> list:
    """O que impede o envio (vazio = ok). O file_uploader já barra a extensão."""
    erros = []
    for arq in arquivos:
        if Path(arq.name).suffix.lower().lstrip(".") not in TIPOS:
            erros.append(f"{arq.name}: só PDF, JPG ou PNG")
        elif arq.size > LIMITE_MB * 1024 * 1024:
            erros.append(f"{arq.name}: passa de {LIMITE_MB} MB")
    return erros


def _existe(manager, bucket: str, caminho: str) -> bool:
    try:
        manager.client.stat_object(bucket, caminho)
        return True
    except Exception:
        return False


def subir(arquivo, bucket: str, base: str) -> str:
    """Envia o arquivo como <base>.<ext> (ou -2, -3…) e devolve o caminho dentro do bucket."""
    manager = _manager()
    manager.create_bucket_if_not_exists(bucket)
    extensao = Path(arquivo.name).suffix.lower() or ".bin"
    caminho, n = f"{base}{extensao}", 1
    while _existe(manager, bucket, caminho):
        n += 1
        caminho = f"{base}-{n}{extensao}"
    conteudo = arquivo.getvalue()
    manager.client.put_object(bucket, caminho, io.BytesIO(conteudo), length=len(conteudo),
                              content_type=arquivo.type or "application/octet-stream")
    return caminho


def remover(bucket: str, caminho: str) -> None:
    try:
        _manager().client.remove_object(bucket, caminho)
    except Exception:
        pass  # só é usado para desfazer um envio; se falhar, sobra um arquivo solto


def registrar(linha: dict, de, para: str, arquivos: list, usuario: dict) -> tuple:
    """Sobe os arquivos e grava a troca. Devolve (ok, mensagem, desfazer).

    `linha` = o item (colunas das telas). `desfazer()` apaga a linha e os
    arquivos, para quando a gravação do próprio item falhar depois.
    """
    dia = regras.hoje()
    base = f"{pasta_item(linha['setor'], linha['item'])}/{nome_legivel(para)}-{dia:%d-%m-%Y}"
    caminhos, bucket = [], None
    try:
        bucket = bucket_do_cliente(linha["implantacao_id"], linha["cliente"])
        for arq in arquivos:
            caminhos.append(subir(arq, bucket, base))
    except Exception as erro:
        for c in caminhos:
            remover(bucket, c)
        return False, f"não anexou a evidência ({erro})", None
    ok, msg, criada = banco.inserir_um(banco.EVIDENCIA, {
        "item_id": int(linha["id"]), "implantacao_id": int(linha["implantacao_id"]), "bucket": bucket,
        "status_anterior": de, "status_novo": para,
        "arquivos": caminhos, "nomes_arquivos": [a.name for a in arquivos],
        "enviado_em": datetime.now(timezone.utc).isoformat(),
        "enviado_por": usuario["email"], "enviado_por_nome": usuario.get("nome"),
    })
    if not ok:
        for c in caminhos:
            remover(bucket, c)
        return False, msg, None

    def desfazer():
        banco.excluir(banco.EVIDENCIA, criada["id"])
        for c in caminhos:
            remover(bucket, c)

    return True, msg, desfazer


def link(bucket: str, caminho: str) -> str | None:
    """Link para abrir o arquivo. O bucket não é público: o link é gerado na hora e vale 1 hora."""
    try:
        return _manager().generate_presigned_download_url(bucket, caminho, expires_hours=1)
    except Exception:
        return None


def campo(rotulo: str, key: str):
    return st.file_uploader(rotulo, type=TIPOS, key=key, accept_multiple_files=True,
                            help=f"PDF ou foto (JPG/PNG), até {LIMITE_MB} MB cada. Pode mandar mais de um.")
