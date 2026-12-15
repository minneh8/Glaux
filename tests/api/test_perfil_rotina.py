"""Perfil do aluno (curso, semestre, média, matérias), rotina de aulas e eventos do calendário."""

import json

from .conftest import CURSO, NOME_CANVAS, _gravar, _iso, banco_do_cliente, matricular, pessoal

MID = str(CURSO)


def _segundo_curso(cliente, tmp_path, cid: int, nome: str, materiais: bool = True, tarefas=None):
    """Outra matéria do aluno: pasta compartilhada, tarefas na pasta pessoal e matrícula."""
    pasta = tmp_path / "raw" / str(cid)
    matricular(cliente, cid)
    _gravar(pasta / "curso.json", {"id": cid, "nome": nome, "professores": ["Prof"]})
    _gravar(pasta / "_arquivos.json", {"1": {"nome": "a.pdf", "categoria": "slides", "updated_at": _iso(-1)}}
            if materiais else {})
    _gravar(pessoal(tmp_path, cid) / "assignments.json", tarefas or [])


def test_salvar_perfil_e_media(cliente):
    r = cliente.put("/api/perfil", json={"curso": "Engenharia de Software", "semestre": 6,
                                         "mediaAprovacao": 5.5, "materiasAcompanhadas": [MID],
                                         "assistenteConcluido": True})
    assert r.status_code == 200, r.text
    p = r.json()
    assert (p["curso"], p["semestre"], p["mediaAprovacao"]) == ("Engenharia de Software", 6, 5.5)
    assert p["perfilCompleto"] is True and p["materiasAcompanhadas"] == [MID]
    assert cliente.get("/api/desempenho/base").json()["mediaAprovacao"] == 5.5


def test_perfil_valida_campos(cliente):
    assert cliente.put("/api/perfil", json={"semestre": 11}).status_code == 422
    assert cliente.put("/api/perfil", json={"mediaAprovacao": 12}).status_code == 422
    assert cliente.put("/api/perfil", json={"materiasAcompanhadas": ["999"]}).status_code == 422


def test_materias_desmarcadas_somem_do_app(cliente, tmp_path):
    _segundo_curso(cliente, tmp_path, 202, "218131 - REDES (MAT) 0101-06-26-2s")
    assert {m["id"] for m in cliente.get("/api/materias").json()} == {MID, "202"}
    cliente.put("/api/perfil", json={"materiasAcompanhadas": ["202"]})
    assert [m["id"] for m in cliente.get("/api/materias").json()] == ["202"]
    assert cliente.get("/api/avisos").json() == []  # o aviso era da matéria desmarcada
    # O detalhe continua abrindo (Configurações e assistente).
    assert cliente.get(f"/api/materias/{MID}").status_code == 200


def test_sugestoes_do_assistente(cliente, tmp_path):
    # Turma teórica com a mesma tarefa da prática; a prática (curso da fixture) tem materiais.
    _segundo_curso(cliente, tmp_path, 301, "218131P - PROJETO INTEGRADOR VI - ENGENHARIA DE SOFTWARE - PRÁTICA (MAT) 0102-06-26-2s",
                   materiais=False, tarefas=[{"id": 9, "name": "Relatório final", "due_at": _iso(3)}])
    _segundo_curso(cliente, tmp_path, 302, "218131 - PROJETO INTEGRADOR VI - ENGENHARIA DE SOFTWARE (MAT) 0101-06-26-2s",
                   tarefas=[{"id": 8, "name": "Relatório final", "due_at": _iso(3)}])
    _segundo_curso(cliente, tmp_path, 303, "218063 - INTRODUÇÃO ÀS TECNOLOGIAS PARA WEB (NOT) 0102-02-26-2s")
    _segundo_curso(cliente, tmp_path, 304, "PROFOCO - Canal de avisos (MAT) 0101-06-26-2s", materiais=False)
    lista = {m["id"]: m for m in cliente.get("/api/perfil/materias").json()}
    assert lista["301"]["sugerida"] is False
    assert lista["301"]["motivo"] == "turma prática sem materiais, tarefa repetida da PI6"
    assert lista["302"]["sugerida"] is True and lista["302"]["etiqueta"] is None
    assert lista["303"]["sugerida"] is True and lista["303"]["etiqueta"] == "outra turma"
    assert lista["304"]["sugerida"] is False and lista["304"]["motivo"] == "não parece ser uma disciplina"
    p = cliente.get("/api/perfil").json()
    assert p["sugestoes"] == {"curso": "Engenharia de Software", "semestre": 6}
    # As duas turmas acompanhadas: a tarefa repetida aparece uma vez só (na teórica).
    cliente.put("/api/perfil", json={"materiasAcompanhadas": ["301", "302"]})
    prazos = {m["id"]: [p["titulo"] for p in m["prazos"]] for m in cliente.get("/api/materias").json()}
    assert prazos == {"301": [], "302": ["Relatório final"]}


