"""Simulados por usuário na API: o que A erra não vira tópico fraco no Tutor de B."""

import json

import pytest

from api import contas
from src.agente_gerador.service import avaliar_respostas_e_registrar
from src.agente_tutor.service import TutorService

CURSO = 101
QUESTOES = [{"id": "q1", "tipo": "multipla_escolha", "correta": "B", "assunto": "Normalização"}]


@pytest.fixture
def dados(tmp_path, monkeypatch):
    monkeypatch.setenv("GLAUX_DATA_DIR", str(tmp_path))
    return tmp_path


def _tutor(processed) -> TutorService:
    return TutorService(raw_dir=str(processed.parent / "raw"), processed_dir=str(processed))


def test_simulado_de_a_nao_aparece_nos_topicos_fracos_de_b(dados):
    a, b = contas.processed_usuario(1), contas.processed_usuario(2)
    avaliar_respostas_e_registrar(CURSO, QUESTOES, {"q1": "A"}, processed_dir=str(a))  # A erra

    assert "Normalização" in _tutor(a)._carregar_desempenho(CURSO)["weak_topics"]
    assert _tutor(b)._carregar_desempenho(CURSO)["weak_topics"] == []
    assert a == dados / "usuarios" / "1" / "processed"
    assert not (dados / "processed" / "student_performance.json").exists()  # o global não é tocado


def test_sem_pasta_do_usuario_continua_no_arquivo_global(dados):
    """CLI e Streamlit: processed_dir padrão, como antes."""
    global_ = dados / "processed"
    avaliar_respostas_e_registrar(CURSO, QUESTOES, {"q1": "A"}, processed_dir=str(global_))
    salvo = json.loads((global_ / "student_performance.json").read_text(encoding="utf-8"))
    assert "Normalização" in salvo[str(CURSO)]["weak_topics"]
    assert "Normalização" in _tutor(global_)._carregar_desempenho(CURSO)["weak_topics"]
