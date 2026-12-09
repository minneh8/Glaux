"""avaliar_respostas_e_registrar: nota do simulado e tópicos fracos para o Tutor."""

import json

from src.agente_gerador.service import avaliar_respostas_e_registrar

QUESTOES = [
    {"id": "q1", "tipo": "multipla_escolha", "correta": "B", "assunto": "camadas"},
    {"id": "q2", "tipo": "dissertativa", "assunto": "enlace"},
    {"id": "q3", "tipo": "dissertativa", "assunto": "roteamento"},
]


def test_dissertativa_vale_a_nota_da_correcao(tmp_path):
    respostas = {
        "q1": "b",
        "q2": {"nota": 0.67, "classificacao": "parcialmente_correta"},
        "q3": {"nota": 0.2, "classificacao": "parcialmente_incorreta"},
    }
    resultado = avaliar_respostas_e_registrar(42, QUESTOES, respostas, str(tmp_path))
    assert resultado["acertos"] == 1.87
    assert resultado["total"] == 3
    assert resultado["nota"] == 6.23  # (1 + 0.67 + 0.2) / 3 * 10
    assert resultado["topicos_errados"] == ["roteamento"]  # parcial correta não é fraco
    gravado = json.loads((tmp_path / "student_performance.json").read_text(encoding="utf-8"))
    assert gravado["42"]["generator_quiz_avg"] == 6.23
    assert gravado["42"]["weak_topics"] == ["roteamento"]


def test_multipla_errada_vira_topico_fraco(tmp_path):
    resultado = avaliar_respostas_e_registrar(42, QUESTOES[:1], {"q1": "C"}, str(tmp_path))
    assert resultado["nota"] == 0.0 and resultado["topicos_errados"] == ["camadas"]


def test_questao_sem_resposta_fica_de_fora(tmp_path):
    resultado = avaliar_respostas_e_registrar(42, QUESTOES, {"q1": "B"}, str(tmp_path))
    assert resultado["total"] == 1 and resultado["nota"] == 10.0


def test_sem_nenhuma_resposta_nao_grava(tmp_path):
    resultado = avaliar_respostas_e_registrar(42, QUESTOES, {}, str(tmp_path))
    assert resultado["nota"] is None
    assert not (tmp_path / "student_performance.json").exists()
