# src/agente_tutor/node.py
import sys
from pathlib import Path
from typing import Any, Dict, List

root_dir = Path(__file__).resolve().parent.parent.parent
if str(root_dir) not in sys.path:
    sys.path.append(str(root_dir))

from src.agente_tutor.service import TutorService
from src.state import CanvasCourse, GlauxState

COURSE_MAP_LOCAL = {
    96829: "ESTUDOS DE BANCO DE DADOS I - PRATICA",
    96825: "ALGORITMOS E LINGUAGEM DE PROGRAMACAO - PRATICA",
    96834: "ESTUDOS DE BANCO DE DADOS I",
    96856: "FUNDAMENTOS DE ENGENHARIA DE SISTEMAS",
    96839: "INTRODUCAO AS TECNOLOGIAS PARA WEB",
    96848: "METODOS DE ENGENHARIA DE SOFTWARE",
    96844: "PROJETO INTEGRADOR II - ENGENHARIA DE SOFTWARE",
}


def _carregar_cursos_fallback(curso_alvo: int | None) -> List[CanvasCourse]:
    """Carrega disciplinas de data/raw/ quando o Canvas foi pulado pelo Orquestrador."""
    raw_dir = Path("data/raw")
    cursos: List[CanvasCourse] = []
    if not raw_dir.exists():
        return cursos

    for folder in raw_dir.iterdir():
        if folder.is_dir() and folder.name.isdigit():
            c_id = int(folder.name)
            if curso_alvo is not None and c_id != curso_alvo:
                continue
            cursos.append(
                CanvasCourse(id=c_id, name=COURSE_MAP_LOCAL.get(c_id, f"Disciplina (ID {c_id})"))
            )
    return cursos


def tutor_agent_node(state: GlauxState) -> Dict[str, Any]:
    print("\n[Agente Tutor] Iniciando processamento pedagogico...")

    try:
        service = TutorService()
        courses = [CanvasCourse(**c) if isinstance(c, dict) else c for c in state.courses]

        if not courses:
            courses = _carregar_cursos_fallback(state.curso_alvo)

        if state.curso_alvo is not None:
            courses = [c for c in courses if c.id == state.curso_alvo]

        # 1. Gera Cronograma
        schedule = service.generate_schedule(courses)
        print(f"[Agente Tutor] Cronograma com {len(schedule)} entrega(s) futura(s) mapeada(s).")

        # 2. Gera Resumos (pula se a acao for apenas cronograma ou planejamento de estudo)
        summaries = list(state.summaries)
        if state.action not in ("GERAR_CRONOGRAMA", "PLANEJAR_ESTUDO"):
            summaries = []
            for course in courses:
                tarefas_curso = [t for t in schedule if t.course_id == course.id]
                summary = service.generate_summary_for_course(
                    course.id,
                    course.name,
                    tarefas=tarefas_curso,
                    tema=getattr(state, "tema", None),
                )
                summaries.append(summary.model_dump())
            print(f"[Agente Tutor] {len(summaries)} resumo(s) gerado(s).")
        else:
            print(f"[Agente Tutor] Acao='{state.action}'; geracao de resumos pulada.")

        # 3. Gera Plano de Estudo Cronometrado
        study_plan = getattr(state, "study_plan", None)
        if state.action in ("PLANEJAR_ESTUDO", "FLUXO_COMPLETO"):
            available_minutes = getattr(state, "available_minutes", 120) or 120
            student_performance = getattr(state, "student_performance", {}) or {}
            plan = service.generate_study_plan(
                courses=courses,
                available_minutes=available_minutes,
                student_performance=student_performance,
            )
            study_plan = plan.model_dump()
            print(
                f"[Agente Tutor] Plano de estudo gerado para {plan.total_available_minutes} min "
                f"com {len(plan.blocks)} bloco(s)."
            )

        return {
            "courses": [c.model_dump() for c in courses],
            "assignments": [s.model_dump() for s in schedule],
            "summaries": summaries,
            "study_plan": study_plan,
        }
    except Exception as e:
        print(f"[Agente Tutor] Erro durante a execucao: {e}")
        return {}