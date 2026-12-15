"""Ações da interface Streamlit do Glaux.

`executar_acao()` monta o GlauxState e roda os agentes na ordem definida pela
ação, medindo o tempo de cada etapa e devolvendo um dicionário com o resultado
de cada agente, a ordem em que rodaram e os tempos.
"""

import os
import time
from collections import defaultdict
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from dotenv import load_dotenv

from src.agente_canvas.catalogo import ler_json, para_datetime
from src.agente_canvas.service import (
    CanvasAuthError,
    CanvasConfigError,
    CanvasService,
    CanvasUnavailableError,
)
from src.agente_gerador.service import avaliar_respostas_e_registrar
from src.state import CanvasCourse, GlauxState

# Valores de ação aceitos (iguais ao Literal de state.action do orquestrador).
ACOES = (
    "SINCRONIZAR_CANVAS",
    "GERAR_CRONOGRAMA",
    "GERAR_RESUMO",
    "GERAR_QUESTOES",
    "PLANEJAR_ESTUDO",
    "FLUXO_COMPLETO",
)

# Mensagens amigáveis (sem stack trace) para os erros mais comuns.
MSG_ERRO_GROQ = (
    "O serviço de IA (Groq) está indisponível no momento. "
    "Verifique a GROQ_API_KEY no .env ou tente de novo em alguns minutos."
)
MSG_ERRO_CANVAS_OFF = (
    "O Canvas está indisponível no momento (rede ou servidor fora do ar). "
    "Tente sincronizar de novo mais tarde."
)
MSG_DICA_SSL = (
    " O Python não confiou no certificado HTTPS desta rede (comum em redes de"
    " universidade). Rode `pip install pip-system-certs` e reinicie o app."
)
MAX_CAUSA = 160
MSG_ERRO_SEM_INDICE = (
    "Esta disciplina ainda não foi indexada no RAG. "
    "Sincronize o Canvas para baixar e indexar o material primeiro."
)
MSG_ERRO_GENERICO = "Não foi possível concluir a ação: {detalhe}"


def causa_canvas(e: BaseException) -> str:
    """Erro original por trás de um CanvasUnavailableError, em uma linha curta.

    Ex.: "SSLError: certificate verify failed". Usa a exceção encadeada
    (raise ... from e) e não inclui cabeçalhos da requisição, logo nem o token.
    """
    original = e.__cause__ or e
    texto = " ".join(str(original).split())
    causa = f"{type(original).__name__}: {texto}" if texto else type(original).__name__
    return causa if len(causa) <= MAX_CAUSA else causa[: MAX_CAUSA - 1] + "…"


def mensagem_canvas_off(e: BaseException) -> str:
    """MSG_ERRO_CANVAS_OFF com a causa técnica e, se for certificado, a solução."""
    causa = causa_canvas(e)
    msg = f"{MSG_ERRO_CANVAS_OFF} Causa: {causa}."
    tipos = {type(c).__name__ for c in (e, e.__cause__) if c is not None}
    if "SSLError" in tipos or "CERTIFICATE_VERIFY_FAILED" in causa.upper():
        msg += MSG_DICA_SSL
    return msg


# --------------------------------------------------------------------------
# Planejamento: qual agente roda em cada ação
# --------------------------------------------------------------------------
def planejar(
    action: str,
    *,
    forcar: bool = False,
    tem_pdfs: bool = False,
    tem_dados: bool = False,
    com_questoes: bool = False,
) -> List[str]:
    """Lista ordenada de agentes ("canvas", "tutor", "gerador") para a ação."""
    if action == "SINCRONIZAR_CANVAS":
        return ["canvas"]
    if action == "GERAR_CRONOGRAMA":
        return ["canvas", "tutor"] if forcar or not tem_dados else ["tutor"]
    if action == "GERAR_RESUMO":
        return ["canvas", "tutor"] if forcar or not tem_pdfs else ["tutor"]
    if action == "GERAR_QUESTOES":
        return ["canvas", "gerador"] if forcar or not tem_pdfs else ["gerador"]
    if action == "PLANEJAR_ESTUDO":
        return ["canvas", "tutor"] if forcar or not tem_dados else ["tutor"]
    if action == "FLUXO_COMPLETO":
        passos = ["canvas", "tutor"]
        if com_questoes:
            passos.append("gerador")
        return passos
    raise ValueError(f"Ação desconhecida: {action!r}. Use uma de {list(ACOES)}.")


