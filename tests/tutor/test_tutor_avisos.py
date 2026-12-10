"""Tutor lê os avisos de onde o Agente Canvas grava (avisos.json ou a coleção avisos)."""

import json
from datetime import datetime, timedelta, timezone

import mongomock
import pytest

from src.agente_tutor.service import TutorService
from src.db.banco_mongo import BancoMongo
from src.db.conexao import criar_indices

CURSO = 101
# Meia-noite: o Tutor conta os dias até a data da prova à 00:00 (sem arredondar para baixo).
AGORA = datetime(2026, 12, 1, 0, 0, tzinfo=timezone.utc)


def _aviso_de_prova(dias: int) -> dict:
    """Como o Agente Canvas grava cada aviso (salvar_extras_curso): title, message, posted_at, author."""
    data = AGORA + timedelta(days=dias)
    return {"id": 1, "title": "Avaliação", "message": f"<p>A prova será dia {data:%d/%m/%Y}.</p>",
            "posted_at": "2026-11-30T10:00:00Z", "author": "Profa. Ana"}


def _gravar(raiz, nome, avisos) -> None:
    (raiz / str(CURSO)).mkdir(parents=True, exist_ok=True)
    (raiz / str(CURSO) / nome).write_text(json.dumps(avisos), encoding="utf-8")


@pytest.fixture
def banco():
    db = mongomock.MongoClient(tz_aware=True)["glaux_teste"]
    criar_indices(db)
    return BancoMongo(db)


def test_le_o_avisos_json_que_o_canvas_grava(tmp_path):
    _gravar(tmp_path, "avisos.json", [_aviso_de_prova(5)])
    assert TutorService(raw_dir=str(tmp_path))._detectar_prova_proxima(CURSO, AGORA) == 5


def test_le_os_avisos_do_banco(tmp_path, banco):
    banco.armazem().gravar_avisos(CURSO, [_aviso_de_prova(3)])
    _gravar(tmp_path, "avisos.json", [_aviso_de_prova(9)])  # com armazém, o arquivo não vale
    tutor = TutorService(raw_dir=str(tmp_path), armazem=banco.do_usuario(1).armazem())
    assert tutor._detectar_prova_proxima(CURSO, AGORA) == 3


def test_avisos_json_vale_mais_que_o_nome_antigo(tmp_path):
    _gravar(tmp_path, "avisos.json", [_aviso_de_prova(4)])
    _gravar(tmp_path, "announcements.json", [_aviso_de_prova(10)])
    assert TutorService(raw_dir=str(tmp_path))._detectar_prova_proxima(CURSO, AGORA) == 4


def test_nome_antigo_ainda_e_lido(tmp_path):
    _gravar(tmp_path, "announcements.json", [_aviso_de_prova(6)])
    assert TutorService(raw_dir=str(tmp_path))._detectar_prova_proxima(CURSO, AGORA) == 6


def test_sem_avisos_nao_ha_prova(tmp_path, banco):
    assert TutorService(raw_dir=str(tmp_path))._detectar_prova_proxima(CURSO, AGORA) is None
    tutor = TutorService(raw_dir=str(tmp_path), armazem=banco.do_usuario(1).armazem())
    assert tutor._detectar_prova_proxima(CURSO, AGORA) is None
