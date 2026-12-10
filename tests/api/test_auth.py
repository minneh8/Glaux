"""Login, cadastro, token do Canvas, isolamento entre usuários e migração dos dados antigos."""

import sqlite3

import pytest
from fastapi.testclient import TestClient

from api import seguranca
from api.db import Banco
from src.state import CanvasCourse

from .conftest import CURSO, NOME_CANVAS, ORIGEM, SENHA, _gravar, _iso, cadastrar, conteudo_bruto, gravar_pessoal, pessoal

MID = str(CURSO)


def _outro_cliente(app) -> TestClient:
    """Segundo navegador (cookies separados) no mesmo app."""
    return TestClient(app, headers={"Origin": ORIGEM})


def _entrar(c, email="caio@exemplo.com", senha=SENHA):
    return c.post("/api/auth/entrar", json={"email": email, "senha": senha})


# ---------------------------------------------------------------------------
# Cadastro e login
# ---------------------------------------------------------------------------
def test_cadastro_abre_sessao_em_cookie_httponly(anonimo):
    r = anonimo.post("/api/auth/cadastro", json={"nome": "Caio Peccinato", "email": " Caio@Exemplo.com ",
                                                 "senha": SENHA, "curso": "Engenharia de Software", "semestre": 6})
    assert r.status_code == 201, r.text
    assert r.json()["email"] == "caio@exemplo.com" and r.json()["canvasConectado"] is False
    cookie = r.headers["set-cookie"].lower()
    assert seguranca.COOKIE_SESSAO in cookie and "httponly" in cookie and "samesite=lax" in cookie
    eu = anonimo.get("/api/auth/eu").json()
    assert (eu["nome"], eu["curso"], eu["semestre"]) == ("Caio Peccinato", "Engenharia de Software", 6)
    # A senha nunca fica em texto puro.
    linha = anonimo.app.state.banco.usuario_por_email("caio@exemplo.com")
    assert linha["senha_hash"].startswith("$argon2") and SENHA not in linha["senha_hash"]


def test_cadastro_valida_campos(anonimo):
    base = {"nome": "Caio", "email": "caio@exemplo.com", "senha": SENHA}
    assert anonimo.post("/api/auth/cadastro", json={**base, "email": "sem-arroba"}).status_code == 422
    assert anonimo.post("/api/auth/cadastro", json={**base, "senha": "curta"}).status_code == 422
    assert anonimo.post("/api/auth/cadastro", json={**base, "semestre": 11}).status_code == 422
    assert anonimo.post("/api/auth/cadastro", json=base).status_code == 201
    r = anonimo.post("/api/auth/cadastro", json={**base, "email": "CAIO@exemplo.com"})
    assert r.status_code == 409


def test_login_e_senha_errada(app, anonimo):
    cadastrar(anonimo, token=None)
    outro = _outro_cliente(app)
    assert outro.get("/api/auth/eu").status_code == 401
    errado = _entrar(outro, senha="senha-errada-1")
    assert errado.status_code == 401 and errado.json()["erro"] == "E-mail ou senha incorretos"
    # E-mail inexistente: a mesma mensagem (não revela se a conta existe).
    assert _entrar(outro, email="ninguem@exemplo.com").json()["erro"] == "E-mail ou senha incorretos"
    assert _entrar(outro).status_code == 200
    assert outro.get("/api/auth/eu").json()["email"] == "caio@exemplo.com"


def test_limite_de_tentativas(app, anonimo):
    cadastrar(anonimo, token=None)
    outro = _outro_cliente(app)
    for _ in range(5):
        assert _entrar(outro, senha="senha-errada-1").status_code == 401
    bloqueado = _entrar(outro)  # mesmo com a senha certa, espera a janela de 1 minuto
    assert bloqueado.status_code == 429 and "segundos" in bloqueado.json()["detalhe"]


def test_sair_apaga_o_cookie(cliente):
    assert cliente.post("/api/auth/sair").status_code == 204
    assert cliente.get("/api/materias").status_code == 401


