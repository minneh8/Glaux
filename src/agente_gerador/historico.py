"""Histórico dos simulados por curso, em data/processed/simulados/<curso>.json.

Guarda cada simulado gerado (questões, respostas, correções e se o desempenho
já foi salvo para o Tutor). Serve para duas coisas:

- a aba Questões do Streamlit recarregar o último simulado como estava;
- o gerador evitar repetir questões de simulados anteriores do mesmo tema.

O app tem um usuário só (estudante_glaux), então o arquivo é por curso.
A gravação é atômica (arquivo temporário + replace): um erro no meio não
corrompe o histórico.
"""

import json
import os
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .texto import normalizar

DIR_SIMULADOS = Path("data/processed/simulados")
# Quantos enunciados anteriores do mesmo tema vão para o prompt (<ja_feitas>).
MAX_ENUNCIADOS_ANTERIORES = 30


def _caminho(curso_id: int, pasta: Path | None) -> Path:
    return Path(pasta or DIR_SIMULADOS) / f"{int(curso_id)}.json"


def carregar(curso_id: int, pasta: Path | None = None) -> list[dict[str, Any]]:
    """Simulados do curso, do mais antigo ao mais novo. Lista vazia se não houver."""
    caminho = _caminho(curso_id, pasta)
    if not caminho.exists():
        return []
    with open(caminho, encoding="utf-8") as arquivo:
        dados = json.load(arquivo)
    return dados if isinstance(dados, list) else []


def _gravar(curso_id: int, simulados: list[dict[str, Any]], pasta: Path | None) -> None:
    caminho = _caminho(curso_id, pasta)
    caminho.parent.mkdir(parents=True, exist_ok=True)
    descritor, temporario = tempfile.mkstemp(dir=caminho.parent, suffix=".tmp")
    try:
        with os.fdopen(descritor, "w", encoding="utf-8") as arquivo:
            json.dump(simulados, arquivo, ensure_ascii=False, indent=2)
        os.replace(temporario, caminho)
    except BaseException:
        Path(temporario).unlink(missing_ok=True)
        raise


def ultimo(curso_id: int, pasta: Path | None = None) -> dict[str, Any] | None:
    """O simulado mais recente do curso, ou None."""
    simulados = carregar(curso_id, pasta)
    return simulados[-1] if simulados else None


def novo_simulado(
    curso_id: int,
    tema: str,
    questoes: list[dict[str, Any]],
    *,
    dificuldade: str | None = None,
    revisao: bool = False,
    pasta: Path | None = None,
) -> dict[str, Any]:
    """Acrescenta um simulado ao histórico e devolve o registro gravado."""
    simulado = {
        "id": uuid.uuid4().hex[:12],
        "criado_em": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "tema": tema,
        "dificuldade": dificuldade,
        "revisao": revisao,
        "questoes": questoes,
        "respostas": {},
        "correcoes": {},
        "salvo_para_tutor": False,
    }
    _gravar(curso_id, [*carregar(curso_id, pasta), simulado], pasta)
    return simulado


def atualizar(
    curso_id: int, simulado_id: str, pasta: Path | None = None, **campos: Any
) -> dict[str, Any]:
    """Troca campos de um simulado (respostas, correcoes, salvo_para_tutor) e grava."""
    simulados = carregar(curso_id, pasta)
    for simulado in simulados:
        if simulado.get("id") == simulado_id:
            simulado.update(campos)
            _gravar(curso_id, simulados, pasta)
            return simulado
    raise KeyError(f"simulado {simulado_id!r} não está no histórico do curso {curso_id}")


def registrar_correcao(
    curso_id: int,
    simulado_id: str,
    chave: str,
    resposta: str,
    correcao: dict[str, Any],
    pasta: Path | None = None,
) -> dict[str, Any]:
    """Guarda a resposta do aluno e a correção de uma questão do simulado."""
    simulado = next(
        (s for s in carregar(curso_id, pasta) if s.get("id") == simulado_id), None
    )
    if simulado is None:
        raise KeyError(f"simulado {simulado_id!r} não está no histórico do curso {curso_id}")
    respostas = {**simulado.get("respostas", {}), chave: resposta}
    correcoes = {**simulado.get("correcoes", {}), chave: correcao}
    return atualizar(curso_id, simulado_id, pasta, respostas=respostas, correcoes=correcoes)


def questoes_anteriores(
    curso_id: int,
    tema: str,
    pasta: Path | None = None,
    limite: int = MAX_ENUNCIADOS_ANTERIORES,
) -> list[dict[str, Any]]:
    """Questões dos simulados anteriores do mesmo tema (comparado sem acento e caixa).

    Cada uma como {"enunciado", "arquivo", "pagina"}, as mais recentes primeiro,
    até `limite`. É o formato que gerar_questoes(anteriores=...) espera.
    """
    alvo = normalizar(tema)
    anteriores: list[dict[str, Any]] = []
    for simulado in reversed(carregar(curso_id, pasta)):
        for questao in simulado.get("questoes", []):
            enunciado = str(questao.get("enunciado") or "")
            if not enunciado or normalizar(questao.get("tema") or simulado.get("tema") or "") != alvo:
                continue
            ref = questao.get("trecho_referencia") or {}
            anteriores.append(
                {"enunciado": enunciado, "arquivo": ref.get("arquivo"), "pagina": ref.get("pagina")}
            )
    return anteriores[:limite]
