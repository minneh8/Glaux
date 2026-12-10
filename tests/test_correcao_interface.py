"""A correção na interface: acoes.corrigir_resposta() e a aba de questões do Streamlit.

Offline: o juiz é um dublê e a geração é substituída; nada chama Groq, RAG ou Canvas.
"""

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
for caminho in (ROOT, ROOT / "tests" / "gerador"):
    if str(caminho) not in sys.path:
        sys.path.insert(0, str(caminho))

from dubles_gerador import LLMFalso
from dubles_gerador import questao_dissertativa as _dissertativa_do_llm
from dubles_gerador import questao_multipla as _multipla_do_llm

from src.agente_gerador.service import RespostaLLM
from src.interface import acoes

TRECHO = {"arquivo": "aula_01.pdf", "pagina": 3, "pagina_fim": 3, "texto": "Trecho da aula."}


def questao_multipla() -> dict:
    """Como fica em generated_questions: já validada, com o trecho completo."""
    return _multipla_do_llm(trecho_referencia=TRECHO)


def questao_dissertativa() -> dict:
    return _dissertativa_do_llm(trecho_referencia=TRECHO)


RESPOSTA = "Os dados se dividem em k partes e cada parte vira teste uma vez."


def saida_juiz(v1: str, v2: str) -> RespostaLLM:
    itens = [
        {"numero": 1, "veredito": v1, "evidencia": "Os dados se dividem em k partes" if v1 != "ausente" else "", "justificativa": "ok"},
        {"numero": 2, "veredito": v2, "evidencia": "cada parte vira teste uma vez" if v2 != "ausente" else "", "justificativa": "ok"},
    ]
    return RespostaLLM(conteudo=json.dumps({"criterios": itens}), finish_reason="stop")


def test_multipla_escolha_certa_e_errada():
    certa = acoes.corrigir_resposta(questao_multipla(), "b")
    assert certa["erro"] is None
    assert certa["correcao"]["classificacao"] == "correta"
    errada = acoes.corrigir_resposta(questao_multipla(), "A")
    assert errada["correcao"]["classificacao"] == "incorreta"
    assert "A correta é B)" in errada["correcao"]["feedback"]


def test_letra_invalida_vira_mensagem():
    assert acoes.corrigir_resposta(questao_multipla(), "") == {
        "erro": acoes.MSG_LETRA_INVALIDA,
        "correcao": None,
    }


def test_questao_incompleta_vira_mensagem():
    questao = questao_dissertativa()
    del questao["criterios"]
    assert acoes.corrigir_resposta(questao, RESPOSTA)["erro"] == acoes.MSG_QUESTAO_INVALIDA


def test_dissertativa_passa_pelo_juiz():
    llm = LLMFalso(saida_juiz("atendido", "atendido"), saida_juiz("atendido", "atendido"))
    resultado = acoes.corrigir_resposta(questao_dissertativa(), RESPOSTA, chamar_llm=llm)
    assert resultado["erro"] is None
    assert resultado["correcao"]["classificacao"] == "correta"
    assert len(llm.chamadas) == 2


def test_erro_do_groq_vira_mensagem(monkeypatch):
    groq = pytest.importorskip("groq")

    def juiz_fora(_mensagens):
        raise groq.APIConnectionError(request=None)

    monkeypatch.setattr(acoes, "_eh_erro_groq", lambda e: True)
    resultado = acoes.corrigir_resposta(questao_multipla(), "B", chamar_llm=juiz_fora)
    assert resultado["erro"] is None  # múltipla escolha não chama o juiz

    def quebra(*_a, **_k):
        raise RuntimeError("fora do ar")

    monkeypatch.setattr("src.agente_gerador.correcao.corrigir", quebra)
    assert acoes.corrigir_resposta(questao_multipla(), "B")["erro"] == acoes.MSG_ERRO_GROQ


def test_classes_tem_rotulo_na_interface():
    from typing import get_args

    from src.agente_gerador.models import Classificacao

    assert set(acoes.ROTULOS_CLASSIFICACAO) == set(get_args(Classificacao))


