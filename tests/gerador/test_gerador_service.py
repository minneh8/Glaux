"""Testes do serviço do gerador: gerar_questoes, validar_saida e chamar_groq.

O RAG e o LLM são falsos (dubles_gerador.py): nada usa rede nem .env.
"""

import json
import random
import logging
from types import SimpleNamespace

import groq
import httpx
import pytest
from dubles_gerador import (
    TRECHO_FRACO,
    TRECHOS,
    BuscarFalso,
    LLMFalso,
    questao_dissertativa,
    questao_multipla,
    referencia,
    resposta,
)
from prompts.agente_gerador_prompts import (
    EXEMPLO_SAIDA,
    EXEMPLO_TIPOS,
    EXEMPLO_TRECHOS,
    PROMPT_SISTEMA_GERADOR,
)
from src.agente_gerador import service
from src.agente_gerador.models import QuestaoDissertativa, QuestaoMultiplaEscolha
from src.agente_gerador.service import (
    SCORE_MINIMO,
    RespostaLLM,
    SaidaInvalida,
    gerar_questoes,
    selecionar_trechos,
    validar_saida,
)

AMBOS = ("multipla_escolha", "dissertativa")
TRECHOS_BONS = [t for t in TRECHOS if t is not TRECHO_FRACO]


def gerar(buscar, llm, quantidade=2, tipos=AMBOS, tema="overfitting"):
    return gerar_questoes(tema, 42, quantidade, tipos, buscar=buscar, chamar_llm=llm)


def sem_chave(questao: dict, chave: str) -> dict:
    copia = dict(questao)
    del copia[chave]
    return copia


def erro_de_conexao() -> groq.APIConnectionError:
    pedido = httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions")
    return groq.APIConnectionError(request=pedido)


# --- Caminho feliz -----------------------------------------------------------


def test_gera_a_quantidade_pedida(buscar):
    llm = LLMFalso(
        resposta(questao_multipla(1), questao_dissertativa(2), questao_multipla(3, TRECHOS[2]))
    )
    resultado = gerar(buscar, llm, quantidade=3)
    assert resultado.status == "ok"
    assert len(resultado.questoes) == 3
    assert resultado.mensagem is None
    assert len(llm.chamadas) == 1


def test_multipla_escolha_sai_com_4_alternativas(buscar):
    llm = LLMFalso(resposta(questao_multipla(1), questao_multipla(2, TRECHOS[1])))
    resultado = gerar(buscar, llm, tipos=("multipla_escolha",))
    for questao in resultado.questoes:
        assert isinstance(questao, QuestaoMultiplaEscolha)
        assert list(questao.alternativas) == ["A", "B", "C", "D"]
        assert questao.correta in ("A", "B", "C", "D")


def test_texto_da_referencia_e_o_original_do_rag(buscar):
    com_texto = {**referencia(TRECHOS[1]), "texto": "texto inventado pelo LLM"}
    llm = LLMFalso(resposta(questao_dissertativa(1, trecho_referencia=com_texto)))
    resultado = gerar(buscar, llm, quantidade=1, tipos=("dissertativa",))
    ref = resultado.questoes[0].trecho_referencia
    assert ref.texto == TRECHOS[1]["texto"]
    assert (ref.arquivo, ref.pagina) == (TRECHOS[1]["arquivo"], TRECHOS[1]["pagina"])
    assert ref.pagina_fim == TRECHOS[1]["pagina_fim"] == 6  # copiado do RAG, não do LLM


def test_pagina_fim_mandada_pelo_llm_e_ignorada(buscar):
    inventada = {**referencia(TRECHOS[0]), "pagina_fim": 99}
    llm = LLMFalso(resposta(questao_dissertativa(1, TRECHOS[0], trecho_referencia=inventada)))
    resultado = gerar(buscar, llm, quantidade=1, tipos=("dissertativa",))
    assert resultado.questoes[0].trecho_referencia.pagina_fim == TRECHOS[0]["pagina_fim"]


def test_ids_sao_renumerados(buscar):
    llm = LLMFalso(resposta(questao_multipla(1, id="x"), questao_dissertativa(2, id="x")))
    resultado = gerar(buscar, llm)
    assert [q.id for q in resultado.questoes] == ["q1", "q2"]


def test_tipos_pedidos_sao_respeitados(buscar):
    llm = LLMFalso(resposta(questao_dissertativa(1), questao_dissertativa(2, TRECHOS[2])))
    resultado = gerar(buscar, llm, tipos=("dissertativa",))
    assert resultado.status == "ok"
    assert all(isinstance(q, QuestaoDissertativa) for q in resultado.questoes)
    assert '<tipos>["dissertativa"]</tipos>' in llm.chamadas[0][1]["content"]


def test_dissertativa_sai_com_a_rubrica(buscar):
    llm = LLMFalso(resposta(questao_dissertativa(1)))
    questao = gerar(buscar, llm, quantidade=1, tipos=("dissertativa",)).questoes[0]
    assert questao.resposta_esperada
    assert [c.peso for c in questao.criterios] == [2, 1]


@pytest.mark.parametrize("chave", ["resposta_esperada", "criterios"])
def test_dissertativa_sem_rubrica_gera_nova_tentativa(buscar, chave):
    sem_rubrica = sem_chave(questao_dissertativa(1), chave)
    llm = LLMFalso(resposta(sem_rubrica), resposta(questao_dissertativa(1)))
    resultado = gerar(buscar, llm, quantidade=1, tipos=("dissertativa",))
    assert resultado.status == "ok"
    assert len(llm.chamadas) == 2


