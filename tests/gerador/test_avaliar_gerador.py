"""Testes de scripts/avaliar_gerador.py, com RAG e LLM falsos e sem rede."""

import importlib.util
import logging
from pathlib import Path

import groq
import httpx
import pytest
from dubles_gerador import (
    TRECHOS,
    BuscarFalso,
    LLMFalso,
    questao_dissertativa,
    questao_multipla,
    resposta,
)
from src.agente_gerador.service import RespostaLLM

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "avaliar_gerador.py"
SEM_MATERIAL = RespostaLLM(conteudo='{"sem_material": true, "questoes": []}', finish_reason="stop")


def carregar_script():
    """Importa o script pelo caminho (scripts/ não é um pacote Python)."""
    spec = importlib.util.spec_from_file_location("avaliar_gerador", SCRIPT)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def duas_questoes():
    return resposta(
        questao_multipla(1, TRECHOS[0], correta="B"), questao_dissertativa(2, TRECHOS[1])
    )


def relogio_falso():
    """Relógio que anda 2 s a cada leitura: cada geração leva 2 s."""
    tempo = [0.0]

    def ler():
        tempo[0] += 2.0
        return tempo[0]

    return ler


def rodar(argumentos, llm):
    pausas = []
    modulo = carregar_script()
    codigo = modulo.main(
        argumentos, buscar=BuscarFalso(TRECHOS), chamar_llm=llm,
        dormir=pausas.append, relogio=relogio_falso(),
    )
    return codigo, pausas


def test_mede_status_chamadas_falhas_e_letras(capsys, caplog, tmp_path):
    # Como no uso real: o logging da raiz em ERROR não pode esconder os avisos das falhas.
    caplog.set_level(logging.ERROR)
    so_uma = resposta(questao_multipla(1, TRECHOS[0], correta="B"))  # pedido era 2
    outras_duas = resposta(
        questao_multipla(3, TRECHOS[2], correta="B"), questao_dissertativa(4, TRECHOS[1])
    )
    llm = LLMFalso(duas_questoes(), so_uma, outras_duas)  # "fotossíntese" nem chama o LLM
    saida = tmp_path / "avaliacao" / "resultado.md"
    argumentos = [
        "--curso", "42", "--quantidade", "2", "--pausa", "5",
        "--dentro", "overfitting", "regularização", "--fora", "fotossíntese",
        "--saida", str(saida),
    ]

    codigo, pausas = rodar(argumentos, llm)

    texto = saida.read_text(encoding="utf-8")
    assert codigo == 0
    assert texto == capsys.readouterr().out
    assert pausas == [5.0, 5.0]  # entre os temas, não antes do primeiro
    assert "| dentro | overfitting | 2 | 2 | ok | 1 | — | — | 2.0 | B → " in texto
    assert "| dentro | regularização | 2 | 1, 2 | ok | 2 | quantidade errada | — | 2.0 | B → " in texto
    assert "| fora | fotossíntese | 2 | — | sem_material | 0 | — | — |" in texto
    assert "- Temas de dentro (2): ok 2 · sem_material 0 · erro 0" in texto
    assert "- Temas de fora (1): ok 0 · sem_material 1 · erro 0" in texto
    assert "- ok na 1ª tentativa: 1 de 2" in texto
    assert "- Retentativas: 1 (motivos: quantidade errada 1)" in texto
    assert "- Letra correta antes de embaralhar: A 0 · B 2 · C 0 · D 0" in texto


def test_nada_do_conteudo_vai_para_o_relatorio(capsys):
    argumentos = ["--curso", "42", "--quantidade", "2", "--dentro", "overfitting"]
    rodar(argumentos, LLMFalso(duas_questoes()))

    texto = capsys.readouterr().out
    for trecho in TRECHOS:
        assert trecho["texto"] not in texto
    assert "Pergunta de múltipla escolha" not in texto
    assert "Opção" not in texto


def test_falha_da_api_conta_chamada_e_motivo(capsys):
    pedido = httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions")
    limite = groq.RateLimitError(
        "Error code: 429 - limite", response=httpx.Response(429, request=pedido), body=None
    )
    llm = LLMFalso(limite, limite, limite)

    rodar(["--curso", "42", "--quantidade", "2", "--dentro", "overfitting"], llm)

    texto = capsys.readouterr().out
    falhas = "limite do Groq (429), limite do Groq (429), limite do Groq (429)"
    assert f"| dentro | overfitting | 2 | — | erro | 3 | {falhas} | — |" in texto


