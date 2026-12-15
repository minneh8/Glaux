# src/agente_tutor/service.py
import html
import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

root_dir = Path(__file__).resolve().parent.parent.parent
if str(root_dir) not in sys.path:
    sys.path.append(str(root_dir))

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_groq import ChatGroq
from prompts.agente_tutor_prompts import TUTOR_STUDY_PLAN_PROMPT, TUTOR_SYSTEM_PROMPT
from src.agente_tutor.models import (
    CourseSummary,
    DailyStudyPlan,
    StudyBlock,
    TaskPriorityItem,
)
from src.rag import buscar
from src.state import CanvasCourse

MAX_CARACTERES_CONSULTA = 300
K_BUSCA = 3
# Saída do LLM do Tutor (ver _obter_llm).
TUTOR_ESFORCO_RACIOCINIO = "low"
TUTOR_LIMITE_TOKENS = 4096
# Tema = nome de um PDF: quantos trechos desse PDF entram no resumo.
K_ARQUIVO = 6


def _arquivos_da_materia(course_id: int) -> List[str]:
    """PDFs indexados da matéria (todas as categorias do gerador); [] se o índice falhar."""
    try:
        from src.rag.busca import arquivos_da_materia

        return arquivos_da_materia(course_id)
    except Exception:  # noqa: BLE001 - sem a lista, o tema vai para a busca normal
        return []


def _arquivo_do_tema(tema: str, arquivos: List[str]) -> Optional[str]:
    from src.agente_gerador.service import arquivo_do_tema

    return arquivo_do_tema(tema, arquivos) if arquivos else None


def _trechos_espalhados(course_id: int, arquivo: str, k: int) -> List[Dict[str, Any]]:
    """Até k trechos do PDF, espalhados do começo ao fim (visão da aula inteira)."""
    from src.rag.busca import trechos_da_materia

    try:
        todos = trechos_da_materia(course_id, arquivo=arquivo)
    except Exception:  # noqa: BLE001
        return []
    if len(todos) <= k:
        return todos
    passo = (len(todos) - 1) / (k - 1)
    return [todos[round(i * passo)] for i in range(k)]
CATEGORIAS_TUTOR = ["slides"]

_TAGS_HTML = re.compile(r"<[^>]+>")
_ESPACOS = re.compile(r"\s+")
_CITACAO = re.compile(r"\[[^\]]+,\s*p\.\d+")
_SO_CITACAO = re.compile(r"^\[[^\]]+,\s*p\.\d+(?:-\d+)?\]\.?$")

MSG_RECUSA = "O material não cobre este ponto."
MSG_SEM_RESUMO = (
    "Não foi possível gerar um resumo a partir do material. "
    "Use --tema para escolher um assunto."
)

_PARENTESES = re.compile(r"\([^)]*\)")
_COD_NUMERICO = re.compile(r"\b\d[\d-]*[a-zA-Z]?\b")
_HIFEN_ISOLADO = re.compile(r"\s+[-–]\s+")


def _limpar_nome_curso(nome: str) -> str:
    n = _PARENTESES.sub(" ", nome or "")
    n = _COD_NUMERICO.sub(" ", n)
    n = _HIFEN_ISOLADO.sub(" ", n)
    return _ESPACOS.sub(" ", n).strip()


def _remover_html(texto: Optional[str]) -> str:
    if not texto:
        return ""
    return _ESPACOS.sub(" ", html.unescape(_TAGS_HTML.sub(" ", texto))).strip()


def frases_sem_citacao(texto: str) -> list:
    linhas = [l.strip() for l in (texto or "").splitlines()]
    sem_citacao = []
    for i, linha in enumerate(linhas):
        if len(linha) < 15 or linha.startswith("#") or _SO_CITACAO.match(linha):
            continue
        if _CITACAO.search(linha):
            continue
        proxima = next((linhas[j] for j in range(i + 1, len(linhas)) if linhas[j]), "")
        if _CITACAO.search(proxima):
            continue
        sem_citacao.append(linha)
    return sem_citacao