def test_prompt_pede_a_rubrica_da_dissertativa():
    assert '"resposta_esperada"' in PROMPT_SISTEMA_GERADOR
    assert '"criterios"' in PROMPT_SISTEMA_GERADOR


def test_mensagens_tem_regras_no_system_e_dados_no_user(buscar):
    llm = LLMFalso(resposta(questao_multipla(1), questao_dissertativa(2)))
    gerar(buscar, llm)
    sistema, usuario = llm.chamadas[0]
    assert sistema == {"role": "system", "content": PROMPT_SISTEMA_GERADOR}
    assert usuario["role"] == "user"
    assert "<tema>overfitting</tema>" in usuario["content"]
    assert "<quantidade>2</quantidade>" in usuario["content"]


# --- Resposta inteira inválida: nada se aproveita ------------------------------


def test_json_truncado_gera_erro(buscar):
    cortado_no_meio = '{"questoes": [{"id": "q1", "tipo": "multi'
    truncada = RespostaLLM(conteudo=cortado_no_meio, finish_reason="length")
    llm = LLMFalso(truncada, truncada, truncada)
    resultado = gerar(buscar, llm)
    assert resultado.status == "erro"
    assert len(llm.chamadas) == 3


def test_length_e_erro_mesmo_com_json_completo():
    completa = resposta(questao_multipla(1), questao_dissertativa(2), finish_reason="length")
    with pytest.raises(SaidaInvalida, match="truncada"):
        validar_saida(completa, AMBOS, TRECHOS_BONS)


@pytest.mark.parametrize(
    "saida",
    [
        RespostaLLM(conteudo="isto não é JSON", finish_reason="stop"),
        RespostaLLM(conteudo=None, finish_reason="stop"),
        RespostaLLM(conteudo="[]", finish_reason="stop"),
        RespostaLLM(conteudo='{"perguntas": []}', finish_reason="stop"),
        resposta(questao_multipla(1), questao_dissertativa(2), finish_reason="content_filter"),
        resposta(questao_multipla(1), questao_dissertativa(2), finish_reason=None),
    ],
    ids=[
        "texto-solto",
        "conteudo-vazio",
        "lista-no-lugar-de-objeto",
        "chave-errada",
        "content-filter",
        "sem-finish-reason",
    ],
)
def test_saidas_invalidas_sao_recusadas(saida):
    with pytest.raises(SaidaInvalida):
        validar_saida(saida, AMBOS, TRECHOS_BONS)


# --- Questão inválida: descartada, as outras se aproveitam ------------------------


@pytest.mark.parametrize(
    ("invalida", "motivo"),
    [
        ("q1", "não é um objeto JSON"),
        (questao_multipla(9, alternativas={"A": "a", "B": "b", "C": "c"}), "inválida"),
        (questao_multipla(9, alternativas={"A": "igual", "B": "Igual", "C": "c", "D": "d"}),
         "inválida"),
        (questao_multipla(9, correta="E"), "inválida"),
        (sem_chave(questao_multipla(9), "correta"), "inválida"),
        (questao_dissertativa(9, enunciado="   "), "inválida"),
        (questao_dissertativa(9, tipo="resumo"), "fora dos pedidos"),
    ],
    ids=[
        "item-que-nao-e-objeto",
        "3-alternativas",
        "alternativa-repetida",
        "correta-fora-de-a-d",
        "correta-ausente",
        "enunciado-vazio",
        "tipo-desconhecido",
    ],
)
def test_questao_invalida_e_descartada_com_o_motivo(invalida, motivo):
    lote = validar_saida(resposta(questao_multipla(1), invalida), AMBOS, TRECHOS_BONS)
    assert len(lote.questoes) == 1
    assert len(lote.descartes) == 1 and motivo in lote.descartes[0]
    assert lote.descartes[0].startswith("a questão 2")


@pytest.mark.parametrize(
    "ref",
    [
        {"arquivo": "aula_que_nao_existe.pdf", "pagina": 3},
        {"arquivo": "aula_ficticia_01.pdf", "pagina": 99},
        {"arquivo": "aula_ficticia_01.pdf", "pagina": "3"},  # página como texto
        {"arquivo": "aula_ficticia_01.pdf", "pagina": True},
        referencia(TRECHO_FRACO),  # existe no RAG, mas foi descartado pelo score
        None,
    ],
)
def test_referencia_inventada_e_descartada(ref):
    saida = resposta(questao_multipla(1), questao_dissertativa(2, trecho_referencia=ref))
    lote = validar_saida(saida, AMBOS, TRECHOS_BONS)
    assert [q.tipo for q in lote.questoes] == ["multipla_escolha"]
    assert "não foi recuperado" in lote.descartes[0]


def test_tipo_nao_pedido_e_descartado():
    saida = resposta(questao_multipla(1), questao_dissertativa(2))
    lote = validar_saida(saida, ("multipla_escolha",), TRECHOS_BONS)
    assert [q.tipo for q in lote.questoes] == ["multipla_escolha"]
    assert "fora dos pedidos" in lote.descartes[0]


# --- Cortar e completar --------------------------------------------------------------


def test_questoes_a_mais_sao_cortadas(buscar):
    tres = resposta(questao_multipla(1), questao_dissertativa(2), questao_multipla(3, TRECHOS[2]))
    llm = LLMFalso(tres)
    resultado = gerar(buscar, llm, quantidade=2)
    assert resultado.status == "ok"
    assert [q.id for q in resultado.questoes] == ["q1", "q2"]
    assert len(llm.chamadas) == 1


