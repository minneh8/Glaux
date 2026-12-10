"""Armazém no MongoDB: Agente Canvas (estado incremental, tarefas, notas, avisos) e desempenho.

Usa os mesmos dublês do Canvas de tests/test_incremental.py e tests/api/test_dados_api.py.
A lógica de parada do download incremental é a mesma: aqui só muda onde o estado fica.
"""

import json

import mongomock
import pytest

from src.agente_canvas.catalogo import EstadoAluno
from src.agente_canvas.service import CanvasService
from src.db.banco_mongo import BancoMongo
from src.db.conexao import criar_indices
from src.performance_store import registrar_desempenho_simulado
from tests.api.test_dados_api import _Canvas
from tests.test_incremental import CURSO, CanvasFalso, Interrompido, llm_simulada


@pytest.fixture
def banco():
    db = mongomock.MongoClient(tz_aware=True)["glaux_teste"]
    criar_indices(db)
    return BancoMongo(db)


@pytest.fixture
def armazem(banco):
    return banco.do_usuario(1).armazem()


@pytest.fixture
def canvas():
    c = CanvasFalso()
    c.adicionar(1, "aula01.pdf", "2026-09-01T10:00:00Z", "Slides de Aula")
    c.adicionar(2, "aula02.pdf", "2026-09-08T10:00:00Z", "Slides de Aula")
    c.adicionar(3, "lista_exercicios_01.pdf", "2026-10-01T10:00:00Z", "Atividade de Entrega")
    c.adicionar(4, "Material de Apoio GP.pdf", "2026-10-05T10:00:00Z")
    c.adicionar(5, "template_relatorio.docx", "2026-10-06T10:00:00Z", "Trabalho do Curso")
    return c


def _servico(tmp_path, canvas, armazem):
    svc = CanvasService(api_url="https://canvas.test", api_key="token_fake",
                        raw_dir=str(tmp_path / "raw"), state_dir=str(tmp_path / "estado"),
                        pessoal_dir=str(tmp_path / "pessoal"), classificador_llm=llm_simulada(),
                        armazem=armazem)
    svc.canvas = canvas
    return svc


# --- estado incremental --------------------------------------------------------------
def test_sincronizacao_grava_estado_e_tarefas_no_banco(tmp_path, canvas, armazem, banco):
    r = _servico(tmp_path, canvas, armazem).sincronizar_curso(CURSO)
    assert r["estado_gravado"] and r["mudou"]
    # Mesmo formato que o JSON tinha, lido pelo EstadoAluno com armazém.
    estado = EstadoAluno(tmp_path / "estado", "1001", armazem=armazem).do_curso(CURSO)
    assert estado["ultimo_updated_at"] == "2026-10-06T10:00:00Z" and estado["ultimo_file_id"] == "5"
    doc = banco.db.cursos_usuario.find_one({"usuario_id": 1, "course_id": CURSO})
    assert doc["incremental"]["canvas_id"] == "1001"
    assert armazem.ler_pessoal(CURSO, "assignments.json") == []
    # Nenhum JSON pessoal nem de estado no disco; PDFs e catálogo continuam lá.
    assert not (tmp_path / "estado").exists() and not (tmp_path / "pessoal").exists()
    assert (tmp_path / "raw" / str(CURSO) / "_arquivos.json").is_file()
    assert (tmp_path / "raw" / str(CURSO) / "slides" / "aula01.pdf").is_file()


def test_segunda_sincronizacao_para_no_primeiro_item(tmp_path, canvas, armazem):
    _servico(tmp_path, canvas, armazem).sincronizar_curso(CURSO)
    canvas.zerar_contadores()
    r = _servico(tmp_path, canvas, armazem).sincronizar_curso(CURSO)
    assert canvas.downloads == []
    assert canvas.listados == ["template_relatorio.docx"]
    assert r["parou_em"] == "template_relatorio.docx" and not r["mudou"]