# --------------------------------------------------------------------------
# Aba de questões (Streamlit AppTest)
# --------------------------------------------------------------------------
def _app_questoes():
    import sys
    from pathlib import Path

    raiz = Path.cwd()
    if str(raiz) not in sys.path:
        sys.path.insert(0, str(raiz))
    sys.path.insert(0, str(raiz / "tests"))
    from test_correcao_interface import questao_dissertativa, questao_multipla

    from app import streamlit_app as app
    from src.interface import acoes

    def executar_falso(acao, curso_id, **kwargs):
        acoes.__dict__["_ultimo_pedido"] = kwargs
        return {
            "erro": None,
            "resultados": {"gerador": acoes.__dict__.get("_gerador_falso") or {
                "status": "ok", "questoes": [questao_multipla(), questao_dissertativa()]}},
            "agentes": ["gerador"],
            "tempos": {"gerador": 0.1},
            "tempo_total": 0.1,
        }

    def corrigir_falso(questao, resposta, **kwargs):
        if questao["tipo"] == "multipla_escolha":
            return acoes.__dict__["_corrigir_original"](questao, resposta)
        return {
            "erro": None,
            "correcao": {
                "status": "ok",
                "classificacao": "parcialmente_correta",
                "nota": 0.67,
                "feedback": "Resposta parcialmente correta.\nFaltou: x.",
            },
        }

    def simulado_falso(curso_id, questoes, respostas):
        # não grava student_performance.json; conta as gravações e devolve o que recebeu
        acoes.__dict__["_simulados_gravados"] = acoes.__dict__.get("_simulados_gravados", 0) + 1
        return {
            "nota": 5.0,
            "acertos": 1,
            "total": 2,
            "topicos_errados": [f"{k}={v}" for k, v in sorted(respostas.items())],
            "detalhes": [],
        }

    acoes.__dict__.setdefault("_corrigir_original", acoes.corrigir_resposta)
    acoes.corrigir_simulado = simulado_falso
    acoes.executar_acao = executar_falso
    acoes.corrigir_resposta = corrigir_falso
    app.garantir_modelo = lambda: None
    app.aba_questoes(42, "Curso")


@pytest.fixture
def app_test(monkeypatch, tmp_path):
    testing = pytest.importorskip("streamlit.testing.v1")
    from src.agente_gerador import historico

    monkeypatch.chdir(ROOT)
    # O histórico dos simulados vai para uma pasta temporária, nunca para data/.
    monkeypatch.setattr(historico, "DIR_SIMULADOS", tmp_path / "simulados")
    original = acoes.corrigir_resposta, acoes.executar_acao, acoes.corrigir_simulado
    yield testing.AppTest.from_function(_app_questoes, default_timeout=30)
    acoes.corrigir_resposta, acoes.executar_acao, acoes.corrigir_simulado = original


def test_aba_questoes_corrige_e_mantem_as_questoes(app_test):
    at = app_test
    at.run()
    at.text_input(key="tema_quest").input("validação cruzada")
    at.button(key="btn_quest").click().run()
    assert not at.exception
    assert len(at.radio) == 1 and len(at.text_area) == 1
    assert not any("Resposta correta" in c.value for c in at.caption)  # sem spoiler

    at.radio(key="resp_42_1").set_value("B")
    at.button(key="btn_corr_42_1").click().run()
    assert any("Correta" in s.value for s in at.success)

    at.text_area(key="resp_42_2").input("Divide em k partes.")
    at.button(key="btn_corr_42_2").click().run()
    assert any("Parcialmente correta" in s.value for s in at.info)
    assert any("Correta" in s.value for s in at.success)  # a 1ª correção continua na tela
    assert len(at.radio) == 1  # as questões não somem depois do clique


def test_multipla_sem_letra_pede_escolha(app_test):
    at = app_test
    at.run()
    at.text_input(key="tema_quest").input("tema")
    at.button(key="btn_quest").click().run()
    at.button(key="btn_corr_42_1").click().run()
    assert any(acoes.MSG_LETRA_INVALIDA in w.value for w in at.warning)


def test_salvar_desempenho_usa_as_correcoes(app_test):
    at = app_test
    at.run()
    at.text_input(key="tema_quest").input("tema")
    at.button(key="btn_quest").click().run()
    at.button(key="btn_corrigir_42").click().run()
    assert any("Corrija pelo menos uma questão" in w.value for w in at.warning)

    at.radio(key="resp_42_1").set_value("B")
    at.button(key="btn_corr_42_1").click().run()
    at.text_area(key="resp_42_2").input("Divide em k partes.")
    at.button(key="btn_corr_42_2").click().run()
    at.button(key="btn_corrigir_42").click().run()
    assert not at.exception
    assert any("5.0 / 10.0" in s.value for s in at.success)
    revisao = " ".join(w.value for w in at.warning)
    assert "=B" in revisao
    assert "'nota': 0.67" in revisao and "parcialmente_correta" in revisao  # vale a nota