def test_questoes_a_menos_sao_completadas_na_segunda_chamada(buscar):
    so_uma = resposta(questao_multipla(1))
    llm = LLMFalso(so_uma, resposta(questao_dissertativa(1)))
    resultado = gerar(buscar, llm, quantidade=2)

    assert resultado.status == "ok"
    assert [q.tipo for q in resultado.questoes] == ["multipla_escolha", "dissertativa"]
    assert [q.id for q in resultado.questoes] == ["q1", "q2"]
    segundo_pedido = llm.chamadas[1][1]["content"]
    assert "<quantidade>1</quantidade>" in segundo_pedido  # só a que falta
    assert "<ja_feitas>" in segundo_pedido
    assert "Pergunta de múltipla escolha número 1?" in segundo_pedido
    assert "<ja_feitas>" not in llm.chamadas[0][1]["content"]


def test_questao_invalida_e_reposta_na_segunda_chamada(buscar, caplog):
    com_invalida = resposta(questao_multipla(1), sem_chave(questao_multipla(2, TRECHOS[1]), "correta"))
    llm = LLMFalso(com_invalida, resposta(questao_multipla(3, TRECHOS[2])))
    with caplog.at_level(logging.WARNING, logger="src.agente_gerador.service"):
        resultado = gerar(buscar, llm, tipos=("multipla_escolha",))
    assert resultado.status == "ok"
    assert len(resultado.questoes) == 2
    assert "(descartada)" in caplog.text
    assert "vieram 1 questões válidas, mas o pedido era 2" in caplog.text


def test_se_ainda_faltar_depois_da_ultima_chamada_entrega_parcial(buscar):
    so_uma = resposta(questao_multipla(1))
    vazia = resposta()
    llm = LLMFalso(so_uma, vazia, vazia)
    resultado = gerar(buscar, llm, quantidade=2)
    assert resultado.status == "ok"
    assert len(resultado.questoes) == 1  # o máximo possível, sem mínimo
    assert resultado.mensagem == "Só foi possível gerar 1 de 2 questões."
    assert len(llm.chamadas) == 3


def test_terceira_chamada_completa_o_que_faltou(buscar):
    q2 = questao_multipla(2, TRECHOS[1], enunciado="Outra pergunta?")
    llm = LLMFalso(resposta(questao_multipla(1)), resposta(), resposta(q2))
    resultado = gerar(buscar, llm, quantidade=2)
    assert resultado.status == "ok" and len(resultado.questoes) == 2
    assert len(llm.chamadas) == 3


def test_llm_recusar_completar_entrega_parcial(buscar):
    llm = LLMFalso(resposta(questao_multipla(1)), sem_material_do_llm(), sem_material_do_llm())
    resultado = gerar(buscar, llm, quantidade=2)
    assert resultado.status == "ok" and len(resultado.questoes) == 1
    assert resultado.mensagem == "Só foi possível gerar 1 de 2 questões."


def test_pedido_completo_nao_tem_mensagem(buscar):
    llm = LLMFalso(resposta(questao_multipla(1), questao_dissertativa(2)))
    resultado = gerar(buscar, llm)
    assert resultado.status == "ok" and resultado.mensagem is None


def test_cota_acabar_no_meio_entrega_parcial(buscar):
    pedido = httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions")
    por_dia = groq.RateLimitError(
        "Error code: 429 - Rate limit reached ... tokens per day (TPD): Limit 200000",
        response=httpx.Response(429, request=pedido), body=None,
    )
    llm = LLMFalso(resposta(questao_multipla(1)), por_dia)
    resultado = gerar(buscar, llm, quantidade=3)
    assert resultado.status == "ok" and len(resultado.questoes) == 1
    assert resultado.mensagem == "Só foi possível gerar 1 de 3 questões."
    assert len(llm.chamadas) == 2  # sem cota: não tenta a 3ª


def test_falha_inteira_na_primeira_repete_o_pedido_completo(buscar):
    lixo = RespostaLLM(conteudo="lixo", finish_reason="stop")
    llm = LLMFalso(lixo, resposta(questao_multipla(1), questao_dissertativa(2)))
    resultado = gerar(buscar, llm)
    assert resultado.status == "ok"
    assert len(llm.chamadas) == 2
    assert llm.chamadas[0] == llm.chamadas[1]  # nada aceito: o mesmo pedido


def test_copiar_o_exemplo_com_trecho_inventado_nao_vira_questao(buscar):
    from prompts.agente_gerador_prompts import EXEMPLO_SAIDA as exemplo

    copia = RespostaLLM(conteudo=json.dumps(exemplo), finish_reason="stop")
    assert validar_saida(copia, AMBOS, TRECHOS_BONS).questoes == []


def test_tres_falhas_viram_erro_com_mensagem(buscar):
    lixo = RespostaLLM(conteudo="lixo", finish_reason="stop")
    llm = LLMFalso(lixo, lixo, lixo)
    resultado = gerar(buscar, llm)
    assert resultado.status == "erro"
    assert resultado.mensagem == service.MENSAGEM_ERRO
    assert resultado.questoes == []
    assert len(llm.chamadas) == service.TENTATIVAS == 3


def test_falha_da_api_conta_como_tentativa(buscar):
    llm = LLMFalso(erro_de_conexao(), resposta(questao_multipla(1), questao_dissertativa(2)))
    resultado = gerar(buscar, llm)
    assert resultado.status == "ok"
    assert len(llm.chamadas) == 2


