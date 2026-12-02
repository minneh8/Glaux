# src/agente_tutor/models.py
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class TaskPriorityItem(BaseModel):
    course_id: int
    course_name: str
    title: str
    description: Optional[str] = None
    due_at: Optional[str] = None
    days_remaining: Optional[int] = None
    priority_level: str = Field(..., description="ALTA, MÉDIA ou BAIXA")
    action_recommendation: str = Field(..., description="Recomendação de ação (ex: Estudar cap 3, Entregar até amanhã)")


class CourseSummary(BaseModel):
    course_id: int
    course_name: str
    topic_title: str
    key_points: List[str] = Field(default_factory=list, description="Principais pontos extraídos do material")
    summary_text: str = Field(..., description="Resumo explicativo gerado pela LLM")
    sources_used: List[Dict[str, Any]] = Field(
        default_factory=list,
        description="Fontes citadas: {arquivo, pagina, pagina_fim}",
    )


class StudyBlock(BaseModel):
    course_id: int
    course_name: str
    allocated_minutes: int = Field(..., description="Minutos recomendados para esta matéria")
    priority_score: float = Field(..., description="Score calculado (0 a 100)")
    reason: str = Field(..., description="Motivo da priorização (notas, provas e prazos)")
    topics_to_focus: List[str] = Field(default_factory=list, description="Tópicos prioritários para revisão")
    study_action: str = Field(..., description="Roteiro prático cronometrado gerado pela LLM")
    sources_used: List[Dict[str, Any]] = Field(default_factory=list)


class DailyStudyPlan(BaseModel):
    total_available_minutes: int
    blocks: List[StudyBlock] = Field(default_factory=list)
    general_advice: str


class TutorOutput(BaseModel):
    schedule: List[TaskPriorityItem] = Field(default_factory=list)
    summaries: List[CourseSummary] = Field(default_factory=list)
    study_plan: Optional[DailyStudyPlan] = None