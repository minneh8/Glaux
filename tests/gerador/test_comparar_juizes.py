"""Testes de scripts/comparar_juizes.py (sem rede, sem LLM)."""

import importlib.util
import json
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "comparar_juizes.py"


@pytest.fixture(scope="module")
def cj():
    spec = importlib.util.spec_from_file_location("comparar_juizes", SCRIPT)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


ROTULOS = {
    "r1": {"pesos": [2, 1], "crit": ["atendido", "atendido"], "holistico": "correta",
           "regra": "correta"},
    "r2": {"pesos": [2, 1], "crit": ["ausente", "ausente"], "holistico": "incorreta",
           "regra": "incorreta"},
    "r3": {"pesos": [2, 1], "crit": ["parcial", "ausente"], "holistico": "parcialmente_correta",
           "regra": "parcialmente_correta"},
}


def linha(id_, juiz, crit, baixa=False):
    return {"id": id_, "juiz": juiz, "crit_juiz": crit, "baixa": baixa, "segundos": 1.0}


def juiz(*linhas):
    return {"linhas": {x["id"]: x for x in linhas}, "contagem": {"chamadas": 6}}


def test_compara_so_as_respostas_dos_dois(cj):
    a = juiz(
        linha("r1", "correta", ["atendido", "atendido"]),
        linha("r2", "parcialmente_correta", ["atendido", "ausente"], baixa=True),
        linha("r3", "parcialmente_correta", ["parcial", "ausente"]),
    )
    b = juiz(
        linha("r1", "parcialmente_correta", ["atendido", "ausente"]),
        linha("r2", "incorreta", ["ausente", "ausente"]),
    )
    r = cj.comparar(a, b, ROTULOS)
    assert r["ids"] == ["r1", "r2"]
    assert r["a"]["holistico"] == 1 and r["b"]["holistico"] == 1
    assert r["a"]["incorretas_aprovadas"] == 1 and r["a"]["erros_pegos"] == 1
    assert r["a"]["brando"] == 1 and r["b"]["rigido"] == 1
    assert r["b"]["abaixo"] == 1 and r["a"]["acima"] == 1
    assert (r["so_a"], r["so_b"]) == (1, 1)
    assert [d[0] for d in r["discordam"]] == ["r1", "r2"]
    texto = cj.relatorio(r, ("A", "B"), ({"chamadas": 6}, {}))
    assert "| `r1` | correta | **correta** | parcialmente_correta |" in texto


def test_roda_nos_arquivos_reais(cj, tmp_path):
    raiz = SCRIPT.parents[1]
    ckpt = raiz / "avaliacao" / "dev_120b_4classes.json"
    rotulos = cj.carregar_rotulos(raiz / "avaliacao" / "correcao_dataset_dev.json")
    r = cj.comparar(cj.carregar_juiz(ckpt), cj.carregar_juiz(ckpt), rotulos)
    assert len(r["ids"]) == 32 and r["discordam"] == [] and r["p"] == 1.0
    assert json.loads(ckpt.read_text())["contagem"]["chamadas"] > 0
