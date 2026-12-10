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


def gravar_pessoal(app, nome: str, dados, cid=CURSO, uid=UID) -> None:
    """assignments/atividades/notas de um usuário onde a API lê: MongoDB ou a pasta pessoal."""
    banco = app.state.banco_teste
    if banco is not None:
        banco.do_usuario(uid).armazem().gravar_pessoal(cid, nome, dados)
    else:
        _gravar(pessoal(app.state.raiz_teste, cid, uid) / nome, dados)


def gravar_avisos(app, avisos, cid=CURSO) -> None:
    """Avisos do curso (compartilhados) onde a API lê: MongoDB ou raw/<curso>/avisos.json."""
    banco = app.state.banco_teste
    if banco is not None:
        banco.armazem().gravar_avisos(cid, avisos)
    else:
        _gravar(app.state.raiz_teste / "raw" / str(cid) / "avisos.json", avisos)


def montar_dados(app) -> None:
    pasta = app.state.raiz_teste / "raw" / str(CURSO)
    _gravar(pasta / "_arquivos.json", {
        "11": {"nome": "Aula 01 - SQL.pdf", "categoria": "slides", "updated_at": _iso(-10)},
        "12": {"nome": "Lista 1.pdf", "categoria": "listas", "updated_at": _iso(-2)},
        "13": {"nome": "Elmasri.pdf", "categoria": "livros", "updated_at": _iso(-30)},
    })
    gravar_pessoal(app, "assignments.json", [
        {"id": 1, "name": "Prova 1", "due_at": _iso(5), "submitted": False},
        {"id": 2, "name": "Lista 1 - SQL", "due_at": _iso(-3), "submitted": True},
        {"id": 3, "name": "Projeto final", "due_at": _iso(20), "submitted": False},
        {"id": 4, "name": "Sem data", "due_at": None, "submitted": False},
    ])
    _gravar(pasta / "curso.json", {"id": CURSO, "nome": NOME_CANVAS, "professores": ["Marina Lopes"]})
    # Guardadas para os testes compararem com o valor exato (graded_at depende da hora).
    app.state.notas_semeadas = [
        {"id": 2, "name": "Lista 1 - SQL", "score": 8, "points_possible": 10, "graded_at": _iso(-1)},
    ]
    gravar_pessoal(app, "notas.json", app.state.notas_semeadas)
    gravar_avisos(app, [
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
        self.chamadas_resumo: list[tuple] = []
        self.chamadas_llm_atividade: list[str] = []
        self.resposta_llm_atividade = (None, True)
        # Canvas falso por token: perfil (id, nome) e cursos que o token enxerga.
        self.tokens_invalidos: set[str] = {"token-invalido-xyz"}
        self.perfis: dict[str, dict] = {}
        self.cursos: dict[str, list] = {}
        self.chamadas_canvas: list[tuple] = []

    def canvas(self, token=None, uid=None, armazem=None):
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

    def gerar_resumo(self, course_id, nome, tema, armazem=None, pessoal_dir=None):
        self.chamadas_resumo.append((course_id, nome, tema))
        self.armazem_resumo = armazem
        self.pessoal_dir_resumo = pessoal_dir
        return CourseSummary(
            course_id=course_id, course_name=nome, topic_title=self.resumo_titulo,
            summary_text=self.resumo_texto,
            sources_used=[{"arquivo": "Aula 01 - SQL.pdf", "pagina": 3, "pagina_fim": 4}],
        )

    def estruturar_resumo(self, texto, fontes):
        if isinstance(self.resposta_estruturar, Exception):
            raise self.resposta_estruturar
        return self.resposta_estruturar

    def gerar_questoes(self, tema, course_id, quantidade, tipos):
        return self.resultado_questoes

    def corretor_dissertativa(self):
        return self.corretor

    def registrar_simulado(self, course_id, questoes, respostas, armazem=None):
        self.simulados.append((course_id, questoes, respostas))
        self.armazem_simulado = armazem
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
    # Importar api.main carrega o .env real: nada dele pode valer nos testes (nem o Atlas).
    for nome in ("PERMITIR_TOKEN_ENV", "COOKIE_SEGURO", "JWT_SECRET", "CANVAS_TOKEN_KEY", "MONGODB_URI",
                 "MONGODB_DB"):
        monkeypatch.delenv(nome, raising=False)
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


def banco_mongomock():
    """BancoMongo sobre um mongomock novo (base vazia, com os índices de produção)."""
    import mongomock

    from src.db.banco_mongo import BancoMongo
    from src.db.conexao import criar_indices

    db = mongomock.MongoClient(tz_aware=True)["glaux_teste"]
    criar_indices(db)
    return BancoMongo(db)


def conteudo_bruto(banco) -> bytes:
    """Tudo o que o banco guardou, como bytes (o arquivo do SQLite ou os documentos do Mongo)."""
    if hasattr(banco, "caminho"):
        return banco.caminho.read_bytes()
    import bson

    return b"".join(bson.encode(doc) for nome in banco.db.list_collection_names() for doc in banco.db[nome].find())


# Os testes da API rodam nos dois bancos: SQLite (fallback) e MongoDB (mongomock).
@pytest.fixture(params=["sqlite", "mongo"])
def tipo_banco(request):
    return request.param


@pytest.fixture
def app(tmp_path, monkeypatch, servicos, tipo_banco):
    monkeypatch.setenv("GLAUX_DATA_DIR", str(tmp_path))
    # Mongo: o banco existe antes da API subir, para os dados do Canvas serem semeados nele.
    banco = banco_mongomock() if tipo_banco == "mongo" else None
    a = criar_app(servicos=servicos, jobs=GerenciadorJobs(sincrono=True), buscar_nomes=False,
                  fabrica_banco=(lambda: banco) if banco is not None else None)
    a.state.raiz_teste = tmp_path
    a.state.banco_teste = banco
    montar_dados(a)
    return a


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
