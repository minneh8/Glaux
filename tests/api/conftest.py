"""Fixtures da API: pasta de dados temporária e serviços falsos (sem rede, sem LLM)."""

import json
from datetime import datetime, timedelta, timezone

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

from api import contas
from api.jobs import GerenciadorJobs
from api.main import criar_app
from src.agente_gerador.models import ResultadoGeracao
from src.agente_tutor.models import CourseSummary
from src.state import CanvasCourse

CURSO = 101
NOME_CANVAS = "ESTUDOS DE BANCO DE DADOS I - PRATICA"
ORIGEM = "http://localhost:5173"
SENHA = "senha-forte-123"
# O primeiro usuário cadastrado no banco temporário de cada teste.
UID = 1


def _iso(dias: float) -> str:
    return (datetime.now(timezone.utc) + timedelta(days=dias)).isoformat().replace("+00:00", "Z")


def _gravar(caminho, dados) -> None:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    caminho.write_text(json.dumps(dados, ensure_ascii=False), encoding="utf-8")


def pessoal(raiz, cid=CURSO, uid=UID):
    """Pasta dos JSONs pessoais (assignments, atividades, notas) de um usuário."""
    return raiz / "usuarios" / str(uid) / "raw" / str(cid)


def montar_dados(raiz) -> None:
    pasta = raiz / "raw" / str(CURSO)
    _gravar(pasta / "_arquivos.json", {
        "11": {"nome": "Aula 01 - SQL.pdf", "categoria": "slides", "updated_at": _iso(-10)},
        "12": {"nome": "Lista 1.pdf", "categoria": "listas", "updated_at": _iso(-2)},
        "13": {"nome": "Elmasri.pdf", "categoria": "livros", "updated_at": _iso(-30)},
    })
    _gravar(pessoal(raiz) / "assignments.json", [
        {"id": 1, "name": "Prova 1", "due_at": _iso(5), "submitted": False},
        {"id": 2, "name": "Lista 1 - SQL", "due_at": _iso(-3), "submitted": True},
        {"id": 3, "name": "Projeto final", "due_at": _iso(20), "submitted": False},
        {"id": 4, "name": "Sem data", "due_at": None, "submitted": False},
    ])
    _gravar(pasta / "curso.json", {"id": CURSO, "nome": NOME_CANVAS, "professores": ["Marina Lopes"]})
    _gravar(pessoal(raiz) / "notas.json", [
        {"id": 2, "name": "Lista 1 - SQL", "score": 8, "points_possible": 10, "graded_at": _iso(-1)},
    ])
    _gravar(pasta / "avisos.json", [
        {"id": 7, "title": "Monitoria", "message": "<p>Monitoria &amp; dúvidas</p>",
         "posted_at": _iso(-0.5), "author": "Marina Lopes"},
    ])


def questao_me(qid: str, correta: str = "B", assunto: str = "Junções") -> dict:
    return {
        "id": qid, "tipo": "multipla_escolha", "enunciado": f"Pergunta {qid}?",
        "alternativas": {"A": "um", "B": "dois", "C": "três", "D": "quatro"},
        "correta": correta, "assunto": assunto,
        "trecho_referencia": {"arquivo": "Aula 01 - SQL.pdf", "pagina": 3, "pagina_fim": 4,
                              "texto": "Trecho do material."},
    }


def questao_diss(qid: str, assunto: str = "Normalização") -> dict:
    return {
        "id": qid, "tipo": "dissertativa", "enunciado": f"Explique {qid}.", "assunto": assunto,
        "resposta_esperada": "A 3FN remove dependências transitivas.",
        "criterios": [{"descricao": "Cita dependências transitivas.", "peso": 3},
                      {"descricao": "Relaciona à 3FN.", "peso": 2}],
        "trecho_referencia": {"arquivo": "Aula 01 - SQL.pdf", "pagina": 5, "pagina_fim": 5,
                              "texto": "A 3FN remove dependências transitivas."},
    }