def test_tres_falhas_da_api_viram_erro(buscar):
    llm = LLMFalso(erro_de_conexao(), erro_de_conexao(), erro_de_conexao())
    assert gerar(buscar, llm).status == "erro"


def test_erro_de_programacao_nao_e_engolido(buscar):
    llm = LLMFalso(RuntimeError("bug no código"))
    with pytest.raises(RuntimeError, match="bug no código"):
        gerar(buscar, llm)


def test_motivo_da_falha_vai_para_o_log(buscar, caplog):
    truncada = RespostaLLM(conteudo='{"questoes": [', finish_reason="length")
    llm = LLMFalso(truncada, truncada, truncada)
    with caplog.at_level(logging.WARNING, logger="src.agente_gerador.service"):
        gerar(buscar, llm)
    assert caplog.text.count("truncada") == 3


# --- Sem material ------------------------------------------------------------------


def test_sem_material_nao_chama_o_llm():
    buscar = BuscarFalso([TRECHO_FRACO])
    llm = LLMFalso()  # fila vazia: se for chamado, o teste falha
    resultado = gerar(buscar, llm, tema="  redes neurais  ")
    assert resultado.status == "sem_material"
    assert resultado.questoes == []
    assert resultado.mensagem == (
        'Não encontrei material sobre "redes neurais" nesta disciplina. '
        "Confira se o tema está escrito como nas aulas."
    )
    assert llm.chamadas == []
    assert buscar.chamadas[0]["pergunta"] == "redes neurais"


def test_rag_sem_resultado_e_sem_material_no_rag():
    llm = LLMFalso()
    resultado = gerar(BuscarFalso([]), llm)
    assert resultado.status == "sem_material"
    assert resultado.mensagem == (
        "Não encontrei slides, listas ou livros desta disciplina no Glaux. "
        "Tente de novo mais tarde ou avise o professor."
    )
    assert resultado.mensagem == service.MENSAGEM_RAG_VAZIO
    assert llm.chamadas == []


def sem_material_do_llm() -> RespostaLLM:
    return RespostaLLM(conteudo='{"sem_material": true, "questoes": []}', finish_reason="stop")


def test_llm_recusa_e_vira_sem_material_sem_nova_tentativa(buscar):
    llm = LLMFalso(sem_material_do_llm())  # só uma resposta na fila: uma segunda chamada falharia
    resultado = gerar(buscar, llm, quantidade=3, tema="  validação cruzada  ")
    assert resultado.status == "sem_material"
    assert resultado.questoes == []
    assert resultado.mensagem == (
        'O material encontrado sobre "validação cruzada" não é suficiente para 3 questões. '
        "Tente um tema mais específico ou peça menos questões."
    )
    assert len(llm.chamadas) == 1


def test_validar_saida_devolve_none_quando_o_llm_recusa():
    assert validar_saida(sem_material_do_llm(), AMBOS, TRECHOS_BONS) is None


def test_sem_material_false_explicito_vale_como_resposta_normal():
    dados = json.loads(resposta(questao_multipla(1), questao_dissertativa(2)).conteudo)
    saida = RespostaLLM(conteudo=json.dumps({"sem_material": False, **dados}), finish_reason="stop")
    assert len(validar_saida(saida, AMBOS, TRECHOS_BONS).questoes) == 2


@pytest.mark.parametrize(
    "conteudo",
    [
        {"sem_material": True, "questoes": ["q1"]},  # tudo ou nada
        {"sem_material": "true", "questoes": []},  # texto no lugar de booleano
        {"sem_material": True},  # falta a lista "questoes"
    ],
    ids=["recusa-com-questoes", "sem-material-texto", "recusa-sem-lista"],
)
def test_sem_material_mal_formado_e_saida_invalida(conteudo):
    saida = RespostaLLM(conteudo=json.dumps(conteudo), finish_reason="stop")
    with pytest.raises(SaidaInvalida):
        validar_saida(saida, AMBOS, TRECHOS_BONS)


def test_recusa_com_questoes_usa_a_nova_tentativa(buscar):
    mal_formada = RespostaLLM(
        conteudo=json.dumps({"sem_material": True, "questoes": [questao_multipla(1)]}),
        finish_reason="stop",
    )
    llm = LLMFalso(mal_formada, resposta(questao_multipla(1), questao_dissertativa(2)))
    resultado = gerar(buscar, llm)
    assert resultado.status == "ok"
    assert len(llm.chamadas) == 2


# --- Trechos e busca -----------------------------------------------------------------


def test_trechos_abaixo_do_limiar_nao_vao_para_o_llm(buscar):
    llm = LLMFalso(resposta(questao_multipla(1), questao_dissertativa(2)))
    gerar(buscar, llm)
    usuario = llm.chamadas[0][1]["content"]
    assert TRECHO_FRACO["arquivo"] not in usuario
    for trecho in TRECHOS_BONS:
        assert trecho["texto"] in usuario


def test_selecionar_trechos_filtra_desduplica_e_ordena():
    trechos = [
        {"texto": "a", "arquivo": "x.pdf", "pagina": 1, "score": 0.85},
        {"texto": "b", "arquivo": "x.pdf", "pagina": 1, "score": 0.9},  # mesma página, maior score
        {"texto": "c", "arquivo": "y.pdf", "pagina": 2, "score": SCORE_MINIMO},  # no limiar: fica
        {"texto": "   ", "arquivo": "z.pdf", "pagina": 3, "score": 0.95},  # texto vazio
        {"texto": "d", "arquivo": "w.pdf", "pagina": 4, "score": SCORE_MINIMO - 0.01},  # abaixo
    ]
    selecionados = selecionar_trechos(trechos)
    assert [(t["arquivo"], t["texto"]) for t in selecionados] == [("x.pdf", "b"), ("y.pdf", "c")]


