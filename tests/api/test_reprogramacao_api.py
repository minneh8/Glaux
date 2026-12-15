"""Itens do Canvas (e revisões) arrastados no calendário: mudança só local, com a data real preservada."""

from datetime import datetime, timedelta

import pytest

from .conftest import CURSO, UID, banco_do_cliente, pessoal

ENTREGA = f"{CURSO}-entrega-{CURSO}-3"   # "Projeto final", em 20 dias
PROVA = f"{CURSO}-prova-{CURSO}-1"       # "Prova 1", em 5 dias
REVISAO = f"{CURSO}-revisao-{CURSO}-1"


def _evento(c, evento_id, **params):
    return next((e for e in c.get("/api/eventos", params=params).json() if e["id"] == evento_id), None)


def _d(texto):
    return datetime.fromisoformat(texto)


def _mover(c, evento_id, **delta):
    ev = _evento(c, evento_id)
    ini, fim = _d(ev["start"]) + timedelta(**delta), _d(ev["end"]) + timedelta(**delta)
    r = c.put(f"/api/eventos/{evento_id}/reprogramacao", json={"inicio": ini.isoformat(), "fim": fim.isoformat()})
    assert r.status_code == 200, r.text
    return ini, fim, r.json()["desfazer"]


def _prazos(c):
    return c.get(f"/api/materias/{CURSO}").json()["prazos"]


@pytest.mark.parametrize("evento_id", [ENTREGA, PROVA])
def test_reprogramar_move_o_card_e_guarda_o_prazo_real(cliente, evento_id):
    antes, prazos = _evento(cliente, evento_id), _prazos(cliente)
    desempenho = cliente.get("/api/desempenho/base").json()["plano"]
    assert "reprogramado" not in antes
    arquivo = pessoal(banco_do_cliente(cliente).caminho.parent) / "assignments.json"
    conteudo = arquivo.read_bytes()

    ini, fim, _ = _mover(cliente, evento_id, days=-2, minutes=-45)

    ev = _evento(cliente, evento_id)
    assert (_d(ev["start"]), _d(ev["end"])) == (ini, fim)
    assert ev["reprogramado"] is True and ev["editavel"] is False
    assert (ev["inicioReal"], ev["fimReal"]) == (antes["start"], antes["end"])
    assert ev["prazoReal"] == next(p["data"] for p in prazos if p["id"] == ev["atividadeId"])
    # Avisos, "Sua semana" e Desempenho saem dos prazos, que não mudam; nem o que veio do Canvas.
    assert _prazos(cliente) == prazos
    assert cliente.get("/api/desempenho/base").json()["plano"] == desempenho
    assert arquivo.read_bytes() == conteudo


def test_guarda_na_tabela_do_usuario(cliente):
    ini, fim, _ = _mover(cliente, ENTREGA, days=1)
    linhas = banco_do_cliente(cliente)._exec("SELECT * FROM reprogramacao_canvas")
    assert [tuple(l)[:3] for l in linhas] == [(UID, CURSO, 3)]
    assert (_d(linhas[0]["inicio"]), _d(linhas[0]["fim"])) == (ini, fim)


def test_restaurar_volta_para_a_data_original(cliente):
    antes = _evento(cliente, ENTREGA)
    _mover(cliente, ENTREGA, days=1)
    r = cliente.delete(f"/api/eventos/{ENTREGA}/reprogramacao")
    assert r.status_code == 200 and _evento(cliente, ENTREGA) == antes
    assert banco_do_cliente(cliente).reprogramacoes_canvas() == {}
    # Desfazer a restauração traz de volta o horário reprogramado.
    assert cliente.post(f"/api/eventos/desfazer/{r.json()['desfazer']}").status_code == 204
    assert _evento(cliente, ENTREGA)["reprogramado"] is True


def test_desfazer_volta_um_passo_de_cada_vez(cliente):
    antes = _evento(cliente, ENTREGA)
    ini, _, t1 = _mover(cliente, ENTREGA, days=1)
    _, _, t2 = _mover(cliente, ENTREGA, days=1)
    assert cliente.post(f"/api/eventos/desfazer/{t2}").status_code == 204
    assert _d(_evento(cliente, ENTREGA)["start"]) == ini
    assert cliente.post(f"/api/eventos/desfazer/{t1}").status_code == 204
    assert _evento(cliente, ENTREGA) == antes


def test_arrastar_de_volta_para_o_lugar_deixa_de_ser_reprogramado(cliente):
    antes = _evento(cliente, ENTREGA)
    _mover(cliente, ENTREGA, days=1)
    _mover(cliente, ENTREGA, days=-1)
    assert _evento(cliente, ENTREGA) == antes


def test_aparece_no_periodo_do_horario_novo_e_no_do_real(cliente):
    real = _d(_evento(cliente, ENTREGA)["start"])
    ini, _, _ = _mover(cliente, ENTREGA, days=-10)
    for centro in (real, ini):
        periodo = {"inicio": (centro - timedelta(days=1)).isoformat(), "fim": (centro + timedelta(days=1)).isoformat()}
        assert _evento(cliente, ENTREGA, **periodo)["reprogramado"] is True


def test_revisao_tambem_move_e_a_prova_fica(cliente):
    prova, revisao = _evento(cliente, PROVA), _evento(cliente, REVISAO)
    ini, _, _ = _mover(cliente, REVISAO, hours=2)
    ev = _evento(cliente, REVISAO)
    assert _d(ev["start"]) == ini and ev["reprogramado"] is True and "prazoReal" not in ev
    assert _evento(cliente, PROVA) == prova
    assert cliente.delete(f"/api/eventos/{REVISAO}/reprogramacao").status_code == 200
    assert _evento(cliente, REVISAO) == revisao


def test_validacao(cliente):
    ev = _evento(cliente, ENTREGA)
    invertido = {"inicio": ev["end"], "fim": ev["start"]}
    assert cliente.put(f"/api/eventos/{ENTREGA}/reprogramacao", json=invertido).status_code == 422
    corpo = {"inicio": ev["start"], "fim": ev["end"]}
    for inexistente in (f"{CURSO}-entrega-{CURSO}-999", "999-entrega-999-1", "qualquer"):
        assert cliente.put(f"/api/eventos/{inexistente}/reprogramacao", json=corpo).status_code == 404
        assert cliente.delete(f"/api/eventos/{inexistente}/reprogramacao").status_code == 404


def test_cada_usuario_tem_a_sua(app, cliente):
    _mover(cliente, ENTREGA, days=1)
    banco = app.state.banco
    assert banco.do_usuario(UID + 1).reprogramacoes_canvas() == {}
    banco.excluir_usuario(UID)
    assert banco.do_usuario(UID).reprogramacoes_canvas() == {}