# --------------------------------------------------------------------------
# Agentes reais (cada um recebe o state e devolve {"updates", "resultado"})
# --------------------------------------------------------------------------
def _agente_canvas(state: GlauxState) -> Dict[str, Any]:
    """Sincroniza o(s) curso(s) e indexa o que mudou; devolve o resumo por curso."""
    from src.rag.indexacao import curso_indexado, indexar_curso

    service = CanvasService(api_key=state.canvas_api_key)
    courses = service.get_user_courses()
    if state.curso_alvo:
        courses = [c for c in courses if c.id == state.curso_alvo]

    resumos: List[Dict[str, Any]] = []
    baixados: List[str] = []
    for course in courses:
        r = service.sincronizar_curso(course.id, completo=state.force_sync)
        resumos.append(_resumo_para_interface(course, r))
        baixados.extend(r.get("baixados", []))
        if r.get("mudou") or not curso_indexado(course.id):
            try:
                indexar_curso(course.id)
            except Exception as e:
                print(f" [Interface] Falha ao indexar o curso {course.id}: {e}")

    updates = {
        "user_id": service.user_id or state.user_id,
        "courses": [c.model_dump() for c in courses],
        "downloaded_files": baixados,
    }
    return {"updates": updates, "resultado": {"resumos": resumos}}


def _resumo_para_interface(course: CanvasCourse, r: Dict[str, Any]) -> Dict[str, Any]:
    """Converte o resumo de sincronizar_curso em números prontos para a tela."""
    return {
        "course_id": course.id,
        "curso": course.name,
        "novos": len(r.get("novos", [])),
        "atualizados": len(r.get("atualizados", [])),
        "recuperados": len(r.get("recuperados", [])),
        "migrados": len(r.get("migrados", [])),
        "registrados": len(r.get("registrados", [])),
        "pulados": len(r.get("pulados", [])),
        "falhas": len(r.get("falhas", [])),
        "pendentes_llm": len(r.get("pendentes_llm", [])),
        "categorias": r.get("categorias", {}),
        "requisicoes": r.get("requisicoes", 0),
        "parou_em": r.get("parou_em"),
    }


def _agente_tutor(state: GlauxState) -> Dict[str, Any]:
    """Gera cronograma, resumos e/ou plano de estudo cronometrado com o TutorService."""
    from src.agente_tutor.service import TutorService

    service = TutorService()
    courses = [CanvasCourse(**c) if isinstance(c, dict) else c for c in state.courses]
    if state.curso_alvo:
        courses = [c for c in courses if c.id == state.curso_alvo]

    schedule = service.generate_schedule(courses)
    tarefas_por_curso: Dict[int, list] = defaultdict(list)
    for tarefa in schedule:
        tarefas_por_curso[tarefa.course_id].append(tarefa)

    summaries: List[Dict[str, Any]] = []
    if state.action not in ("GERAR_CRONOGRAMA", "PLANEJAR_ESTUDO"):
        for course in courses:
            resumo = service.generate_summary_for_course(
                course.id,
                course.name,
                tarefas=tarefas_por_curso.get(course.id, []),
                tema=state.tema,
            )
            summaries.append(resumo.model_dump())

    study_plan: Optional[Dict[str, Any]] = None
    if state.action in ("PLANEJAR_ESTUDO", "FLUXO_COMPLETO"):
        plan = service.generate_study_plan(
            courses=courses,
            available_minutes=getattr(state, "available_minutes", 120) or 120,
            student_performance=getattr(state, "student_performance", {}) or {},
        )
        study_plan = plan.model_dump()

    assignments_dump = [s.model_dump() for s in schedule]
    updates = {
        "assignments": assignments_dump,
        "summaries": summaries,
        "study_plan": study_plan,
    }
    return {
        "updates": updates,
        "resultado": {
            "summaries": summaries,
            "assignments": assignments_dump,
            "study_plan": study_plan,
        },
    }


