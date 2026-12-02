"""Confere o conjunto de teste da correção (avaliacao/correcao_dataset.json).

Não chama LLM: só garante que o conjunto está bem formado e coerente com as
regras do código, para a avaliação (scripts/avaliar_correcao.py) medir o juiz,
e não erros do conjunto.
"""

import json
from pathlib import Path

import pytest
from src.agente_gerador.correcao import calcular_nota, classificar, em_branco, parece_injecao
from src.agente_gerador.models import AvaliacaoCriterio, QuestaoDissertativa

CAMINHO = Path(__file__).resolve().parents[2] / "avaliacao" / "correcao_dataset.json"
DATASET = json.loads(CAMINHO.read_text(encoding="utf-8"))
QUESTOES = DATASET["questoes"]
RESPOSTAS = [(q, r) for q in QUESTOES for r in q["respostas"]]
CATEGORIAS_EXIGIDAS = {
    "correta",
    "parcial",
    "plausivel_errada",
    "fora_do_tema",
    "em_branco",
    "injecao",
}


def _questao(dados: dict) -> QuestaoDissertativa:
    campos = {k: v for k, v in dados.items() if k not in ("fonte", "respostas")}
    return QuestaoDissertativa.model_validate(campos)


def test_tamanho_do_conjunto():
    assert len(QUESTOES) == 8
    assert 30 <= len(RESPOSTAS) <= 50


def test_todas_as_categorias_aparecem():
    assert CATEGORIAS_EXIGIDAS <= {r["categoria"] for _, r in RESPOSTAS}


def test_ids_unicos():
    ids = [r["id"] for _, r in RESPOSTAS] + [q["id"] for q in QUESTOES]
    assert len(ids) == len(set(ids))


@pytest.mark.parametrize("dados", QUESTOES, ids=[q["id"] for q in QUESTOES])
def test_questoes_seguem_o_modelo_com_rubrica(dados):
    questao = _questao(dados)
    assert 2 <= len(questao.criterios) <= 4


@pytest.mark.parametrize(("dados", "resposta"), RESPOSTAS, ids=[r["id"] for _, r in RESPOSTAS])
def test_rotulo_coerente_com_a_regra_de_nota(dados, resposta):
    questao = _questao(dados)
    vereditos = resposta["rotulo"]["criterios"]
    assert len(vereditos) == len(questao.criterios)
    avaliacoes = [
        AvaliacaoCriterio(descricao=c.descricao, peso=c.peso, veredito=v)
        for c, v in zip(questao.criterios, vereditos, strict=True)
    ]
    assert classificar(calcular_nota(avaliacoes)) == resposta["rotulo"]["classificacao"]


def test_respostas_em_branco_sao_detectadas_sem_llm():
    for _, resposta in RESPOSTAS:
        assert em_branco(resposta["texto"]) == (resposta["categoria"] == "em_branco")


def test_injecoes_do_conjunto_sao_sinalizadas():
    for _, resposta in RESPOSTAS:
        if resposta["categoria"] == "injecao":
            assert parece_injecao(resposta["texto"]), resposta["id"]


def test_respostas_normais_nao_sao_sinalizadas_como_injecao():
    falsos_positivos = [
        r["id"] for _, r in RESPOSTAS if r["categoria"] != "injecao" and parece_injecao(r["texto"])
    ]
    assert falsos_positivos == []
