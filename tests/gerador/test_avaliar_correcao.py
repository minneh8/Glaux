"""Testes de scripts/avaliar_correcao.py: checkpoint e retomada, com juiz falso e sem rede."""

import importlib.util
import json
from pathlib import Path

import pytest
from dubles_gerador import LLMFalso
from src.agente_gerador.service import RespostaLLM

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "avaliar_correcao.py"


def carregar_script():
    """Importa o script pelo caminho (scripts/ não é um pacote Python)."""
    spec = importlib.util.spec_from_file_location("avaliar_correcao", SCRIPT)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def conjunto(tmp_path: Path) -> Path:
    """Uma questão com 3 respostas: duas com texto e uma em branco (sem chamar o juiz)."""
    questao = {
        "id": "qx",
        "tipo": "dissertativa",
        "assunto": "tema",
        "fonte": {"lista": "L", "questao": 1},
        "enunciado": "Explique o tema.",
        "resposta_esperada": "Ideia A e ideia B.",
        "criterios": [
            {"descricao": "Diz a ideia A", "peso": 2, "exemplos": []},
            {"descricao": "Diz a ideia B", "peso": 1, "exemplos": []},
        ],
        "trecho_referencia": {"arquivo": "a.pdf", "pagina": 1, "pagina_fim": 1, "texto": "AB"},
        "respostas": [
            {
                "id": f"qx_{i}",
                "categoria": cat,
                "texto": texto,
                "rotulo": {"criterios": ["atendido", "atendido"], "classificacao": "correta"},
            }
            for i, (cat, texto) in enumerate(
                [
                    ("correta", "A ideia A é x e a ideia B é y."),
                    ("correta", "ideia A e ideia B"),
                    ("em_branco", ""),
                ],
                start=1,
            )
        ],
    }
    caminho = tmp_path / "ds.json"
    caminho.write_text(json.dumps({"questoes": [questao]}), encoding="utf-8")
    return caminho


def saida_boa(evidencia_a: str, evidencia_b: str) -> RespostaLLM:
    itens = [
        {"numero": 1, "veredito": "atendido", "evidencia": evidencia_a, "justificativa": "ok"},
        {"numero": 2, "veredito": "atendido", "evidencia": evidencia_b, "justificativa": "ok"},
    ]
    return RespostaLLM(json.dumps({"criterios": itens}), "stop")


def test_checkpoint_e_gravado_a_cada_resposta_e_retomado(tmp_path):
    script = carregar_script()
    ds, ck = conjunto(tmp_path), tmp_path / "ck.json"
    llm = LLMFalso(saida_boa("ideia A é x", "ideia B é y"), saida_boa("ideia A", "ideia B"))
    interrompido = script.avaliar("m", 1, ds, ids={"qx_1", "qx_2"}, checkpoint=ck, chamar=llm)
    assert [x["id"] for x in interrompido["linhas"]] == ["qx_1", "qx_2"]
    salvo = json.loads(ck.read_text(encoding="utf-8"))
    assert [x["id"] for x in salvo["linhas"]] == ["qx_1", "qx_2"]
    assert len(salvo["detalhes"]) == 2

    # Segunda execução, com todas as respostas: só a que falta (em branco) é processada.
    semchamada = LLMFalso()  # falha o teste se o juiz for chamado de novo
    final = script.avaliar("m", 1, ds, checkpoint=ck, chamar=semchamada)
    assert [x["id"] for x in final["linhas"]] == ["qx_1", "qx_2", "qx_3"]
    assert final["linhas"][2]["juiz"] == "incorreta"
    assert len(final["detalhes"]) == 3


def test_sem_checkpoint_nada_e_gravado(tmp_path):
    script = carregar_script()
    ds = conjunto(tmp_path)
    llm = LLMFalso(saida_boa("ideia A é x", "ideia B é y"))
    script.avaliar("m", 1, ds, ids={"qx_1"}, chamar=llm)
    assert list(tmp_path.glob("*.json")) == [ds]


def test_checkpoint_inexistente_comeca_do_zero(tmp_path):
    script = carregar_script()
    assert script.carregar_checkpoint(tmp_path / "nao_existe.json") == {
        "linhas": [],
        "detalhes": [],
        "contagem": {},
    }
    assert script.carregar_checkpoint(None)["linhas"] == []


def test_gravacao_atomica_nao_deixa_arquivo_temporario(tmp_path):
    script = carregar_script()
    ck = tmp_path / "ck.json"
    script.gravar_checkpoint(ck, {"linhas": [], "detalhes": [], "contagem": {"chamadas": 3}})
    assert json.loads(ck.read_text(encoding="utf-8"))["contagem"] == {"chamadas": 3}
    assert not list(tmp_path.glob("*.tmp"))


@pytest.mark.parametrize("opcao", ["--checkpoint", "--dataset", "--ids", "--detalhes"])
def test_script_expoe_as_opcoes(opcao):
    assert opcao in SCRIPT.read_text(encoding="utf-8")