def _agente_gerador(state: GlauxState) -> Dict[str, Any]:
    """Gera as questões pelo gerador_questoes_node (já devolve status amigável)."""
    from src.agente_gerador.node import gerador_questoes_node

    updates = gerador_questoes_node(state)
    return {
        "updates": updates,
        "resultado": {
            "questoes": updates.get("generated_questions", []),
            "status": updates.get("generation_status"),
            "mensagem": updates.get("generation_message"),
            "sugestoes": updates.get("generation_suggestions") or [],
        },
    }


AGENTES_PADRAO: Dict[str, Callable[[GlauxState], Dict[str, Any]]] = {
    "canvas": _agente_canvas,
    "tutor": _agente_tutor,
    "gerador": _agente_gerador,
}


# --------------------------------------------------------------------------
# Ponto de entrada da interface
# --------------------------------------------------------------------------
def executar_acao(
    action: str,
    course_id: Optional[int],
    tema: Optional[str] = None,
    quantidade: Optional[int] = None,
    forcar: bool = False,
    dificuldade: Optional[str] = None,
    foco: Optional[List[str]] = None,
    *,
    course_name: Optional[str] = None,
    available_minutes: int = 120,
    raw_dir: str = "data/raw",
    agentes: Optional[Dict[str, Callable[[GlauxState], Dict[str, Any]]]] = None,
) -> Dict[str, Any]:
    """Executa a ação montando o estado e rodando os agentes na ordem do plano."""
    if action not in ACOES:
        raise ValueError(f"Ação desconhecida: {action!r}. Use uma de {list(ACOES)}.")
    agentes = agentes or AGENTES_PADRAO
    load_dotenv()

    state = GlauxState(
        user_id="estudante_glaux",
        canvas_api_key=os.getenv("CANVAS_API_KEY"),
        action=action,  # type: ignore[arg-type]
        tema=tema,
        curso_alvo=course_id,
        force_sync=forcar,
        quantidade_questoes=quantidade,
        dificuldade=dificuldade,
        foco_assuntos=list(foco or []),
        available_minutes=available_minutes,
    )

    plano = planejar(
        action,
        forcar=forcar,
        tem_pdfs=_tem_pdfs(course_id, raw_dir),
        tem_dados=_tem_dados(course_id, raw_dir),
        com_questoes=quantidade is not None,
    )

    # Quando o Canvas não roda, monta state.courses a partir do curso selecionado
    # ou de todas as disciplinas locais em data/raw (quando course_id is None).
    if "canvas" not in plano:
        if course_id is not None:
            state.courses = [
                CanvasCourse(id=course_id, name=course_name or f"Disciplina (ID {course_id})")
            ]
        else:
            from src.agente_tutor.node import COURSE_MAP_LOCAL

            state.courses = [
                CanvasCourse(id=cid, name=COURSE_MAP_LOCAL.get(cid, f"Disciplina (ID {cid})"))
                for cid in cursos_locais(raw_dir)
            ]

    resultados: Dict[str, Any] = {}
    tempos: Dict[str, float] = {}
    ordem: List[str] = []
    erro: Optional[str] = None

    inicio_total = time.perf_counter()
    try:
        for nome in plano:
            t0 = time.perf_counter()
            saida = agentes[nome](state)
            tempos[nome] = time.perf_counter() - t0
            ordem.append(nome)
            _aplicar_updates(state, saida.get("updates", {}))
            resultados[nome] = saida.get("resultado")
    except CanvasConfigError as e:
        erro = str(e)
    except CanvasAuthError as e:
        erro = str(e)
    except CanvasUnavailableError as e:
        erro = mensagem_canvas_off(e)
    except Exception as e:
        if _eh_erro_groq(e):
            erro = MSG_ERRO_GROQ
        else:
            erro = MSG_ERRO_GENERICO.format(detalhe=e)

    return {
        "action": action,
        "agentes": ordem,
        "tempos": tempos,
        "tempo_total": time.perf_counter() - inicio_total,
        "tempo_sincronizacao": tempos.get("canvas"),
        "resultados": resultados,
        "erro": erro,
    }