def test_salvar_desempenho_duas_vezes_grava_um_simulado_so(app_test):
    from app.streamlit_app import MSG_DESEMPENHO_JA_SALVO

    acoes.__dict__["_simulados_gravados"] = 0
    at = app_test
    at.run()
    at.text_input(key="tema_quest").input("tema")
    at.button(key="btn_quest").click().run()
    at.radio(key="resp_42_1").set_value("B")
    at.button(key="btn_corr_42_1").click().run()
    at.button(key="btn_corrigir_42").click().run()
    at.button(key="btn_corrigir_42").click().run()
    assert not at.exception
    assert acoes.__dict__["_simulados_gravados"] == 1
    assert any(MSG_DESEMPENHO_JA_SALVO in w.value for w in at.warning)

    # Um simulado novo pode ser salvo de novo.
    at.button(key="btn_quest").click().run()
    at.radio(key="resp_42_1").set_value("B")
    at.button(key="btn_corr_42_1").click().run()
    at.button(key="btn_corrigir_42").click().run()
    assert acoes.__dict__["_simulados_gravados"] == 2


def test_fonte_mostra_uma_pagina_sem_intervalo(app_test):
    at = app_test
    at.run()
    at.text_input(key="tema_quest").input("tema")
    at.button(key="btn_quest").click().run()
    fontes = [c.value for c in at.caption if c.value.startswith("Fonte:")]
    assert fontes and all(f == "Fonte: aula_01.pdf, p. 3" for f in fontes)


def test_recarregar_a_pagina_mantem_simulado_respostas_e_correcoes(app_test):
    at = app_test
    at.run()
    at.text_input(key="tema_quest").input("tema")
    at.button(key="btn_quest").click().run()
    at.radio(key="resp_42_1").set_value("B")
    at.button(key="btn_corr_42_1").click().run()
    at.text_area(key="resp_42_2").input("Divide em k partes.")
    at.button(key="btn_corr_42_2").click().run()
    at.button(key="btn_corrigir_42").click().run()

    recarregada = type(at).from_function(_app_questoes, default_timeout=30)  # sessão nova
    recarregada.run()
    assert not recarregada.exception
    assert recarregada.radio(key="resp_42_1").value == "B"
    assert recarregada.text_area(key="resp_42_2").value == "Divide em k partes."
    assert any("Correta" in s.value for s in recarregada.success)
    assert any("Parcialmente correta" in i.value for i in recarregada.info)
    recarregada.button(key="btn_corrigir_42").click().run()  # já salvo antes de recarregar
    from app.streamlit_app import MSG_DESEMPENHO_JA_SALVO

    assert any(MSG_DESEMPENHO_JA_SALVO in w.value for w in recarregada.warning)


def test_dificuldade_escolhida_vai_para_o_gerador_e_para_o_historico(app_test, tmp_path):
    from src.agente_gerador import historico

    at = app_test
    at.run()
    assert at.selectbox(key="dificuldade_quest").value == "medio"  # padrão
    at.selectbox(key="dificuldade_quest").set_value("dificil")
    at.text_input(key="tema_quest").input("tema")
    at.button(key="btn_quest").click().run()
    assert acoes.__dict__["_ultimo_pedido"]["dificuldade"] == "dificil"
    assert historico.ultimo(42)["dificuldade"] == "dificil"


def test_gerar_de_novo_limpa_as_respostas_do_simulado_anterior(app_test):
    at = app_test
    at.run()
    at.text_input(key="tema_quest").input("tema")
    at.button(key="btn_quest").click().run()
    at.radio(key="resp_42_1").set_value("B")
    at.button(key="btn_corr_42_1").click().run()
    at.button(key="btn_quest").click().run()
    assert at.radio(key="resp_42_1").value is None
    assert not any("Correta" in s.value for s in at.success)


