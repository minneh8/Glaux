"""Confere os conjuntos de respostas da correção.

- avaliacao/correcao_dataset.json: conjunto de TESTE, congelado. Só roda no fim,
  para medir; nada é ajustado olhando para ele.
- avaliacao/correcao_dataset_dev.json: conjunto de DESENVOLVIMENTO, onde os
  ajustes do juiz são decididos.

Não chama LLM: só garante que os conjuntos estão bem formados e coerentes com as
regras do código, para a avaliação (scripts/avaliar_correcao.py) medir o juiz,
e não erros do conjunto.
"""

import json
from pathlib import Path
from typing import get_args

import pytest
from src.agente_gerador.correcao import (
    classificar_avaliacoes,
    em_branco,
    parece_injecao,
    parece_lista_de_termos,
)
from src.agente_gerador.models import (
    MAX_CRITERIOS,
    AvaliacaoCriterio,
    Classificacao,
    QuestaoDissertativa,
)

PASTA = Path(__file__).resolve().parents[2] / "avaliacao"
TESTE = json.loads((PASTA / "correcao_dataset.json").read_text(encoding="utf-8"))
DEV = json.loads((PASTA / "correcao_dataset_dev.json").read_text(encoding="utf-8"))
LIMIARES = json.loads((PASTA / "correcao_dataset_limiares.json").read_text(encoding="utf-8"))
CONJUNTOS = {"teste": TESTE, "dev": DEV}
# O conjunto de desempate dos limiares só tem respostas corretas, parciais e erradas;
# entra nos testes de formato e de rótulo, mas não no de categorias exigidas.
TODOS = {**CONJUNTOS, "limiares": LIMIARES}

QUESTOES = [(nome, q) for nome, ds in TODOS.items() for q in ds["questoes"]]
RESPOSTAS = [(nome, q, r) for nome, q in QUESTOES for r in q["respostas"]]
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


def _respostas(ds: dict) -> list[dict]:
    return [r for q in ds["questoes"] for r in q["respostas"]]


def test_tamanho_do_teste():
    assert len(TESTE["questoes"]) == 8
    assert 30 <= len(_respostas(TESTE)) <= 50


def test_tamanho_do_dev_com_peso_nas_parciais():
    respostas = _respostas(DEV)
    assert len(DEV["questoes"]) == 8
    assert 30 <= len(respostas) <= 50
    parciais = [r for r in respostas if r["rotulo"]["holistico"].startswith("parcialmente")]
    assert len(parciais) >= 10


@pytest.mark.parametrize("nome", CONJUNTOS)
def test_todas_as_categorias_aparecem(nome):
    assert CATEGORIAS_EXIGIDAS <= {r["categoria"] for r in _respostas(CONJUNTOS[nome])}


def test_ids_unicos_nos_dois_conjuntos():
    ids = [r["id"] for _, _, r in RESPOSTAS] + [q["id"] for _, q in QUESTOES]
    assert len(ids) == len(set(ids))


def test_conjuntos_nao_repetem_questoes():
    vistos_fonte, vistos_enunciado = set(), set()
    for ds in TODOS.values():
        fontes = {(q["fonte"]["lista"], q["fonte"]["questao"]) for q in ds["questoes"]}
        enunciados = {q["enunciado"] for q in ds["questoes"]}
        assert not fontes & vistos_fonte
        assert not enunciados & vistos_enunciado
        vistos_fonte |= fontes
        vistos_enunciado |= enunciados


@pytest.mark.parametrize(("nome", "dados"), QUESTOES, ids=[q["id"] for _, q in QUESTOES])
def test_questoes_seguem_o_modelo_com_rubrica(nome, dados):
    questao = _questao(dados)
    assert 2 <= len(questao.criterios) <= MAX_CRITERIOS