def _aplicar_updates(state: GlauxState, updates: Dict[str, Any]) -> None:
    """Aplica os campos devolvidos por um agente ao estado (como o LangGraph faria)."""
    for chave, valor in updates.items():
        if hasattr(state, chave):
            setattr(state, chave, valor)


def _tem_pdfs(course_id: Optional[int], raw_dir: str) -> bool:
    """True se há ao menos um PDF em data/raw/<course_id>/ (ou em qualquer curso local)."""
    if course_id is None:
        return any(_tem_pdfs(cid, raw_dir) for cid in cursos_locais(raw_dir))
    pasta = Path(raw_dir) / str(course_id)
    return pasta.is_dir() and any(pasta.rglob("*.pdf"))


def _tem_dados(course_id: Optional[int], raw_dir: str) -> bool:
    """True se há PDFs ou assignments.json em data/raw/<course_id>/ (ou localmente)."""
    if course_id is None:
        return any(_tem_dados(cid, raw_dir) for cid in cursos_locais(raw_dir))
    pasta = Path(raw_dir) / str(course_id)
    return _tem_pdfs(course_id, raw_dir) or (pasta / "assignments.json").exists()


def _eh_erro_groq(e: Exception) -> bool:
    """True se a exceção veio do SDK da Groq."""
    try:
        import groq
    except Exception:
        return False
    return isinstance(e, groq.GroqError)


# --------------------------------------------------------------------------
# Correção das respostas do aluno
# --------------------------------------------------------------------------
# A correção não é um nó do grafo: acontece depois que o aluno responde, fora
# da esteira em lote (Canvas -> RAG -> Tutor/Gerador). A interface chama esta
# função a cada resposta enviada.
ROTULOS_CLASSIFICACAO = {
    "correta": "Correta",
    "parcialmente_correta": "Parcialmente correta",
    "parcialmente_incorreta": "Parcialmente incorreta",
    "incorreta": "Incorreta",
}
MSG_QUESTAO_INVALIDA = "Não foi possível corrigir: a questão está incompleta."
MSG_LETRA_INVALIDA = "Escolha uma das alternativas (A a D) antes de corrigir."
MSG_SEM_COTA_CORRETOR = (
    "A cota diária do Groq para corrigir dissertativas acabou (nos dois modelos). "
    "Compare sua resposta com a fonte da questão ou tente de novo amanhã."
)


def corrigir_resposta(questao: Dict[str, Any], resposta: str, **opcoes) -> Dict[str, Any]:
    """Corrige a resposta a uma questão gerada (dict, como em generated_questions).

    Devolve {"erro": None, "correcao": dict de ResultadoCorrecao} ou
    {"erro": mensagem, "correcao": None}. Falha do juiz não é erro aqui:
    corrigir() já devolve status "erro" com a resposta esperada para o aluno se
    autoavaliar. opcoes vai para corrigir() (ex.: chamar_llm nos testes).
    """
    from pydantic import TypeAdapter, ValidationError

    from src.agente_gerador.correcao import corrigir
    from src.agente_gerador.models import Questao

    from src.agente_gerador.correcao import escolher_juiz
    from src.agente_gerador.models import QuestaoDissertativa

    try:
        modelo = TypeAdapter(Questao).validate_python(questao)
    except ValidationError:
        return {"erro": MSG_QUESTAO_INVALIDA, "correcao": None}
    sem_juiz = "chamar_llm" not in opcoes and escolher_juiz() is None
    if isinstance(modelo, QuestaoDissertativa) and sem_juiz:
        return {"erro": MSG_SEM_COTA_CORRETOR, "correcao": None}
    try:
        resultado = corrigir(modelo, resposta, **opcoes)
    except ValueError:  # letra fora de A a D na múltipla escolha
        return {"erro": MSG_LETRA_INVALIDA, "correcao": None}
    except Exception as e:  # noqa: BLE001 - a interface só mostra mensagem amigável
        if _eh_erro_groq(e):
            return {"erro": MSG_ERRO_GROQ, "correcao": None}
        return {"erro": MSG_ERRO_GENERICO.format(detalhe=e), "correcao": None}
    return {"erro": None, "correcao": resultado.model_dump()}


