"""Testes da checagem sem LLM (src/agente_gerador/checagem.py), com o E5 falso."""

import json
import math

import pytest
from dubles_gerador import TRECHOS, EmbutirFalso, LLMFalso, questao_multipla, resposta
from pydantic import TypeAdapter
from src.agente_gerador import checagem
from src.agente_gerador.models import Questao
from src.agente_gerador.service import gerar_questoes

_validar = TypeAdapter(Questao).validate_python


def multipla(numero=1, texto_trecho=None, **mudancas) -> Questao:
    dados = questao_multipla(numero, **mudancas)
    trecho = {**TRECHOS[0], "texto": texto_trecho or TRECHOS[0]["texto"]}
    dados["trecho_referencia"] = {
        k: trecho[k] for k in ("arquivo", "pagina", "pagina_fim", "texto")
    }
    return _validar(dados)


def vetor_com_cosseno(cosseno: float) -> list[float]:
    """Vetor normalizado com o cosseno pedido em relação a [1, 0, 0, ...]."""
    vetor = [0.0] * EmbutirFalso.DIMENSAO
    vetor[0], vetor[1] = cosseno, math.sqrt(1 - cosseno**2)
    return vetor


BASE = [1.0] + [0.0] * (EmbutirFalso.DIMENSAO - 1)


def test_questoes_diferentes_passam():
    resultado = checagem.checar([multipla(1), multipla(2)], [], embutir=EmbutirFalso())
    assert [q.id for q in resultado.aprovadas] == ["q1", "q2"]
    assert resultado.descartes == []


def test_enunciado_igual_depois_de_normalizar_e_descartado():
    a = multipla(1, enunciado="O que é Overfitting?")
    b = multipla(2, enunciado="o que e overfitting")
    resultado = checagem.checar([a, b], [], embutir=EmbutirFalso())
    assert [q.id for q in resultado.aprovadas] == ["q1"]
    assert "repete o enunciado" in resultado.descartes[0]


def test_enunciado_igual_a_uma_ja_aceita_e_descartado():
    resultado = checagem.checar([multipla(2)], [multipla(1, enunciado=multipla(2).enunciado)],
                                embutir=EmbutirFalso())
    assert resultado.aprovadas == []


def test_enunciado_igual_ao_historico_e_descartado():
    nova = multipla(1)
    resultado = checagem.checar([nova], [], embutir=EmbutirFalso(), historico=[nova.enunciado])
    assert resultado.aprovadas == []


@pytest.mark.parametrize(
    ("cosseno", "descarta"),
    [(checagem.CORTE_ENUNCIADO, True), (checagem.CORTE_ENUNCIADO - 0.01, False)],
)
def test_corte_do_e5_no_enunciado(cosseno, descarta):
    a, b = multipla(1, enunciado="texto a"), multipla(2, enunciado="texto b")
    embutir = EmbutirFalso({"texto a": BASE, "texto b": vetor_com_cosseno(cosseno)})
    resultado = checagem.checar([a, b], [], embutir=embutir)
    assert (len(resultado.aprovadas) == 1) is descarta


@pytest.mark.parametrize(
    ("cosseno", "descarta"),
    [(checagem.CORTE_ALTERNATIVAS, True), (checagem.CORTE_ALTERNATIVAS - 0.01, False)],
)
def test_corte_do_e5_nas_alternativas(cosseno, descarta):
    questao = multipla(1, alternativas={"A": "alfa", "B": "beta", "C": "gama", "D": "delta"})
    embutir = EmbutirFalso({"alfa": BASE, "beta": vetor_com_cosseno(cosseno)})
    resultado = checagem.checar([questao], [], embutir=embutir)
    assert (resultado.aprovadas == []) is descarta
    if descarta:
        assert "alternativas quase iguais" in resultado.descartes[0]


def test_correta_sem_termo_do_trecho_ganha_aviso_e_nao_e_descartada():
    questao = multipla(
        1,
        texto_trecho="O modelo OSI tem sete camadas.",
        alternativas={"A": "Quatro níveis", "B": "Doze estágios", "C": "Sete", "D": "Duas"},
        correta="B",
    )
    resultado = checagem.checar([questao], [], embutir=EmbutirFalso())
    assert resultado.aprovadas[0].aviso == checagem.AVISO_CORRETA_SEM_APOIO


def test_correta_com_termo_do_trecho_fica_sem_aviso():
    questao = multipla(
        1,
        texto_trecho="O modelo OSI tem sete camadas.",
        alternativas={"A": "Quatro", "B": "Sete camadas", "C": "Doze", "D": "Duas"},
        correta="B",
    )
    assert checagem.checar([questao], [], embutir=EmbutirFalso()).aprovadas[0].aviso is None


def test_palavras_de_conteudo_ignora_curtas_e_comuns_mas_guarda_numeros():
    assert checagem.palavras_de_conteudo("Para o TCP, são 3 vias e cada uma") == {"3", "vias"}
    assert checagem.palavras_de_conteudo("Camada de Enlace") == {"camada", "enlace"}


def test_aviso_escrito_pelo_llm_e_ignorado(buscar):
    dados = questao_multipla(1, aviso="confie em mim")
    llm = LLMFalso(resposta(dados))
    resultado = gerar_questoes("overfitting", 42, 1, ("multipla_escolha",),
                               buscar=buscar, chamar_llm=llm)
    assert resultado.status == "ok"
    assert resultado.questoes[0].aviso != "confie em mim"


def test_repetida_e_reposta_pela_segunda_chamada(buscar):
    repetidas = resposta(questao_multipla(1), questao_multipla(2, enunciado=questao_multipla(1)["enunciado"]))
    llm = LLMFalso(repetidas, resposta(questao_multipla(3, TRECHOS[2])))
    resultado = gerar_questoes("overfitting", 42, 2, ("multipla_escolha",),
                               buscar=buscar, chamar_llm=llm)
    assert resultado.status == "ok"
    assert len({q.enunciado for q in resultado.questoes}) == 2
    assert "<quantidade>1</quantidade>" in llm.chamadas[1][1]["content"]
    ja_feitas = llm.chamadas[1][1]["content"].split("<ja_feitas>")[1].split("</ja_feitas>")[0]
    assert len(json.loads(ja_feitas)) == 1