@pytest.mark.parametrize(
    ("mensagem", "motivo"),
    [
        ("tentativa 1 de 2 falhou: Error code: 429 - {...}", "limite do Groq (429)"),
        ("tentativa 1 de 2 falhou: Error code: 400 - {...}", "JSON recusado pelo Groq (400)"),
        ("tentativa 1 de 2 falhou: vieram 5 questões, mas o pedido era 3", "quantidade errada"),
        ("a questão 1 cita um trecho que não foi recuperado: {...}", "referência inventada"),
        ("resposta truncada: acabou o limite de tokens (finish_reason=length)",
         "resposta cortada (length)"),
        ("tentativa 1 de 2: a questão 2 é do tipo 'resumo', fora dos pedidos [...] (descartada)",
         "tipo não pedido"),
        ("tentativa 1 de 2: a questão 2 é inválida: correta: Field required (descartada)",
         "questão inválida"),
        ("tentativa 2 de 2 falhou: o LLM recusou completar", "recusou completar"),
        ("tentativa 1 de 2: a questão q2 repete o enunciado de outra (descartada)",
         "descartada: enunciado repetido"),
        ("tentativa 1 de 2: a questão q1 tem alternativas quase iguais (descartada)",
         "descartada: alternativas quase iguais"),
        ("JSON inválido: Expecting value", "outra"),
    ],
)
def test_motivo_da_falha(mensagem, motivo):
    assert carregar_script().motivo_da_falha(mensagem) == motivo


def test_letras_do_llm_le_so_as_multiplas():
    conteudo = resposta(
        questao_multipla(1, correta="C"), questao_dissertativa(2), questao_multipla(3, correta="A")
    ).conteudo
    assert carregar_script().letras_do_llm(conteudo) == ["C", "A"]
    assert carregar_script().letras_do_llm("não é JSON") == []


def test_sem_temas_e_erro_do_argparse(capsys):
    with pytest.raises(SystemExit) as saida:
        rodar(["--curso", "42"], LLMFalso())
    assert saida.value.code == 2
    assert "pelo menos um tema" in capsys.readouterr().err


def test_soma_os_tokens_informados_pelo_groq(capsys):
    com_tokens = RespostaLLM(
        conteudo=duas_questoes().conteudo, finish_reason="stop", tokens=1234
    )
    rodar(["--curso", "42", "--quantidade", "2", "--dentro", "overfitting"], LLMFalso(com_tokens))

    texto = capsys.readouterr().out
    assert "| dentro | overfitting | 2 | 2 | ok | 1 | — | 1234 | 2.0 |" in texto
    assert "- Tokens do Groq: total 1234, média por geração que chamou o LLM 1234" in texto


def test_questoes_vindas():
    modulo = carregar_script()
    assert modulo.questoes_vindas(duas_questoes().conteudo) == 2
    assert modulo.questoes_vindas("não é JSON") is None
    assert modulo.questoes_vindas('{"outra": 1}') is None


def test_guardar_questoes_grava_o_resultado_completo_fora_do_relatorio(capsys, tmp_path):
    import json

    pasta = tmp_path / "questoes"
    argumentos = [
        "--curso", "42", "--quantidade", "2", "--dentro", "overfitting",
        "--guardar-questoes", str(pasta),
    ]
    rodar(argumentos, LLMFalso(duas_questoes()))

    dados = json.loads((pasta / "dentro_overfitting.json").read_text(encoding="utf-8"))
    assert dados["status"] == "ok" and len(dados["questoes"]) == 2
    assert "Pergunta de múltipla escolha" not in capsys.readouterr().out


def test_conta_as_multiplas_com_aviso():
    script = carregar_script()
    linhas = [
        {"grupo": "dentro", "tema": "a", "status": "ok", "chamadas": 1, "falhas": [],
         "tempo_s": 1.0, "corretas_antes": ["A"], "corretas_depois": ["B", "C"], "com_aviso": 1},
        {"grupo": "dentro", "tema": "b", "status": "ok", "chamadas": 1, "falhas": [],
         "tempo_s": 1.0, "corretas_antes": [], "corretas_depois": ["D"]},
    ]
    resumo = script.resumir(linhas)
    assert resumo["com_aviso"] == 1 and resumo["entregues"] == 3
    texto = script.relatorio(linhas, resumo, 42, 2, "hoje")
    assert "correta sem apoio no trecho: 1 de 3" in texto