# ---------------------------------------------------------------------------
# Rotas protegidas e CSRF
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("metodo,rota", [
    ("get", "/api/perfil"), ("get", "/api/materias"), ("get", f"/api/materias/{MID}"),
    ("get", "/api/eventos"), ("get", "/api/avisos"), ("get", "/api/resumos"), ("get", "/api/desempenho/base"),
    ("post", "/api/sync"), ("get", "/api/auth/eu"), ("get", "/api/avisos/lidos"),
])
def test_rota_sem_login_responde_401(anonimo, metodo, rota):
    r = getattr(anonimo, metodo)(rota)
    assert r.status_code == 401
    assert r.json()["erro"] == "Faça login para continuar."


def test_saude_continua_aberta(anonimo):
    assert anonimo.get("/api/saude").json() == {"ok": True}


def test_csrf_exige_a_origem_do_front(app, cliente):
    sem_origem = TestClient(app)
    sem_origem.cookies = cliente.cookies
    r = sem_origem.post("/api/sync")
    assert r.status_code == 403 and r.json()["detalhe"] == "Origem não permitida."
    r = sem_origem.post("/api/sync", headers={"Origin": "https://site-malicioso.example"})
    assert r.status_code == 403
    assert sem_origem.get("/api/materias").status_code == 200  # leitura não precisa de Origin
    assert TestClient(app).post("/api/auth/entrar", json={"email": "a@b.co", "senha": "x"}).status_code == 403


# ---------------------------------------------------------------------------
# Token do Canvas
# ---------------------------------------------------------------------------
def test_token_cifrado_no_banco(anonimo, servicos):
    cadastrar(anonimo, token=None)
    r = anonimo.put("/api/auth/canvas-token", json={"token": "token-canvas-secreto-123"})
    assert r.status_code == 200 and r.json()["canvasConectado"] is True
    assert r.json()["canvasNome"] == "Caio Peccinato"
    cifrado = anonimo.app.state.banco.usuario_por_email("caio@exemplo.com")["canvas_token_cifrado"]
    assert cifrado and "token-canvas-secreto-123" not in cifrado
    assert seguranca.decifrar(cifrado) == "token-canvas-secreto-123"
    # O arquivo do banco também não tem o token em texto puro.
    assert b"token-canvas-secreto-123" not in conteudo_bruto(anonimo.app.state.banco)


def test_token_invalido_tem_mensagem_clara(anonimo):
    cadastrar(anonimo, token=None)
    r = anonimo.put("/api/auth/canvas-token", json={"token": "token-invalido-xyz"})
    assert r.status_code == 422
    assert r.json()["erro"] == "Token inválido ou expirado. Gere um novo e tente de novo."
    assert anonimo.get("/api/auth/eu").json()["canvasConectado"] is False


def test_sincroniza_com_o_token_do_usuario_logado(cliente, servicos):
    servicos.chamadas_canvas.clear()
    assert cliente.post("/api/sync").status_code == 202
    assert servicos.chamadas_canvas == [("token-canvas-caio", 1)]


def test_sem_token_nao_sincroniza(anonimo, monkeypatch, servicos):
    cadastrar(anonimo, token=None)
    r = anonimo.post("/api/sync")
    assert r.status_code == 409 and r.json()["erro"] == "Conecte o Canvas para sincronizar."
    # Só em desenvolvimento, com PERMITIR_TOKEN_ENV=true, cai no CANVAS_API_KEY do .env.
    monkeypatch.setenv("PERMITIR_TOKEN_ENV", "true")
    assert anonimo.post("/api/sync").status_code == 202
    assert servicos.chamadas_canvas[-1] == (None, 1)


def test_excluir_token(cliente):
    r = cliente.request("DELETE", "/api/auth/canvas-token")
    assert r.status_code == 200 and r.json()["canvasConectado"] is False and "Canvas" in r.json()["lembrete"]
    assert cliente.app.state.banco.usuario(1)["canvas_token_cifrado"] is None