class TutorService:
    _REGEX_PROVA = re.compile(
        r"\b(prova|avalia[çc][ãa]o|exame|p1|p2|p3|substitutiva|simulado)\b",
        re.IGNORECASE,
    )
    _REGEX_DATA_BR = re.compile(r"\b(\d{1,2})/(\d{1,2})(?:/(\d{2,4}))?\b")

    def __init__(
        self,
        raw_dir: str = "data/raw",
        processed_dir: str = "data/processed",
        model_name: str = "openai/gpt-oss-20b",
        temperature: float = 0.0,
        pessoal_dir: Optional[str] = None,
    ):
        """`pessoal_dir`: pasta pessoal do usuário (API), com <curso>/assignments.json.
        Sem ela (CLI, Streamlit), as tarefas vêm de raw_dir, como antes."""
        self.raw_dir = Path(raw_dir)
        self.processed_dir = Path(processed_dir)
        self.pessoal_dir = Path(pessoal_dir) if pessoal_dir else None
        self.model_name = model_name
        self.temperature = temperature
        self._api_key = os.getenv("GROQ_API_KEY")
        self._llm = None

    def _obter_llm(self) -> ChatGroq:
        if self._llm is None:
            if not self._api_key:
                print(" AVISO: GROQ_API_KEY não encontrada no .env. A chamada de LLM pode falhar.")
            # Sem teto e com raciocínio "médio", o gpt-oss gastava os 2048 tokens padrão
            # pensando e devolvia o resumo vazio (finish_reason "length"), mais ainda com
            # vários temas. Raciocínio baixo e 4096 tokens deixam espaço para o texto.
            self._llm = ChatGroq(
                model_name=self.model_name,
                temperature=self.temperature,
                groq_api_key=self._api_key,
                reasoning_effort=TUTOR_ESFORCO_RACIOCINIO,
                model_kwargs={"max_completion_tokens": TUTOR_LIMITE_TOKENS},
            )
        return self._llm

    def _ler_tarefas(self, course_id: int) -> Optional[List[Dict[str, Any]]]:
        """assignments.json do aluno: da pasta pessoal (API) ou de raw_dir (CLI).

        None quando o curso ainda não tem tarefas sincronizadas.
        """
        base = getattr(self, "pessoal_dir", None) or self.raw_dir
        arquivo = Path(base) / str(course_id) / "assignments.json"
        if not arquivo.exists():
            return None
        with open(arquivo, "r", encoding="utf-8") as f:
            return json.load(f)

    # --------------------------------------------------------------------------
    # 1. CRONOGRAMA & TAREFAS
    # --------------------------------------------------------------------------
    def generate_schedule(self, courses: List[CanvasCourse]) -> List[TaskPriorityItem]:
        schedule_items: List[TaskPriorityItem] = []
        now = datetime.now(timezone.utc)

        for course in courses:
            assignments = self._ler_tarefas(course.id)
            if assignments is None:
                continue

            for assign in assignments:
                if assign.get("submitted", False):
                    continue

                due_at_str = assign.get("due_at")
                days_rem = None
                priority = "BAIXA"
                recommendation = "Manter estudos regulares."

                if due_at_str:
                    try:
                        due_date = datetime.fromisoformat(due_at_str.replace("Z", "+00:00"))
                        days_rem = (due_date - now).days
                        if days_rem < 0:
                            continue
                        if days_rem <= 2:
                            priority = "ALTA"
                            recommendation = "URGENTE: Foco total na entrega até o prazo."
                        elif days_rem <= 7:
                            priority = "MÉDIA"
                            recommendation = "ATENÇÃO: Adiantar tarefas desta semana."
                    except ValueError:
                        pass

                schedule_items.append(
                    TaskPriorityItem(
                        course_id=course.id,
                        course_name=course.name,
                        title=assign.get("title", assign.get("name", "Tarefa sem título")),
                        description=assign.get("description"),
                        due_at=due_at_str,
                        days_remaining=days_rem,
                        priority_level=priority,
                        action_recommendation=recommendation,
                    )
                )

        schedule_items.sort(key=lambda x: (x.days_remaining is None, x.days_remaining))
        return schedule_items

    # --------------------------------------------------------------------------
    # 2. CAMADA DE CONTEXTO (via RAG / buscar)
    # --------------------------------------------------------------------------
    def _consulta_da_tarefa(self, tarefa: TaskPriorityItem) -> str:
        titulo = (tarefa.title or "").strip()
        descricao = _remover_html(tarefa.description)
        return f"{titulo} {descricao}".strip()[:MAX_CARACTERES_CONSULTA]

    def _recuperar_trechos(self, course_id: int, consultas: List[str]) -> List[Dict[str, Any]]:
        por_pagina: Dict[tuple, Dict[str, Any]] = {}
        arquivos: Optional[List[str]] = None
        for consulta in consultas:
            if not consulta or not consulta.strip():
                continue
            if arquivos is None:
                arquivos = _arquivos_da_materia(course_id)
            arquivo = _arquivo_do_tema(consulta, arquivos)
            if arquivo:
                # Tema que é o nome de um PDF (ex.: tema fraco vindo do gerador, que usa
                # livros e outros PDFs além dos slides): trechos espalhados desse PDF.
                resultados = _trechos_espalhados(course_id, arquivo, K_ARQUIVO)
            else:
                try:
                    resultados = buscar(consulta, course_id, k=K_BUSCA, categorias=CATEGORIAS_TUTOR)
                except ValueError:
                    continue
            for r in resultados:
                chave = (r["arquivo"], r["pagina"])
                if chave not in por_pagina or r["score"] > por_pagina[chave]["score"]:
                    por_pagina[chave] = r
        return sorted(por_pagina.values(), key=lambda r: r["score"], reverse=True)

    # --------------------------------------------------------------------------
    # 3. GERAÇÃO DE RESUMOS COM GROQ
    # --------------------------------------------------------------------------
    def generate_summary_for_course(
        self,
        course_id: int,
        course_name: str,
        tarefas: Optional[List[TaskPriorityItem]] = None,
        tema: Optional[str] = None,
        temas: Optional[List[str]] = None,
    ) -> CourseSummary:
        """`temas`: vários temas num resumo só; cada um vira uma busca no RAG (juntos numa
        frase só, a busca acha trechos que não falam bem de nenhum deles)."""
        tarefas = tarefas or []
        nome_limpo = _limpar_nome_curso(course_name) or course_name
        temas = [t.strip() for t in (temas or []) if t and t.strip()]

        if len(temas) > 1:
            consultas = temas
            foco = (tema or "").strip() or "; ".join(temas)
            topic_title = f"Tema: {foco}"
        elif tema and tema.strip():
            consultas = [tema.strip()]
            foco = tema.strip()
            topic_title = f"Tema: {tema.strip()}"
        elif tarefas:
            consultas = [self._consulta_da_tarefa(t) for t in tarefas[:3]]
            consultas = [c for c in consultas if c]
            foco = "; ".join(t.title for t in tarefas[:3])
            topic_title = "Próximas tarefas pendentes"
            if not consultas:
                consultas = [nome_limpo]
                foco = nome_limpo
        else:
            consultas = [nome_limpo]
            foco = nome_limpo
            topic_title = f"Visão geral: {nome_limpo}"

        trechos = self._recuperar_trechos(course_id, consultas)

        if not trechos:
            return CourseSummary(
                course_id=course_id,
                course_name=course_name,
                topic_title="Matéria não indexada",
                key_points=[],
                summary_text=(
                    f"A matéria '{course_name}' (curso {course_id}) não está indexada "
                    "no RAG. Rode a indexação (scripts/indexar.py) antes de gerar o resumo."
                ),
                sources_used=[],
            )

        contexto = "\n\n".join(
            f"[{r['arquivo']}, p.{r['pagina']}-{r['pagina_fim']}] {r['texto']}"
            for r in trechos
        )
        fontes = [
            {"arquivo": r["arquivo"], "pagina": r["pagina"], "pagina_fim": r["pagina_fim"]}
            for r in trechos
        ]

        messages = [
            SystemMessage(content=TUTOR_SYSTEM_PROMPT),
            HumanMessage(
                content=(
                    f"Disciplina: {course_name}\n"
                    f"Foco do estudo: {foco}\n\n"
                    "Trechos do material (use APENAS estes e cite a fonte de cada "
                    f"afirmação):\n{contexto}\n\n"
                    "Gere o resumo seguindo exatamente as regras e a estrutura do sistema."
                )
            ),
        ]

        response = self._obter_llm().invoke(messages)
        texto = (response.content or "").strip()

        if not texto and tema and tema.strip():
            print(f" [Tutor] Resposta vazia do LLM para o tema '{tema.strip()}'; tentando mais uma vez...")
            response = self._obter_llm().invoke(messages)
            texto = (response.content or "").strip()

        if texto and texto != MSG_RECUSA:
            faltantes = frases_sem_citacao(texto)
            if faltantes:
                print(f" [Tutor] {len(faltantes)} frase(s) sem citação inline; reescrevendo uma vez...")
                reescrito = (self._reescrever_com_citacao(texto, contexto) or "").strip()
                if reescrito and len(frases_sem_citacao(reescrito)) <= len(faltantes):
                    texto = reescrito
                restantes = frases_sem_citacao(texto)
                if restantes:
                    print(f" [Tutor] AVISO: {len(restantes)} frase(s) seguem sem citação após a reescrita.")

        if not texto:
            texto = MSG_SEM_RESUMO

        return CourseSummary(
            course_id=course_id,
            course_name=course_name,
            topic_title=topic_title,
            key_points=[],
            summary_text=texto,
            sources_used=fontes,
        )

    def _reescrever_com_citacao(self, resumo: str, contexto: str) -> str:
        messages = [
            SystemMessage(content=TUTOR_SYSTEM_PROMPT),
            HumanMessage(
                content=(
                    "Reescreva o RESUMO abaixo mantendo EXATAMENTE o mesmo conteúdo — "
                    "sem acrescentar, remover ou alterar nenhuma informação. A única "
                    "mudança permitida é garantir que CADA frase termine com a citação "
                    "[arquivo, p.X-Y] da fonte correspondente, usando apenas as fontes "
                    f"que aparecem nos TRECHOS.\n\nTRECHOS:\n{contexto}\n\nRESUMO:\n{resumo}"
                )
            ),
        ]
        return str(self._obter_llm().invoke(messages).content or "")

    # --------------------------------------------------------------------------
    # 4. PLANEJAMENTO DE ESTUDO POR TEMPO E PRIORIDADE (Notas + Provas + Tarefas)
    # --------------------------------------------------------------------------
    def _carregar_desempenho(
        self, course_id: int, state_performance: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """Lê notas das avaliações passadas (assignments.json) + notas do Agente Gerador."""
        state_performance = state_performance or {}
        perf_file = self.processed_dir / "student_performance.json"
        file_perf: Dict[str, Any] = {}
        if perf_file.exists():
            with open(perf_file, "r", encoding="utf-8") as f:
                file_perf = json.load(f)

        dados_curso = (
            state_performance.get(str(course_id))
            or file_perf.get(str(course_id))
            or {}
        )

        canvas_scores: List[float] = []
        for a in self._ler_tarefas(course_id) or []:
            score = a.get("score")
            possible = a.get("points_possible")
            if score is not None and possible and float(possible) > 0:
                canvas_scores.append((float(score) / float(possible)) * 10.0)

        canvas_avg = (
            round(sum(canvas_scores) / len(canvas_scores), 2)
            if canvas_scores
            else dados_curso.get("canvas_avg")
        )
        generator_avg = dados_curso.get("generator_quiz_avg")
        weak_topics = list(dados_curso.get("weak_topics", []))

        return {
            "canvas_avg": canvas_avg,
            "generator_quiz_avg": generator_avg,
            "weak_topics": weak_topics,
        }

    def _ler_avisos(self, course_id: int) -> Optional[List[Dict[str, Any]]]:
        """Avisos do curso de onde o Agente Canvas grava: raw/<curso>/avisos.json.

        announcements.json (nome antigo, que nada mais grava) só vale se avisos.json não existir.
        """
        pasta = self.raw_dir / str(course_id)
        for nome in ("avisos.json", "announcements.json"):
            arquivo = pasta / nome
            if arquivo.exists():
                with open(arquivo, "r", encoding="utf-8") as f:
                    return json.load(f)
        return None

    def _detectar_prova_proxima(self, course_id: int, now: datetime) -> Optional[int]:
        """Verifica nos avisos do curso se há menção a prova futura e retorna dias restantes."""
        announcements = self._ler_avisos(course_id)
        if not announcements:
            return None

        menor_prazo: Optional[int] = None
        for ann in announcements:
            texto = _remover_html(f"{ann.get('title', '')} {ann.get('message', '')}")
            if not self._REGEX_PROVA.search(texto):
                continue

            for dia_s, mes_s, ano_s in self._REGEX_DATA_BR.findall(texto):
                try:
                    ano = int(ano_s) if ano_s else now.year
                    if ano < 100:
                        ano += 2000
                    data_prova = datetime(ano, int(mes_s), int(dia_s), tzinfo=timezone.utc)
                    dias = (data_prova - now).days
                    if 0 <= dias <= 21:
                        if menor_prazo is None or dias < menor_prazo:
                            menor_prazo = dias
                except ValueError:
                    continue

        return menor_prazo

    def _calcular_score_disciplina(
        self,
        tarefas_curso: List[TaskPriorityItem],
        perf: Dict[str, Any],
        dias_prova: Optional[int],
    ) -> tuple[float, List[str]]:
        """Calcula score (0 a 100) combinando Urgência, Déficit de Notas e Volume."""
        motivos: List[str] = []

        # 1. Urgência (0 a 100) - peso 0.45
        prazos_tarefas = [t.days_remaining for t in tarefas_curso if t.days_remaining is not None]
        menor_tarefa = min(prazos_tarefas) if prazos_tarefas else None

        urgencia_tarefa = 15.0
        if menor_tarefa is not None:
            if menor_tarefa <= 2:
                urgencia_tarefa = 95.0
                motivos.append(f"tarefa vence em {menor_tarefa} dia(s)")
            elif menor_tarefa <= 7:
                urgencia_tarefa = 70.0
                motivos.append(f"tarefa vence em {menor_tarefa} dia(s)")
            else:
                urgencia_tarefa = 35.0

        urgencia_prova = 0.0
        if dias_prova is not None:
            if dias_prova <= 3:
                urgencia_prova = 100.0
            elif dias_prova <= 7:
                urgencia_prova = 85.0
            else:
                urgencia_prova = 60.0
            motivos.append(f"prova prevista em {dias_prova} dia(s)")

        urgencia = max(urgencia_tarefa, urgencia_prova)

        # 2. Déficit de Desempenho (0 a 100) - peso 0.40 (Canvas + Agente Gerador)
        notas_validas = [
            float(n)
            for n in (perf.get("canvas_avg"), perf.get("generator_quiz_avg"))
            if n is not None
        ]
        if notas_validas:
            media_geral = sum(notas_validas) / len(notas_validas)
            deficit = max(0.0, min(100.0, (7.5 - media_geral) * 20.0))
            if media_geral < 7.0:
                motivos.append(f"média atual {media_geral:.1f} (abaixo da meta 7.0)")
        else:
            deficit = 25.0

        # 3. Volume de pendências (0 a 100) - peso 0.15
        volume = min(100.0, len(tarefas_curso) * 25.0)

        score = round((0.45 * urgencia) + (0.40 * deficit) + (0.15 * volume), 1)
        if not motivos:
            motivos.append("revisão preventiva contínua")

        return score, motivos

    def generate_study_plan(
        self,
        courses: List[CanvasCourse],
        available_minutes: int = 120,
        student_performance: Optional[Dict[str, Any]] = None,
    ) -> DailyStudyPlan:
        """Distribui o tempo disponível do aluno nas disciplinas mais prioritárias."""
        available_minutes = max(30, available_minutes)
        now = datetime.now(timezone.utc)
        todas_tarefas = self.generate_schedule(courses)

        candidatos: List[Dict[str, Any]] = []
        for course in courses:
            tarefas_c = [t for t in todas_tarefas if t.course_id == course.id]
            perf = self._carregar_desempenho(course.id, student_performance)
            dias_prova = self._detectar_prova_proxima(course.id, now)
            score, motivos = self._calcular_score_disciplina(tarefas_c, perf, dias_prova)
            candidatos.append({
                "course": course,
                "tarefas": tarefas_c,
                "perf": perf,
                "score": score,
                "motivo": "; ".join(motivos).capitalize(),
            })

        candidatos.sort(key=lambda x: x["score"], reverse=True)
        max_blocos = 1 if available_minutes <= 45 else (2 if available_minutes <= 120 else 3)
        selecionados = [c for c in candidatos if c["score"] > 0][:max_blocos]

        if not selecionados:
            return DailyStudyPlan(
                total_available_minutes=available_minutes,
                blocks=[],
                general_advice="Nenhuma disciplina ativa encontrada para planejar.",
            )

        soma_scores = sum(c["score"] for c in selecionados) or 1.0
        minutos_restantes = available_minutes
        blocks: List[StudyBlock] = []

        for idx, item in enumerate(selecionados):
            if idx == len(selecionados) - 1:
                mins = minutos_restantes
            else:
                mins = max(20, round((item["score"] / soma_scores) * available_minutes / 5) * 5)
                mins = min(mins, minutos_restantes - 20 * (len(selecionados) - idx - 1))
                minutos_restantes -= mins

            course: CanvasCourse = item["course"]
            weak_topics: List[str] = item["perf"]["weak_topics"]
            tarefas_c: List[TaskPriorityItem] = item["tarefas"]

            consultas = list(weak_topics[:2]) + [self._consulta_da_tarefa(t) for t in tarefas_c[:2]]
            if not consultas:
                consultas = [_limpar_nome_curso(course.name) or course.name]

            trechos = self._recuperar_trechos(course.id, consultas)
            fontes = [
                {"arquivo": r["arquivo"], "pagina": r["pagina"], "pagina_fim": r["pagina_fim"]}
                for r in trechos
            ]

            if trechos:
                contexto = "\n\n".join(
                    f"[{r['arquivo']}, p.{r['pagina']}-{r['pagina_fim']}] {r['texto']}"
                    for r in trechos
                )
                messages = [
                    SystemMessage(content=TUTOR_STUDY_PLAN_PROMPT),
                    HumanMessage(
                        content=(
                            f"Disciplina: {course.name}\n"
                            f"Tempo alocado: {mins} minutos\n"
                            f"Motivo da prioridade: {item['motivo']}\n"
                            f"Tópicos com dificuldade (Agente Gerador): {', '.join(weak_topics) or 'Nenhum registrado'}\n"
                            f"Próximas entregas: {', '.join(t.title for t in tarefas_c[:2]) or 'Nenhuma'}\n\n"
                            f"Trechos dos slides:\n{contexto}\n\n"
                            f"Monte um roteiro objetivo de {mins} minutos."
                        )
                    ),
                ]
                study_action = str(self._obter_llm().invoke(messages).content or "").strip()
            else:
                topics_str = ", ".join(weak_topics or [t.title for t in tarefas_c[:2]]) or course.name
                study_action = (
                    f"Dedicar {mins} min revisando os tópicos: {topics_str} "
                    "(indexe os slides da matéria para recomendações com página exata)."
                )

            topics = weak_topics[:3] or [t.title for t in tarefas_c[:2]] or [_limpar_nome_curso(course.name)]
            blocks.append(
                StudyBlock(
                    course_id=course.id,
                    course_name=course.name,
                    allocated_minutes=mins,
                    priority_score=item["score"],
                    reason=item["motivo"],
                    topics_to_focus=topics,
                    study_action=study_action,
                    sources_used=fontes,
                )
            )

        return DailyStudyPlan(
            total_available_minutes=available_minutes,
            blocks=blocks,
            general_advice=(
                f"Plano otimizado para {available_minutes} min focado nas {len(blocks)} "
                "disciplina(s) de maior risco e urgência."
            ),
        )