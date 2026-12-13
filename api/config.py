"""Caminhos usados pela API.

GLAUX_DATA_DIR troca a pasta de dados (os testes usam uma pasta temporária).
Os agentes usam caminhos relativos ("data/raw"), por isso a API roda a partir
da raiz do repositório.
"""

import os
from pathlib import Path

ORIGEM_FRONT_PADRAO = "http://localhost:5173"

RAIZ_REPO = Path(__file__).resolve().parents[1]

_VALORES_FALSOS = ("0", "false", "nao", "não", "no", "off")


def cadastro_aberto() -> bool:
    """CADASTRO_ABERTO do .env. Sem a variável, o cadastro fica aberto; false fecha (só contas já criadas)."""
    return (os.getenv("CADASTRO_ABERTO") or "").strip().lower() not in _VALORES_FALSOS


def origens_front() -> list[str]:
    """FRONT_ORIGIN do .env (várias separadas por vírgula): únicas origens aceitas em POST/PUT/PATCH/DELETE."""
    valor = os.getenv("FRONT_ORIGIN") or ORIGEM_FRONT_PADRAO
    return [o.strip().rstrip("/") for o in valor.split(",") if o.strip()]


def dir_dados() -> Path:
    return Path(os.getenv("GLAUX_DATA_DIR") or RAIZ_REPO / "data")


def dir_raw() -> Path:
    return dir_dados() / "raw"


def dir_processed() -> Path:
    return dir_dados() / "processed"


def caminho_db() -> Path:
    return dir_dados() / "glaux.db"