# ---------------------------------------------------------------------------
# Sessão revogável
# ---------------------------------------------------------------------------
def test_trocar_senha_derruba_as_outras_sessoes(app, cliente):
    outro = _outro_cliente(app)
    assert _entrar(outro).status_code == 200
    assert cliente.put("/api/auth/senha", json={"atual": "errada-123", "nova": "nova-senha-456"}).status_code == 422
    assert cliente.put("/api/auth/senha", json={"atual": SENHA, "nova": "nova-senha-456"}).status_code == 204
    assert cliente.get("/api/materias").status_code == 200  # esta sessão ganhou um cookie novo
    assert outro.get("/api/materias").status_code == 401  # a outra caiu
    assert _entrar(outro).status_code == 401
    assert _entrar(outro, senha="nova-senha-456").status_code == 200


def test_sair_de_todos_os_dispositivos(app, cliente):
    outro = _outro_cliente(app)
    _entrar(outro)
    antigo = dict(cliente.cookies)
    assert cliente.post("/api/auth/sair-de-todos").status_code == 204
    assert outro.get("/api/materias").status_code == 401
    reaproveitado = _outro_cliente(app)
    reaproveitado.cookies.update(antigo)  # o JWT antigo, mesmo dentro dos 7 dias, não vale mais
    assert reaproveitado.get("/api/materias").status_code == 401


# ---------------------------------------------------------------------------
# Isolamento entre usuários e controle de acesso por matrícula
# ---------------------------------------------------------------------------
def _segundo_usuario(app, servicos, tmp_path):
    """Bia: outro usuário Canvas, matriculada só no curso 202."""
    servicos.perfis["token-canvas-bia"] = {"id": "888", "nome": "Bia Lima", "avatar": ""}
    servicos.cursos["token-canvas-bia"] = [CanvasCourse(id=202, name="REDES (MAT) 0101-06-26-2s")]
    _gravar(tmp_path / "raw" / "202" / "curso.json", {"id": 202, "nome": "REDES", "professores": ["Prof"]})
    _gravar(tmp_path / "raw" / "202" / "_arquivos.json", {})
    bia = _outro_cliente(app)
    cadastrar(bia, email="bia@exemplo.com", nome="Bia Lima", token="token-canvas-bia")
    return bia


def test_dois_usuarios_nao_misturam_dados(app, cliente, servicos, tmp_path):
    seg = "2026-12-07T10:00:00-03:00"
    assert cliente.post("/api/eventos", json={"titulo": "Estudar SQL", "inicio": seg,
                                              "fim": "2026-12-07T11:00:00-03:00"}).status_code == 201
    cliente.put("/api/perfil", json={"mediaAprovacao": 7})
    cliente.put("/api/rotina", json=[{"materiaId": MID, "dia": 1, "inicio": "19:00", "fim": "21:00"}])
    cliente.post("/api/avisos/lidos", json={"ids": [f"{MID}-7"]})
    sessao = cliente.post("/api/questoes", json={"materia_id": MID, "topico": "Junções"}).json()
    job_resumo = cliente.post("/api/resumos", json={"materia_id": MID, "tema": "sql"}).json()["job_id"]

    bia = _segundo_usuario(app, servicos, tmp_path)
    assert [m["id"] for m in bia.get("/api/materias").json()] == ["202"]
    assert bia.get("/api/perfil").json()["mediaAprovacao"] == 5.0
    assert bia.get("/api/perfil").json()["nome"] == "Bia Lima"
    assert bia.get("/api/rotina").json() == []
    assert bia.get("/api/resumos").json() == []
    assert bia.get("/api/avisos/lidos").json() == []
    assert not any(e["titulo"] == "Estudar SQL" for e in bia.get(
        "/api/eventos", params={"inicio": "2026-12-06T00:00:00-03:00", "fim": "2026-12-08T00:00:00-03:00"}).json())
    # Jobs, sessões e questões do outro usuário: como se não existissem.
    assert bia.get(f"/api/jobs/{job_resumo}").status_code == 404
    job_q = sessao["job_id"]
    resultado = cliente.get(f"/api/jobs/{job_q}").json()["resultado"]
    qid = resultado["questoes"][0]["id"]
    assert bia.post(f"/api/questoes/{qid}/resposta", json={"resposta": "B"}).status_code == 404
    assert bia.get(f"/api/sessoes/{resultado['sessao_id']}/resultado").status_code == 404
    # E o primeiro usuário continua vendo tudo o que é dele.
    assert cliente.get("/api/perfil").json()["mediaAprovacao"] == 7.0
    assert len(cliente.get("/api/rotina").json()) == 1
    assert cliente.get("/api/avisos/lidos").json() == [f"{MID}-7"]


