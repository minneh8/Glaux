"""Testes de scripts/calibrar_limiares.py (sem rede, sem LLM)."""

import importlib.util
from pathlib import Path

import pytest
from src.agente_gerador import correcao

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "calibrar_limiares.py"


@pytest.fixture(scope="module")
def cal():
    spec = importlib.util.spec_from_file_location("calibrar_limiares", SCRIPT)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def caso(pesos, vereditos, alvo):
    return {"id": alvo, "pesos": pesos, "vereditos": vereditos, "alvo": alvo}


def test_nota_igual_a_do_codigo_de_producao(cal):
    avaliacoes = [
        correcao.AvaliacaoCriterio(descricao=f"c{i}", peso=p, veredito=v)
        for i, (p, v) in enumerate([(3, "atendido"), (2, "parcial"), (1, "ausente")])
    ]
    assert cal.nota([3, 2, 1], ["atendido", "parcial", "ausente"]) == correcao.calcular_nota(
        avaliacoes
    )
    assert cal.nota([3, 2, 1], ["atendido", "parcial", "ausente"], "iguais") == 0.5


def test_classe_com_os_limiares_de_producao_bate_com_classificar(cal):
    limiares = (
        correcao.LIMIAR_PARCIALMENTE_INCORRETA,
        correcao.LIMIAR_PARCIALMENTE_CORRETA,
        correcao.LIMIAR_CORRETA,
    )
    for vereditos in (["atendido"] * 3, ["atendido", "parcial", "ausente"], ["ausente"] * 3):
        c = caso([3, 2, 1], vereditos, "x")
        assert cal.classe(c, limiares, "atuais", False) == correcao.classificar(
            cal.nota([3, 2, 1], vereditos)
        )


def test_porta_so_detalhe_vira_incorreta(cal):
    c = caso([1, 3, 1, 1], ["atendido", "ausente", "atendido", "atendido"], "x")
    assert cal.classe(c, (0.1, 0.3, 0.8), "atuais", False) == "parcialmente_correta"
    assert cal.classe(c, (0.1, 0.3, 0.8), "atuais", True) == "incorreta"


def test_porta_igual_a_da_producao(cal):
    from src.agente_gerador.models import AvaliacaoCriterio

    for pesos, vereditos in [
        ([3, 2, 1], ["ausente", "atendido", "atendido"]),
        ([3, 2, 1], ["ausente", "ausente", "atendido"]),
        ([2, 1, 1], ["ausente", "atendido", "parcial"]),
        ([1, 1], ["ausente", "atendido"]),
        ([2, 2, 1], ["atendido", "errado", "atendido"]),
        ([3, 2, 1], ["errado", "atendido", "atendido"]),
        ([2, 1, 1], ["atendido", "atendido", "errado"]),
        ([3, 2, 1], ["errado", "errado", "atendido"]),
    ]:
        av = [
            AvaliacaoCriterio(numero=i, descricao="c", peso=p, veredito=v, evidencia="")
            for i, (p, v) in enumerate(zip(pesos, vereditos), start=1)
        ]
        assert cal.classe(caso(pesos, vereditos, "x"), cal.EM_USO, "atuais", True) == (
            correcao.classificar_avaliacoes(av)
        )


def test_kappa_quadratico(cal):
    assert cal.kappa_quadratico([("correta", "correta"), ("incorreta", "incorreta")]) == 1.0
    perto = cal.kappa_quadratico(
        [("correta", "parcialmente_correta"), ("incorreta", "incorreta"), ("correta", "correta")]
    )
    longe = cal.kappa_quadratico(
        [("correta", "incorreta"), ("incorreta", "incorreta"), ("correta", "correta")]
    )
    assert longe < perto < 1.0


def test_calibrar_acha_limiar_que_separa_os_casos(cal):
    casos = [
        caso([1, 1], ["atendido", "atendido"], "correta"),
        caso([1, 1], ["atendido", "ausente"], "parcialmente_correta"),
        caso([1, 1, 1, 1], ["atendido", "ausente", "ausente", "ausente"], "parcialmente_incorreta"),
        caso([1, 1], ["ausente", "ausente"], "incorreta"),
    ]
    resultado = cal.calibrar(casos, "atuais", False, passo=0.05)
    assert resultado["melhor"][0] == 4
    assert cal.medir(casos, resultado["centro"], "atuais", False)["acertos"] == 4
    assert resultado["centro"][2] <= cal.TETO_CORRETA


def test_relatorio_roda_nos_conjuntos_reais(cal):
    texto = cal.relatorio(cal.carregar_casos(cal.DEV), cal.carregar_casos(cal.TESTE), 0.05)
    assert "| atuais | não |" in texto