def test_selecionar_trechos_tira_o_mesmo_texto_vindo_de_outro_arquivo():
    trechos = [
        {"texto": "Camadas do modelo", "arquivo": "copia.pdf", "pagina": 2, "score": 0.87},
        {"texto": "camadas  do\nmodelo", "arquivo": "original.pdf", "pagina": 2, "score": 0.88},
        {"texto": "Outro conteúdo", "arquivo": "copia.pdf", "pagina": 3, "score": 0.80},
    ]
    selecionados = selecionar_trechos(trechos)
    assert [(t["arquivo"], t["pagina"]) for t in selecionados] == [
        ("original.pdf", 2),  # o repetido de maior score fica
        ("copia.pdf", 3),
    ]


@pytest.mark.parametrize(("quantidade", "k"), [(1, 30), (10, 30), (service.TETO_QUESTOES, max(30, 2 * service.TETO_QUESTOES))])
def test_k_do_rag_acompanha_a_quantidade(quantidade, k):
    buscar = BuscarFalso([])  # sem material: aqui só interessa a chamada ao RAG
    gerar(buscar, LLMFalso(), quantidade=quantidade)
    assert buscar.chamadas == [{"pergunta": "overfitting", "course_id": 42, "k": k}]


# --- Entradas inválidas ---------------------------------------------------------------


@pytest.mark.parametrize(
    "mudanca",
    [
        {"tema": None},
        {"quantidade": 0},
        {"quantidade": 11},
        {"quantidade": 2.5},
        {"quantidade": True},
        {"tipos": ()},
        {"tipos": ("resumo",)},
        {"tipos": "dissertativa"},
        {"course_id": "42"},
    ],
)
def test_entrada_invalida_levanta_value_error(mudanca):
    buscar, llm = BuscarFalso(TRECHOS), LLMFalso()
    argumentos = {"tema": "overfitting", "course_id": 42, "quantidade": 2, "tipos": AMBOS}
    with pytest.raises(ValueError):
        gerar_questoes(**(argumentos | mudanca), buscar=buscar, chamar_llm=llm)
    assert buscar.chamadas == []
    assert llm.chamadas == []


def test_tipos_repetidos_viram_um_so(buscar):
    llm = LLMFalso(resposta(questao_dissertativa(1)))
    gerar(buscar, llm, quantidade=1, tipos=("dissertativa", "dissertativa"))
    assert '<tipos>["dissertativa"]</tipos>' in llm.chamadas[0][1]["content"]


# --- Exemplo do prompt -----------------------------------------------------------------


def test_exemplo_do_prompt_passa_na_validacao_do_codigo():
    saida = RespostaLLM(conteudo=json.dumps(EXEMPLO_SAIDA), finish_reason="stop")
    lote = validar_saida(saida, EXEMPLO_TIPOS, EXEMPLO_TRECHOS)
    assert len(lote.questoes) == 2 and lote.descartes == []


def test_copiar_o_exemplo_do_prompt_gera_erro(buscar):
    copia = RespostaLLM(conteudo=json.dumps(EXEMPLO_SAIDA), finish_reason="stop")
    llm = LLMFalso(copia, copia, copia)
    assert gerar(buscar, llm).status == "erro"  # exemplo_ficticio.pdf nunca está nos trechos


# --- chamar_groq, sem rede ---------------------------------------------------------------


def test_chamar_groq_usa_os_parametros_combinados(monkeypatch):
    capturado = {}

    class ChatGroqFalso:
        def __init__(self, **opcoes):
            capturado["opcoes"] = opcoes

        def invoke(self, mensagens):
            capturado["mensagens"] = mensagens
            return SimpleNamespace(
                content='{"questoes": []}', response_metadata={"finish_reason": "stop"}
            )

    monkeypatch.setattr(service, "load_dotenv", lambda caminho: False)  # não lê o .env real
    monkeypatch.setenv("GROQ_API_KEY", "chave-falsa-de-teste")
    monkeypatch.setattr(service, "ChatGroq", ChatGroqFalso)

    mensagens = [{"role": "user", "content": "oi"}]
    assert service.chamar_groq(mensagens) == RespostaLLM('{"questoes": []}', "stop")
    assert capturado["mensagens"] == mensagens
    assert capturado["opcoes"] == {
        "model": "openai/gpt-oss-20b",
        "api_key": "chave-falsa-de-teste",
        "temperature": 0.6,
        "reasoning_effort": "low",
        "timeout": 60,
        "max_retries": 0,
        "model_kwargs": {
            "top_p": 0.95,
            "max_completion_tokens": 8000,
            "response_format": {"type": "json_object"},
            "include_reasoning": False,
        },
    }


