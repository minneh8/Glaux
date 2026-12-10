"""Eventos editáveis do calendário: criar, mover, redimensionar, excluir, desfazer e escopos."""

from datetime import date, datetime, time, timedelta, timezone

import pytest

from .conftest import CURSO, banco_do_cliente

MID = str(CURSO)


def _segunda_que_vem() -> date:
    hoje = date.today()
    return hoje + timedelta(days=7 - hoje.weekday())


def _dt(d: date, h: int, m: int = 0) -> datetime:
    return datetime.combine(d, time(h, m)).astimezone()


def _editaveis(cliente, **params):
    return [e for e in cliente.get("/api/eventos", params=params).json() if e.get("editavel")]


@pytest.fixture
def seg():
    return _segunda_que_vem()


def _criar(cliente, d, **extra):
    corpo = {"titulo": "Estudar SQL", "tipo": "estudo", "materiaId": MID,
             "inicio": _dt(d, 14).isoformat(), "fim": _dt(d, 16).isoformat(), **extra}
    r = cliente.post("/api/eventos", json=corpo)
    assert r.status_code == 201, r.text
    return r.json()


def test_criar_evento_aparece_editavel(cliente, seg):
    r = _criar(cliente, seg, descricao="Capítulo 3")
    assert r["id"] == f"{r['id'][:-11]}-{seg.isoformat()}" and r["desfazer"]
    (ev,) = _editaveis(cliente)
    assert ev["id"] == r["id"] and ev["title"] == "Estudar SQL" and ev["type"] == "estudo"
    assert ev["fonte"] == "aluno" and ev["recorrente"] is False and ev["description"] == "Capítulo 3"
    assert ev["materiaId"] == MID and ev["cor"]
    # Os do Canvas continuam somente leitura.
    assert all(e["editavel"] is False for e in cliente.get("/api/eventos").json() if e["fonte"] == "canvas")


def test_evento_sem_materia(cliente, seg):
    _criar(cliente, seg, materiaId=None, tipo="pessoal", titulo="Dentista")
    (ev,) = _editaveis(cliente)
    assert ev["materiaId"] is None and ev["cor"] is None and ev["type"] == "pessoal"


def test_mover_redimensionar_e_desfazer(cliente, seg):
    r = _criar(cliente, seg)
    quarta = seg + timedelta(days=2)
    m = cliente.patch(f"/api/eventos/{r['id']}", json={"inicio": _dt(quarta, 14, 15).isoformat(),
                                                       "fim": _dt(quarta, 16, 15).isoformat()})
    assert m.status_code == 200, m.text
    (ev,) = _editaveis(cliente)
    assert datetime.fromisoformat(ev["start"]) == _dt(quarta, 14, 15)
    # Redimensionar: só o fim muda (o id é o da data original do evento único, que agora é a quarta).
    rd = cliente.patch(f"/api/eventos/{ev['id']}", json={"fim": _dt(quarta, 17).isoformat()})
    assert rd.status_code == 200
    (ev,) = _editaveis(cliente)
    assert datetime.fromisoformat(ev["end"]) == _dt(quarta, 17)
    # Desfazer o redimensionamento e depois o movimento.
    assert cliente.post(f"/api/eventos/desfazer/{rd.json()['desfazer']}").status_code == 204
    assert datetime.fromisoformat(_editaveis(cliente)[0]["end"]) == _dt(quarta, 16, 15)
    assert cliente.post(f"/api/eventos/desfazer/{m.json()['desfazer']}").status_code == 204
    (ev,) = _editaveis(cliente)
    assert datetime.fromisoformat(ev["start"]) == _dt(seg, 14)
    # O mesmo token não desfaz duas vezes.
    assert cliente.post(f"/api/eventos/desfazer/{m.json()['desfazer']}").status_code == 404


def test_excluir_e_desfazer(cliente, seg):
    r = _criar(cliente, seg)
    x = cliente.delete(f"/api/eventos/{r['id']}")
    assert x.status_code == 200 and _editaveis(cliente) == []
    assert cliente.post(f"/api/eventos/desfazer/{x.json()['desfazer']}").status_code == 204
    assert [e["id"] for e in _editaveis(cliente)] == [r["id"]]


def test_validacao(cliente, seg):
    assert cliente.post("/api/eventos", json={"titulo": "", "inicio": _dt(seg, 14).isoformat(),
                                              "fim": _dt(seg, 15).isoformat()}).status_code == 422
    assert cliente.post("/api/eventos", json={"titulo": "X", "inicio": _dt(seg, 14).isoformat(),
                                              "fim": _dt(seg, 13).isoformat()}).status_code == 422
    assert cliente.patch("/api/eventos/u-naoexiste-2026-01-01", json={"fim": _dt(seg, 13).isoformat()}
                         ).status_code == 404
    r = _criar(cliente, seg)
    assert cliente.patch(f"/api/eventos/{r['id']}", json={"fim": _dt(seg, 13).isoformat()}).status_code == 422


