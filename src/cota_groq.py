"""Contador local da cota diária de tokens do Groq, por modelo.

O Groq limita tokens por dia (TPD) por modelo, mas nenhum cabeçalho da resposta
diz quanto resta do dia: os cabeçalhos de tokens são por minuto
(console.groq.com/docs/rate-limits). Por isso o gasto é somado aqui, a partir do
uso que cada resposta informa, em data/processed/cota_groq.json.

Limites:
- é uma estimativa: não vê o que outras máquinas gastam com a mesma chave;
- o dia vira à meia-noite UTC. [Chute] O Groq não documenta quando a cota diária
  zera; se souber, troque virada_do_dia();
- um 429 de limite diário (marcar_esgotado) vale mais que a conta: o modelo fica
  sem saldo até a virada.

O limite de cada modelo vem do .env (GROQ_TPD_<MODELO>, ex.: GROQ_TPD_OPENAI_GPT_OSS_120B),
ou de GROQ_TPD, ou do padrão de 200 mil.
"""

import json
import os
import re
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ARQUIVO = Path("data/processed/cota_groq.json")
LIMITE_PADRAO = 200_000

# Erros 429 do Groq que falam do limite por dia (tokens ou requisições).
_LIMITE_DIARIO = re.compile(r"\((?:TPD|RPD)\)|per day", re.IGNORECASE)


def virada_do_dia() -> str:
    """Chave do dia atual da cota (data UTC)."""
    return datetime.now(timezone.utc).date().isoformat()


def limite_diario(modelo: str) -> int:
    """Tokens por dia do modelo: GROQ_TPD_<MODELO>, senão GROQ_TPD, senão LIMITE_PADRAO."""
    especifico = "GROQ_TPD_" + re.sub(r"[^A-Z0-9]+", "_", modelo.upper()).strip("_")
    for nome in (especifico, "GROQ_TPD"):
        valor = os.getenv(nome, "").strip()
        if valor.isdigit():
            return int(valor)
    return LIMITE_PADRAO


def _ler(arquivo: Path | None) -> dict[str, Any]:
    caminho = Path(arquivo or ARQUIVO)
    if not caminho.exists():
        return {}
    try:
        dados = json.loads(caminho.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return dados if isinstance(dados, dict) else {}


def _gravar(dados: dict[str, Any], arquivo: Path | None) -> None:
    caminho = Path(arquivo or ARQUIVO)
    caminho.parent.mkdir(parents=True, exist_ok=True)
    descritor, temporario = tempfile.mkstemp(dir=caminho.parent, suffix=".tmp")
    try:
        with os.fdopen(descritor, "w", encoding="utf-8") as saida:
            json.dump(dados, saida, ensure_ascii=False, indent=2)
        os.replace(temporario, caminho)
    except BaseException:
        Path(temporario).unlink(missing_ok=True)
        raise


def _do_dia(dados: dict[str, Any], modelo: str) -> dict[str, Any]:
    """Registro de hoje do modelo; os dias anteriores são descartados."""
    dia = virada_do_dia()
    for chave in [c for c in dados if c != dia]:
        del dados[chave]
    return dados.setdefault(dia, {}).setdefault(modelo, {"tokens": 0, "esgotado": False})


def registrar(modelo: str, tokens: int | None, arquivo: Path | None = None) -> None:
    """Soma os tokens de uma resposta do Groq ao gasto de hoje do modelo."""
    if not tokens:
        return
    dados = _ler(arquivo)
    _do_dia(dados, modelo)["tokens"] += int(tokens)
    _gravar(dados, arquivo)


def marcar_esgotado(modelo: str, arquivo: Path | None = None) -> None:
    """O Groq recusou por limite diário: o modelo fica sem saldo até a virada do dia."""
    dados = _ler(arquivo)
    _do_dia(dados, modelo)["esgotado"] = True
    _gravar(dados, arquivo)


def eh_limite_diario(erro: BaseException) -> bool:
    """True se o erro (um 429 do Groq) é do limite por dia, e não do limite por minuto."""
    return bool(_LIMITE_DIARIO.search(str(erro)))


def gasto_hoje(modelo: str, arquivo: Path | None = None) -> int:
    return int(_ler(arquivo).get(virada_do_dia(), {}).get(modelo, {}).get("tokens", 0))


def saldo(modelo: str, arquivo: Path | None = None) -> int:
    """Tokens que ainda restam hoje (estimativa). 0 se o Groq já recusou por limite diário."""
    registro = _ler(arquivo).get(virada_do_dia(), {}).get(modelo, {})
    if registro.get("esgotado"):
        return 0
    return max(limite_diario(modelo) - int(registro.get("tokens", 0)), 0)


def tem_saldo(modelo: str, custo_estimado: int, arquivo: Path | None = None) -> bool:
    return saldo(modelo, arquivo) >= custo_estimado
