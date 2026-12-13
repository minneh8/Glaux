"""Contas da apresentação (scripts/criar_contas_demo.py) e cadastro fechado por configuração."""

import importlib.util
import json

import pytest
from fastapi.testclient import TestClient

from api import config
from api.db import Banco

from .conftest import CURSO, ORIGEM, SENHA, _gravar, cadastrar, pessoal

CAIO = ("caio.demo@exemplo.com", "senha-do-caio-1")
LUCAS = ("lucas.demo@exemplo.com", "senha-do-lucas-1")


def _carregar_script():
    spec = importlib.util.spec_from_file_location("criar_contas_demo",
                                                  config.RAIZ_REPO / "scripts" / "criar_contas_demo.py")
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


@pytest.fixture
def script(tmp_path, monkeypatch):
    """O script com a pasta de dados temporária e as contas no ambiente (sem ler o .env real)."""
    monkeypatch.setenv("GLAUX_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("DEMO_CAIO_EMAIL", CAIO[0])
    monkeypatch.setenv("DEMO_CAIO_SENHA", CAIO[1])
    monkeypatch.setenv("DEMO_LUCAS_EMAIL", LUCAS[0])
    monkeypatch.setenv("DEMO_LUCAS_SENHA", LUCAS[1])
    modulo = _carregar_script()
    monkeypatch.setattr(modulo, "load_dotenv", lambda *a, **k: None)
    return modulo


def _usuarios(tmp_path) -> list[dict]:
    banco = Banco(tmp_path / "glaux.db")
    try:
        return [dict(l) for l in banco._exec("SELECT * FROM usuarios ORDER BY id")]
    finally:
        banco.fechar()


def _entrar(c, email, senha):
    return c.post("/api/auth/entrar", json={"email": email, "senha": senha})


# ---------------------------------------------------------------------------
# Script
# ---------------------------------------------------------------------------
def test_script_cria_as_duas_contas_com_argon2(script, tmp_path, capsys):
    assert script.main() == 0
    saida = capsys.readouterr()
    assert "Caio Peccinato" in saida.out and "Lucas Minneh" in saida.out and "criada" in saida.out
    assert CAIO[1] not in saida.out + saida.err and LUCAS[1] not in saida.out + saida.err
    usuarios = _usuarios(tmp_path)
    assert [(u["nome"], u["email"]) for u in usuarios] == [("Caio Peccinato", CAIO[0]), ("Lucas Minneh", LUCAS[0])]
    assert all(u["senha_hash"].startswith("$argon2") for u in usuarios)
    assert all(float(u["media_aprovacao"]) == 5.0 for u in usuarios)


def test_script_e_idempotente(script, tmp_path, capsys):
    assert script.main() == 0
    antes = _usuarios(tmp_path)
    capsys.readouterr()
    assert script.main() == 0
    saida = capsys.readouterr().out
    assert "criada" not in saida and saida.count("sem mudanças") == 2
    depois = _usuarios(tmp_path)
    assert len(depois) == 2
    # Mesmo id, mesmo hash e mesma versão de sessão: nada foi recriado nem desconectado.
    assert [(u["id"], u["senha_hash"], u["versao_sessao"]) for u in depois] == \
           [(u["id"], u["senha_hash"], u["versao_sessao"]) for u in antes]


def test_script_atualiza_a_senha_sem_apagar_dados(script, tmp_path, monkeypatch, capsys):
    assert script.main() == 0
    banco = Banco(tmp_path / "glaux.db")
    caio = banco.usuario_por_email(CAIO[0])
    # Dados da conta que não podem sumir: perfil, token do Canvas e um arquivo pessoal.
    banco.atualizar_usuario(int(caio["id"]), curso="Engenharia de Software", canvas_token_cifrado="cifrado")
    _gravar(pessoal(tmp_path, uid=int(caio["id"])) / "notas.json", [{"id": 1}])
    banco.fechar()

    monkeypatch.setenv("DEMO_CAIO_SENHA", "senha-nova-do-caio")
    capsys.readouterr()
    assert script.main() == 0
    saida = capsys.readouterr().out
    assert "Caio Peccinato" in saida and "atualizada" in saida and "senha-nova-do-caio" not in saida

    banco = Banco(tmp_path / "glaux.db")
    from api import seguranca

    depois = banco.usuario_por_email(CAIO[0])
    banco.fechar()
    assert depois["id"] == caio["id"] and depois["versao_sessao"] == caio["versao_sessao"] + 1
    assert seguranca.senha_confere(depois["senha_hash"], "senha-nova-do-caio")
    assert not seguranca.senha_confere(depois["senha_hash"], CAIO[1])
    assert (depois["curso"], depois["canvas_token_cifrado"]) == ("Engenharia de Software", "cifrado")
    assert json.loads((pessoal(tmp_path, uid=int(caio["id"])) / "notas.json").read_text()) == [{"id": 1}]
    assert len(_usuarios(tmp_path)) == 2


def test_script_sem_variaveis_avisa_quais_faltam(script, monkeypatch, tmp_path):
    monkeypatch.delenv("DEMO_LUCAS_SENHA")
    with pytest.raises(SystemExit) as erro:
        script.main()
    assert "DEMO_LUCAS_SENHA" in str(erro.value)
    assert not (tmp_path / "glaux.db").exists()


def test_script_usa_as_validacoes_do_cadastro(script, monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("DEMO_LUCAS_SENHA", "curta")
    monkeypatch.setenv("DEMO_CAIO_EMAIL", "sem-arroba")
    assert script.main() == 1
    saida = capsys.readouterr()
    assert "não foi criada" in saida.err and "curta" not in saida.out + saida.err
    assert _usuarios(tmp_path) == []


# ---------------------------------------------------------------------------
# Login das contas criadas pelo script e isolamento entre elas
# ---------------------------------------------------------------------------
def test_login_das_duas_contas_e_isolamento(script, app, servicos, tmp_path, monkeypatch):
    monkeypatch.setenv("CADASTRO_ABERTO", "false")
    assert script.main() == 0
    servicos.perfis = {"token-caio": {"id": "1001", "nome": "Caio Peccinato", "avatar": ""},
                       "token-lucas": {"id": "1002", "nome": "Lucas Minneh", "avatar": ""}}
    with TestClient(app, headers={"Origin": ORIGEM}) as caio, TestClient(app, headers={"Origin": ORIGEM}) as lucas:
        assert _entrar(caio, *CAIO).status_code == 200
        assert _entrar(lucas, *LUCAS).status_code == 200
        assert caio.get("/api/auth/eu").json()["nome"] == "Caio Peccinato"
        assert lucas.get("/api/auth/eu").json()["nome"] == "Lucas Minneh"
        assert _entrar(TestClient(app, headers={"Origin": ORIGEM}), CAIO[0], LUCAS[1]).status_code == 401

        assert caio.put("/api/auth/canvas-token", json={"token": "token-caio"}).status_code == 200
        assert lucas.put("/api/auth/canvas-token", json={"token": "token-lucas"}).status_code == 200
        assert caio.get("/api/auth/eu").json()["id"] != lucas.get("/api/auth/eu").json()["id"]

        # O que o Caio grava não aparece para o Lucas.
        dia = {"inicio": "2026-12-16T10:00:00-03:00", "fim": "2026-12-16T11:00:00-03:00"}
        periodo = {"inicio": "2026-12-15T00:00:00-03:00", "fim": "2026-12-17T00:00:00-03:00"}
        assert caio.post("/api/eventos", json={"titulo": "Ensaiar a apresentação", **dia}).status_code == 201
        assert caio.put("/api/perfil", json={"mediaAprovacao": 7}).status_code == 200
        assert caio.put("/api/rotina", json=[{"materiaId": str(CURSO), "dia": 1, "inicio": "19:00",
                                              "fim": "21:00"}]).status_code == 200
        assert caio.post("/api/avisos/lidos", json={"ids": [f"{CURSO}-7"]}).status_code == 204

        assert lucas.get("/api/perfil").json()["mediaAprovacao"] == 5.0
        assert lucas.get("/api/rotina").json() == []
        assert lucas.get("/api/avisos/lidos").json() == []
        assert not any(e["title"] == "Ensaiar a apresentação"
                       for e in lucas.get("/api/eventos", params=periodo).json())
        assert caio.get("/api/perfil").json()["mediaAprovacao"] == 7.0
        assert any(e["title"] == "Ensaiar a apresentação" for e in caio.get("/api/eventos", params=periodo).json())

        assert caio.post("/api/auth/sair").status_code == 204
        assert lucas.get("/api/auth/eu").status_code == 200  # sair de uma conta não derruba a outra


# ---------------------------------------------------------------------------
# Cadastro aberto ou fechado
# ---------------------------------------------------------------------------
def test_cadastro_aberto_por_padrao(anonimo, monkeypatch):
    monkeypatch.delenv("CADASTRO_ABERTO", raising=False)
    assert anonimo.get("/api/auth/config").json() == {"cadastroAberto": True}
    cadastrar(anonimo, token=None)


@pytest.mark.parametrize("valor", ["false", "FALSE", "0", "nao", "não"])
def test_cadastro_fechado_responde_403(anonimo, monkeypatch, valor):
    monkeypatch.setenv("CADASTRO_ABERTO", valor)
    assert anonimo.get("/api/auth/config").json() == {"cadastroAberto": False}
    r = anonimo.post("/api/auth/cadastro", json={"nome": "Visitante", "email": "visita@exemplo.com", "senha": SENHA})
    assert r.status_code == 403
    assert r.json()["erro"] == "O cadastro de novas contas está fechado."
    assert "administrador" in r.json()["detalhe"]
    assert anonimo.app.state.banco.usuario_por_email("visita@exemplo.com") is None
    assert anonimo.get("/api/auth/eu").status_code == 401


def test_cadastro_fechado_nao_atrapalha_o_login(app, anonimo, monkeypatch):
    cadastrar(anonimo, token=None)
    monkeypatch.setenv("CADASTRO_ABERTO", "false")
    with TestClient(app, headers={"Origin": ORIGEM}) as outro:
        assert _entrar(outro, "caio@exemplo.com", SENHA).status_code == 200


def test_config_publica_nao_exige_login(anonimo, monkeypatch):
    monkeypatch.setenv("CADASTRO_ABERTO", "true")
    r = anonimo.get("/api/auth/config")
    assert r.status_code == 200 and r.json() == {"cadastroAberto": True}
