# src/performance_store.py
import json
from pathlib import Path
from typing import Any, Dict, List, Optional


def registrar_desempenho_simulado(
    course_id: int,
    nota_obtida: float,
    topicos_errados: Optional[List[str]] = None,
    processed_dir: str = "data/processed",
) -> Dict[str, Any]:
    """Atualiza a media do aluno nos simulados do Agente Gerador e acumula
    os topicos com dificuldade em data/processed/student_performance.json.
    """
    perf_path = Path(processed_dir) / "student_performance.json"
    perf_path.parent.mkdir(parents=True, exist_ok=True)

    dados: Dict[str, Any] = {}
    if perf_path.exists():
        with open(perf_path, "r", encoding="utf-8") as f:
            dados = json.load(f)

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

    existentes = list(atual.get("weak_topics", []))
    for topico in topicos_errados or []:
        t_limpo = str(topico).strip()
        if t_limpo and t_limpo not in existentes:
            existentes.insert(0, t_limpo)
    atual["weak_topics"] = existentes[:5]

    dados[cid_key] = atual
    with open(perf_path, "w", encoding="utf-8") as f:
        json.dump(dados, f, ensure_ascii=False, indent=2)

    return atual