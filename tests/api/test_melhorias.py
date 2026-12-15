"""Ajustes depois do teste com as contas da apresentação: nomes das matérias antes da
primeira sincronização, links do Canvas, sincronizar só os avisos e vários temas."""

import json

import pytest

from api.rotas import dividir_quantidade, juntar_temas
from src.agente_gerador.models import ResultadoGeracao
from src.state import CanvasCourse

from .conftest import CURSO, NOME_CANVAS, cadastrar, questao_me

MID = str(CURSO)
OUTRO = 202


def _resultado_job(cliente, resposta):
    assert resposta.status_code == 202, resposta.text
    return cliente.get(f"/api/jobs/{resposta.json()['job_id']}").json()


# ---------------------------------------------------------------------------
# Nome da matéria antes da primeira sincronização
# ---------------------------------------------------------------------------
def test_materia_sem_curso_json_usa_o_nome_do_canvas(app, anonimo, servicos, tmp_path):
    # Pasta local sem curso.json (ex.: dados copiados de outra máquina): antes saía "Disciplina 202".
    (tmp_path / "raw" / str(OUTRO)).mkdir(parents=True)
    servicos.cursos["token-canvas-caio"] = [CanvasCourse(id=CURSO, name=NOME_CANVAS),
                                            CanvasCourse(id=OUTRO, name="ALGORITMOS E GRAFOS - 0101-06-26-2s")]
    cadastrar(anonimo)
    nomes = {c["id"]: c["nome"] for c in anonimo.get("/api/perfil/materias").json()}
    assert not any(n.startswith("Disciplina") for n in nomes.values())
    assert "Grafos" in nomes[str(OUTRO)]
    gravado = json.loads((tmp_path / "raw" / str(OUTRO) / "curso.json").read_text(encoding="utf-8"))
    assert gravado["nome"] == "ALGORITMOS E GRAFOS - 0101-06-26-2s" and gravado["professores"] == []


def test_nome_do_canvas_nao_sobrescreve_curso_json_existente(cliente, tmp_path):
    antes = json.loads((tmp_path / "raw" / MID / "curso.json").read_text(encoding="utf-8"))
    cliente.get("/api/perfil/materias")
    assert json.loads((tmp_path / "raw" / MID / "curso.json").read_text(encoding="utf-8")) == antes


# ---------------------------------------------------------------------------
# Links do Canvas
# ---------------------------------------------------------------------------
def test_links_do_canvas_na_materia_tarefas_e_eventos(cliente, monkeypatch):
    monkeypatch.setenv("CANVAS_API_URL", "https://pucpr.instructure.com/api/v1/")
    m = cliente.get(f"/api/materias/{MID}").json()
    assert m["canvasUrl"] == f"https://pucpr.instructure.com/courses/{CURSO}"
    prova = next(p for p in m["prazos"] if p["titulo"].startswith("Prova"))
    assert prova["canvasUrl"] == f"https://pucpr.instructure.com/courses/{CURSO}/assignments/1"
    atividades = cliente.get(f"/api/materias/{MID}/atividades").json()
    assert all(a["canvasUrl"].startswith(f"https://pucpr.instructure.com/courses/{CURSO}/assignments/")
               for a in atividades)
    eventos = cliente.get("/api/eventos").json()
    do_canvas = [e for e in eventos if e["fonte"] == "canvas"]
    assert do_canvas and all(e["canvasUrl"].endswith(e["atividadeId"].split("-")[1]) for e in do_canvas)


def test_sem_canvas_api_url_nao_tem_link(cliente, monkeypatch):
    monkeypatch.delenv("CANVAS_API_URL", raising=False)
    m = cliente.get(f"/api/materias/{MID}").json()
    assert m["canvasUrl"] is None and all(p["canvasUrl"] is None for p in m["prazos"])


# ---------------------------------------------------------------------------
# Sincronizar só os avisos
# ---------------------------------------------------------------------------
def test_sincronizar_so_avisos_nao_baixa_materiais(cliente, servicos, monkeypatch):
    chamadas_sync = []
    monkeypatch.setattr(servicos, "sincronizar_curso", lambda svc, cid: chamadas_sync.append(cid) or {})
    job = _resultado_job(cliente, cliente.post("/api/sync", json={"escopo": "avisos"}))
    assert job["estado"] == "ok", job
    assert job["resultado"]["escopo"] == "avisos" and job["resultado"]["materias"] == 1
    assert servicos.chamadas_avisos == [CURSO] and chamadas_sync == []