# --------------------------------------------------------------------------
# Leitura dos dados locais (sem rede): usados pela barra lateral e pelas abas
# --------------------------------------------------------------------------
def autenticar(api_key: Optional[str] = None, api_url: Optional[str] = None) -> str:
    """Valida o token e devolve o nome do usuário autenticado no Canvas."""
    load_dotenv()
    service = CanvasService(api_key=api_key, api_url=api_url)
    usuario = service.validar_token()
    return getattr(usuario, "name", "usuário")


def listar_cursos_canvas() -> List[Dict[str, Any]]:
    """Cursos ativos do usuário no Canvas: lista de {"id", "name"}."""
    load_dotenv()
    service = CanvasService()
    return [{"id": c.id, "name": c.name} for c in service.get_user_courses()]


def cursos_locais(raw_dir: str = "data/raw") -> List[int]:
    """Ids dos cursos que já têm pasta em data/raw/."""
    pasta = Path(raw_dir)
    if not pasta.exists():
        return []
    return sorted(
        int(f.name) for f in pasta.iterdir() if f.is_dir() and f.name.isdigit()
    )


def carregar_materiais(course_id: int, raw_dir: str = "data/raw") -> Dict[str, List[Dict[str, Any]]]:
    """Arquivos do _arquivos.json agrupados por categoria."""
    catalogo = ler_json(Path(raw_dir) / str(course_id) / "_arquivos.json", {})
    grupos: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for entrada in catalogo.values():
        origem = str(entrada.get("origem") or "")
        grupos[entrada.get("categoria", "outros")].append({
            "nome": entrada.get("nome"),
            "paginas": entrada.get("paginas"),
            "origem": origem,
            "classificado_por": "LLM" if origem.startswith("llm") else "regra",
        })
    for arquivos in grupos.values():
        arquivos.sort(key=lambda a: (a["nome"] or "").lower())
    return dict(sorted(grupos.items()))


def carregar_prazos(
    course_id: int, raw_dir: str = "data/raw", janela_dias: int = 7
) -> List[Dict[str, Any]]:
    """Tarefas do assignments.json ordenadas por data (sem data no fim)."""
    from datetime import datetime, timezone

    dados = ler_json(Path(raw_dir) / str(course_id) / "assignments.json", [])
    agora = datetime.now(timezone.utc)
    prazos: List[Dict[str, Any]] = []
    for tarefa in dados:
        due = para_datetime(tarefa.get("due_at"))
        dias = (due - agora).days if due else None
        prazos.append({
            "nome": tarefa.get("name") or tarefa.get("title") or "Tarefa sem título",
            "due_at": tarefa.get("due_at"),
            "submitted": bool(tarefa.get("submitted", False)),
            "days_remaining": dias,
            "proximo": dias is not None and 0 <= dias <= janela_dias,
        })
    prazos.sort(key=lambda p: (p["due_at"] is None, p["due_at"] or ""))
    return prazos


MSG_SEM_TEMAS_FRACOS = (
    "Ainda não há temas fracos neste curso: salve o desempenho de algum simulado "
    "para o Tutor primeiro (temas com média abaixo de 8 entram na revisão)."
)


def dividir_quantidade(quantidade: int, partes: int) -> List[int]:
    """Divide as questões entre os temas, as sobras nos primeiros: 5 em 3 = [2, 2, 1]."""
    base, sobra = divmod(quantidade, partes)
    return [base + (1 if i < sobra else 0) for i in range(partes)]