def test_chamar_groq_chega_ao_sdk_groq_com_o_pedido_combinado(monkeypatch):
    """Usa o ChatGroq de verdade e troca só o cliente do SDK groq, para ver o pedido final."""
    capturado = {}

    class CompletionsFalso:
        def create(self, **pedido):
            capturado["pedido"] = pedido
            mensagem = {"role": "assistant", "content": '{"questoes": []}'}
            return {"choices": [{"message": mensagem, "finish_reason": "stop"}], "usage": {}}

    class ChatGroqComClienteFalso(service.ChatGroq):
        def __init__(self, **opcoes):
            super().__init__(**opcoes)
            capturado["sdk"] = (self.client._client.timeout, self.client._client.max_retries)
            self.client = CompletionsFalso()

    monkeypatch.setattr(service, "load_dotenv", lambda caminho: False)  # não lê o .env real
    monkeypatch.setenv("GROQ_API_KEY", "chave-falsa-de-teste")
    monkeypatch.setattr(service, "ChatGroq", ChatGroqComClienteFalso)

    mensagens = [{"role": "system", "content": "s"}, {"role": "user", "content": "u"}]
    assert service.chamar_groq(mensagens) == RespostaLLM('{"questoes": []}', "stop")
    assert capturado["sdk"] == (60, 0)
    pedido = capturado["pedido"]
    assert pedido["messages"] == mensagens
    assert {
        chave: pedido[chave]
        for chave in (
            "model",
            "temperature",
            "top_p",
            "max_completion_tokens",
            "reasoning_effort",
            "response_format",
            "include_reasoning",
        )
    } == {
        "model": "openai/gpt-oss-20b",
        "temperature": 0.6,
        "top_p": 0.95,
        "max_completion_tokens": 8000,
        "reasoning_effort": "low",
        "response_format": {"type": "json_object"},
        "include_reasoning": False,
    }
    assert "max_tokens" not in pedido  # o limite vai só como max_completion_tokens


def test_chamar_groq_sem_chave_avisa_onde_preencher(monkeypatch):
    caminhos = []
    monkeypatch.setattr(service, "load_dotenv", caminhos.append)  # registra, não lê
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match="GROQ_API_KEY"):
        service.chamar_groq([])
    assert caminhos == [service.CAMINHO_ENV]
    assert service.CAMINHO_ENV.name == ".env"
    raiz = service.CAMINHO_ENV.parent  # a raiz do projeto: a pasta que tem src/ e prompts/
    assert (raiz / "src" / "agente_gerador").is_dir()
    assert (raiz / "prompts").is_dir()


# --- chamar_groq: espera curta no limite do Groq (429) --------------------------------------


def erro_429(retry_after: str | None) -> groq.RateLimitError:
    cabecalhos = {"retry-after": retry_after} if retry_after is not None else {}
    pedido = httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions")
    resposta_http = httpx.Response(429, headers=cabecalhos, request=pedido)
    return groq.RateLimitError("limite", response=resposta_http, body=None)


def _groq_que_falha(monkeypatch, *falhas):
    """ChatGroq falso que lança as falhas dadas, em ordem, e depois responde."""
    fila = list(falhas)
    chamadas = []

    class ChatGroqFalso:
        def __init__(self, **opcoes):
            pass

        def invoke(self, mensagens):
            chamadas.append(mensagens)
            if fila:
                raise fila.pop(0)
            return SimpleNamespace(content="{}", response_metadata={"finish_reason": "stop"})

    monkeypatch.setattr(service, "load_dotenv", lambda caminho: False)
    monkeypatch.setenv("GROQ_API_KEY", "chave-falsa-de-teste")
    monkeypatch.setattr(service, "ChatGroq", ChatGroqFalso)
    esperas = []
    monkeypatch.setattr(service, "dormir", esperas.append)
    return chamadas, esperas


def test_429_com_espera_curta_espera_e_tenta_de_novo(monkeypatch):
    chamadas, esperas = _groq_que_falha(monkeypatch, erro_429("3.5"))
    assert service.chamar_groq([]) == RespostaLLM("{}", "stop")
    assert esperas == [3.5]
    assert len(chamadas) == 2


@pytest.mark.parametrize("retry_after", ["61", None, "depois"])
def test_429_com_espera_longa_ou_sem_prazo_falha_na_hora(monkeypatch, retry_after):
    chamadas, esperas = _groq_que_falha(monkeypatch, erro_429(retry_after))
    with pytest.raises(groq.RateLimitError):
        service.chamar_groq([])
    assert esperas == []
    assert len(chamadas) == 1


def test_429_duas_vezes_seguidas_falha_depois_de_uma_espera(monkeypatch):
    chamadas, esperas = _groq_que_falha(monkeypatch, erro_429("2"), erro_429("2"))
    with pytest.raises(groq.RateLimitError):
        service.chamar_groq([])
    assert esperas == [2.0]
    assert len(chamadas) == 2


def test_strings_vazias_entre_as_questoes_sao_ignoradas(buscar, caplog):
    # Padrão visto no gpt-oss-20b em 09/12: [{q1}, "", {q2}, "", {q3}].
    q = [questao_multipla(i, TRECHOS[i - 1], enunciado=f"Pergunta {i}?") for i in (1, 2, 3)]
    llm = LLMFalso(resposta(q[0], "", q[1], "  ", q[2]))
    resultado = gerar_questoes("overfitting", 42, 3, ("multipla_escolha",),
                               buscar=buscar, chamar_llm=llm)
    assert resultado.status == "ok" and len(resultado.questoes) == 3
    assert len(llm.chamadas) == 1
    assert "descartada" not in caplog.text


def test_string_com_texto_continua_descartada(buscar):
    q1 = questao_multipla(1, TRECHOS[0])
    llm = LLMFalso(resposta(q1, "lixo"))
    resultado = gerar_questoes("overfitting", 42, 1, ("multipla_escolha",),
                               buscar=buscar, chamar_llm=llm)
    assert resultado.status == "ok" and len(resultado.questoes) == 1


