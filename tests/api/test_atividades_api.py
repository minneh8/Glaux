"""Classificação das atividades na API: prazos, notas, pesos, override manual e cache da LLM."""

import json

from src.agente_canvas.classificar_atividades import Classificacao

from .conftest import CURSO, _iso, pessoal

MID = str(CURSO)


def _gravar_atividades(tmp_path, aplicar=True):
    atividades = [
        {"id": 1, "nome": "Prova 1", "grupo_id": 10, "submission_types": ["on_paper"], "points_possible": 10,
         "due_at": _iso(5), "envio": None},
        {"id": 2, "nome": "Lista 1 - SQL", "grupo_id": 20, "submission_types": ["online_upload"],
         "points_possible": 10, "due_at": _iso(-3),
         "envio": {"estado": "graded", "enviado_em": _iso(-4), "nota": 8, "avaliado_em": _iso(-1)}},
        {"id": 3, "nome": "MÉDIA FINAL", "grupo_id": 20, "submission_types": ["none"], "points_possible": 10,
         "due_at": _iso(0.2), "envio": {"estado": "graded", "nota": 7.5, "avaliado_em": _iso(-0.5)}},
        {"id": 4, "nome": "Média das notas", "grupo_id": 20, "submission_types": ["online_text_entry"],
         "points_possible": 10, "due_at": _iso(1), "envio": None},
    ]
    dados = {"aplicar_pesos_grupos": aplicar,
             "grupos": [{"id": 10, "nome": "Provas", "peso": 60}, {"id": 20, "nome": "Trabalhos", "peso": 40}],
             "atividades": atividades}
    (pessoal(tmp_path) / "atividades.json").write_text(json.dumps(dados), encoding="utf-8")


def test_media_consolidada_nao_vira_prazo_nem_evento(cliente, tmp_path):
    _gravar_atividades(tmp_path)
    m = cliente.get(f"/api/materias/{MID}").json()
    titulos = {p["titulo"]: p for p in m["prazos"]}
    assert "MÉDIA FINAL" not in titulos
    assert titulos["Prova 1"]["tipo"] == "prova" and titulos["Prova 1"]["categoria"] == "avaliacao"
    assert titulos["Lista 1 - SQL"]["entregue"] is True
    eventos = cliente.get("/api/eventos").json()
    assert not any("MÉDIA" in e["title"] for e in eventos)
    prova = next(e for e in eventos if e["type"] == "prova")
    assert prova["atividadeId"] == f"{MID}-1"


def test_desempenho_com_pesos_reais_e_media_publicada(cliente, tmp_path):
    _gravar_atividades(tmp_path)
    b = cliente.get("/api/desempenho/base").json()
    assert [a["nome"] for a in b["avaliacoes"]] == ["Lista 1 - SQL"]
    assert b["mediasPublicadas"] == [{"id": f"{MID}-3", "materiaId": MID, "nome": "Média final", "nota": 7.5,
                                      "data": b["mediasPublicadas"][0]["data"]}]
    pesos = {p["nome"]: p["peso"] for p in b["plano"] if p["materiaId"] == MID}
    # Provas 60%; Trabalhos 40% dividido entre a lista e o item ambíguo (palpite: tarefa).
    assert pesos == {"Prova 1": 0.6, "Lista 1 - SQL": 0.2, "Média das notas": 0.2}
    assert b["pesosFonte"][MID] == "canvas"


def test_sem_pesos_de_grupo_divide_igual(cliente, tmp_path):
    _gravar_atividades(tmp_path, aplicar=False)
    b = cliente.get("/api/desempenho/base").json()
    pesos = {p["nome"]: p["peso"] for p in b["plano"] if p["materiaId"] == MID}
    assert set(pesos.values()) == {round(1 / 3, 4)}
    assert b["pesosFonte"][MID] == "igual"


def test_override_manual(cliente, tmp_path):
    _gravar_atividades(tmp_path)
    r = cliente.patch(f"/api/atividades/{MID}-4", json={"categoria": "nota_consolidada"})
    assert r.status_code == 200
    assert r.json()["origem"] == "manual" and r.json()["categoria"] == "nota_consolidada"
    m = cliente.get(f"/api/materias/{MID}").json()
    assert "Média das notas" not in {p["titulo"] for p in m["prazos"]}
    lista = cliente.get(f"/api/materias/{MID}/atividades").json()
    assert {a["nome"]: a["origem"] for a in lista}["Média das notas"] == "manual"


def test_override_valida_categoria_e_id(cliente, tmp_path):
    _gravar_atividades(tmp_path)
    assert cliente.patch(f"/api/atividades/{MID}-4", json={"categoria": "outra"}).status_code == 422
    assert cliente.patch(f"/api/atividades/{MID}-999", json={"categoria": "tarefa"}).status_code == 404
    assert cliente.patch("/api/atividades/abc", json={"categoria": "tarefa"}).status_code == 404


def test_sincronizacao_pergunta_a_llm_so_uma_vez(cliente, servicos, tmp_path):
    _gravar_atividades(tmp_path)
    servicos.resposta_llm_atividade = (Classificacao("nota_consolidada", 0.9, "LLM: média"), True)
    cliente.post("/api/sync")
    assert servicos.chamadas_llm_atividade == ["Média das notas"]
    cliente.post("/api/sync")  # cache: não pergunta de novo
    assert servicos.chamadas_llm_atividade == ["Média das notas"]
    lista = {a["nome"]: a for a in cliente.get(f"/api/materias/{MID}/atividades").json()}
    assert lista["Média das notas"]["categoria"] == "nota_consolidada"
    assert lista["Média das notas"]["origem"] == "llm"


def test_erro_da_llm_nao_vai_para_o_cache(cliente, servicos, tmp_path):
    _gravar_atividades(tmp_path)
    servicos.resposta_llm_atividade = (None, False)
    cliente.post("/api/sync")
    cliente.post("/api/sync")
    assert servicos.chamadas_llm_atividade == ["Média das notas", "Média das notas"]
