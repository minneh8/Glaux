"""Classificador de assignments: tarefa, avaliação ou nota consolidada."""

from types import SimpleNamespace

from src.agente_canvas.classificar_atividades import (
    chave_cache,
    classificar,
    classificar_llm,
    interpretar_resposta,
    normalizar,
)


def at(nome, tipos=(), pontos=10, due="2026-11-10T12:00:00Z", omit=False):
    return {"nome": nome, "submission_types": list(tipos), "points_possible": pontos,
            "due_at": due, "omit_from_final_grade": omit}


def test_normalizar():
    assert normalizar("  MÉDIA   Final! ") == "media final"


def test_media_final_sem_entrega_e_nota_consolidada():
    c = classificar(at("MÉDIA FINAL", ["none"]))
    assert (c.categoria, c.ambigua) == ("nota_consolidada", False) and c.confianca >= 0.9


def test_grupo_de_medias():
    assert classificar(at("1º bimestre", ["none"]), "Notas finais").categoria == "nota_consolidada"


def test_omit_sem_entrega_vira_consolidada():
    assert classificar(at("Conceito", ["none"], omit=True)).categoria == "nota_consolidada"


def test_nota_de_algo_e_componente_nunca_tarefa_nem_prova():
    for nome, tipos in (("Nota de prova", ["on_paper"]), ("Nota da P1", ["none"]), ("Nota prova oral", []),
                        ("Nota do seminário", ["online_upload"]), ("Seminário - nota do grupo", ["online_upload"])):
        c = classificar(at(nome, tipos))
        assert (c.categoria, c.ambigua) == ("componente_nota", False), nome


def test_nota_final_continua_consolidada_e_notas_fiscais_nao_e_nota():
    assert classificar(at("Nota final", ["none"])).categoria == "nota_consolidada"
    assert classificar(at("Nota final", ["online_upload"])).categoria == "nota_consolidada"
    assert classificar(at("Lista de notas fiscais", ["online_upload"])).categoria == "tarefa"


def test_prova_em_sala():
    for nome in ("Prova 1", "P2", "Avaliação final", "Exame", "AV1"):
        c = classificar(at(nome, ["on_paper"]))
        assert c.categoria == "avaliacao" and not c.ambigua, nome


def test_entrega_online_e_tarefa():
    for tipos in (["online_upload"], ["online_text_entry"], ["online_quiz"], ["external_tool"],
                  ["discussion_topic"]):
        c = classificar(at("Seminário 1", tipos))
        assert c.categoria == "tarefa" and not c.ambigua, tipos


def test_quiz_semanal_chamado_teste_e_tarefa():
    assert classificar(at("teste 3 - Gestão da Qualidade", ["online_quiz"])).categoria == "tarefa"


def test_sinais_conflitantes_sao_ambiguos():
    assert classificar(at("Média Final", ["online_text_entry"])).ambigua
    # "Nota …" deixou de ser ambígua: a regra da nota vem antes da LLM.
    assert classificar(at("Nota Prova Oral", ["online_text_entry"])).categoria == "componente_nota"
    assert classificar(at("Item 3", ["none"])).ambigua


def test_termo_de_ciencia_e_tarefa():
    for nome in ("TERMO DE CIÊNCIA DA MÉDIA FINAL", "Ciente das regras", "Confirmação de presença no evento"):
        c = classificar(at(nome, ["online_quiz"], pontos=1))
        assert c.categoria == "tarefa" and not c.ambigua, nome


def test_componente_da_nota():
    assert classificar(at("D: Participação fazendo perguntas nas apresentações", ["none"])).categoria == "componente_nota"
    assert classificar(at("Nota de participação em sala/atividades", ["online_text_entry"])).categoria == "componente_nota"
    assert classificar(at("Presença", ["on_paper"])).categoria == "componente_nota"
    assert classificar(at("Conceito", ["none"])).categoria == "componente_nota"
    # "valendo frequência" no meio do nome de um exercício online continua tarefa.
    assert classificar(at("Exercício Prático 01 (Valendo Frequência do dia 13/Ago)", ["online_upload"])).categoria == "tarefa"
    # Conceito final é média.
    assert classificar(at("Conceito final", ["none"])).categoria == "nota_consolidada"


def test_lista_entregue_no_papel_e_tarefa():
    c = classificar(at("Lista 2", ["on_paper"]))
    assert c.categoria == "tarefa" and not c.ambigua


def test_chave_do_cache_muda_com_nome_grupo_e_tipos():
    a = at("Média Final", ["online_text_entry"])
    assert chave_cache(a, "Tarefas") == chave_cache(dict(a), "Tarefas")
    assert chave_cache(a, "Tarefas") != chave_cache(a, "Médias")
    assert chave_cache(a, "Tarefas") != chave_cache(at("Média Final", ["none"]), "Tarefas")


def test_interpretar_resposta():
    c = interpretar_resposta('ok {"categoria": "nota_consolidada", "confianca": 0.9, "justificativa": "média"}')
    assert c.categoria == "nota_consolidada" and c.motivo == "LLM: média"
    assert interpretar_resposta('{"categoria": "tarefa", "confianca": 0.3}') is None
    assert interpretar_resposta("sem json") is None


def test_classificar_llm_com_cliente_simulado():
    class Cliente:
        def invoke(self, mensagens):
            assert "Média Final" in mensagens[1].content and "online_text_entry" in mensagens[1].content
            return SimpleNamespace(content='{"categoria": "nota_consolidada", "confianca": 0.95}')

    c, respondeu = classificar_llm(at("Média Final", ["online_text_entry"]), "Tarefas", llm=Cliente())
    assert respondeu and c.categoria == "nota_consolidada"


def test_classificar_llm_erro_de_api_nao_conta_como_resposta():
    class Quebrado:
        def invoke(self, mensagens):
            raise RuntimeError("sem rede")

    assert classificar_llm(at("Média Final", ["online_text_entry"]), llm=Quebrado()) == (None, False)