def _repetido(cliente, seg):
    _criar(cliente, seg, repetirAte=(seg + timedelta(days=21)).isoformat())
    evs = sorted(_editaveis(cliente, fim=_dt(seg + timedelta(days=30), 0).isoformat()), key=lambda e: e["start"])
    assert len(evs) == 4 and all(e["recorrente"] for e in evs)
    return evs


def test_repeticao_escopos_ao_mover(cliente, seg):
    fim = _dt(seg + timedelta(days=30), 0).isoformat()
    evs = _repetido(cliente, seg)
    # Só esta: a segunda ocorrência vai para as 18h.
    d1 = seg + timedelta(days=7)
    cliente.patch(f"/api/eventos/{evs[1]['id']}", json={"escopo": "ocorrencia", "inicio": _dt(d1, 18).isoformat(),
                                                       "fim": _dt(d1, 20).isoformat()})
    horas = [datetime.fromisoformat(e["start"]).hour for e in sorted(_editaveis(cliente, fim=fim), key=lambda e: e["start"])]
    assert horas == [14, 18, 14, 14]
    # Esta e as próximas (a partir da terceira): 9h.
    d2 = seg + timedelta(days=14)
    cliente.patch(f"/api/eventos/{evs[2]['id']}", json={"escopo": "proximas", "inicio": _dt(d2, 9).isoformat(),
                                                       "fim": _dt(d2, 11).isoformat()})
    horas = [datetime.fromisoformat(e["start"]).hour for e in sorted(_editaveis(cliente, fim=fim), key=lambda e: e["start"])]
    assert horas == [14, 18, 9, 9]
    # Todas (pela primeira): a série original anda 1 h; a nova série (9h) não muda.
    m = cliente.patch(f"/api/eventos/{evs[0]['id']}", json={"escopo": "todas", "inicio": _dt(seg, 15).isoformat(),
                                                           "fim": _dt(seg, 17).isoformat()})
    horas = [datetime.fromisoformat(e["start"]).hour for e in sorted(_editaveis(cliente, fim=fim), key=lambda e: e["start"])]
    assert horas == [15, 18, 9, 9]
    cliente.post(f"/api/eventos/desfazer/{m.json()['desfazer']}")
    horas = [datetime.fromisoformat(e["start"]).hour for e in sorted(_editaveis(cliente, fim=fim), key=lambda e: e["start"])]
    assert horas == [14, 18, 9, 9]


def test_repeticao_escopos_ao_excluir(cliente, seg):
    fim = _dt(seg + timedelta(days=30), 0).isoformat()
    evs = _repetido(cliente, seg)
    x = cliente.delete(f"/api/eventos/{evs[1]['id']}", params={"escopo": "ocorrencia"})
    assert len(_editaveis(cliente, fim=fim)) == 3
    cliente.post(f"/api/eventos/desfazer/{x.json()['desfazer']}")  # o toast "Desfazer" logo em seguida
    assert len(_editaveis(cliente, fim=fim)) == 4
    cliente.delete(f"/api/eventos/{evs[1]['id']}", params={"escopo": "ocorrencia"})
    cliente.delete(f"/api/eventos/{evs[2]['id']}", params={"escopo": "proximas"})
    assert [e["id"] for e in _editaveis(cliente, fim=fim)] == [evs[0]["id"]]
    cliente.delete(f"/api/eventos/{evs[0]['id']}", params={"escopo": "todas"})
    assert _editaveis(cliente, fim=fim) == []


def test_aula_da_rotina_so_esta_e_esta_e_as_proximas(cliente, seg):
    fim = _dt(seg + timedelta(days=22), 0).isoformat()
    fim_largo = _dt(seg + timedelta(days=26), 0).isoformat()
    cliente.put("/api/rotina", json=[{"materiaId": MID, "dia": 1, "inicio": "19:00", "fim": "20:40", "local": "H15"}])
    aulas = sorted(_editaveis(cliente, inicio=_dt(seg, 0).isoformat(), fim=fim), key=lambda e: e["start"])
    assert len(aulas) == 4 and all(a["fonte"] == "rotina" and a["recorrente"] for a in aulas)
    # Só esta aula: arrastada para terça 08:00.
    ter = seg + timedelta(days=1)
    r = cliente.patch(f"/api/eventos/{aulas[0]['id']}", json={"escopo": "ocorrencia", "inicio": _dt(ter, 8).isoformat(),
                                                              "fim": _dt(ter, 9, 40).isoformat()})
    assert r.status_code == 200, r.text
    aulas2 = sorted(_editaveis(cliente, inicio=_dt(seg, 0).isoformat(), fim=fim), key=lambda e: e["start"])
    assert datetime.fromisoformat(aulas2[0]["start"]) == _dt(ter, 8) and datetime.fromisoformat(aulas2[1]["start"]).hour == 19
    # Esta e as próximas, a partir da terceira: quarta 10:00. A rotina do assistente mostra só a linha que vale.
    d = seg + timedelta(days=14)
    qua = d + timedelta(days=2)
    cliente.patch(f"/api/eventos/{aulas[2]['id']}", json={"escopo": "proximas", "inicio": _dt(qua, 10).isoformat(),
                                                          "fim": _dt(qua, 11, 40).isoformat()})
    aulas3 = sorted(_editaveis(cliente, inicio=_dt(seg, 0).isoformat(), fim=fim_largo), key=lambda e: e["start"])
    assert [datetime.fromisoformat(a["start"]).weekday() for a in aulas3] == [1, 0, 2, 2]
    assert all(a.get("local") == "H15" for a in aulas3)