def test_interrupcao_nao_grava_estado_no_banco(tmp_path, canvas, armazem):
    canvas.interromper_em = {2}
    with pytest.raises(Interrompido):
        _servico(tmp_path, canvas, armazem).sincronizar_curso(CURSO)
    assert armazem.ler_estado() == {}
    canvas.interromper_em = set()
    assert _servico(tmp_path, canvas, armazem).sincronizar_curso(CURSO)["estado_gravado"]


def test_outra_conta_do_canvas_recomeca(tmp_path, canvas, armazem):
    _servico(tmp_path, canvas, armazem).sincronizar_curso(CURSO)
    assert EstadoAluno(tmp_path, "1001", armazem=armazem).do_curso(CURSO) is not None
    assert EstadoAluno(tmp_path, "2002", armazem=armazem).do_curso(CURSO) is None


def test_estado_e_por_usuario(tmp_path, canvas, banco):
    _servico(tmp_path, canvas, banco.do_usuario(1).armazem()).sincronizar_curso(CURSO)
    assert banco.do_usuario(2).armazem().ler_estado() == {}


# --- extras do curso ------------------------------------------------------------------------
def test_salvar_extras_grava_notas_atividades_e_avisos_no_banco(tmp_path, armazem):
    svc = CanvasService.__new__(CanvasService)  # como nos testes de test_dados_api
    svc.raw_dir = tmp_path / "raw"
    svc.pessoal_dir = tmp_path / "pessoal"
    svc.armazem = armazem
    svc.canvas = _Canvas()
    svc.user_id = "1"
    assert svc.salvar_extras_curso(5) == {"curso": True, "notas": True, "avisos": True, "atividades": True}
    # curso.json continua local; o resto foi para o banco.
    assert sorted(p.name for p in (tmp_path / "raw" / "5").iterdir()) == ["curso.json"]
    assert not (tmp_path / "pessoal").exists()
    assert [n["score"] for n in armazem.ler_pessoal(5, "notas.json")] == [7.5]
    assert armazem.ler_pessoal(5, "atividades.json")["grupos"] == [{"id": 70, "nome": "Provas", "peso": 60}]
    assert armazem.ler_avisos(5)[0]["author"] == "Profa. Ana"
    assert armazem.atualizado_em(5)


def test_avisos_sao_do_curso_e_tarefas_do_aluno(banco):
    a, b = banco.do_usuario(1).armazem(), banco.do_usuario(2).armazem()
    a.gravar_avisos(5, [{"id": 1, "title": "Prova"}])
    a.gravar_pessoal(5, "notas.json", [{"id": 9, "score": 10}])
    assert b.ler_avisos(5) == [{"id": 1, "title": "Prova"}]  # compartilhado
    assert b.ler_pessoal(5, "notas.json") is None  # pessoal
    assert a.cursos_pessoais() == {5} and b.cursos_pessoais() == set()


def test_conteudo_com_chave_invalida_vai_como_json(armazem, banco):
    dados = {"atividades": [], "grupos": {"a.b": 1, "$x": 2}}
    armazem.gravar_pessoal(5, "atividades.json", dados)
    assert armazem.ler_pessoal(5, "atividades.json") == dados
    assert "json" in banco.db.canvas_pessoal.find_one({})["atividades"]


# --- desempenho (performance_store) -------------------------------------------------------
def test_desempenho_no_banco_tem_a_mesma_conta_do_arquivo(tmp_path, armazem):
    sequencia = [(6.0, ["JOIN"]), (8.0, ["Índices", "JOIN"]), (10.0, [])]
    for nota, topicos in sequencia:
        no_arquivo = registrar_desempenho_simulado(101, nota, topicos, processed_dir=str(tmp_path))
        no_banco = registrar_desempenho_simulado(101, nota, topicos, armazem=armazem)
        assert no_banco == no_arquivo
    assert armazem.ler_desempenho()["101"]["quiz_count"] == 3


def test_desempenho_por_usuario_nao_toca_no_arquivo(tmp_path, banco):
    registrar_desempenho_simulado(101, 4.0, ["JOIN"], processed_dir=str(tmp_path),
                                  armazem=banco.do_usuario(1).armazem())
    assert not (tmp_path / "student_performance.json").exists()
    assert banco.do_usuario(2).armazem().ler_desempenho() == {}


