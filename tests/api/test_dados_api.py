"""Conversões da API (nomes, siglas, resumos) e a leitura de extras no CanvasService."""

import json
from datetime import datetime, timezone
from types import SimpleNamespace

from api.dados import formatar_resumo, nome_bonito, sigla_de, tipo_prazo
from api.jobs import GerenciadorJobs
from src.agente_canvas.service import CanvasService


def test_nome_bonito():
    assert nome_bonito("ESTUDOS DE BANCO DE DADOS I - PRATICA") == "Estudos de Banco de Dados I (Prática)"
    assert nome_bonito("INTRODUCAO AS TECNOLOGIAS PARA WEB") == "Introducao as Tecnologias para Web"
    assert nome_bonito("ETICA E LEGISLACAO PROFISSIONAL EM TI") == "Etica e Legislacao Profissional em TI"
    assert nome_bonito("PROJETO INTEGRADOR II - ENGENHARIA DE SOFTWARE") == \
        "Projeto Integrador II Engenharia de Software"


def test_sigla():
    assert sigla_de("ESTUDOS DE BANCO DE DADOS I") == "BD1"
    assert sigla_de("ESTUDOS DE BANCO DE DADOS I - PRATICA") == "BD1P"
    assert sigla_de("PROJETO INTEGRADOR II - ENGENHARIA DE SOFTWARE") == "PI2"
    assert sigla_de("METODOS DE ENGENHARIA DE SOFTWARE") == "MES"


def test_tipo_do_prazo():
    assert tipo_prazo("P1 - Avaliação") == "prova"
    assert tipo_prazo("Lista de exercícios 2") == "lista"
    assert tipo_prazo("Relatório do projeto") == "trabalho"


def test_formatar_resumo_mantem_texto_e_junta_fontes_repetidas():
    texto = "# 📌 Visão Geral\nTexto [a.pdf, p.1].\n\n## Algo novo\n• item"
    fontes = [{"arquivo": "a.pdf", "pagina": 1, "pagina_fim": 1},
              {"arquivo": "a.pdf", "pagina": 1, "pagina_fim": 1}]
    assert formatar_resumo(texto, fontes) == (
        "## Visão Geral da Aula\nTexto [a.pdf, p.1].\n\n## Algo novo\n- item\n\n## Fontes\n- a.pdf, p. 1"
    )


def test_job_cancelado_descarta_o_resultado():
    jobs = GerenciadorJobs(sincrono=True)
    capturado = {}

    def tarefa(job):
        capturado["job"] = job
        jobs.cancelar(job.id)  # o aluno cancelou no meio
        return {"ok": True}

    job = jobs.criar("resumo", tarefa)
    assert job.estado == "cancelado" and job.resultado is None
    assert "resultado" not in job.para_json()


class _Curso:
    id = 5
    name = "CURSO X"
    teachers = [{"display_name": "Profa. Ana"}]

    def get_assignments(self, **kwargs):
        assert kwargs == {"include": ["submission"]}
        return [
            SimpleNamespace(id=1, name="P1", points_possible=10, due_at=None,
                            submission={"score": 7.5, "graded_at": "2026-11-01T10:00:00Z"}),
            SimpleNamespace(id=2, name="Lista", points_possible=10, due_at=None, submission={"score": None}),
        ]

    apply_assignment_group_weights = True

    def get_assignment_groups(self, **kwargs):
        assert kwargs == {"include": ["assignments", "submission"]}
        return [SimpleNamespace(id=70, name="Provas", group_weight=60, assignments=[
            {"id": 1, "name": "P1", "submission_types": ["on_paper"], "points_possible": 10,
             "due_at": None, "submission": {"workflow_state": "graded", "score": 7.5}},
        ])]


class _Canvas:
    def get_course(self, course_id, **kwargs):
        assert kwargs == {"include": ["teachers"]}
        return _Curso()

    def get_announcements(self, context_codes, **kwargs):
        assert context_codes == ["course_5"] and "start_date" in kwargs
        # Sem end_date, o Canvas só devolve 28 dias a partir de start_date.
        assert kwargs["end_date"] >= datetime.now(timezone.utc).date().isoformat()
        return [SimpleNamespace(id=9, title="Aviso", message="<p>oi</p>", posted_at="2026-11-02T10:00:00Z",
                                author={"display_name": "Profa. Ana"})]


def test_salvar_extras_curso(tmp_path):
    svc = CanvasService.__new__(CanvasService)  # sem conectar ao Canvas
    svc.raw_dir = tmp_path
    svc.canvas = _Canvas()
    svc.user_id = "1"

    assert svc.salvar_extras_curso(5) == {"curso": True, "notas": True, "avisos": True, "atividades": True}
    ler = lambda nome: json.loads((tmp_path / "5" / nome).read_text(encoding="utf-8"))  # noqa: E731
    assert ler("curso.json") == {"id": 5, "nome": "CURSO X", "professores": ["Profa. Ana"]}
    assert [n["score"] for n in ler("notas.json")] == [7.5]
    assert ler("avisos.json")[0]["author"] == "Profa. Ana"
    ativ = ler("atividades.json")
    assert ativ["aplicar_pesos_grupos"] is True
    assert ativ["grupos"] == [{"id": 70, "nome": "Provas", "peso": 60}]
    assert ativ["atividades"][0]["submission_types"] == ["on_paper"]
    assert ativ["atividades"][0]["envio"]["estado"] == "graded"


def test_salvar_extras_continua_quando_uma_parte_falha(tmp_path):
    class CanvasSemAvisos(_Canvas):
        def get_announcements(self, context_codes, **kwargs):
            raise ValueError("anúncios desativados")

    svc = CanvasService.__new__(CanvasService)
    svc.raw_dir = tmp_path
    svc.canvas = CanvasSemAvisos()
    svc.user_id = "1"
    assert svc.salvar_extras_curso(5) == {"curso": True, "notas": True, "avisos": False, "atividades": True}


def test_salvar_extras_separa_o_que_e_pessoal(tmp_path):
    svc = CanvasService.__new__(CanvasService)
    svc.raw_dir = tmp_path / "raw"
    svc.pessoal_dir = tmp_path / "usuarios" / "1" / "raw"
    svc.canvas = _Canvas()
    svc.user_id = "1"
    svc.salvar_extras_curso(5)
    # Compartilhado entre os alunos do curso.
    assert sorted(p.name for p in (tmp_path / "raw" / "5").iterdir()) == ["avisos.json", "curso.json"]
    # Só do dono do token: notas e entregas.
    assert sorted(p.name for p in (tmp_path / "usuarios" / "1" / "raw" / "5").iterdir()) == ["atividades.json", "notas.json"]