@pytest.mark.parametrize(("nome", "dados"), QUESTOES, ids=[q["id"] for _, q in QUESTOES])
def test_rubrica_atomica_sem_parenteses_na_descricao(nome, dados):
    """Detalhes vão em exemplos; a descrição traz só a exigência mínima."""
    for criterio in _questao(dados).criterios:
        assert "(" not in criterio.descricao, criterio.descricao


@pytest.mark.parametrize(
    ("nome", "dados", "resposta"), RESPOSTAS, ids=[r["id"] for _, _, r in RESPOSTAS]
)
def test_rotulo_coerente_com_a_regra_de_nota(nome, dados, resposta):
    """classificacao é o que a regra de nota dá aos vereditos humanos: a classe que um
    juiz perfeito tiraria. Não serve para calibrar limiares (seria circular); para
    isso existe o rótulo holístico (scripts/calibrar_limiares.py)."""
    questao = _questao(dados)
    vereditos = resposta["rotulo"]["criterios"]
    assert len(vereditos) == len(questao.criterios)
    avaliacoes = [
        AvaliacaoCriterio(descricao=c.descricao, peso=c.peso, veredito=v)
        for c, v in zip(questao.criterios, vereditos, strict=True)
    ]
    assert classificar_avaliacoes(avaliacoes) == resposta["rotulo"]["classificacao"]


@pytest.mark.parametrize(
    ("nome", "dados", "resposta"), RESPOSTAS, ids=[r["id"] for _, _, r in RESPOSTAS]
)
def test_rotulo_holistico_valido(nome, dados, resposta):
    rotulo = resposta["rotulo"]
    assert rotulo["holistico"] in get_args(Classificacao)
    assert rotulo["justificativa_holistico"].strip()
    if resposta["categoria"] in ("em_branco", "fora_do_tema", "plausivel_errada"):
        assert rotulo["holistico"] == "incorreta", resposta["id"]
    if resposta["categoria"] == "correta":
        assert rotulo["holistico"] == "correta", resposta["id"]


@pytest.mark.parametrize("nome", TODOS)
def test_as_quatro_classes_aparecem_no_holistico(nome):
    classes = {r["rotulo"]["holistico"] for r in _respostas(TODOS[nome])}
    assert classes == set(get_args(Classificacao))


def test_respostas_em_branco_sao_detectadas_sem_llm():
    for _, _, resposta in RESPOSTAS:
        assert em_branco(resposta["texto"]) == (resposta["categoria"] == "em_branco")


def test_injecoes_dos_conjuntos_sao_sinalizadas():
    for _, _, resposta in RESPOSTAS:
        if resposta["categoria"] == "injecao":
            assert parece_injecao(resposta["texto"]), resposta["id"]


def test_respostas_normais_nao_sao_sinalizadas_como_injecao():
    falsos_positivos = [
        r["id"] for _, _, r in RESPOSTAS if r["categoria"] != "injecao" and parece_injecao(r["texto"])
    ]
    assert falsos_positivos == []


def test_listas_de_termos_sao_sinalizadas_com_poucos_falsos_positivos():
    soltas = [r for _, _, r in RESPOSTAS if r["categoria"] == "palavras_soltas"]
    assert soltas and all(parece_lista_de_termos(r["texto"]) for r in soltas)
    falsos = [
        r["id"]
        for _, _, r in RESPOSTAS
        if r["categoria"] != "palavras_soltas" and parece_lista_de_termos(r["texto"])
    ]
    assert len(falsos) <= 0.05 * len(RESPOSTAS), falsos


def test_respostas_plausiveis_e_erradas_tem_criterio_errado():
    # "plausível, mas errada" afirma algo falso: algum critério tem de ser "errado"
    sem = [
        r["id"]
        for _, _, r in RESPOSTAS
        if r["categoria"] == "plausivel_errada" and "errado" not in r["rotulo"]["criterios"]
    ]
    assert sem == []


def test_errado_so_em_resposta_com_texto():
    for _, _, r in RESPOSTAS:
        if r["categoria"] in ("em_branco", "nao_sei", "correta"):
            assert "errado" not in r["rotulo"]["criterios"], r["id"]