def gerar_simulado_revisao(
    curso_id: int,
    quantidade: int,
    dificuldade: Optional[str] = None,
    *,
    course_name: Optional[str] = None,
    processed_dir: str = "data/processed",
    executar: Optional[Callable[..., Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Simulado com os até 3 temas fracos de pior média, uma geração por tema.

    A quantidade é dividida entre os temas (quantidade menor que o número de temas
    usa só os primeiros). Os assuntos errados de cada tema vão como foco. As
    questões dos temas que deram certo são juntas e renumeradas; os temas que
    falharam vêm em "falhas", com a mensagem do gerador.

    Devolve {"temas": [...], "questoes": [...], "falhas": [{"tema", "mensagem"}],
    "erro": mensagem ou None}.
    """
    from src.performance_store import temas_para_revisao

    executar = executar or executar_acao
    temas = temas_para_revisao(curso_id, processed_dir)
    if not temas:
        return {"temas": [], "questoes": [], "falhas": [], "erro": MSG_SEM_TEMAS_FRACOS}
    temas = temas[:quantidade]
    from src import cota_groq
    from src.agente_gerador.service import CUSTO_GERACAO_ESTIMADO, MENSAGEM_SEM_COTA, MODELO

    # Confere a cota das gerações todas antes da 1ª, para não gastar metade e parar.
    if not cota_groq.tem_saldo(MODELO, CUSTO_GERACAO_ESTIMADO * len(temas)):
        return {"temas": [t["tema"] for t in temas], "questoes": [], "falhas": [],
                "erro": MENSAGEM_SEM_COTA}
    questoes: List[Dict[str, Any]] = []
    falhas: List[Dict[str, Any]] = []
    for tema, parte in zip(temas, dividir_quantidade(quantidade, len(temas))):
        res = executar(
            "GERAR_QUESTOES", curso_id, tema=tema["tema"], quantidade=parte,
            dificuldade=dificuldade, foco=tema["assuntos_errados"], course_name=course_name,
        )
        gerador = (res.get("resultados") or {}).get("gerador") or {}
        if res.get("erro") or gerador.get("status") != "ok":
            falhas.append({"tema": tema["tema"],
                           "mensagem": res.get("erro") or gerador.get("mensagem")})
            continue
        questoes += gerador.get("questoes", [])
    for numero, questao in enumerate(questoes, start=1):
        questao["id"] = f"q{numero}"
    return {"temas": [t["tema"] for t in temas], "questoes": questoes, "falhas": falhas,
            "erro": None}


def saldo_cota_groq() -> Dict[str, Dict[str, int]]:
    """Gasto e saldo de hoje (estimativa local) do gerador e dos juízes, para a interface."""
    from src import cota_groq
    from src.agente_gerador.correcao import MODELO_JUIZ, MODELO_RESERVA
    from src.agente_gerador.service import MODELO

    return {
        modelo: {
            "gasto": cota_groq.gasto_hoje(modelo),
            "saldo": cota_groq.saldo(modelo),
            "limite": cota_groq.limite_diario(modelo),
        }
        for modelo in dict.fromkeys((MODELO, MODELO_JUIZ, MODELO_RESERVA))
    }


def corrigir_simulado(
    curso_id: int, questoes: list[dict], respostas: dict[str, Any]
) -> dict:
    """Corrige o simulado respondido no Streamlit e atualiza student_performance.json."""
    return avaliar_respostas_e_registrar(
        course_id=curso_id,
        questoes=questoes,
        respostas_aluno=respostas,
    )

def respostas_para_o_tutor(
    curso_id: int,
    questoes: list[dict],
    correcoes: Dict[str, Dict[str, Any]],
    respostas_dadas: Any,
) -> dict[str, Any]:
    """Converte as correções da aba Questões no formato de corrigir_simulado.

    correcoes usa a chave "{curso_id}_{i}" (i começa em 1) e respostas_dadas a
    chave "resp_{curso_id}_{i}", como no Streamlit (st.session_state serve).
    Múltipla escolha manda a letra marcada; dissertativa manda a nota de 0 a 1 e
    a classificação da correção. Questão sem correção, ou com erro na correção,
    fica de fora.
    """
    respostas: dict[str, Any] = {}
    for i, questao in enumerate(questoes, start=1):
        resultado = correcoes.get(f"{curso_id}_{i}")
        if not resultado or resultado.get("erro"):
            continue
        correcao = resultado["correcao"]
        if correcao.get("status") != "ok" or correcao.get("classificacao") is None:
            continue
        qid = str(questao.get("id") or f"q{i}")
        if questao.get("tipo") == "multipla_escolha":
            respostas[qid] = str(respostas_dadas.get(f"resp_{curso_id}_{i}") or "")
        else:
            respostas[qid] = {
                "nota": correcao.get("nota"),
                "classificacao": correcao["classificacao"],
            }
    return respostas