def test_tutor_e_simulado_recebem_os_dados_do_usuario_logado(app, cliente, servicos, tmp_path, tipo_banco):
    bia = _segundo_usuario(app, servicos, tmp_path)
    assert bia.post("/api/resumos", json={"materia_id": "202", "tema": "redes"}).status_code in (200, 202)
    if tipo_banco == "mongo":
        assert servicos.armazem_resumo.uid == 2  # a conta da Bia, não a do Caio
    else:
        assert servicos.armazem_resumo is None  # SQLite: arquivos, como antes
    cliente.post("/api/resumos", json={"materia_id": MID, "tema": "sql"})
    if tipo_banco == "mongo":
        assert servicos.armazem_resumo.uid == 1  # e o resumo do Caio usa a conta dele


def test_tutor_recebe_a_pasta_pessoal_do_usuario_logado(app, cliente, servicos, tmp_path):
    bia = _segundo_usuario(app, servicos, tmp_path)
    bia.post("/api/resumos", json={"materia_id": "202", "tema": "redes"})
    assert servicos.pessoal_dir_resumo == tmp_path / "usuarios" / "2" / "raw"
    cliente.post("/api/resumos", json={"materia_id": MID, "tema": "sql"})
    assert servicos.pessoal_dir_resumo == tmp_path / "usuarios" / "1" / "raw"  # nunca data/raw


@pytest.mark.parametrize("metodo,rota,corpo", [
    ("get", f"/api/materias/{MID}", None),
    ("get", f"/api/materias/{MID}/avisos", None),
    ("get", f"/api/materias/{MID}/atividades", None),
    ("get", f"/api/materias/{MID}/resumos", None),
    ("post", f"/api/materias/{MID}/visto", None),
    ("post", f"/api/sync/materias/{MID}", None),
    ("post", "/api/resumos", {"materia_id": MID, "tema": "sql"}),       # RAG (Tutor)
    ("post", "/api/questoes", {"materia_id": MID, "topico": "Junções"}),  # RAG (Gerador)
    ("patch", f"/api/atividades/{MID}-1", {"categoria": "tarefa"}),
    ("post", "/api/eventos", {"titulo": "x", "inicio": "2026-12-07T10:00:00-03:00",
                              "fim": "2026-12-07T11:00:00-03:00", "materiaId": MID}),
])
def test_materia_de_outro_usuario_responde_404(app, cliente, servicos, tmp_path, metodo, rota, corpo):
    bia = _segundo_usuario(app, servicos, tmp_path)
    r = getattr(bia, metodo)(rota, **({"json": corpo} if corpo is not None else {}))
    assert r.status_code == 404, r.text
    assert servicos.chamadas_resumo == []  # o Tutor nem chegou a ser chamado


