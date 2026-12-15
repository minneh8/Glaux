"""Tema barrado por palavra que o material não usa: sugestão com o termo do material."""

import math

from dubles_gerador import BuscarFalso, EmbutirFalso, LLMFalso
from src.agente_gerador import node, service
from src.agente_gerador.service import gerar_questoes, sugerir_temas
from src.interface import acoes
from src.state import GlauxState

DIM = EmbutirFalso.DIMENSAO


def vetor(*pesos):
    """Vetor unitário nas últimas posições (longe dos one-hot do EmbutirFalso)."""
    v = [0.0] * DIM
    for i, peso in enumerate(pesos):
        v[DIM - 1 - i] = peso
    norma = math.sqrt(sum(x * x for x in v))
    return [x / norma for x in v]


def parecido(sim, eixo):
    """Cosseno `sim` com vetor(1): o resto vai para outra posição."""
    pesos = [sim] + [0.0] * eixo
    pesos[eixo] = math.sqrt(1 - sim * sim)
    return vetor(*pesos)


E5 = EmbutirFalso({
    "gestão": vetor(1),
    "gerenciamento": parecido(0.985, 1),
    "administração": parecido(0.97, 2),
    "configuração": parecido(0.90, 3),
})

TRECHOS = [{
    "texto": "Gerenciamento de redes: administração e configuração dos roteadores.",
    "arquivo": "gerencia.pdf", "pagina": 3, "pagina_fim": 3, "score": 0.9,
}]


def test_troca_a_palavra_que_faltou_e_mantem_acento():
    assert sugerir_temas("gestão de redes", ["gestao"], TRECHOS, E5) == [
        "gerenciamento de redes", "administração de redes"]


def test_parecida_abaixo_do_corte_nao_vira_sugestao():
    e5 = EmbutirFalso({"gestão": vetor(1), "gerenciamento": parecido(0.95, 1)})
    assert sugerir_temas("gestão de redes", ["gestao"], TRECHOS, e5) == []


def test_todas_as_que_faltaram_precisam_de_parecida():
    assert sugerir_temas("gestão da qualidade", ["gestao", "qualidade"], TRECHOS, E5) == []


def test_sem_palavra_faltando_nao_ha_sugestao():
    assert sugerir_temas("gerenciamento de redes", [], TRECHOS, E5) == []


def test_gerador_devolve_sugestao_sem_chamar_o_llm():
    llm = LLMFalso()  # qualquer chamada quebraria o teste
    resultado = gerar_questoes("gestão de redes", 42, 1, buscar=BuscarFalso(TRECHOS),
                               chamar_llm=llm, embutir=E5)
    assert resultado.status == "sem_material"
    assert resultado.sugestoes == ["gerenciamento de redes", "administração de redes"]
    assert "Termos parecidos no material: gerenciamento de redes; administração de redes." \
        in resultado.mensagem
    assert llm.chamadas == []


def test_no_e_acoes_repassam_as_sugestoes(monkeypatch):
    monkeypatch.setattr(node, "gerar_questoes", lambda *a, **k: service.gerar_questoes(
        *a, buscar=BuscarFalso(TRECHOS), chamar_llm=LLMFalso(), embutir=E5, **k))
    estado = GlauxState(user_id="u", tema="gestão de redes", curso_alvo=42,
                        quantidade_questoes=1)
    saida = node.gerador_questoes_node(estado)
    assert saida["generation_suggestions"] == ["gerenciamento de redes", "administração de redes"]
    assert acoes._agente_gerador(estado)["resultado"]["sugestoes"] == saida["generation_suggestions"]
