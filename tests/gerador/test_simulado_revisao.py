"""Simulado de revisão: foco no prompt, divisão da quantidade e montagem por tema."""

import json

import pytest
from dubles_gerador import TRECHOS, BuscarFalso, LLMFalso, questao_multipla, resposta
from src import performance_store
from src.agente_gerador import node, service
from src.agente_gerador.service import gerar_questoes
from src.interface import acoes
from src.state import GlauxState


def foco(texto):
    return json.loads(texto.split("<foco>")[1].split("</foco>")[0])


def test_foco_vai_no_pedido(buscar):
    llm = LLMFalso(resposta(questao_multipla(1)))
    gerar_questoes("overfitting", 42, 1, ("multipla_escolha",), buscar=buscar,
                   chamar_llm=llm, foco=["regularização", "variância"])
    assert foco(llm.chamadas[0][1]["content"]) == ["regularização", "variância"]


def test_sem_foco_a_tag_nao_aparece(buscar):
    llm = LLMFalso(resposta(questao_multipla(1)))
    gerar_questoes("overfitting", 42, 1, ("multipla_escolha",), buscar=buscar, chamar_llm=llm)
    assert "<foco>" not in llm.chamadas[0][1]["content"]


def test_no_passa_o_foco_do_estado(monkeypatch):
    llm = LLMFalso(resposta(questao_multipla(1)))
    monkeypatch.setattr(node, "gerar_questoes", lambda *a, **k: service.gerar_questoes(
        *a, buscar=BuscarFalso(TRECHOS), chamar_llm=llm, **k))
    saida = node.gerador_questoes_node(GlauxState(
        user_id="u", tema="overfitting", curso_alvo=42, quantidade_questoes=1,
        foco_assuntos=["regularização"]))
    assert saida["generation_status"] == "ok"
    assert foco(llm.chamadas[0][1]["content"]) == ["regularização"]


@pytest.mark.parametrize("quantidade,partes,esperado", [
    (5, 3, [2, 2, 1]), (6, 3, [2, 2, 2]), (5, 1, [5]), (2, 2, [1, 1]), (10, 3, [4, 3, 3]),
])
def test_dividir_quantidade(quantidade, partes, esperado):
    assert acoes.dividir_quantidade(quantidade, partes) == esperado
    assert sum(acoes.dividir_quantidade(quantidade, partes)) == quantidade


# --- gerar_simulado_revisao -------------------------------------------------------


def registrar(tmp_path, por_tema):
    performance_store.registrar_desempenho_simulado(
        42, 5.0, [], processed_dir=str(tmp_path), por_tema=por_tema)


def questao(i):
    return {"id": f"q{i}", "tipo": "multipla_escolha", "enunciado": f"E{i}"}


class ExecutarFalso:
    def __init__(self, falhar=()):
        self.pedidos = []
        self.falhar = set(falhar)

    def __call__(self, acao, curso_id, **kw):
        self.pedidos.append(kw)
        if kw["tema"] in self.falhar:
            return {"erro": None, "resultados": {"gerador": {
                "status": "sem_material", "mensagem": "sem material"}}}
        n = kw["quantidade"]
        return {"erro": None, "resultados": {"gerador": {
            "status": "ok", "questoes": [questao(i) for i in range(1, n + 1)]}}}


POR_TEMA = {
    "Camada de Rede": {"pontos": 1.0, "n": 4, "assuntos_errados": ["roteamento"]},
    "Modelo OSI": {"pontos": 2.0, "n": 4, "assuntos_errados": ["sessão"]},
    "Camada de Enlace": {"pontos": 3.0, "n": 4, "assuntos_errados": []},
    "TCP": {"pontos": 3.6, "n": 4, "assuntos_errados": ["janela"]},
    "Ethernet": {"pontos": 4.0, "n": 4, "assuntos_errados": []},  # média 10: não é fraco
}


def test_sem_temas_fracos_devolve_aviso_sem_gerar(tmp_path):
    executar = ExecutarFalso()
    res = acoes.gerar_simulado_revisao(42, 5, processed_dir=str(tmp_path), executar=executar)
    assert res["erro"] == acoes.MSG_SEM_TEMAS_FRACOS
    assert executar.pedidos == []


def test_pega_os_3_piores_divide_e_manda_o_foco(tmp_path):
    registrar(tmp_path, POR_TEMA)
    executar = ExecutarFalso()
    res = acoes.gerar_simulado_revisao(42, 5, "dificil", processed_dir=str(tmp_path),
                                       executar=executar)
    assert res["erro"] is None and res["falhas"] == []
    assert res["temas"] == ["Camada de Rede", "Modelo OSI", "Camada de Enlace"]
    assert [p["quantidade"] for p in executar.pedidos] == [2, 2, 1]
    assert executar.pedidos[0]["foco"] == ["roteamento"]
    assert all(p["dificuldade"] == "dificil" for p in executar.pedidos)
    assert [q["id"] for q in res["questoes"]] == ["q1", "q2", "q3", "q4", "q5"]


def test_quantidade_menor_que_os_temas_usa_so_os_primeiros(tmp_path):
    registrar(tmp_path, POR_TEMA)
    executar = ExecutarFalso()
    res = acoes.gerar_simulado_revisao(42, 2, processed_dir=str(tmp_path), executar=executar)
    assert res["temas"] == ["Camada de Rede", "Modelo OSI"]
    assert [p["quantidade"] for p in executar.pedidos] == [1, 1]


def test_tema_que_falha_vai_para_falhas_e_os_outros_sao_entregues(tmp_path):
    registrar(tmp_path, POR_TEMA)
    executar = ExecutarFalso(falhar={"Modelo OSI"})
    res = acoes.gerar_simulado_revisao(42, 5, processed_dir=str(tmp_path), executar=executar)
    assert res["falhas"] == [{"tema": "Modelo OSI", "mensagem": "sem material"}]
    assert len(res["questoes"]) == 3
    assert [q["id"] for q in res["questoes"]] == ["q1", "q2", "q3"]


def test_sem_cota_para_todos_os_temas_nao_gera_nenhum(tmp_path, monkeypatch):
    from src import cota_groq

    registrar(tmp_path, POR_TEMA)
    # Saldo para 2 gerações, mas a revisão precisa de 3.
    monkeypatch.setenv("GROQ_TPD", str(service.CUSTO_GERACAO_ESTIMADO * 2))
    executar = ExecutarFalso()
    res = acoes.gerar_simulado_revisao(42, 5, processed_dir=str(tmp_path), executar=executar)
    assert res["erro"] == service.MENSAGEM_SEM_COTA
    assert executar.pedidos == []
    assert cota_groq.gasto_hoje(service.MODELO) == 0
