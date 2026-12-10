# src/state.py
from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field

ActionType = Literal[
    "SINCRONIZAR_CANVAS",
    "GERAR_CRONOGRAMA",
    "GERAR_RESUMO",
    "GERAR_QUESTOES",
    "PLANEJAR_ESTUDO",
    "FLUXO_COMPLETO",
]


class CanvasCourse(BaseModel):
    id: int
    name: str


class CanvasFileMetadata(BaseModel):
    course_id: int
    filename: str
    url: Optional[str] = None
    category: Optional[str] = None


class CanvasAssignment(BaseModel):
    id: int
    course_id: int
    title: str
    description: Optional[str] = None
    due_at: Optional[str] = None
    points_possible: Optional[float] = None
    submitted: bool = False


class CanvasAnnouncement(BaseModel):
    id: int
    course_id: int
    title: str
    message: str
    posted_at: str


class GlauxState(BaseModel):
    """Estado global validado pelo Pydantic compartilhado entre todos os nos do LangGraph."""

    # Identificacao e credenciais
    user_id: str
    canvas_api_key: Optional[str] = None

    # Entradas de comando (Botoes / CLI)
    action: ActionType = "FLUXO_COMPLETO"
    curso_alvo: Optional[int] = None
    target_subject: Optional[str] = None
    force_sync: bool = False

    # Controle do Orquestrador
    execution_plan: List[str] = Field(default_factory=list)
    next_node: Optional[str] = None
    plan_initialized: bool = False
    orchestrator_logs: List[str] = Field(default_factory=list)
    rag_indexed_courses: List[int] = Field(default_factory=list)

    # Dados do Agente Canvas
    courses: List[CanvasCourse] = Field(default_factory=list)
    low_grade_courses: List[str] = Field(default_factory=list)
    downloaded_files: List[CanvasFileMetadata] = Field(default_factory=list)
    assignments: List[Dict[str, Any]] = Field(default_factory=list)
    announcements: List[CanvasAnnouncement] = Field(default_factory=list)

    # Dados do Agente Tutor e Planejamento por Tempo
    summaries: List[Dict[str, Any]] = Field(default_factory=list)
    available_minutes: int = 120
    student_performance: Dict[str, Any] = Field(default_factory=dict)
    study_plan: Optional[Dict[str, Any]] = None

    # Dados do Agente Gerador
    tema: Optional[str] = None
    quantidade_questoes: Optional[int] = None
    dificuldade: Optional[str] = None  # "facil", "medio" ou "dificil"; None = "medio"
    foco_assuntos: List[str] = Field(default_factory=list)  # simulado de revisão
    generated_questions: List[Dict[str, Any]] = Field(default_factory=list)
    generation_status: Optional[str] = None
    generation_message: Optional[str] = None
    generation_suggestions: List[str] = Field(default_factory=list)
    quiz_answers: Optional[Dict[str, str]] = None