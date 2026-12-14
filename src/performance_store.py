# src/performance_store.py
"""Desempenho do aluno nos simulados do Agente Gerador, por curso.

Grava em data/processed/student_performance.json, por curso:
- generator_quiz_avg (0 a 10) e quiz_count: média dos simulados, lida pelo Tutor;
- por_tema: pontos (0 a 1 por questão), número de questões e os últimos assuntos
  errados de cada tema pedido (a chave é o tema sem acento e em minúsculas);
- weak_topics: os temas com média abaixo de LIMIAR_TEMA_FRACO, do pior para o
  melhor (até MAX_WEAK_TOPICS). Sem nenhum tema medido ainda, continua sendo a
  lista dos últimos assuntos errados, como antes. O Tutor lê esta lista.
"""
import json
import re
import unicodedata
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional

# Média (0 a 10) abaixo da qual um tema é fraco: o limiar de "correta" da correção.
LIMIAR_TEMA_FRACO = 8.0
MAX_WEAK_TOPICS = 5
MAX_ASSUNTOS_ERRADOS = 5


def chave_do_tema(tema: str) -> str:
    """Tema sem acento, em minúsculas e com um espaço entre as palavras.

    Igual a src.agente_gerador.texto.normalizar; fica aqui porque importar o pacote
    do gerador daqui criaria um import circular (o service importa este módulo).
    """
    sem_acento = unicodedata.normalize("NFKD", tema or "")
    sem_acento = "".join(c for c in sem_acento if not unicodedata.combining(c))
    return " ".join(re.sub(r"[^\w]+", " ", sem_acento.casefold()).split())


def _caminho(processed_dir: str) -> Path:
    return Path(processed_dir) / "student_performance.json"


def _ler(processed_dir: str) -> Dict[str, Any]:
    caminho = _caminho(processed_dir)
    if not caminho.exists():
        return {}
    with open(caminho, "r", encoding="utf-8") as f:
        return json.load(f)


def media_do_tema(registro: Mapping[str, Any]) -> Optional[float]:
    """Média de 0 a 10 de um tema de por_tema, ou None sem questões."""
    n = int(registro.get("n", 0))
    return round(float(registro.get("pontos", 0.0)) / n * 10.0, 2) if n else None


def temas_fracos(
    dados_curso: Mapping[str, Any], limiar: float = LIMIAR_TEMA_FRACO
) -> List[Dict[str, Any]]:
    """Temas com média abaixo do limiar, do pior para o melhor.

    Cada um: {"tema", "media", "n", "assuntos_errados"}.
    """
    fracos = []
    for registro in (dados_curso.get("por_tema") or {}).values():
        media = media_do_tema(registro)
        if media is not None and media < limiar:
            fracos.append({
                "tema": registro.get("tema"),
                "media": media,
                "n": int(registro.get("n", 0)),
                "assuntos_errados": list(registro.get("assuntos_errados", [])),
            })
    return sorted(fracos, key=lambda t: (t["media"], -t["n"]))


def temas_para_revisao(
    course_id: int, processed_dir: str = "data/processed", maximo: int = 3
) -> List[Dict[str, Any]]:
    """Os `maximo` temas fracos de pior média do curso (para o simulado de revisão)."""
    return temas_fracos(_ler(processed_dir).get(str(course_id), {}))[:maximo]


def registrar_desempenho_simulado(
    course_id: int,
    nota_obtida: float,
    topicos_errados: Optional[List[str]] = None,
    processed_dir: str = "data/processed",
    por_tema: Optional[Mapping[str, Mapping[str, Any]]] = None,
) -> Dict[str, Any]:
    """Atualiza a média do aluno nos simulados e o desempenho por tema.

    por_tema: {tema: {"pontos": soma 0 a 1, "n": questões, "assuntos_errados": [...]}}
    deste simulado, somado ao que já estava gravado.
    """
    perf_path = _caminho(processed_dir)
    perf_path.parent.mkdir(parents=True, exist_ok=True)
    dados = _ler(processed_dir)

    cid_key = str(course_id)
    atual = dados.get(
        cid_key,
        {"canvas_avg": None, "generator_quiz_avg": None, "quiz_count": 0, "weak_topics": []},
    )

    qtd_anterior = int(atual.get("quiz_count", 0))
    media_anterior = atual.get("generator_quiz_avg")
    if media_anterior is not None and qtd_anterior > 0:
        nova_media = ((float(media_anterior) * qtd_anterior) + float(nota_obtida)) / (qtd_anterior + 1)
    else:
        nova_media = float(nota_obtida)

    atual["generator_quiz_avg"] = round(nova_media, 2)
    atual["quiz_count"] = qtd_anterior + 1

    temas = dict(atual.get("por_tema") or {})
    for tema, novo in (por_tema or {}).items():
        chave = chave_do_tema(tema)
        if not chave:
            continue
        registro = dict(temas.get(chave) or {"tema": tema, "pontos": 0.0, "n": 0, "assuntos_errados": []})
        registro["tema"] = tema  # a grafia mais recente
        registro["pontos"] = round(float(registro["pontos"]) + float(novo.get("pontos", 0.0)), 4)
        registro["n"] = int(registro["n"]) + int(novo.get("n", 0))
        errados = list(registro.get("assuntos_errados", []))
        for assunto in novo.get("assuntos_errados", []):
            if assunto in errados:
                errados.remove(assunto)
            errados.insert(0, assunto)
        registro["assuntos_errados"] = errados[:MAX_ASSUNTOS_ERRADOS]
        temas[chave] = registro
    if temas:
        atual["por_tema"] = temas

    if temas:
        atual["weak_topics"] = [t["tema"] for t in temas_fracos(atual)][:MAX_WEAK_TOPICS]
    else:
        existentes = list(atual.get("weak_topics", []))
        for topico in topicos_errados or []:
            t_limpo = str(topico).strip()
            if t_limpo and t_limpo not in existentes:
                existentes.insert(0, t_limpo)
        atual["weak_topics"] = existentes[:MAX_WEAK_TOPICS]

    dados[cid_key] = atual
    with open(perf_path, "w", encoding="utf-8") as f:
        json.dump(dados, f, ensure_ascii=False, indent=2)

    return atual