def test_limite_diario_do_groq_para_sem_tentar_de_novo(buscar):
    pedido = httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions")
    por_dia = groq.RateLimitError(
        "Error code: 429 - Rate limit reached ... tokens per day (TPD): Limit 200000",
        response=httpx.Response(429, request=pedido), body=None,
    )
    llm = LLMFalso(por_dia)
    resultado = gerar(buscar, llm)
    assert resultado.status == "erro"
    assert resultado.mensagem == service.MENSAGEM_SEM_COTA
    assert len(llm.chamadas) == 1


def test_trechos_quase_iguais_viram_um_so():
    from src.agente_gerador.service import selecionar_trechos

    agenda = "Capítulo 1b Conceitos Básicos 1. A base teórica 2. Definições Bibliografia Tanenbaum"
    trechos = [
        {"arquivo": "a.pdf", "pagina": 2, "score": 0.89, "texto": agenda},
        {"arquivo": "a.pdf", "pagina": 3, "score": 0.89, "texto": agenda.replace("1b", "1b -")},
        {"arquivo": "a.pdf", "pagina": 4, "score": 0.84, "texto": "Sinal é uma sequência de estados."},
    ]
    escolhidos = selecionar_trechos(trechos)
    assert [t["pagina"] for t in escolhidos] == [2, 4]


def test_no_maximo_max_trechos_vao_ao_llm():
    from src.agente_gerador.service import selecionar_trechos

    trechos = [{"arquivo": "a.pdf", "pagina": n, "score": 0.9 - n / 1000,
                "texto": f"palavra{n} distinta{n} conteudo{n} assunto{n}"} for n in range(40)]
    assert len(selecionar_trechos(trechos)) == service.MAX_TRECHOS
    assert len(selecionar_trechos(trechos, maximo=25)) == 25



def test_tema_sem_as_palavras_nos_trechos_nem_chama_o_llm(buscar):
    llm = LLMFalso()  # qualquer chamada quebraria o teste
    resultado = gerar(buscar, llm, tema="gestão da qualidade")
    assert resultado.status == "sem_material"
    assert resultado.mensagem == service.MENSAGEM_TEMA_FORA.format(
        faltam="gestao, qualidade", tema="gestão da qualidade")
    assert llm.chamadas == []


@pytest.mark.parametrize(("tema", "faltam"), [
    ("overfitting", []),
    ("Validação Cruzada", []),        # sem acento e sem maiúsculas
    ("modelos", ["modelos"]),         # palavra do tema maior que a do texto: não acha
    ("model", []),                    # começo de "modelo"
    ("bolo", ["bolo"]),               # não vale no meio da palavra
    ("DNS", []),                      # sem palavra de conteúdo: não barra
])
def test_palavras_do_tema_ausentes(tema, faltam):
    trechos = [{"texto": "Overfitting: o modelo memoriza. Na validação cruzada... símbolo"}]
    assert service.palavras_do_tema_ausentes(tema, trechos) == faltam


def erro_429_tpm(texto: str) -> groq.RateLimitError:
    pedido = httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions")
    return groq.RateLimitError(texto, response=httpx.Response(429, request=pedido), body=None)


def test_429_por_minuto_sem_cabecalho_usa_o_tempo_da_mensagem(monkeypatch):
    # Mensagem vista em 10/12, sem retry-after: a espera vem do texto.
    texto = ("Error code: 429 - Rate limit reached ... tokens per minute (TPM): Limit 8000, "
             "Used 5025, Requested 5501. Please try again in 18.945s.")
    chamadas, esperas = _groq_que_falha(monkeypatch, erro_429_tpm(texto))
    assert service.chamar_groq([]) == RespostaLLM("{}", "stop")
    assert esperas == [18.945]
    assert len(chamadas) == 2


def test_429_de_319_s_visto_em_10_12_espera(monkeypatch):
    chamadas, esperas = _groq_que_falha(
        monkeypatch, erro_429_tpm("... TPM ... Please try again in 31.867499999s."))
    assert service.chamar_groq([]) == RespostaLLM("{}", "stop")
    assert esperas == [31.867499999]


def test_429_que_pede_mais_de_60_s_falha_na_hora(monkeypatch):
    chamadas, esperas = _groq_que_falha(
        monkeypatch, erro_429_tpm("... TPM ... Please try again in 1m5.2s."))
    with pytest.raises(groq.RateLimitError):
        service.chamar_groq([])
    assert esperas == []


def test_chamada_de_completar_manda_so_trechos_nao_usados(buscar):
    q1 = questao_multipla(1, TRECHOS[0])
    q2 = questao_multipla(2, TRECHOS[1], enunciado="Outra pergunta?")
    llm = LLMFalso(resposta(q1), resposta(q2))
    resultado = gerar(buscar, llm, quantidade=2)
    assert resultado.status == "ok"
    primeira, segunda = (c[1]["content"] for c in llm.chamadas)
    assert TRECHOS[0]["texto"] in primeira
    assert TRECHOS[0]["texto"] not in segunda  # já usado pela q1
    assert TRECHOS[1]["texto"] in segunda


def test_completar_usa_no_maximo_max_trechos_completar():
    trechos = [{"arquivo": "a.pdf", "pagina": n} for n in range(25)]
    assert len(service.trechos_para_completar(trechos, [])) == service.MAX_TRECHOS_COMPLETAR


# --------------------------------------------------------------------------
# Tema vazio (todos os temas) e tema = nome de um PDF (chips de aula)
# --------------------------------------------------------------------------

def _texto_unico(aula: str, pagina: int) -> str:
    # Palavras diferentes em cada trecho, para o filtro de quase iguais não juntar.
    return " ".join(f"conceito{aula[:6]}{pagina}x{n}" for n in range(30))