def test_sincronizar_tudo_continua_o_padrao(cliente, servicos):
    job = _resultado_job(cliente, cliente.post("/api/sync"))
    assert job["estado"] == "ok" and servicos.chamadas_avisos == []
    assert _resultado_job(cliente, cliente.post("/api/sync", json={"escopo": "tudo"}))["estado"] == "ok"


def test_escopo_de_sync_invalido(cliente):
    assert cliente.post("/api/sync", json={"escopo": "pdfs"}).status_code == 422


# ---------------------------------------------------------------------------
# Vários temas
# ---------------------------------------------------------------------------
def test_dividir_quantidade_e_juntar_temas():
    assert dividir_quantidade(10, 3) == [4, 3, 3] and dividir_quantidade(5, 2) == [3, 2]
    assert juntar_temas(["SQL"]) == "SQL" and juntar_temas(["A", "B", "C"]) == "A, B e C"


def test_questoes_de_varios_topicos_dividem_a_quantidade(cliente, servicos):
    servicos.resultado_questoes = lambda tema: ResultadoGeracao(
        status="ok", questoes=[questao_me("q1", assunto=tema), questao_me("q2", assunto=tema)])
    job = _resultado_job(cliente, cliente.post("/api/questoes", json={
        "materia_id": MID, "topicos": ["Junções", "Índices", " junções "], "quantidade": 5}))
    assert job["estado"] == "ok", job
    s = job["resultado"]
    # Repetido sai; vieram 4 de 5, então há uma rodada extra (o fake repete e nada entra).
    assert servicos.chamadas_questoes[:2] == [("Junções", 3), ("Índices", 2)]
    assert s["topico"] == "Junções e Índices"
    ids = [q["id"] for q in s["questoes"]]
    assert len(ids) == 4 and len(set(ids)) == 4
    assert {q["assunto"] for q in s["questoes"]} == {"Junções", "Índices"}
    # As respostas continuam funcionando com os ids novos.
    r = cliente.post(f"/api/questoes/{ids[-1]}/resposta", json={"resposta": "B"})
    assert r.status_code == 200, r.text


def test_um_topico_sem_material_nao_derruba_os_outros(cliente, servicos):
    servicos.resultado_questoes = lambda tema: (
        ResultadoGeracao(status="sem_material", mensagem="Nada sobre isso.") if tema == "Grafos"
        else ResultadoGeracao(status="ok", questoes=[questao_me("q1", assunto=tema)]))
    s = _resultado_job(cliente, cliente.post("/api/questoes", json={
        "materia_id": MID, "topicos": ["Grafos", "Junções"]}))["resultado"]
    assert s["status"] == "ok" and [q["assunto"] for q in s["questoes"]] == ["Junções"]


def test_questoes_com_um_topico_continuam_iguais(cliente, servicos):
    s = _resultado_job(cliente, cliente.post("/api/questoes", json={
        "materia_id": MID, "topico": "Junções", "quantidade": 5}))["resultado"]
    assert servicos.chamadas_questoes == [("Junções", 5)] and s["topico"] == "Junções"
    assert s["questoes"][0]["id"] == f"{s['sessao_id']}-q1"


@pytest.mark.parametrize("corpo", [
    {"topicos": ["a"]}, {"topico": "a"}, {"topicos": ["A1", "B1", "C1", "D1", "E1"]},
])
def test_topicos_invalidos(cliente, corpo):
    assert cliente.post("/api/questoes", json={"materia_id": MID, **corpo}).status_code == 422


@pytest.mark.parametrize("corpo", [{}, {"topicos": []}, {"topico": ""}, {"topico": "  "}])
def test_sem_topico_vale_todos_os_temas(cliente, servicos, corpo):
    s = _resultado_job(cliente, cliente.post("/api/questoes", json={
        "materia_id": MID, "quantidade": 3, **corpo}))["resultado"]
    assert servicos.chamadas_questoes == [("", 3)] and s["topico"] == "Todos os temas"


def test_varios_topicos_levam_a_dificuldade_e_pulam_parte_zero(cliente, servicos):
    _resultado_job(cliente, cliente.post("/api/questoes", json={
        "materia_id": MID, "topicos": ["Grafos", "Junções", "Índices"], "quantidade": 2,
        "dificuldade": "dificil"}))
    assert servicos.chamadas_questoes == [("Grafos", 1), ("Junções", 1)]
    assert servicos.dificuldades == ["dificil", "dificil"]


def test_resumo_de_varios_temas(cliente, servicos):
    job = _resultado_job(cliente, cliente.post("/api/resumos", json={
        "materia_id": MID, "temas": ["Normalização", "Junções"]}))
    assert job["estado"] == "ok", job
    assert servicos.chamadas_resumo == [(CURSO, NOME_CANVAS, "Normalização e Junções")]