def test_arquivos_pessoais_ficam_na_pasta_do_usuario(app, cliente, servicos, tmp_path):
    bia = _segundo_usuario(app, servicos, tmp_path)
    # Bia também cursa 101 e tem as próprias notas: as entregas de um não vazam para o outro.
    servicos.cursos["token-canvas-bia"].append(CanvasCourse(id=CURSO, name=NOME_CANVAS))
    bia.put("/api/auth/canvas-token", json={"token": "token-canvas-bia"})
    gravar_pessoal(app, "assignments.json", [{"id": 1, "name": "Prova 1", "due_at": _iso(5), "submitted": False}],
                   uid=2)
    prazos_bia = next(m for m in bia.get("/api/materias").json() if m["id"] == MID)["prazos"]
    prazos_caio = next(m for m in cliente.get("/api/materias").json() if m["id"] == MID)["prazos"]
    assert [p["titulo"] for p in prazos_bia] == ["Prova 1"]
    assert len(prazos_caio) == 3
    # Materiais (PDFs) são os mesmos: pasta compartilhada do curso.
    materiais = lambda c: next(m for m in c.get("/api/materias").json() if m["id"] == MID)["materiais"]  # noqa: E731
    assert materiais(bia) == materiais(cliente)


# ---------------------------------------------------------------------------
# Excluir a conta
# ---------------------------------------------------------------------------
def test_excluir_conta(app, cliente, servicos, tmp_path, tipo_banco):
    bia = _segundo_usuario(app, servicos, tmp_path)
    bia.put("/api/perfil", json={"mediaAprovacao": 8})
    cliente.post("/api/resumos", json={"materia_id": MID, "tema": "sql"})
    if tipo_banco == "mongo":
        # No MongoDB nada pessoal vai para o disco: tarefas e notas ficam em canvas_pessoal.
        assert not (tmp_path / "usuarios" / "1").exists()
        assert app.state.banco.db.canvas_pessoal.count_documents({"usuario_id": 1}) == 1
    else:
        assert (tmp_path / "usuarios" / "1").is_dir()

    assert cliente.request("DELETE", "/api/auth/conta", json={"email": "outro@exemplo.com"}).status_code == 422
    r = cliente.request("DELETE", "/api/auth/conta", json={"email": "Caio@Exemplo.com"})
    assert r.status_code == 200 and "Integrações aprovadas" in r.json()["lembrete"]
    assert not (tmp_path / "usuarios" / "1").exists()
    assert cliente.get("/api/auth/eu").status_code == 401
    assert _entrar(_outro_cliente(app)).status_code == 401
    banco = app.state.banco
    assert banco.usuario(1) is None and banco.do_usuario(1).resumos() == []
    if tipo_banco == "mongo":
        assert banco.db.canvas_pessoal.count_documents({"usuario_id": 1}) == 0
    # A outra conta não é afetada.
    assert bia.get("/api/perfil").json()["mediaAprovacao"] == 8.0


# ---------------------------------------------------------------------------
# Dados de antes do login
# ---------------------------------------------------------------------------
def _dados_antigos(app, tmp_path, dono: str | None):
    """Como estava antes do login: linhas com usuario_id = 0 e JSONs pessoais em data/raw."""
    banco = app.state.banco  # visão sem dono (uid 0)
    banco.salvar_perfil(curso="Engenharia de Software", semestre=6, media_aprovacao=6.5, assistente_concluido=True)
    banco.salvar_resumo("r-antigo", CURSO, "Resumo antigo", "sql", "texto")
    banco.kv_set("ultima_sync", "2026-11-30T10:00:00+00:00")
    _gravar(tmp_path / "raw" / MID / "notas.json", [{"id": 2, "score": 9, "points_possible": 10}])
    if dono:
        _gravar(tmp_path / "canvas_state" / f"{dono}.json", {"cursos": {}})