class ServicosFalsos:
    """Imita api.servicos.Servicos. Cada atributo pode ser trocado no teste."""

    def __init__(self):
        self.erro_sync: Exception | None = None
        self.resumo_texto = (
            "# 📌 Visão Geral\nA aula tratou de SQL [Aula 01 - SQL.pdf, p.3].\n\n"
            "# 🔑 Conceitos-Chave\n* JOIN combina tabelas [Aula 01 - SQL.pdf, p.3].\n\n"
            "# 💡 Aplicação Prática\n* Relatórios [Aula 01 - SQL.pdf, p.4]."
        )
        self.resumo_titulo = "SQL"
        # Resposta do LLM ao estruturar o resumo (vazia = JSON inválido, cai no markdown).
        self.resposta_estruturar = ""
        self.resultado_questoes = ResultadoGeracao(
            status="ok", questoes=[questao_me("q1", "B"), questao_me("q2", "A", "Índices"),
                                   questao_diss("q3")],
        )
        self.corretor = None
        self.simulados: list[tuple] = []
        self.dificuldades: list[str] = []
        self.geracoes: list[dict] = []
        self.temas_que_falham: set[str] = set()
        self.cota_conferida: list[int] = []
        self.chamadas_resumo: list[tuple] = []
        self.chamadas_llm_atividade: list[str] = []
        self.resposta_llm_atividade = (None, True)
        # Canvas falso por token: perfil (id, nome) e cursos que o token enxerga.
        self.tokens_invalidos: set[str] = {"token-invalido-xyz"}
        self.perfis: dict[str, dict] = {}
        self.cursos: dict[str, list] = {}
        self.chamadas_canvas: list[tuple] = []
        self.chamadas_questoes: list[tuple] = []
        self.chamadas_avisos: list[int] = []

    def canvas(self, token=None, uid=None):
        from src.agente_canvas.service import CanvasAuthError

        if token in self.tokens_invalidos:
            raise CanvasAuthError("Token inválido.")
        self.chamadas_canvas.append((token, uid))
        return {"token": token, "uid": uid}

    def perfil_canvas(self, svc):
        return dict(self.perfis.get(svc["token"], {"id": "777", "nome": "Caio Peccinato", "avatar": ""}))

    def cursos_canvas(self, svc):
        return list(self.cursos.get(svc["token"], [CanvasCourse(id=CURSO, name=NOME_CANVAS)]))

    def sincronizar_curso(self, svc, course_id):
        if self.erro_sync:
            raise self.erro_sync
        return {"novos": ["a.pdf", "b.pdf"], "atualizados": ["c.pdf"], "recuperados": []}

    def classificar_atividade_llm(self, atividade, grupo):
        self.chamadas_llm_atividade.append(atividade.get("nome"))
        return self.resposta_llm_atividade

    def gerar_resumo(self, course_id, nome, tema, pessoal_dir=None, processed_dir=None, temas=()):
        self.chamadas_resumo.append((course_id, nome, tema))
        self.temas_resumo = list(temas)
        self.pessoal_dir_resumo = pessoal_dir
        self.processed_dir_resumo = processed_dir
        return CourseSummary(
            course_id=course_id, course_name=nome, topic_title=self.resumo_titulo,
            summary_text=self.resumo_texto,
            sources_used=[{"arquivo": "Aula 01 - SQL.pdf", "pagina": 3, "pagina_fim": 4}],
        )

    def estruturar_resumo(self, texto, fontes):
        if isinstance(self.resposta_estruturar, Exception):
            raise self.resposta_estruturar
        return self.resposta_estruturar

    def gerar_questoes(self, tema, course_id, quantidade, tipos, dificuldade="medio", foco=()):
        self.dificuldades.append(dificuldade)
        self.geracoes.append({"tema": tema, "quantidade": quantidade, "foco": list(foco)})
        self.chamadas_questoes.append((tema, quantidade))
        if tema in self.temas_que_falham:
            return ResultadoGeracao(status="sem_material", mensagem="sem material")
        r = self.resultado_questoes
        return r(tema) if callable(r) else r

    def sincronizar_avisos(self, svc, course_id):
        self.chamadas_avisos.append(course_id)
        return True

    def conferir_cota_geracoes(self, geracoes):
        self.cota_conferida.append(geracoes)

    def corretor_dissertativa(self):
        return self.corretor

    def registrar_simulado(self, course_id, questoes, respostas, processed_dir=None):
        self.simulados.append((course_id, questoes, respostas))
        self.processed_dir_simulado = processed_dir
        return {}


@pytest.fixture
def servicos():
    return ServicosFalsos()


@pytest.fixture(autouse=True)
def chaves(monkeypatch):
    """Chaves de teste no lugar das do .env (cada teste tem as suas)."""
    monkeypatch.setenv("APP_SECRET_KEY", "chave-de-teste-" + "x" * 40)
    monkeypatch.setenv("FERNET_KEY", Fernet.generate_key().decode())
    monkeypatch.setenv("FRONT_ORIGIN", ORIGEM)
    monkeypatch.delenv("PERMITIR_TOKEN_ENV", raising=False)
    monkeypatch.delenv("COOKIE_SEGURO", raising=False)
    # O .env real (lido ao importar api.main) pode ter CADASTRO_ABERTO=false para a apresentação.
    monkeypatch.delenv("CADASTRO_ABERTO", raising=False)
    from api.auth import limite_login

    limite_login._tentativas.clear()


def cadastrar(c, email="caio@exemplo.com", nome="Caio Peccinato", token: str | None = "token-canvas-caio"):
    """Cadastra (a sessão fica no cookie do cliente) e, se 	oken, conecta o Canvas falso."""
    r = c.post("/api/auth/cadastro", json={"nome": nome, "email": email, "senha": SENHA})
    assert r.status_code == 201, r.text
    if token:
        r2 = c.put("/api/auth/canvas-token", json={"token": token})
        assert r2.status_code == 200, r2.text
    return r.json()


def banco_do_cliente(c, uid=UID):
    """O banco visto pelo usuário uid (para preparar dados direto no teste)."""
    return contas.banco_do_usuario(c.app.state.banco, uid)


def matricular(c, *cids, uid=UID):
    """Acrescenta matérias às matrículas do usuário (como se o token dele as enxergasse)."""
    banco = banco_do_cliente(c, uid)
    atuais = banco.matriculas() or set()
    banco.definir_matriculas({cid: str(cid) for cid in atuais | {int(x) for x in cids}})


@pytest.fixture
def app(tmp_path, monkeypatch, servicos):
    monkeypatch.setenv("GLAUX_DATA_DIR", str(tmp_path))
    montar_dados(tmp_path)
    return criar_app(servicos=servicos, jobs=GerenciadorJobs(sincrono=True), buscar_nomes=False)


@pytest.fixture
def anonimo(app):
    """Cliente sem login (com a origem do front, para passar na proteção de CSRF)."""
    with TestClient(app, headers={"Origin": ORIGEM}) as c:
        yield c


@pytest.fixture
def cliente(anonimo):
    """Cliente logado como o primeiro usuário, com o Canvas (falso) conectado."""
    cadastrar(anonimo)
    return anonimo
