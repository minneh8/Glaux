"""Fixtures de todos os testes: nada grava em data/ do projeto."""

import pytest


@pytest.fixture(autouse=True)
def dados_em_pasta_temporaria(monkeypatch, tmp_path):
    """Histórico dos simulados e contador de cota do Groq numa pasta temporária."""
    from src import cota_groq
    from src.agente_gerador import historico

    monkeypatch.setattr(historico, "DIR_SIMULADOS", tmp_path / "simulados")
    monkeypatch.setattr(cota_groq, "ARQUIVO", tmp_path / "cota_groq.json")
    for nome in ("GROQ_TPD", "GROQ_TPD_OPENAI_GPT_OSS_20B", "GROQ_TPD_OPENAI_GPT_OSS_120B"):
        monkeypatch.delenv(nome, raising=False)
