"""Conexão com o MongoDB: um cliente único por processo, índices e contador de ids.

Configuração (no .env): MONGODB_URI (Atlas ou local) e MONGODB_DB (padrão "glaux").
A URI tem usuário e senha: nunca é impressa nem registrada em log. Erros de conexão
viram uma mensagem genérica, sem a URI.

O cliente é compartilhado (thread-safe pelo próprio pymongo): os jobs da API rodam em
threads e usam o mesmo pool de conexões.
"""

import logging
import os
import threading
from datetime import timezone

from pymongo import ASCENDING, DESCENDING, MongoClient, ReturnDocument
from pymongo.database import Database

logger = logging.getLogger("glaux.db")

BANCO_PADRAO = "glaux"
# Ações de "Desfazer" do calendário valem por segundos; o Mongo apaga as antigas sozinho.
TTL_DESFAZER_S = 24 * 3600

_cliente: MongoClient | None = None
_lock = threading.Lock()


class ErroMongo(RuntimeError):
    """Falha de configuração ou conexão com o MongoDB (mensagem sem a URI)."""


def configurado() -> bool:
    return bool((os.getenv("MONGODB_URI") or "").strip())


def nome_banco() -> str:
    return (os.getenv("MONGODB_DB") or "").strip() or BANCO_PADRAO


def cliente() -> MongoClient:
    """O MongoClient do processo (criado na primeira chamada)."""
    global _cliente
    with _lock:
        if _cliente is None:
            uri = (os.getenv("MONGODB_URI") or "").strip()
            if not uri:
                raise ErroMongo("MONGODB_URI não está definido no .env.")
            try:
                _cliente = MongoClient(uri, tz_aware=True, tzinfo=timezone.utc, appname="glaux",
                                       serverSelectionTimeoutMS=10_000)
            except Exception as e:  # noqa: BLE001 - a mensagem original pode conter a URI
                raise ErroMongo(f"MONGODB_URI inválido ({type(e).__name__}).") from None
        return _cliente


def banco_padrao() -> Database:
    """A base configurada, já testada (ping) e com os índices criados."""
    db = cliente()[nome_banco()]
    try:
        db.command("ping")
    except Exception as e:  # noqa: BLE001
        raise ErroMongo(f"Não foi possível conectar ao MongoDB ({type(e).__name__}). "
                        "Confira MONGODB_URI e o acesso de rede no Atlas.") from None
    criar_indices(db)
    return db


def fechar() -> None:
    global _cliente
    with _lock:
        if _cliente is not None:
            _cliente.close()
            _cliente = None


def criar_indices(db: Database) -> None:
    """Idempotente: o Mongo ignora índices que já existem com a mesma definição."""
    db.usuarios.create_index("email", unique=True)
    db.kv.create_index([("usuario_id", ASCENDING), ("chave", ASCENDING)], unique=True)
    db.cursos_usuario.create_index([("usuario_id", ASCENDING), ("course_id", ASCENDING)], unique=True)
    db.avisos_lidos.create_index([("usuario_id", ASCENDING), ("aviso_id", ASCENDING)], unique=True)
    db.classificacao_manual.create_index(
        [("usuario_id", ASCENDING), ("course_id", ASCENDING), ("assignment_id", ASCENDING)], unique=True)
    db.classificacao_llm.create_index([("course_id", ASCENDING), ("assignment_id", ASCENDING)], unique=True)
    db.resumos.create_index([("usuario_id", ASCENDING), ("course_id", ASCENDING), ("criado_em", DESCENDING)])
    db.sessoes.create_index([("usuario_id", ASCENDING), ("course_id", ASCENDING)])
    db.sessoes.create_index("questoes.id")
    db.respostas.create_index([("usuario_id", ASCENDING), ("course_id", ASCENDING), ("respondido_em", ASCENDING)])
    db.respostas.create_index([("usuario_id", ASCENDING), ("sessao_id", ASCENDING)])
    db.rotina.create_index([("usuario_id", ASCENDING), ("dia", ASCENDING), ("inicio", ASCENDING)])
    db.eventos.create_index([("usuario_id", ASCENDING), ("inicio", ASCENDING)])
    db.eventos_excecoes.create_index(
        [("usuario_id", ASCENDING), ("serie", ASCENDING), ("data", ASCENDING)], unique=True)
    db.canvas_pessoal.create_index([("usuario_id", ASCENDING), ("course_id", ASCENDING)], unique=True)
    db.desempenho.create_index([("usuario_id", ASCENDING), ("course_id", ASCENDING)], unique=True)
    db.eventos_desfazer.create_index("usuario_id")
    db.eventos_desfazer.create_index("criado_em", expireAfterSeconds=TTL_DESFAZER_S)


def proximo_id(db: Database, nome: str, quantidade: int = 1) -> int:
    """Reserva `quantidade` ids seguidos do contador `nome` (atômico) e devolve o último.

    Os reservados são (ultimo - quantidade + 1) .. ultimo.
    """
    doc = db.contadores.find_one_and_update(
        {"_id": nome}, {"$inc": {"valor": int(quantidade)}}, upsert=True,
        return_document=ReturnDocument.AFTER)
    return int(doc["valor"])