def test_rotina_vira_aulas_no_calendario(cliente):
    r = cliente.put("/api/rotina", json=[
        {"materiaId": MID, "dia": 1, "inicio": "19:00", "fim": "20:40", "local": "Sala 12"},
        {"materiaId": MID, "dia": 3, "inicio": "19:00", "fim": "20:40"},
    ])
    assert r.status_code == 200, r.text
    assert len(cliente.get("/api/rotina").json()) == 2
    assert cliente.get("/api/perfil").json()["temRotina"] is True
    aulas = [e for e in cliente.get("/api/eventos").json() if e["type"] == "aula"]
    assert aulas and all(e["fonte"] == "rotina" for e in aulas)
    assert {e.get("local") for e in aulas} == {"Sala 12", None}
    assert "Local: Sala 12." in next(e for e in aulas if e.get("local"))["description"]


def test_rotina_valida_horario_e_materia(cliente):
    assert cliente.put("/api/rotina", json=[{"materiaId": MID, "dia": 1, "inicio": "20:00", "fim": "19:00"}]
                       ).status_code == 422
    assert cliente.put("/api/rotina", json=[{"materiaId": "999", "dia": 1, "inicio": "19:00", "fim": "20:00"}]
                       ).status_code == 422
    assert cliente.put("/api/rotina", json=[{"materiaId": MID, "dia": 7, "inicio": "19:00", "fim": "20:00"}]
                       ).status_code == 422


def test_calendario_sem_eventos_de_exemplo(cliente):
    eventos = cliente.get("/api/eventos").json()
    assert {e["type"] for e in eventos} <= {"prova", "revisao", "entrega"}
    assert not any(e["fonte"] == "mock" for e in eventos)
    entregas = [e for e in eventos if e["type"] == "entrega"]
    assert {e["title"] for e in entregas} == {"Lista 1 - SQL", "Projeto final"}
    assert all(e["atividadeId"].startswith(f"{MID}-") for e in entregas)


def test_componente_da_nota_conta_na_media_mas_nao_vira_prazo(cliente, tmp_path):
    dados = {"aplicar_pesos_grupos": False, "grupos": [], "atividades": [
        {"id": 1, "nome": "D: Participação fazendo perguntas", "submission_types": ["none"],
         "points_possible": 10, "due_at": _iso(2), "envio": {"estado": "graded", "nota": 9}},
        {"id": 2, "nome": "Lista 1", "submission_types": ["online_upload"], "points_possible": 10,
         "due_at": _iso(4), "envio": None},
    ]}
    (pessoal(tmp_path) / "atividades.json").write_text(json.dumps(dados), encoding="utf-8")
    m = cliente.get(f"/api/materias/{MID}").json()
    assert [p["titulo"] for p in m["prazos"]] == ["Lista 1"]
    b = cliente.get("/api/desempenho/base").json()
    assert {p["nome"]: p["categoria"] for p in b["plano"]} == {
        "D: Participação fazendo perguntas": "componente_nota", "Lista 1": "tarefa"}
    assert [a["nome"] for a in b["avaliacoes"]] == ["D: Participação fazendo perguntas"]
    assert not any("Participação" in e["title"] for e in cliente.get("/api/eventos").json())


def test_nome_canvas_da_fixture():
    assert "PRATICA" in NOME_CANVAS


def test_materia_nova_depois_da_escolha_aparece_sozinha(cliente, tmp_path):
    _segundo_curso(cliente, tmp_path, 202, "218131 - REDES (MAT) 0101-06-26-2s")
    cliente.put("/api/perfil", json={"materiasAcompanhadas": [MID]})  # desmarcou a 202
    assert [m["id"] for m in cliente.get("/api/materias").json()] == [MID]
    # Uma sincronização depois traz a 203: ela aparece sem o aluno ter de marcar.
    _segundo_curso(cliente, tmp_path, 203, "218063 - INTRODUÇÃO ÀS TECNOLOGIAS PARA WEB (NOT) 0102-02-26-2s")
    assert {m["id"] for m in cliente.get("/api/materias").json()} == {MID, "203"}
    assert cliente.get("/api/perfil").json()["materiasAcompanhadas"] == [MID, "203"]
    lista = {m["id"]: m["acompanhada"] for m in cliente.get("/api/perfil/materias").json()}
    assert lista == {MID: True, "202": False, "203": True}
    # Desmarcar a 203 agora vale: ela já é conhecida.
    cliente.put("/api/perfil", json={"materiasAcompanhadas": [MID]})
    assert [m["id"] for m in cliente.get("/api/materias").json()] == [MID]


def test_perfil_antigo_sem_registro_mostra_as_nao_marcadas(cliente, tmp_path):
    from api.dados import KV_MATERIAS_CONHECIDAS

    _segundo_curso(cliente, tmp_path, 202, "218131 - REDES (MAT) 0101-06-26-2s")
    cliente.put("/api/perfil", json={"materiasAcompanhadas": [MID]})
    banco_do_cliente(cliente).kv_set(KV_MATERIAS_CONHECIDAS, None)  # perfil de antes da mudança
    assert {m["id"] for m in cliente.get("/api/materias").json()} == {MID, "202"}
