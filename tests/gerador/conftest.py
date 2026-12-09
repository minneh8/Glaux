"""Fixtures do gerador de questões. Nada aqui usa rede, .env ou data/raw."""

import pytest
from dubles_gerador import TRECHOS, BuscarFalso, EmbutirFalso
from src.agente_gerador import service


@pytest.fixture
def buscar():
    """RAG falso com os trechos fictícios (um deles abaixo do limiar de score)."""
    return BuscarFalso(TRECHOS)


@pytest.fixture(autouse=True)
def e5_falso(monkeypatch):
    """Nenhum teste do gerador carrega o E5 de verdade (torch e o download do modelo)."""
    falso = EmbutirFalso()
    monkeypatch.setattr(service, "_embutir_padrao", lambda: falso)
    return falso

