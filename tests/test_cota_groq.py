"""Contador local da cota diária do Groq (src/cota_groq.py) e o registro em chamar_groq."""

from types import SimpleNamespace

import groq
import httpx
import pytest
from src import cota_groq
from src.agente_gerador import service

MODELO = "openai/gpt-oss-120b"


def test_sem_gasto_o_saldo_e_o_limite():
    assert cota_groq.saldo(MODELO) == cota_groq.LIMITE_PADRAO == 200_000


def test_registrar_soma_por_modelo():
    cota_groq.registrar(MODELO, 1500)
    cota_groq.registrar(MODELO, 500)
    cota_groq.registrar("openai/gpt-oss-20b", 700)
    cota_groq.registrar(MODELO, None)  # resposta sem uso informado
    assert cota_groq.gasto_hoje(MODELO) == 2000
    assert cota_groq.saldo(MODELO) == 198_000
    assert cota_groq.gasto_hoje("openai/gpt-oss-20b") == 700


def test_limite_vem_do_env_especifico_ou_geral(monkeypatch):
    monkeypatch.setenv("GROQ_TPD", "1000")
    assert cota_groq.limite_diario("openai/gpt-oss-20b") == 1000
    monkeypatch.setenv("GROQ_TPD_OPENAI_GPT_OSS_120B", "5000")
    assert cota_groq.limite_diario(MODELO) == 5000


def test_tem_saldo_compara_com_o_custo_estimado(monkeypatch):
    monkeypatch.setenv("GROQ_TPD", "10000")
    cota_groq.registrar(MODELO, 6000)
    assert cota_groq.tem_saldo(MODELO, 4000)
    assert not cota_groq.tem_saldo(MODELO, 4001)


def test_esgotado_zera_o_saldo_ate_virar_o_dia(monkeypatch):
    cota_groq.marcar_esgotado(MODELO)
    assert cota_groq.saldo(MODELO) == 0
    monkeypatch.setattr(cota_groq, "virada_do_dia", lambda: "2999-01-01")
    assert cota_groq.saldo(MODELO) == cota_groq.LIMITE_PADRAO
    cota_groq.registrar(MODELO, 10)  # gravar num dia novo descarta os anteriores
    assert list(cota_groq._ler(None)) == ["2999-01-01"]


@pytest.mark.parametrize(
    ("mensagem", "diario"),
    [
        ("Rate limit reached for model `x` on tokens per day (TPD): Limit 200000", True),
        ("Rate limit reached ... on requests per day (RPD): Limit 1000", True),
        ("Rate limit reached ... on tokens per minute (TPM): Limit 8000", False),
    ],
)
def test_eh_limite_diario(mensagem, diario):
    assert cota_groq.eh_limite_diario(Exception(mensagem)) is diario


def test_arquivo_corrompido_vale_como_vazio(tmp_path):
    cota_groq.ARQUIVO.write_text("{ nao é json", encoding="utf-8")
    assert cota_groq.saldo(MODELO) == cota_groq.LIMITE_PADRAO


# --- chamar_groq registra o gasto ------------------------------------------------------


def _chat_groq(monkeypatch, *, tokens=None, erro=None):
    class ChatGroqFalso:
        def __init__(self, **opcoes):
            pass

        def invoke(self, mensagens):
            if erro is not None:
                raise erro
            return SimpleNamespace(
                content="{}", response_metadata={"finish_reason": "stop"},
                usage_metadata={"total_tokens": tokens} if tokens else None,
            )

    monkeypatch.setattr(service, "load_dotenv", lambda caminho: False)
    monkeypatch.setenv("GROQ_API_KEY", "chave-falsa-de-teste")
    monkeypatch.setattr(service, "ChatGroq", ChatGroqFalso)


def test_chamar_groq_soma_os_tokens_do_modelo_usado(monkeypatch):
    _chat_groq(monkeypatch, tokens=1234)
    resposta = service.chamar_groq([], modelo=MODELO)
    assert resposta.tokens == 1234
    assert cota_groq.gasto_hoje(MODELO) == 1234


def _erro_429(mensagem):
    pedido = httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions")
    return groq.RateLimitError(mensagem, response=httpx.Response(429, request=pedido), body=None)


def test_429_de_limite_diario_marca_o_modelo_como_esgotado(monkeypatch):
    _chat_groq(monkeypatch, erro=_erro_429("on tokens per day (TPD): Limit 200000"))
    with pytest.raises(groq.RateLimitError):
        service.chamar_groq([], modelo=MODELO)
    assert cota_groq.saldo(MODELO) == 0


def test_429_por_minuto_nao_marca_esgotado(monkeypatch):
    _chat_groq(monkeypatch, erro=_erro_429("on tokens per minute (TPM): Limit 8000"))
    with pytest.raises(groq.RateLimitError):
        service.chamar_groq([], modelo=MODELO)
    assert cota_groq.saldo(MODELO) == cota_groq.LIMITE_PADRAO