def test_sem_cota_de_nenhum_juiz_avisa_e_nao_corrige(monkeypatch):
    from src import cota_groq
    from src.agente_gerador import correcao

    cota_groq.marcar_esgotado(correcao.MODELO_JUIZ)
    cota_groq.marcar_esgotado(correcao.MODELO_RESERVA)
    monkeypatch.setattr(correcao, "chamar_groq", None)  # se for chamado, quebra
    resultado = acoes.corrigir_resposta(questao_dissertativa(), RESPOSTA)
    assert resultado == {"erro": acoes.MSG_SEM_COTA_CORRETOR, "correcao": None}
    # múltipla escolha não usa o Groq: continua corrigindo
    assert acoes.corrigir_resposta(questao_multipla(), "B")["erro"] is None


def test_saldo_da_cota_por_modelo():
    from src import cota_groq

    cota_groq.registrar("openai/gpt-oss-20b", 5000)
    saldo = acoes.saldo_cota_groq()
    assert set(saldo) == {"openai/gpt-oss-20b", "openai/gpt-oss-120b"}
    assert saldo["openai/gpt-oss-20b"] == {"gasto": 5000, "saldo": 195000, "limite": 200000}


def test_aba_mostra_a_cota_de_hoje(app_test):
    at = app_test
    at.run()
    assert any("Cota de hoje no Groq" in c.value for c in at.caption)


def _resultado(classificacao, nota=0.5):
    return {
        "erro": None,
        "correcao": {"status": "ok", "classificacao": classificacao, "nota": nota},
    }


def test_respostas_para_o_tutor():
    questoes = [
        {"id": "m", "tipo": "multipla_escolha"},
        {"id": "d1", "tipo": "dissertativa"},
        {"id": "d2", "tipo": "dissertativa"},
        {"id": "d3", "tipo": "dissertativa"},
        {"tipo": "dissertativa"},
    ]
    correcoes = {
        "7_1": _resultado("incorreta"),
        "7_2": _resultado("parcialmente_correta"),
        "7_3": _resultado("parcialmente_incorreta"),
        "7_4": {"erro": "Groq fora do ar", "correcao": None},
        "7_5": {"erro": None, "correcao": {"status": "erro", "classificacao": None}},
    }
    respostas = acoes.respostas_para_o_tutor(7, questoes, correcoes, {"resp_7_1": "C"})
    assert respostas == {
        "m": "C",
        "d1": {"nota": 0.5, "classificacao": "parcialmente_correta"},
        "d2": {"nota": 0.5, "classificacao": "parcialmente_incorreta"},
    }


def test_simulado_de_revisao_sem_temas_fracos_avisa(app_test, monkeypatch):
    from src import performance_store

    monkeypatch.setattr(performance_store, "temas_para_revisao", lambda *a, **k: [])
    at = app_test
    at.run()
    at.button(key="btn_revisao").click().run()
    assert not at.exception
    assert any(acoes.MSG_SEM_TEMAS_FRACOS in w.value for w in at.warning)
    assert len(at.radio) == 0


def test_simulado_de_revisao_mostra_questoes_e_grava_no_historico(app_test, monkeypatch):
    from src import performance_store
    from src.agente_gerador import historico

    monkeypatch.setattr(performance_store, "temas_para_revisao", lambda *a, **k: [
        {"tema": "Camada de Rede", "media": 2.5, "n": 4, "assuntos_errados": ["roteamento"]}])
    at = app_test
    at.run()
    at.button(key="btn_revisao").click().run()
    assert not at.exception
    assert any("Camada de Rede" in i.value for i in at.info)
    assert len(at.radio) == 1 and len(at.text_area) == 1
    assert acoes.__dict__["_ultimo_pedido"]["foco"] == ["roteamento"]
    salvo = historico.ultimo(42)
    assert salvo["revisao"] is True and salvo["tema"] == "revisão: Camada de Rede"



def test_tema_barrado_mostra_sugestao_e_o_clique_preenche_o_tema(app_test, monkeypatch):
    monkeypatch.setitem(acoes.__dict__, "_gerador_falso", {
        "status": "sem_material", "questoes": [],
        "mensagem": 'Não encontrei no material desta disciplina as palavras "gestao".',
        "sugestoes": ["gerenciamento de redes", "administração de redes"],
    })
    at = app_test
    at.run()
    at.text_input(key="tema_quest").input("gestão de redes")
    at.button(key="btn_quest").click().run()
    assert any("gestao" in w.value for w in at.warning)
    at.button(key="btn_sugestao_1").click().run()
    assert not at.exception
    assert at.text_input(key="tema_quest").value == "gerenciamento de redes"