def test_materia_vista_zera_o_badge(cliente):
    def novidades():
        return {m["id"]: m["novidades"] for m in cliente.get("/api/materias").json()}

    banco = banco_do_cliente(cliente)
    banco.registrar_sync(CURSO, 3)
    assert novidades()[MID] == 3
    assert cliente.post(f"/api/materias/{MID}/visto").status_code == 204
    assert novidades()[MID] == 0
    banco.registrar_sync(CURSO, 2)  # nova sincronização com novidades: o badge volta
    assert novidades()[MID] == 2
    assert cliente.post("/api/materias/999/visto").status_code == 404


def test_prova_do_aluno_vira_avaliacao_da_materia(cliente, seg):
    r = _criar(cliente, seg, titulo="Prova de SQL", tipo="prova")
    m = cliente.get(f"/api/materias/{MID}").json()
    (p,) = [p for p in m["prazos"] if p.get("fonte") == "aluno"]
    assert p["id"] == r["id"] and p["categoria"] == "avaliacao" and p["tipo"] == "prova"
    eventos = cliente.get("/api/eventos").json()
    # O evento do aluno não é duplicado como "prova do Canvas", mas ganha a revisão da véspera.
    assert [e["id"] for e in eventos if e["type"] == "prova" and "Prova de SQL" in e["title"]] == [r["id"]]
    assert any(e["type"] == "revisao" and e["title"] == "Revisão para Prova de SQL" for e in eventos)
    # Excluída, some dos prazos.
    assert cliente.request("DELETE", f"/api/eventos/{r['id']}", params={"escopo": "todas"}).status_code in (200, 204)
    assert not [p for p in cliente.get(f"/api/materias/{MID}").json()["prazos"] if p.get("fonte") == "aluno"]


# ---------------------------------------------------------------------------
# Fuso: registro criado às 22h de Brasília (01h UTC do dia seguinte)
# ---------------------------------------------------------------------------
BRASILIA = timezone(timedelta(hours=-3))


def test_evento_das_22h_de_brasilia_fica_no_mesmo_dia(cliente, seg, tipo_banco):
    inicio = datetime.combine(seg, time(22, 0), BRASILIA)
    corpo = {"titulo": "Revisão noturna", "tipo": "estudo", "materiaId": MID,
             "inicio": inicio.isoformat(), "fim": (inicio + timedelta(hours=1)).isoformat()}
    assert cliente.post("/api/eventos", json=corpo).status_code == 201
    (ev,) = _editaveis(cliente)
    volta = datetime.fromisoformat(ev["start"]).astimezone(BRASILIA)
    assert (volta.date(), volta.hour) == (seg, 22)
    if tipo_banco == "mongo":
        doc = cliente.app.state.banco.db.eventos.find_one({})
        assert doc["inicio"] == datetime.combine(seg + timedelta(days=1), time(1, 0), timezone.utc)


def test_resumo_das_22h_de_brasilia_mostra_o_dia_local(cliente, monkeypatch, tipo_banco):
    momento = datetime(2026, 12, 15, 22, 30, tzinfo=BRASILIA)
    if tipo_banco == "mongo":
        monkeypatch.setattr("src.db.banco_mongo.agora", lambda: momento.astimezone(timezone.utc))
    else:
        monkeypatch.setattr("api.db.agora_iso", lambda: momento.astimezone(timezone.utc).isoformat())
    assert cliente.post("/api/resumos", json={"materia_id": MID, "tema": "sql"}).status_code in (200, 202)
    (r,) = cliente.get("/api/resumos").json()
    criado = datetime.fromisoformat(r["criadoEm"].replace("Z", "+00:00"))
    assert criado.utcoffset() == timedelta(0)  # a API manda em UTC (o front converte com new Date)
    assert criado.astimezone(BRASILIA).date() == date(2026, 12, 15)