def test_tutor_de_b_nao_ve_o_desempenho_de_a(tmp_path, banco):
    from src.agente_tutor.service import TutorService

    a, b = banco.do_usuario(1).armazem(), banco.do_usuario(2).armazem()
    registrar_desempenho_simulado(101, 4.0, ["JOIN", "Índices"], armazem=a)
    # Um student_performance.json global (de antes) não pode vazar para ninguém com armazém.
    (tmp_path / "student_performance.json").write_text(json.dumps(
        {"101": {"generator_quiz_avg": 1.0, "weak_topics": ["Do arquivo"]}}), encoding="utf-8")

    def tutor(armazem):
        return TutorService(raw_dir=str(tmp_path / "raw"), processed_dir=str(tmp_path), armazem=armazem)

    perf_a = tutor(a)._carregar_desempenho(101)
    perf_b = tutor(b)._carregar_desempenho(101)
    assert perf_a["generator_quiz_avg"] == 4.0 and perf_a["weak_topics"] == ["Índices", "JOIN"]
    assert perf_b == {"canvas_avg": None, "generator_quiz_avg": None, "weak_topics": []}
    # Sem armazém (CLI), continua lendo o arquivo.
    assert tutor(None)._carregar_desempenho(101)["weak_topics"] == ["Do arquivo"]


def test_excluir_usuario_leva_dados_do_canvas_e_desempenho(banco):
    a = banco.do_usuario(1).armazem()
    a.gravar_pessoal(5, "notas.json", [])
    a.registrar_desempenho(5, 7.0)
    banco.excluir_usuario(1)
    assert banco.db.canvas_pessoal.count_documents({}) == 0 and banco.db.desempenho.count_documents({}) == 0


# --- importação dos arquivos de antes --------------------------------------------------------
def _arquivos_antigos(raiz):
    (raiz / "pessoal" / "101").mkdir(parents=True)
    (raiz / "pessoal" / "101" / "assignments.json").write_text(json.dumps([{"id": 1, "name": "Prova 1"}]), "utf-8")
    (raiz / "pessoal" / "101" / "notas.json").write_text(json.dumps([{"id": 1, "score": 9}]), "utf-8")
    (raiz / "estado").mkdir()
    (raiz / "estado" / "55525.json").write_text(json.dumps({"101": {
        "ultimo_updated_at": "2026-11-01T10:00:00Z", "ultimo_file_id": "77",
        "sincronizado_em": "2026-11-02T08:00:00Z"}}), "utf-8")
    (raiz / "raw" / "101").mkdir(parents=True)
    (raiz / "raw" / "101" / "avisos.json").write_text(json.dumps([{"id": 3, "title": "Aviso"}]), "utf-8")


def test_importar_arquivos_simula_importa_e_e_idempotente(tmp_path, armazem):
    _arquivos_antigos(tmp_path)
    args = (tmp_path / "pessoal", tmp_path / "estado", tmp_path / "raw")
    esperado = {"pessoais": 2, "estado": 1, "avisos": 1}
    assert armazem.importar_arquivos(*args, simular=True) == esperado
    assert armazem.ler_pessoal(101, "assignments.json") is None  # simulação não grava

    assert armazem.importar_arquivos(*args) == esperado
    assert armazem.ler_pessoal(101, "notas.json") == [{"id": 1, "score": 9}]
    assert armazem.ler_estado("55525")["101"] == {"ultimo_updated_at": "2026-11-01T10:00:00Z",
                                                  "ultimo_file_id": "77", "sincronizado_em": "2026-11-02T08:00:00Z"}
    assert armazem.ler_avisos(101) == [{"id": 3, "title": "Aviso"}]

    assert armazem.importar_arquivos(*args) == {"pessoais": 0, "estado": 0, "avisos": 0}
    # Os arquivos originais continuam lá.
    assert (tmp_path / "pessoal" / "101" / "notas.json").is_file()
    assert (tmp_path / "estado" / "55525.json").is_file()