def test_dados_antigos_migram_ao_conectar_o_mesmo_usuario_canvas(app, anonimo, servicos, tmp_path, tipo_banco):
    _dados_antigos(app, tmp_path, dono="777")
    # Outro usuário Canvas conecta primeiro: não leva nada.
    servicos.perfis["token-canvas-bia"] = {"id": "888", "nome": "Bia Lima", "avatar": ""}
    bia = _outro_cliente(app)
    cadastrar(bia, email="bia@exemplo.com", nome="Bia Lima", token="token-canvas-bia")
    assert bia.get("/api/resumos").json() == []
    assert bia.get("/api/auth/eu").json()["podeImportarDados"] is False  # o dono é conhecido

    # O dono (Canvas 777) conecta: tudo passa para ele.
    cadastrar(anonimo, token=None)
    r = anonimo.put("/api/auth/canvas-token", json={"token": "token-canvas-caio"})
    assert r.json()["dadosMigrados"] is True
    assert [x["titulo"] for x in anonimo.get("/api/resumos").json()] == ["Resumo antigo"]
    p = anonimo.get("/api/perfil").json()
    assert (p["curso"], p["semestre"], p["mediaAprovacao"]) == ("Engenharia de Software", 6, 6.5)
    assert p["ultimaSincronizacao"] == "2026-11-30T10:00:00+00:00"
    assert (pessoal(tmp_path, uid=2) / "notas.json").exists()
    assert not (tmp_path / "raw" / MID / "notas.json").exists()
    assert (tmp_path / "usuarios" / "2" / "canvas_state" / "777.json").exists()
    assert not app.state.banco.tem_linhas_sem_dono()
    if tipo_banco == "mongo":  # a API lê do banco: as notas antigas entraram na conta do dono
        notas = app.state.banco.do_usuario(2).armazem().ler_pessoal(CURSO, "notas.json")
        assert notas == [{"id": 2, "score": 9, "points_possible": 10}]
        # Bia (uid 1, outro usuário Canvas) continua só com as notas dela, as da fixture.
        assert app.state.banco.do_usuario(1).armazem().ler_pessoal(CURSO, "notas.json") == app.state.notas_semeadas


def test_sem_dono_conhecido_importa_pelo_botao(app, anonimo, tmp_path):
    _dados_antigos(app, tmp_path, dono=None)
    cadastrar(anonimo, token=None)
    assert anonimo.get("/api/auth/eu").json()["podeImportarDados"] is True
    assert anonimo.get("/api/resumos").json() == []  # nada migra sozinho
    r = anonimo.post("/api/auth/importar-dados")
    assert r.status_code == 200 and r.json()["podeImportarDados"] is False
    assert [x["titulo"] for x in anonimo.get("/api/resumos").json()] == ["Resumo antigo"]
    # Sem Canvas conectado, as matrículas vêm das matérias importadas.
    assert [m["id"] for m in anonimo.get("/api/materias").json()] == [MID]
    assert anonimo.post("/api/auth/importar-dados").status_code == 409


def test_banco_antigo_ganha_usuario_id_e_backup(tmp_path):
    caminho = tmp_path / "glaux.db"
    con = sqlite3.connect(caminho)
    con.executescript("""
        CREATE TABLE kv (chave TEXT PRIMARY KEY, valor TEXT);
        CREATE TABLE resumos (id TEXT PRIMARY KEY, course_id INTEGER NOT NULL, titulo TEXT NOT NULL,
            tema TEXT, conteudo TEXT NOT NULL, criado_em TEXT NOT NULL);
        CREATE TABLE materia_vista (course_id INTEGER PRIMARY KEY, visto_em TEXT NOT NULL);
        INSERT INTO resumos VALUES ('r1', 101, 'Antigo', NULL, 'x', '2026-11-01');
        INSERT INTO materia_vista VALUES (101, '2026-11-02');
    """)
    con.commit()
    con.close()
    banco = Banco(caminho)
    assert [r["titulo"] for r in banco.resumos()] == ["Antigo"]  # visão sem dono
    assert banco.vistas() == {101: "2026-11-02"}
    assert banco.do_usuario(1).resumos() == []
    assert list((tmp_path / "_backup").glob("glaux-antes-usuarios-*.db"))
    banco.fechar()
