"""Histórico dos simulados (src/agente_gerador/historico.py), numa pasta temporária."""

import json

import pytest
from src.agente_gerador import historico


def questao(enunciado, tema=None):
    dados = {"id": "q1", "tipo": "multipla_escolha", "enunciado": enunciado}
    if tema:
        dados["tema"] = tema
    return dados


def test_sem_arquivo_nao_ha_simulado(tmp_path):
    assert historico.carregar(42, tmp_path) == []
    assert historico.ultimo(42, tmp_path) is None


def test_novo_simulado_fica_gravado_e_e_o_ultimo(tmp_path):
    primeiro = historico.novo_simulado(42, "OSI", [questao("a")], dificuldade="facil", pasta=tmp_path)
    segundo = historico.novo_simulado(42, "TCP", [questao("b")], pasta=tmp_path)
    assert historico.ultimo(42, tmp_path) == segundo
    assert [s["tema"] for s in historico.carregar(42, tmp_path)] == ["OSI", "TCP"]
    assert primeiro["dificuldade"] == "facil" and primeiro["salvo_para_tutor"] is False
    assert historico.carregar(7, tmp_path) == []  # cada curso no seu arquivo


def test_registrar_correcao_guarda_resposta_e_correcao(tmp_path):
    simulado = historico.novo_simulado(42, "OSI", [questao("a")], pasta=tmp_path)
    historico.registrar_correcao(42, simulado["id"], "42_1", "B", {"status": "ok"}, tmp_path)
    historico.registrar_correcao(42, simulado["id"], "42_2", "texto", {"status": "erro"}, tmp_path)
    gravado = historico.ultimo(42, tmp_path)
    assert gravado["respostas"] == {"42_1": "B", "42_2": "texto"}
    assert gravado["correcoes"]["42_2"] == {"status": "erro"}


def test_atualizar_marca_salvo_para_tutor(tmp_path):
    simulado = historico.novo_simulado(42, "OSI", [], pasta=tmp_path)
    historico.atualizar(42, simulado["id"], tmp_path, salvo_para_tutor=True)
    assert historico.ultimo(42, tmp_path)["salvo_para_tutor"] is True


def test_simulado_inexistente_levanta_key_error(tmp_path):
    with pytest.raises(KeyError):
        historico.atualizar(42, "nao-existe", tmp_path, salvo_para_tutor=True)


def test_questoes_anteriores_so_do_tema_mais_recentes_primeiro(tmp_path):
    historico.novo_simulado(42, "Modelo OSI", [questao("antigo")], pasta=tmp_path)
    historico.novo_simulado(42, "TCP", [questao("outro tema")], pasta=tmp_path)
    com_fonte = {**questao("novo"), "trecho_referencia": {"arquivo": "a.pdf", "pagina": 3}}
    historico.novo_simulado(42, "modelo osi", [com_fonte], pasta=tmp_path)
    # questão de simulado de revisão guarda o próprio tema
    historico.novo_simulado(42, "revisão", [questao("da revisão", tema="Modelo OSI")], pasta=tmp_path)
    anteriores = historico.questoes_anteriores(42, "MODELO OSI", tmp_path)
    assert [a["enunciado"] for a in anteriores] == ["da revisão", "novo", "antigo"]
    assert anteriores[1] == {"enunciado": "novo", "arquivo": "a.pdf", "pagina": 3}
    assert len(historico.questoes_anteriores(42, "modelo osi", tmp_path, limite=1)) == 1


def test_gravacao_e_json_legivel(tmp_path):
    historico.novo_simulado(42, "Camada física", [questao("Ç")], pasta=tmp_path)
    texto = (tmp_path / "42.json").read_text(encoding="utf-8")
    assert json.loads(texto)[0]["tema"] == "Camada física"
    assert list(tmp_path.glob("*.tmp")) == []