MATERIA = [
    {"texto": _texto_unico(a, i), "arquivo": f"{a}.pdf", "pagina": i,
     "pagina_fim": i, "caracteres": 300, "score": 1.0}
    for a in ("Aula04", "aula08_api_fetch", "Aula11_Autenticação") for i in range(1, 9)
] + [{"texto": "Capa", "arquivo": "Aula04.pdf", "pagina": 99, "pagina_fim": 99,
      "caracteres": 4, "score": 1.0}]


class ListarFalso:
    def __init__(self, trechos):
        self.trechos = trechos
        self.chamadas = []

    def __call__(self, course_id, arquivo=None):
        self.chamadas.append(arquivo)
        return [dict(t) for t in self.trechos if arquivo in (None, t["arquivo"])]


def _arquivos(course_id):
    return sorted({t["arquivo"] for t in MATERIA})


def gerar_materia(llm, tema, quantidade=3, buscar=None):
    return gerar_questoes(
        tema, 42, quantidade, ("multipla_escolha",),
        buscar=buscar or BuscarFalso(TRECHOS), chamar_llm=llm, rng=random.Random(7),
        listar_trechos=(listar := ListarFalso(MATERIA)), listar_arquivos=_arquivos,
    ), listar


def test_arquivo_do_tema_casa_chips_de_aula():
    from src.agente_gerador.service import arquivo_do_tema

    arquivos = _arquivos(42)
    assert arquivo_do_tema("Aula04", arquivos) == "Aula04.pdf"
    assert arquivo_do_tema("aula08_api_fetch", arquivos) == "aula08_api_fetch.pdf"
    assert arquivo_do_tema("aula08 api fetch", arquivos) == "aula08_api_fetch.pdf"
    assert arquivo_do_tema("Aula11_Autenticacao", arquivos) == "Aula11_Autenticação.pdf"
    assert arquivo_do_tema("autenticação", arquivos) is None


def test_espalhados_cobrem_todas_as_aulas_sem_capa():
    from src.agente_gerador.service import escolher_trechos_espalhados

    escolhidos = escolher_trechos_espalhados(MATERIA, 6, random.Random(1))
    assert len(escolhidos) == 6
    assert {t["arquivo"] for t in escolhidos} == {t["arquivo"] for t in MATERIA}
    assert all(t["texto"] != "Capa" for t in escolhidos)


def _questao_de(numero, arquivo, pagina):
    trecho = next(t for t in MATERIA if t["arquivo"] == arquivo and t["pagina"] == pagina)
    return questao_multipla(numero, trecho, enunciado=f"Pergunta sobre {arquivo} {pagina}?")


def test_tema_vazio_manda_trechos_de_todas_as_aulas_sem_busca():
    buscar = BuscarFalso(TRECHOS)
    llm = LLMFalso(resposta(), resposta(), resposta())
    _, listar = gerar_materia(llm, "", buscar=buscar)
    enviados = llm.chamadas[0][1]["content"]
    assert buscar.chamadas == []  # sem busca por significado
    assert listar.chamadas == [None]
    for arquivo in ("Aula04.pdf", "aula08_api_fetch.pdf", "Aula11_Autenticação.pdf"):
        assert arquivo in enviados
    assert "<tema>" + service.TEMA_PROMPT_TODOS + "</tema>" in enviados


def test_tema_vazio_cada_questao_tem_a_aula_do_trecho(monkeypatch):
    escolhidos = [t for t in MATERIA if t["pagina"] == 1]
    monkeypatch.setattr(service, "escolher_trechos_espalhados", lambda *a, **k: escolhidos)
    llm = LLMFalso(resposta(
        _questao_de(1, "Aula04.pdf", 1), _questao_de(2, "aula08_api_fetch.pdf", 1),
    ))
    resultado, _ = gerar_materia(llm, "   ", quantidade=2)
    assert resultado.status == "ok"
    assert sorted(q.tema for q in resultado.questoes) == ["Aula04", "aula08_api_fetch"]


def test_tema_nome_do_pdf_usa_so_esse_pdf_e_nao_e_barrado():
    buscar = BuscarFalso(TRECHOS)
    llm = LLMFalso(resposta(_questao_de(1, "aula08_api_fetch.pdf", 2)))
    resultado, listar = gerar_materia(llm, "aula08_api_fetch", quantidade=1, buscar=buscar)
    assert buscar.chamadas == []
    assert listar.chamadas == ["aula08_api_fetch.pdf"]
    enviados = llm.chamadas[0][1]["content"]
    assert "Aula04.pdf" not in enviados and "aula08_api_fetch.pdf" in enviados
    assert resultado.status == "ok"
    assert resultado.questoes[0].tema == "aula08_api_fetch"


def test_tema_livre_continua_com_busca_e_barreira():
    buscar = BuscarFalso(TRECHOS)
    resultado, listar = gerar_materia(LLMFalso(), "gestão da qualidade", buscar=buscar)
    assert listar.chamadas == []
    assert len(buscar.chamadas) == 1
    assert resultado.status == "sem_material"


def test_tema_vazio_sem_material_indexado():
    resultado = gerar_questoes(
        "", 42, 2, ("multipla_escolha",), buscar=BuscarFalso(TRECHOS), chamar_llm=LLMFalso(),
        listar_trechos=lambda *a, **k: [], listar_arquivos=lambda c: [],
    )
    assert resultado.status == "sem_material"
    assert resultado.mensagem == service.MENSAGEM_RAG_VAZIO
