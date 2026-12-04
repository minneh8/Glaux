"""Testes de scripts/comparar_limiares.py (sem rede, sem LLM)."""

import argparse
import importlib.util
import json
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "comparar_limiares.py"
A, B = (0.15, 0.30, 0.80), (0.20, 0.40, 0.80)


@pytest.fixture(scope="module")
def cmp():
    spec = importlib.util.spec_from_file_location("comparar_limiares", SCRIPT)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def caso(id_, pesos, vereditos, alvo):
    return {"id": id_, "conjunto": "x", "pesos": pesos, "vereditos": vereditos, "alvo": alvo}


def test_so_as_notas_entre_os_limiares_dividem_os_trios(cmp):
    casos = [
        caso(
            "meio",
            [3, 2, 1, 1],
            ["parcial", "ausente", "atendido", "ausente"],
            "parcialmente_incorreta",
        ),
        caso("alto", [1, 1], ["atendido", "atendido"], "correta"),
        caso("zero", [1, 1], ["ausente", "ausente"], "incorreta"),
    ]
    r = cmp.comparar(casos, [A, B])
    assert [d["caso"]["id"] for d in r["divergentes"]] == ["meio"]  # nota 0,36
    assert r["resumo"][A]["acertos"] == 2
    assert r["resumo"][B]["acertos"] == 3
    assert r["pares"][A, B][:2] == (0, 1)


def test_teste_do_sinal(cmp):
    assert cmp.teste_do_sinal(0, 0) == 1.0
    assert cmp.teste_do_sinal(3, 3) == 1.0
    assert cmp.teste_do_sinal(0, 6) == pytest.approx(2 / 64)
    assert cmp.teste_do_sinal(2, 7) == pytest.approx(2 * (1 + 9 + 36) / 512)


def test_trio_aceita_virgula_e_barra(cmp):
    assert cmp._trio("0.15,0.30,0.80") == A
    assert cmp._trio("0,20/0,40/0,80") == B
    with pytest.raises(argparse.ArgumentTypeError):
        cmp._trio("0.4,0.3,0.8")


def _conjunto(tmp_path: Path) -> Path:
    dados = {
        "questoes": [
            {
                "enunciado": "Explique.",
                "criterios": [{"peso": 1}, {"peso": 1}],
                "respostas": [
                    {
                        "id": "r1",
                        "texto": "texto 1",
                        "rotulo": {
                            "criterios": ["atendido", "ausente"],
                            "holistico": "parcialmente_correta",
                        },
                    },
                    {
                        "id": "r2",
                        "texto": "texto 2",
                        "rotulo": {"criterios": ["ausente", "ausente"], "holistico": "incorreta"},
                    },
                ],
            }
        ]
    }
    caminho = tmp_path / "ds.json"
    caminho.write_text(json.dumps(dados), encoding="utf-8")
    return caminho


def test_rotulagem_cega_ida_e_volta(cmp, tmp_path):
    ds = _conjunto(tmp_path)
    planilha = tmp_path / "rotulagem.csv"
    assert cmp.exportar_rotulagem([ds], planilha) == 2
    texto = planilha.read_text(encoding="utf-8-sig")
    assert "holistico" not in texto and "atendido" not in texto  # nada de rótulo nem veredito
    assert "r1" not in texto  # id real escondido
    preenchida = texto.replace("texto 1;", "texto 1;Parcialmente Incorreta").replace(
        "texto 2;", "texto 2;incorreta"
    )
    planilha.write_text(preenchida, encoding="utf-8-sig")
    assert cmp.importar_rotulagem(planilha, [ds]) == 2
    rotulos = {r["id"]: r["rotulo"] for r in json.loads(ds.read_text())["questoes"][0]["respostas"]}
    assert rotulos["r1"]["holistico_2"] == "parcialmente_incorreta"
    assert cmp.concordancia_rotuladores([ds]).startswith("Concordância entre os rotuladores: 1/2")


def test_importar_recusa_classe_desconhecida(cmp, tmp_path):
    ds = _conjunto(tmp_path)
    planilha = tmp_path / "r.csv"
    cmp.exportar_rotulagem([ds], planilha)
    planilha.write_text(
        planilha.read_text(encoding="utf-8-sig").replace("texto 1;", "texto 1;meio certa"),
        encoding="utf-8-sig",
    )
    with pytest.raises(ValueError):
        cmp.importar_rotulagem(planilha, [ds])


def test_vereditos_do_juiz_substituem_os_humanos(cmp, tmp_path):
    ds = _conjunto(tmp_path)
    ckpt = tmp_path / "ckpt.json"
    ckpt.write_text(json.dumps({"linhas": [{"id": "r1", "crit_juiz": ["atendido", "atendido"]}]}))
    casos = cmp.carregar([ds], "holistico", cmp.carregar_juiz([ckpt]))
    assert [(c["id"], c["vereditos"]) for c in casos] == [("r1", ["atendido", "atendido"])]


def test_relatorio_roda_nos_conjuntos_reais(cmp):
    casos = cmp.carregar(cmp.DATASETS, "holistico", None)
    texto = cmp.relatorio(casos, cmp.TRIOS, "holistico", "humanos")
    assert "Respostas em que os trios discordam" in texto


def test_importar_planilha_salva_pelo_excel_em_cp1252(cmp, tmp_path):
    ds = _conjunto(tmp_path)
    planilha = tmp_path / "excel.csv"
    cmp.exportar_rotulagem([ds], planilha)
    texto = planilha.read_text(encoding="utf-8-sig")
    texto = texto.replace("texto 1;", "texto 1;incorreta").replace("texto 2;", "texto 2;incorreta")
    planilha.write_bytes(texto.replace("\n", "\r\n").encode("cp1252"))
    assert cmp.importar_rotulagem(planilha, [ds]) == 2
