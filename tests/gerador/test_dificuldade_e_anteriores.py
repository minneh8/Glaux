"""Dificuldade do simulado e anti-repetição com o histórico, no serviço e no nó."""

import json

import pytest
from dubles_gerador import TRECHOS, BuscarFalso, LLMFalso, questao_multipla, resposta
from src.agente_gerador import historico, node, service
from src.agente_gerador.service import gerar_questoes, trechos_novos_primeiro
from src.state import GlauxState

SO_MULTIPLA = ("multipla_escolha",)


def pedido(llm, chamada=0):
    return llm.chamadas[chamada][1]["content"]


def ja_feitas(texto):
    return json.loads(texto.split("<ja_feitas>")[1].split("</ja_feitas>")[0])


@pytest.mark.parametrize("dificuldade", ["facil", "medio", "dificil"])
def test_dificuldade_vai_no_pedido_e_fica_em_cada_questao(buscar, dificuldade):
    llm = LLMFalso(resposta(questao_multipla(1)))
    resultado = gerar_questoes("overfitting", 42, 1, SO_MULTIPLA, buscar=buscar,
                               chamar_llm=llm, dificuldade=dificuldade)
    assert f"<dificuldade>{dificuldade}</dificuldade>" in pedido(llm)
    assert resultado.questoes[0].dificuldade == dificuldade
    assert resultado.questoes[0].tema == "overfitting"


def test_padrao_e_medio(buscar):
    llm = LLMFalso(resposta(questao_multipla(1)))
    resultado = gerar_questoes("overfitting", 42, 1, SO_MULTIPLA, buscar=buscar, chamar_llm=llm)
    assert resultado.questoes[0].dificuldade == "medio"


def test_dificuldade_e_tema_escritos_pelo_llm_sao_ignorados(buscar):
    llm = LLMFalso(resposta(questao_multipla(1, dificuldade="facil", tema="outro")))
    resultado = gerar_questoes("overfitting", 42, 1, SO_MULTIPLA, buscar=buscar,
                               chamar_llm=llm, dificuldade="dificil")
    assert resultado.questoes[0].dificuldade == "dificil"
    assert resultado.questoes[0].tema == "overfitting"


def test_dificuldade_desconhecida_levanta_value_error(buscar):
    with pytest.raises(ValueError, match="dificuldade"):
        gerar_questoes("overfitting", 42, 1, buscar=buscar, chamar_llm=LLMFalso(),
                       dificuldade="impossivel")


def test_prompt_define_os_tres_niveis():
    from prompts.agente_gerador_prompts import PROMPT_SISTEMA_GERADOR

    for nivel in ('"facil"', '"medio"', '"dificil"'):
        assert nivel in PROMPT_SISTEMA_GERADOR


# --- Anti-repetição com o histórico ----------------------------------------------

ANTERIOR = {"enunciado": "Questão de um simulado antigo?", "arquivo": TRECHOS[0]["arquivo"],
            "pagina": TRECHOS[0]["pagina"]}


def test_anteriores_vao_para_ja_feitas_desde_a_primeira_chamada(buscar):
    llm = LLMFalso(resposta(questao_multipla(1)))
    gerar_questoes("overfitting", 42, 1, SO_MULTIPLA, buscar=buscar, chamar_llm=llm,
                   anteriores=[ANTERIOR])
    assert ja_feitas(pedido(llm)) == [ANTERIOR]


def test_enunciado_igual_ao_do_historico_e_descartado_e_reposto(buscar):
    repetida = questao_multipla(1, enunciado=ANTERIOR["enunciado"])
    llm = LLMFalso(resposta(repetida), resposta(questao_multipla(2, TRECHOS[2])))
    resultado = gerar_questoes("overfitting", 42, 1, SO_MULTIPLA, buscar=buscar,
                               chamar_llm=llm, anteriores=[ANTERIOR])
    assert resultado.status == "ok"
    assert resultado.questoes[0].enunciado != ANTERIOR["enunciado"]
    assert len(llm.chamadas) == 2


def test_trechos_usados_vao_para_o_fim_sem_sumir():
    trechos = [dict(t) for t in TRECHOS[:3]]
    ordenados = trechos_novos_primeiro(trechos, [ANTERIOR])
    assert ordenados[-1]["pagina"] == ANTERIOR["pagina"]
    assert len(ordenados) == 3


# --- Nó -------------------------------------------------------------------------


def test_no_passa_dificuldade_e_le_o_historico(monkeypatch):
    historico.novo_simulado(
        42, "Overfitting",
        [{"tipo": "multipla_escolha", "enunciado": ANTERIOR["enunciado"],
          "trecho_referencia": {"arquivo": ANTERIOR["arquivo"], "pagina": ANTERIOR["pagina"]}}],
    )
    llm = LLMFalso(resposta(questao_multipla(1)))
    monkeypatch.setattr(node, "gerar_questoes", lambda *a, **k: service.gerar_questoes(
        *a, buscar=BuscarFalso(TRECHOS), chamar_llm=llm, **k))
    saida = node.gerador_questoes_node(GlauxState(
        user_id="u", tema="overfitting", curso_alvo=42, quantidade_questoes=1,
        dificuldade="facil"))
    assert saida["generation_status"] == "ok"
    assert saida["generated_questions"][0]["dificuldade"] == "facil"
    assert ja_feitas(pedido(llm)) == [ANTERIOR]


def test_no_com_dificuldade_invalida_grava_erro_sem_chamar_nada(monkeypatch):
    monkeypatch.setattr(node, "gerar_questoes", None)  # se for chamado, quebra
    saida = node.gerador_questoes_node(GlauxState(
        user_id="u", tema="t", curso_alvo=42, quantidade_questoes=1, dificuldade="extrema"))
    assert saida["generation_status"] == "erro"
    assert saida["generation_message"] == node.MENSAGEM_DIFICULDADE_INVALIDA


def test_no_sem_cota_do_gerador_avisa_sem_chamar_nada(monkeypatch):
    from src import cota_groq

    cota_groq.marcar_esgotado(service.MODELO)
    monkeypatch.setattr(node, "gerar_questoes", None)  # se for chamado, quebra
    saida = node.gerador_questoes_node(GlauxState(
        user_id="u", tema="t", curso_alvo=42, quantidade_questoes=1))
    assert saida["generation_status"] == "erro"
    assert saida["generation_message"] == service.MENSAGEM_SEM_COTA
