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


# --- Desempenho por tema e temas fracos ------------------------------------------------

from src import performance_store  # noqa: E402


def _q(qid, tipo, tema, assunto, **extra):
    return {"id": qid, "tipo": tipo, "tema": tema, "assunto": assunto, **extra}


def test_desempenho_e_somado_por_tema(tmp_path):
    questoes = [
        _q("q1", "multipla_escolha", "Camada de Rede", "roteamento", correta="A"),
        _q("q2", "multipla_escolha", "Camada de Rede", "IP", correta="A"),
        _q("q3", "dissertativa", "Modelo OSI", "camadas"),
    ]
    respostas = {"q1": "A", "q2": "B",
                 "q3": {"nota": 0.9, "classificacao": "correta"}}
    avaliar_respostas_e_registrar(42, questoes, respostas, str(tmp_path))
    dados = json.loads((tmp_path / "student_performance.json").read_text(encoding="utf-8"))
    por_tema = dados["42"]["por_tema"]
    assert por_tema["camada de rede"] == {
        "tema": "Camada de Rede", "pontos": 1.0, "n": 2, "assuntos_errados": ["IP"]}
    assert por_tema["modelo osi"]["n"] == 1
    # Rede: 5,0 (fraco, abaixo de 8); OSI: 9,0 (não é fraco)
    assert dados["42"]["weak_topics"] == ["Camada de Rede"]


def test_tema_acumula_entre_simulados_e_ignora_acento_e_caixa(tmp_path):
    q = [_q("q1", "multipla_escolha", "Camada Física", "meios", correta="A")]
    avaliar_respostas_e_registrar(42, q, {"q1": "B"}, str(tmp_path))
    q2 = [_q("q1", "multipla_escolha", "camada fisica", "sinais", correta="A")]
    avaliar_respostas_e_registrar(42, q2, {"q1": "A"}, str(tmp_path))
    fracos = performance_store.temas_para_revisao(42, str(tmp_path))
    assert fracos == [{"tema": "camada fisica", "media": 5.0, "n": 2, "assuntos_errados": ["meios"]}]


def test_temas_para_revisao_do_pior_para_o_melhor_ate_tres(tmp_path):
    questoes, respostas = [], {}
    # médias: A 0, B 5, C 6,7, D 7,5, E 10 (só A a D são fracos; só 3 voltam)
    acertos = {"A": (0, 2), "B": (1, 2), "C": (2, 3), "D": (3, 4), "E": (1, 1)}
    for tema, (certas, total) in acertos.items():
        for i in range(total):
            qid = f"{tema}{i}"
            questoes.append(_q(qid, "multipla_escolha", tema, "x", correta="A"))
            respostas[qid] = "A" if i < certas else "B"
    avaliar_respostas_e_registrar(42, questoes, respostas, str(tmp_path))
    revisao = performance_store.temas_para_revisao(42, str(tmp_path))
    assert [t["tema"] for t in revisao] == ["A", "B", "C"]
    dados = json.loads((tmp_path / "student_performance.json").read_text(encoding="utf-8"))
    assert dados["42"]["weak_topics"] == ["A", "B", "C", "D"]


def test_questoes_sem_tema_mantem_os_assuntos_errados_como_antes(tmp_path):
    avaliar_respostas_e_registrar(42, QUESTOES[:1], {"q1": "C"}, str(tmp_path))
    dados = json.loads((tmp_path / "student_performance.json").read_text(encoding="utf-8"))
    assert dados["42"]["weak_topics"] == ["camadas"]
    assert "por_tema" not in dados["42"]


def test_formato_antigo_acertou_errou_ainda_conta(tmp_path):
    respostas = {"q1": "B", "q2": "ACERTOU", "q3": "errou"}
    resultado = avaliar_respostas_e_registrar(42, QUESTOES, respostas, str(tmp_path))
    assert resultado["total"] == 3
    assert resultado["nota"] == 6.67  # 2 de 3
    assert resultado["topicos_errados"] == ["roteamento"]
