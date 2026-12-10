"""BancoMongo e src/db/conexao com mongomock (sem Atlas, sem rede).

O comportamento visto pela API (cadastro, login, isolamento entre usuários, resumos,
exercícios, calendário) já roda nos dois bancos em tests/api. Aqui fica o que é próprio
do Mongo: datas BSON, contador atômico, índices, tentativas e migração dos dados sem dono.
"""

import threading
from datetime import datetime, timedelta, timezone

import mongomock
import pytest
from pymongo.errors import DuplicateKeyError

from api import seguranca
from api.db import Banco, abrir_banco
from src.db import conexao
from src.db.banco_mongo import MAX_TENTATIVAS, BancoMongo, para_data, para_iso


@pytest.fixture
def db():
    d = mongomock.MongoClient(tz_aware=True)["glaux_teste"]
    conexao.criar_indices(d)
    return d


@pytest.fixture
def banco(db):
    return BancoMongo(db)


def _usuario(banco, email="a@b.co") -> int:
    return banco.criar_usuario("Ana", email, "hash", None, None)


# --- conexão, índices e contador ---------------------------------------------------
def test_contador_e_atomico_entre_threads(db):
    ids: list[int] = []
    lock = threading.Lock()

    def pegar():
        for _ in range(50):
            novo = conexao.proximo_id(db, "x")
            with lock:
                ids.append(novo)

    threads = [threading.Thread(target=pegar) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sorted(ids) == list(range(1, 401))


def test_contador_reserva_faixa(db):
    assert conexao.proximo_id(db, "rotina", 3) == 3
    assert conexao.proximo_id(db, "rotina") == 4


def test_email_unico_no_indice(banco):
    _usuario(banco, "a@b.co")
    with pytest.raises(DuplicateKeyError):
        _usuario(banco, "a@b.co")


def test_indices_de_producao(db):
    indices = db.eventos_desfazer.index_information()
    ttl = [i for i in indices.values() if i.get("expireAfterSeconds")]
    assert ttl and ttl[0]["key"] == [("criado_em", 1)]
    assert db.usuarios.index_information()["email_1"]["unique"] is True
    assert db.cursos_usuario.index_information()["usuario_id_1_course_id_1"]["unique"] is True
    conexao.criar_indices(db)  # idempotente


def test_sem_uri_nao_conecta(monkeypatch):
    monkeypatch.delenv("MONGODB_URI", raising=False)
    assert conexao.configurado() is False
    with pytest.raises(conexao.ErroMongo):
        conexao.cliente()


def test_erro_de_uri_nao_mostra_a_uri(monkeypatch):
    conexao.fechar()
    segredo = "mongodb+srv://usuario:senha-super-secreta@cluster-que-nao-existe.invalid/?x=1"
    monkeypatch.setenv("MONGODB_URI", segredo)
    try:
        with pytest.raises(conexao.ErroMongo) as erro:
            conexao.banco_padrao()
        assert "senha-super-secreta" not in str(erro.value) and "usuario:" not in str(erro.value)
    finally:
        conexao.fechar()


def test_abrir_banco_sem_uri_usa_sqlite(tmp_path, monkeypatch):
    monkeypatch.delenv("MONGODB_URI", raising=False)
    banco = abrir_banco(tmp_path / "glaux.db")
    assert isinstance(banco, Banco)
    banco.fechar()


def test_abrir_banco_com_uri_usa_mongo(tmp_path, monkeypatch, db):
    monkeypatch.setenv("MONGODB_URI", "mongodb://exemplo")
    monkeypatch.setattr(conexao, "banco_padrao", lambda: db)
    assert isinstance(abrir_banco(tmp_path / "glaux.db"), BancoMongo)
    assert not (tmp_path / "glaux.db").exists()


# --- datas -----------------------------------------------------------------------
def test_datas_ficam_como_bson_date_e_voltam_em_iso(banco, db):
    uid = _usuario(banco)
    visao = banco.do_usuario(uid)
    visao.salvar_resumo("r-1", 101, "SQL", "joins", "texto")
    visao.kv_set("ultima_sync", "2026-11-30T10:00:00-03:00")
    visao.inserir("eventos_usuario", {"id": "e1", "titulo": "Prova", "tipo": "prova", "materia_id": 101,
                                      "inicio": "2026-12-15T19:00:00-03:00", "fim": "2026-12-15T21:00:00-03:00",
                                      "origem": "aluno", "criado_em": "2026-12-10T12:00:00+00:00"})
    visao.salvar_rotina([{"course_id": 101, "dia": 1, "inicio": "19:00", "fim": "20:40"}])

    assert isinstance(db.resumos.find_one({"_id": "r-1"})["criado_em"], datetime)
    assert isinstance(db.usuarios.find_one({"_id": uid})["criado_em"], datetime)
    assert isinstance(db.kv.find_one({"chave": "ultima_sync"})["valor"], datetime)
    evento = db.eventos.find_one({"_id": "e1"})
    assert evento["inicio"] == datetime(2026, 12, 15, 22, 0, tzinfo=timezone.utc)
    # Horário da rotina não é instante: continua texto.
    assert db.rotina.find_one({})["inicio"] == "19:00"

    assert visao.kv_get("ultima_sync") == "2026-11-30T13:00:00+00:00"
    assert visao.linha("eventos_usuario", "e1")["inicio"] == "2026-12-15T22:00:00+00:00"
    criado = visao.resumos()[0]["criadoEm"]
    assert datetime.fromisoformat(criado).tzinfo is not None


def test_relogio_e_estritamente_crescente_em_milissegundos():
    from src.db.banco_mongo import agora

    instantes = [agora() for _ in range(2000)]  # bem mais rápido que 1 por milissegundo
    assert all(b > a for a, b in zip(instantes, instantes[1:]))
    assert all(i.microsecond % 1000 == 0 for i in instantes)  # cabe exato no BSON Date


def test_vista_e_sync_no_mesmo_milissegundo_mantem_a_ordem(banco):
    v = banco.do_usuario(_usuario(banco))
    for _ in range(200):  # antes do relógio crescente, isto empatava às vezes
        v.marcar_vista(101)
        v.registrar_sync(101, 2)
        assert v.vistas()[101] < v.syncs()[101]["ultima"]


def test_para_data_sem_fuso_vale_hora_local():
    local = datetime(2026, 12, 15, 19, 0)
    assert para_data("2026-12-15T19:00:00") == local.astimezone(timezone.utc)
    assert para_iso(None) is None and para_data("") is None


def test_respostas_desde_compara_datas(banco):
    uid = _usuario(banco)
    visao = banco.do_usuario(uid)
    visao.criar_sessao("s1", 101, "SQL", "misto", [{"id": "s1-q1", "assunto": "JOIN"}])
    visao.salvar_resposta("s1-q1", "s1", 101, "JOIN", "B", True, 1.0, "correta", False)
    agora = datetime.now(timezone.utc)
    assert len(visao.respostas_desde(agora - timedelta(minutes=1))) == 1
    assert visao.respostas_desde(agora + timedelta(minutes=1)) == []


# --- tentativas (item 6) ------------------------------------------------------------
def test_ultima_resposta_em_cima_e_historico_em_tentativas(banco, db):
    uid = _usuario(banco)
    visao = banco.do_usuario(uid)
    visao.criar_sessao("s1", 101, "SQL", "misto", [{"id": "s1-q1", "assunto": "JOIN"}])
    visao.salvar_resposta("s1-q1", "s1", 101, "JOIN", "A", False, 0.0, "incorreta", False)
    visao.salvar_resposta("s1-q1", "s1", 101, "JOIN", "B", True, 1.0, "correta", False)

    [r] = visao.respostas_da_sessao("s1")
    assert (r["resposta"], r["acertou"], r["nota"]) == ("B", 1, 1.0)
    doc = db.respostas.find_one({"_id": "s1-q1"})
    assert [t["resposta"] for t in doc["tentativas"]] == ["A", "B"]
    # Métricas continuam usando só a última resposta.
    assert visao.acertos_por_topico() == {101: [{"nome": "JOIN", "acertos": 100}]}


def test_tentativas_param_em_20(banco, db):
    uid = _usuario(banco)
    visao = banco.do_usuario(uid)
    visao.criar_sessao("s1", 101, "SQL", "misto", [{"id": "s1-q1", "assunto": "JOIN"}])
    for i in range(MAX_TENTATIVAS + 5):
        visao.salvar_resposta("s1-q1", "s1", 101, "JOIN", str(i), False, 0.0, "incorreta", False)
    tentativas = db.respostas.find_one({"_id": "s1-q1"})["tentativas"]
    assert len(tentativas) == MAX_TENTATIVAS and tentativas[-1]["resposta"] == str(MAX_TENTATIVAS + 4)


def test_resposta_de_outro_usuario_nao_muda(banco, db):
    a, b = _usuario(banco, "a@b.co"), _usuario(banco, "b@b.co")
    banco.do_usuario(a).criar_sessao("s1", 101, "SQL", "misto", [{"id": "s1-q1", "assunto": "JOIN"}])
    banco.do_usuario(a).salvar_resposta("s1-q1", "s1", 101, "JOIN", "B", True, 1.0, "correta", False)
    banco.do_usuario(b).salvar_resposta("s1-q1", "s1", 101, "JOIN", "A", False, 0.0, "incorreta", False)
    doc = db.respostas.find_one({"_id": "s1-q1"})
    assert doc["usuario_id"] == a and doc["resposta"] == "B" and len(doc["tentativas"]) == 1
    assert banco.do_usuario(b).questao("s1-q1") is None


# --- isolamento e exclusão -----------------------------------------------------------
def test_excluir_usuario_apaga_so_os_dados_dele(banco, db):
    a, b = _usuario(banco, "a@b.co"), _usuario(banco, "b@b.co")
    for uid in (a, b):
        v = banco.do_usuario(uid)
        v.salvar_resumo(f"r-{uid}", 101, "SQL", None, "x")
        v.definir_matriculas({101: "BD"})
        v.marcar_avisos_lidos(["7"])
    banco.excluir_usuario(a)
    assert banco.usuario(a) is None and banco.do_usuario(a).resumos() == []
    assert [r["id"] for r in banco.do_usuario(b).resumos()] == [f"r-{b}"]
    assert banco.do_usuario(b).matriculas() == {101} and banco.do_usuario(b).avisos_lidos() == ["7"]


def test_avisos_lidos_mantem_a_ordem(banco):
    v = banco.do_usuario(_usuario(banco))
    v.marcar_avisos_lidos(["3", "1", "2"])
    v.marcar_avisos_lidos(["1", "9"])
    assert v.avisos_lidos() == ["3", "1", "2", "9"]


# --- dados sem dono -------------------------------------------------------------------
def test_migrar_sem_dono_completa_o_curso_do_usuario(banco, db):
    banco.registrar_sync(101, 4)  # visão sem dono
    banco.marcar_vista(101)
    uid = _usuario(banco)
    banco.do_usuario(uid).definir_matriculas({101: "BD"})  # o token já criou o documento do curso
    assert banco.tem_linhas_sem_dono()

    banco.migrar_sem_dono(uid)
    v = banco.do_usuario(uid)
    assert v.syncs()[101]["novos"] == 4 and 101 in v.vistas() and v.matriculas() == {101}
    assert db.cursos_usuario.count_documents({"usuario_id": 0}) == 0
    assert not banco.tem_linhas_sem_dono()


# --- variáveis do .env ------------------------------------------------------------------
def test_nomes_novos_das_chaves_tem_prioridade(monkeypatch):
    from cryptography.fernet import Fernet

    monkeypatch.setenv("APP_SECRET_KEY", "antiga-" + "x" * 40)
    monkeypatch.setenv("JWT_SECRET", "nova-" + "y" * 40)
    monkeypatch.delenv("FERNET_KEY", raising=False)
    monkeypatch.setenv("CANVAS_TOKEN_KEY", Fernet.generate_key().decode())
    token = seguranca.criar_jwt(1, 0)
    monkeypatch.delenv("JWT_SECRET")
    assert seguranca.ler_jwt(token) is None  # assinado com JWT_SECRET, não com a antiga
    assert seguranca.decifrar(seguranca.cifrar("abc")) == "abc"
    assert seguranca.chaves_configuradas()


def test_nomes_antigos_continuam_valendo(monkeypatch):
    from cryptography.fernet import Fernet

    for nome in ("JWT_SECRET", "CANVAS_TOKEN_KEY"):
        monkeypatch.delenv(nome, raising=False)
    monkeypatch.setenv("APP_SECRET_KEY", "antiga-" + "x" * 40)
    monkeypatch.setenv("FERNET_KEY", Fernet.generate_key().decode())
    assert seguranca.ler_jwt(seguranca.criar_jwt(5, 2)) == (5, 2)
    assert seguranca.decifrar(seguranca.cifrar("abc")) == "abc"
