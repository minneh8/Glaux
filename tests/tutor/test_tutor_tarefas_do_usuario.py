"""Tutor lê as tarefas do usuário: banco (MongoDB), pasta pessoal (SQLite) ou raw (CLI)."""

import json
from datetime import datetime, timedelta, timezone

import mongomock
import pytest

from src.agente_tutor.service import TutorService
from src.db.banco_mongo import BancoMongo
from src.db.conexao import criar_indices
from src.state import CanvasCourse

CURSO = 101
MATERIA = [CanvasCourse(id=CURSO, name="Banco de Dados I")]


def _prazo(dias: int) -> str:
    return (datetime.now(timezone.utc) + timedelta(days=dias)).strftime("%Y-%m-%dT%H:%M:%SZ")


def _tarefa(nome: str, **extra) -> dict:
    return {"id": abs(hash(nome)) % 10_000, "name": nome, "description": "", "due_at": _prazo(3),
            "submitted": False, **extra}


def _gravar(pasta, tarefas) -> None:
    (pasta / str(CURSO)).mkdir(parents=True, exist_ok=True)
    (pasta / str(CURSO) / "assignments.json").write_text(json.dumps(tarefas), encoding="utf-8")


@pytest.fixture
def raiz(tmp_path):
    # A pasta compartilhada tem tarefas de outro aluno (formato antigo, de antes do login).
    _gravar(tmp_path / "raw", [_tarefa("Tarefa da pasta compartilhada")])
    return tmp_path


@pytest.fixture
def banco():
    db = mongomock.MongoClient(tz_aware=True)["glaux_teste"]
    criar_indices(db)
    return BancoMongo(db)


def _titulos(tutor) -> list[str]:
    return [t.title for t in tutor.generate_schedule(MATERIA)]


def test_com_pasta_pessoal_le_as_tarefas_do_usuario(raiz):
    _gravar(raiz / "usuarios" / "1" / "raw", [_tarefa("Lista da Ana")])
    tutor = TutorService(raw_dir=str(raiz / "raw"), pessoal_dir=str(raiz / "usuarios" / "1" / "raw"))
    assert _titulos(tutor) == ["Lista da Ana"]


def test_pasta_pessoal_sem_tarefas_nao_cai_na_compartilhada(raiz):
    tutor = TutorService(raw_dir=str(raiz / "raw"), pessoal_dir=str(raiz / "usuarios" / "2" / "raw"))
    assert _titulos(tutor) == []


def test_com_armazem_le_do_banco_e_isola_usuarios(raiz, banco):
    banco.do_usuario(1).armazem().gravar_pessoal(CURSO, "assignments.json", [_tarefa("Lista da Ana")])
    ana = TutorService(raw_dir=str(raiz / "raw"), armazem=banco.do_usuario(1).armazem())
    bia = TutorService(raw_dir=str(raiz / "raw"), armazem=banco.do_usuario(2).armazem())
    assert _titulos(ana) == ["Lista da Ana"]
    assert _titulos(bia) == []  # nem a da Ana, nem a da pasta compartilhada


def test_sem_usuario_continua_lendo_raw(raiz):
    assert _titulos(TutorService(raw_dir=str(raiz / "raw"))) == ["Tarefa da pasta compartilhada"]


def test_desempenho_usa_as_tarefas_do_usuario(raiz, banco):
    nota = _tarefa("Prova 1", score=8, points_possible=10)
    _gravar(raiz / "usuarios" / "1" / "raw", [nota])
    banco.do_usuario(1).armazem().gravar_pessoal(CURSO, "assignments.json", [nota])
    _gravar(raiz / "raw", [_tarefa("Prova da pasta", score=2, points_possible=10)])

    pela_pasta = TutorService(raw_dir=str(raiz / "raw"), processed_dir=str(raiz),
                              pessoal_dir=str(raiz / "usuarios" / "1" / "raw"))
    pelo_banco = TutorService(raw_dir=str(raiz / "raw"), processed_dir=str(raiz),
                              armazem=banco.do_usuario(1).armazem())
    assert pela_pasta._carregar_desempenho(CURSO)["canvas_avg"] == 8.0
    assert pelo_banco._carregar_desempenho(CURSO)["canvas_avg"] == 8.0
