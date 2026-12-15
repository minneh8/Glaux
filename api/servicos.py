"""Ponte entre a API e os agentes: chama o código Python existente, sem reimplementar.

Os testes trocam esta classe por uma versão falsa (sem rede e sem LLM).
"""

import logging
import os
from typing import Any, Callable, Sequence

from dotenv import load_dotenv

from api import config, contas

logger = logging.getLogger("glaux.api")


class Servicos:
    def __init__(self) -> None:
        load_dotenv(config.RAIZ_REPO / ".env")

    # --- Canvas ---------------------------------------------------------------
    def canvas(self, token: str | None = None, uid: int | None = None):
        """Agente Canvas com o token do usuário e as pastas dele (PDFs e índice continuam compartilhados).

        Sem token, só usa o CANVAS_API_KEY do .env se PERMITIR_TOKEN_ENV=true (desenvolvimento).
        """
        from src.agente_canvas.service import CanvasAuthError, CanvasService

        if not token and not token_env_permitido():
            raise CanvasAuthError("Conecte o Canvas em Configurações → Conta para sincronizar.")
        return CanvasService(
            api_key=token or None,
            raw_dir=str(config.dir_raw()),
            state_dir=str(contas.state_usuario(uid) if uid else config.dir_dados() / "canvas_state"),
            pessoal_dir=str(contas.raw_pessoal(uid)) if uid else None,
        )

    def perfil_canvas(self, svc) -> dict:
        """{"id", "nome", "avatar"} do dono do token (GET /api/v1/users/self)."""
        usuario = svc.validar_token()
        return {"id": str(getattr(usuario, "id", "") or ""), "nome": getattr(usuario, "name", None),
                "avatar": getattr(usuario, "avatar_url", "") or ""}

    def cursos_canvas(self, svc) -> list:
        return svc.get_user_courses()

    def sincronizar_curso(self, svc, course_id: int) -> dict:
        """Sincroniza (Agente Canvas), indexa o que mudou (RAG) e grava professores/notas/avisos."""
        from src.agente_canvas.service import CanvasAuthError
        from src.rag.indexacao import curso_indexado, indexar_curso

        resumo = svc.sincronizar_curso(course_id)
        if resumo.get("mudou") or not curso_indexado(course_id):
            try:
                indexar_curso(course_id)
            except Exception as e:  # noqa: BLE001 - a indexação não derruba a sincronização
                logger.warning("Falha ao indexar o curso %s: %s", course_id, e)
        try:
            svc.salvar_extras_curso(course_id)
        except CanvasAuthError:
            raise
        except Exception as e:  # noqa: BLE001
            logger.warning("Falha ao salvar extras do curso %s: %s", course_id, e)
        return resumo

    def sincronizar_avisos(self, svc, course_id: int) -> bool:
        """Só os avisos dos professores (avisos.json): sem baixar PDFs nem reindexar."""
        return bool(svc.salvar_extras_curso(course_id, partes={"avisos"}).get("avisos"))

    def classificar_atividade_llm(self, atividade: dict, grupo: str | None):
        """(Classificacao | None, respondeu) para um assignment ambíguo (só nome, grupo e tipos)."""
        from src.agente_canvas.classificar_atividades import classificar_llm

        return classificar_llm(atividade, grupo)

    # --- Tutor ----------------------------------------------------------------
    def gerar_resumo(self, course_id: int, nome: str, tema: str, pessoal_dir=None, processed_dir=None,
                     temas: Sequence[str] = ()):
        """CourseSummary do Agente Tutor (RAG + LLM).

        `pessoal_dir`: tarefas do usuário; `processed_dir`: os simulados dele (sem ela, data/processed).
        """
        from src.agente_tutor.service import TutorService

        service = TutorService(raw_dir=str(config.dir_raw()),
                               processed_dir=str(processed_dir or config.dir_processed()),
                               pessoal_dir=str(pessoal_dir) if pessoal_dir else None)
        return service.generate_summary_for_course(course_id, nome, tema=tema, temas=list(temas))

    def estruturar_resumo(self, texto: str, fontes: list[dict]) -> str:
        """Resposta do LLM convertendo o texto do Tutor no JSON do resumo estruturado."""
        from langchain_core.messages import HumanMessage, SystemMessage

        from api.resumo_estruturado import PROMPT_ESTRUTURAR, mensagem_estruturar
        from src.agente_tutor.service import TutorService

        llm = TutorService(raw_dir=str(config.dir_raw()), processed_dir=str(config.dir_processed()))._obter_llm()
        resposta = llm.invoke([SystemMessage(content=PROMPT_ESTRUTURAR),
                               HumanMessage(content=mensagem_estruturar(texto, fontes))])
        return str(resposta.content or "")
    # --- Gerador --------------------------------------------------------------
    def gerar_questoes(self, tema: str, course_id: int, quantidade: int, tipos: Sequence[str],
                       dificuldade: str = "medio", foco: Sequence[str] = ()):
        """ResultadoGeracao do Agente Gerador (RAG + LLM). foco: assuntos a priorizar."""
        from src.agente_gerador.service import gerar_questoes

        return gerar_questoes(tema, course_id, quantidade, tipos, dificuldade=dificuldade,
                              foco=foco)

    def conferir_cota_geracoes(self, geracoes: int) -> None:
        """Erro 429 antes de começar se a cota de hoje não cobre todas as gerações."""
        from src import cota_groq
        from src.agente_gerador.service import CUSTO_GERACAO_ESTIMADO, MENSAGEM_SEM_COTA, MODELO

        if not cota_groq.tem_saldo(MODELO, CUSTO_GERACAO_ESTIMADO * geracoes):
            from api.erros import ErroAPI

            raise ErroAPI(429, "Cota diária do gerador esgotada.", MENSAGEM_SEM_COTA)

    def corretor_dissertativa(self) -> Callable[[dict, str], Any] | None:
        """corrigir() do Agente Gerador; None se o módulo não existir (aí vale a autoavaliação)."""
        try:
            from pydantic import TypeAdapter

            from src.agente_gerador.correcao import corrigir
            from src.agente_gerador.models import Questao
        except ImportError:
            return None
        adaptador = TypeAdapter(Questao)
        return lambda questao, resposta: corrigir(adaptador.validate_python(questao), resposta)

    def registrar_simulado(self, course_id: int, questoes: list[dict], respostas: dict[str, str],
                           processed_dir=None) -> dict:
        """Grava nota e tópicos errados em <processed_dir>/student_performance.json (usado pelo Tutor).

        A API passa a pasta do usuário; sem ela, data/processed (global).
        """
        from src.agente_gerador.service import avaliar_respostas_e_registrar

        return avaliar_respostas_e_registrar(
            course_id=course_id, questoes=questoes, respostas_aluno=respostas,
            processed_dir=str(processed_dir or config.dir_processed()),
        )


def token_env_permitido() -> bool:
    """CANVAS_API_KEY do .env como fallback: só em desenvolvimento, desligado por padrão."""
    return (os.getenv("PERMITIR_TOKEN_ENV") or "").strip().lower() in ("1", "true", "sim")