def test_resumo_sem_tema(cliente):
    assert cliente.post("/api/resumos", json={"materia_id": MID}).status_code == 422
    assert cliente.post("/api/resumos", json={"materia_id": MID, "temas": ["x"]}).status_code == 422


# ---------------------------------------------------------------------------
# Resumo de vários temas (ex.: "Ver resumo" depois do simulado de revisão)
# ---------------------------------------------------------------------------
def test_resumo_de_varios_temas_busca_cada_tema(cliente, servicos):
    _resultado_job(cliente, cliente.post("/api/resumos", json={
        "materia_id": MID, "temas": ["OracleDB", "Aula11 Autenticação, poolMin"]}))
    # Cada tema vai separado para o Tutor (uma busca por tema), não só a frase juntada.
    assert servicos.temas_resumo == ["OracleDB", "Aula11 Autenticação, poolMin"]


def test_resumo_que_so_recusa_nao_e_salvo(cliente, servicos):
    servicos.resumo_texto = (
        "## Visão Geral da Aula\nO material não cobre este ponto.\n\n"
        "## Conceitos-Chave\n- O material não cobre este ponto.\n\n"
        "## Fontes\n- Aula 01 - SQL.pdf, p. 3\n"
    )
    job = _resultado_job(cliente, cliente.post("/api/resumos", json={"materia_id": MID, "tema": "VPN"}))
    assert job["estado"] == "erro", job
    assert cliente.get("/api/resumos").json() == []


def test_so_recusa_aceita_resumo_com_conteudo():
    from api.rotas import so_recusa

    recusa = "O material não cobre este ponto."
    assert so_recusa("## Visão geral\nO material não cobre este ponto.", recusa)
    assert not so_recusa("## Visão geral\nJunções ligam tabelas [1].\n## Conceitos\n"
                         "O material não cobre este ponto.", recusa)


# ---------------------------------------------------------------------------
# Atividade real (questões respondidas por dia) no desempenho
# ---------------------------------------------------------------------------
def test_atividade_diaria_conta_as_respostas_reais(cliente, servicos):
    assert cliente.get("/api/desempenho/base").json()["atividadeDiaria"] == []
    servicos.resultado_questoes = ResultadoGeracao(
        status="ok", questoes=[questao_me("q1"), questao_me("q2")])
    s = _resultado_job(cliente, cliente.post("/api/questoes", json={
        "materia_id": MID, "topico": "SQL", "quantidade": 2}))["resultado"]
    for q in s["questoes"]:
        assert cliente.post(f"/api/questoes/{q['id']}/resposta", json={"resposta": "B"}).status_code == 200
    b = cliente.get("/api/desempenho/base").json()
    assert [(a["materiaId"], a["questoes"]) for a in b["atividadeDiaria"]] == [(MID, 2)]
    assert b["fontes"]["atividadeDiaria"] == "glaux"


def test_conceito_que_so_repete_o_termo_sai_do_resumo():
    from api.resumo_estruturado import explica_algo

    assert not explica_algo("LAN sem fio", "LAN sem fio.")
    assert not explica_algo("Protocolos", "Protocolos de enlace.")
    assert not explica_algo("Conexão lógica", "Conexão lógica entre processos.")
    assert explica_algo("ALOHA", "ALOHA e Ethernet como exemplos de protocolos de acesso.")
    assert explica_algo("PPP", "requisitos de projeto, incluindo enquadramento de pacote e detecção de erros.")


def test_revisao_completa_com_os_temas_que_deram_certo(cliente, servicos):
    from .test_api import _gravar_desempenho

    _gravar_desempenho({"Junções": (1, 4, ["JOIN"]), "Índices": (3, 4, ["B-tree"])})
    servicos.temas_que_falham = {"Índices"}
    contador = iter(range(100))
    servicos.resultado_questoes = lambda tema: ResultadoGeracao(status="ok", questoes=[
        questao_me(f"q{next(contador)}", assunto=tema) for _ in range(3)])
    s = _resultado_job(cliente, cliente.post("/api/questoes/revisao", json={
        "materia_id": MID, "quantidade": 5}))["resultado"]
    # 3 de Junções na 1ª rodada; Índices falhou; a rodada extra pede 2 a Junções.
    assert len(s["questoes"]) == 5
    assert servicos.chamadas_questoes == [("Junções", 3), ("Índices", 2), ("Junções", 2)]
    assert s["mensagem"] == "Sem questões de: Índices. Os outros temas completam a revisão."
