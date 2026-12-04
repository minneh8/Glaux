"""O gerador dentro da esteira (src/graph.py): o grafo e a opção --questoes.

Só compila o grafo e lê as opções; nada chama Canvas, RAG ou LLM.
"""

import pytest

from src import graph
from src.agente_gerador.service import TETO_QUESTOES


def test_grafo_compila_com_o_gerador_ligado_ao_orquestrador():
    """Desde o merge do orquestrador, todo agente sai dele e volta para ele.

    A ordem (por exemplo, tutor antes do gerador) é decidida pelo plano do
    OrchestratorService, não por arestas fixas.
    """
    desenho = graph.build_glaux_graph().get_graph()
    arestas = {(aresta.source, aresta.target) for aresta in desenho.edges}

    assert "question_generator_agent" in desenho.nodes
    assert ("orchestrator", "question_generator_agent") in arestas
    assert ("question_generator_agent", "orchestrator") in arestas
    assert ("question_generator_agent", "__end__") not in arestas
    assert ("orchestrator", "__end__") in arestas


def test_roteamento_do_orquestrador_chega_ao_gerador():
    from src.agente_orquestrador.node import route_from_orchestrator
    from src.state import GlauxState

    estado = GlauxState(user_id="u", next_node="question_generator_agent")
    assert route_from_orchestrator(estado) == "question_generator_agent"
    assert route_from_orchestrator(GlauxState(user_id="u")) == "END"


@pytest.mark.parametrize(
    ("argumentos", "erro"),
    [
        (["--questoes", "3"], "--questoes exige --tema e --curso"),
        (["--questoes", "3", "--tema", "overfitting"], "--questoes exige --tema e --curso"),
        (["--questoes", "3", "--curso", "42"], "--questoes exige --tema e --curso"),
        (["--questoes", "0", "--tema", "overfitting", "--curso", "42"], f"de 1 a {TETO_QUESTOES}"),
        (
            ["--questoes", str(TETO_QUESTOES + 1), "--tema", "overfitting", "--curso", "42"],
            f"de 1 a {TETO_QUESTOES}",
        ),
    ],
)
def test_opcao_questoes_invalida_para_antes_da_esteira(monkeypatch, capsys, argumentos, erro):
    def nao_deve_rodar():
        raise AssertionError("a esteira não deveria rodar")

    monkeypatch.setattr(graph, "build_glaux_graph", nao_deve_rodar)
    monkeypatch.setattr("sys.argv", ["graph.py", *argumentos])

    with pytest.raises(SystemExit) as saida:
        graph.main()

    assert saida.value.code == 2  # código do argparse para opção inválida
    assert erro in capsys.readouterr().err
