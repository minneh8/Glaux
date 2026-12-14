# src/agente_canvas/classificar_atividades.py
"""Classifica os assignments do Canvas em tarefa, avaliação ou nota consolidada.

No Canvas, tudo o que tem nota é um assignment: entregas do aluno, provas feitas
em sala e também colunas como "MÉDIA FINAL", que o professor lança à mão. Sem
separar, a média final vira "tarefa que vence hoje" e entra no cálculo de
quanto falta para passar.

Categorias:
    tarefa            entrega real do aluno (upload, texto, quiz, ferramenta externa, fórum,
                      termo de ciência/confirmação).
    avaliacao         prova/avaliação em sala (sem entrega online + nome de prova).
    componente_nota   participação, presença, frequência, conceito e qualquer "Nota de …"
                      ("Nota de prova", "Nota da P1"): conta na média, mas não é entrega
                      nem prova (nunca vira prazo nem evento).
    nota_consolidada  média ou nota final publicada pelo professor; não é atividade.

Regras primeiro (classificar). Só quando elas não decidem (`ambigua=True`) o
chamador pode pedir a LLM (classificar_llm), com nome + grupo + tipos de
submissão. Nenhum dado do aluno (notas, envios) vai para a LLM.
"""

import hashlib
import json
import logging
import re
import unicodedata
from dataclasses import asdict, dataclass
from typing import Iterable, Literal, Optional

from pydantic import BaseModel, Field, ValidationError

logger = logging.getLogger(__name__)

CATEGORIAS = ("tarefa", "avaliacao", "componente_nota", "nota_consolidada")
Categoria = Literal["tarefa", "avaliacao", "componente_nota", "nota_consolidada"]

# Abaixo disso a classificação das regras é tratada como ambígua.
CONFIANCA_REGRAS = 0.6
CONFIANCA_MINIMA_LLM = 0.6
# Modelo do fallback: GROQ_MODEL_CLASSIFICADOR no .env; padrão, o do Tutor.
# (O llama-3.1-8b-instant não está disponível na conta da Groq do projeto.)
MODELO_PADRAO_LLM = "openai/gpt-oss-20b"
# O gpt-oss raciocina antes de responder: com pouco espaço o JSON sai cortado.
MAX_TOKENS_LLM = 1024

TIPOS_ONLINE = {
    "online_upload", "online_text_entry", "online_quiz", "external_tool",
    "discussion_topic", "online_url", "media_recording", "student_annotation",
}

_RE_CONSOLIDADA = re.compile(
    r"\b(medias?( (final|finais|parcial|parciais|geral|do semestre|semestral))?"
    r"|notas? (final|finais|do semestre|do bimestre|semestral)"
    r"|mf|nf|conceito final|resultado( final)?|situacao final)\b"
)
_RE_AVALIACAO = re.compile(
    r"\b(provas?|p ?[1-4]|avaliac(ao|oes)|exames?|av ?[1-4]|substitutiva|sub|recuperacao"
    r"|prova pratica|prova teorica|prova oral)\b"
)
_RE_TAREFA = re.compile(
    r"\b(listas?|trabalhos?|atividades?|tarefas?|exercicios?|relatorios?|projetos?|entregas?"
    r"|seminarios?|questionarios?|quiz|forum|apresentac(ao|oes)|resenha|artigo|portfolio)\b"
)
_RE_TERMO = re.compile(r"\b(termos? de ciencia|ciente|cientes|confirmac(ao|oes)|de acordo)\b")
# "Nota …" no começo, ou "nota de/da/do …", "nota prova", "nota P1" no meio ("Lista de notas fiscais" não).
_RE_NOTA = re.compile(r"^notas?\b|\bnotas? (d[aeo]s?|prova|p ?[1-4]|av ?[1-4])\b")
_RE_COMPONENTE = re.compile(r"\b(participac(ao|oes)|presencas?|frequencias?|conceito)\b")
_RE_GRUPO_CONSOLIDADA =re.compile(r"\b(medias?|notas? finais?|nota final|resultados?|conceito final)\b")
_RE_GRUPO_AVALIACAO = re.compile(r"\b(provas?|avaliac(ao|oes)|exames?)\b")
_RE_GRUPO_TAREFA = re.compile(r"\b(trabalhos?|atividades?|listas?|tarefas?|exercicios?|projetos?|entregas?)\b")


@dataclass
class Classificacao:
    categoria: str
    confianca: float
    motivo: str
    ambigua: bool = False

    def para_dict(self) -> dict:
        return asdict(self)


def normalizar(texto: Optional[str]) -> str:
    """Sem acento, minúsculas, pontuação vira espaço, espaços simples."""
    sem_acento = "".join(c for c in unicodedata.normalize("NFD", texto or "")
                         if unicodedata.category(c) != "Mn")
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9]+", " ", sem_acento.lower())).strip()


def _tipos(atividade: dict) -> set[str]:
    return {t for t in (atividade.get("submission_types") or []) if t}


def classificar(atividade: dict, grupo: Optional[str] = None) -> Classificacao:
    """Classifica um assignment só por regras.

    Args:
        atividade: item de atividades.json (nome, submission_types, points_possible,
            grading_type, omit_from_final_grade, due_at).
        grupo: nome do assignment group, se houver.
    """
    nome = normalizar(atividade.get("nome") or atividade.get("name"))
    g = normalizar(grupo)
    tipos = _tipos(atividade)
    online = sorted(tipos & TIPOS_ONLINE)
    sem_entrega = not online  # on_paper, none, not_graded ou vazio
    omitida = bool(atividade.get("omit_from_final_grade"))
    tem_prazo = bool(atividade.get("due_at"))
    descr_tipos = ", ".join(sorted(tipos)) or "sem tipo"

    nome_cons = _RE_CONSOLIDADA.search(nome)
    nome_aval = _RE_AVALIACAO.search(nome)
    nome_tarefa = _RE_TAREFA.search(nome)
    nome_termo = _RE_TERMO.search(nome)
    nome_comp = _RE_COMPONENTE.search(nome)
    grupo_cons = _RE_GRUPO_CONSOLIDADA.search(g) if g else None
    grupo_aval = _RE_GRUPO_AVALIACAO.search(g) if g else None
    grupo_tarefa = _RE_GRUPO_TAREFA.search(g) if g else None

    # 0. Termo de ciência / confirmação: o aluno precisa responder, mesmo que cite a média.
    if nome_termo:
        return Classificacao("tarefa", 0.9, f'nome com "{nome_termo.group(0)}" (confirmação do aluno)')

    # 0b. "Nota de prova", "Nota da P1", "Nota do seminário": é a nota lançada de algo,
    # conta na média e nunca é prazo nem evento. "Nota final"/"média" seguem consolidadas.
    # Vem antes das regras de avaliação e da LLM.
    nome_nota = _RE_NOTA.search(nome)
    if nome_nota:
        if nome_cons:
            return Classificacao("nota_consolidada", 0.95, f'nome com "{nome_cons.group(0)}"')
        return Classificacao("componente_nota", 0.95, f'nome com "{nome_nota.group(0)}" (nota lançada, não é entrega)')

    # 1. Média / nota final.
    if nome_cons and sem_entrega:
        return Classificacao("nota_consolidada", 0.95,
                             f'nome com "{nome_cons.group(0)}" e sem entrega online ({descr_tipos})')
    if grupo_cons and sem_entrega and not nome_aval and not nome_tarefa:
        return Classificacao("nota_consolidada", 0.85, f'grupo "{grupo}" e sem entrega online')

    # 1b. Participação, presença, frequência, conceito: conta na média, não é entrega.
    # Só no começo do nome ("D: Participação…", "Nota de participação…") ou sem entrega
    # online; assim "Exercício 01 (valendo frequência)" continua tarefa.
    if nome_comp and not nome_cons and not omitida and (
            sem_entrega or nome_comp.start() <= 2 or nome.startswith("nota ")):
        return Classificacao("componente_nota", 0.9 if sem_entrega else 0.85,
                             f'nome com "{nome_comp.group(0)}"' + ("" if sem_entrega else f' (tipos: {descr_tipos})'))
    if nome_cons:  # "média" com entrega online: estranho, deixa para a LLM
        return Classificacao("tarefa", 0.4, f'nome com "{nome_cons.group(0)}", mas com entrega online '
                             f'({", ".join(online)})', ambigua=True)
    if omitida and sem_entrega and not nome_aval:
        return Classificacao("nota_consolidada", 0.75,
                             "não conta na nota final (omit_from_final_grade) e não tem entrega online")

    # 2. Prova / avaliação.
    if (nome_aval or grupo_aval) and sem_entrega:
        sinal = f'nome com "{nome_aval.group(0)}"' if nome_aval else f'grupo "{grupo}"'
        return Classificacao("avaliacao", 0.95 if nome_aval else 0.85,
                             f"{sinal} e sem entrega online ({descr_tipos})")
    if nome_aval and online:
        # Ex.: "P1" aplicada como quiz online. Pode ser prova ou atividade comum.
        palpite = "avaliacao" if "online_quiz" in online and not nome_tarefa else "tarefa"
        return Classificacao(palpite, 0.5, f'nome com "{nome_aval.group(0)}", mas com entrega online '
                             f'({", ".join(online)})', ambigua=True)

    # 3. Entrega online.
    if online:
        conf = 0.95 if (grupo_tarefa or nome_tarefa) else 0.9
        return Classificacao("tarefa", conf, f'entrega online ({", ".join(online)})')

    # 4. Sem entrega online e sem nome de prova/média.
    if nome_tarefa or grupo_tarefa:
        sinal = f'nome com "{nome_tarefa.group(0)}"' if nome_tarefa else f'grupo "{grupo}"'
        return Classificacao("tarefa", 0.7, f"{sinal}, entregue fora do Canvas ({descr_tipos})")
    if grupo_aval:
        return Classificacao("avaliacao", 0.7, f'grupo "{grupo}"')
    palpite = "avaliacao" if tem_prazo else "nota_consolidada"
    return Classificacao(palpite, 0.35, f"sem entrega online ({descr_tipos}) e nome sem sinal claro",
                         ambigua=True)


# ---------------------------------------------------------------------------
# Fallback de LLM (só para os ambíguos)
# ---------------------------------------------------------------------------
class RespostaLLM(BaseModel):
    categoria: Categoria
    confianca: float = Field(ge=0.0, le=1.0)
    justificativa: str = Field(default="", max_length=300)


_OBJETO_JSON = re.compile(r"\{.*\}", re.DOTALL)


def chave_cache(atividade: dict, grupo: Optional[str]) -> str:
    """Muda quando nome, grupo ou tipos mudam: aí a LLM é chamada de novo."""
    base = json.dumps([normalizar(atividade.get("nome")), normalizar(grupo), sorted(_tipos(atividade))])
    return hashlib.sha1(base.encode("utf-8")).hexdigest()[:16]


def interpretar_resposta(conteudo: str) -> Optional[Classificacao]:
    achado = _OBJETO_JSON.search(conteudo or "")
    try:
        if not achado:
            raise ValueError("resposta sem objeto JSON")
        r = RespostaLLM.model_validate(json.loads(achado.group(0)))
    except (ValueError, ValidationError) as e:
        logger.warning("Resposta inválida da LLM ao classificar atividade (%s): %r", e, (conteudo or "")[:200])
        return None
    if r.confianca < CONFIANCA_MINIMA_LLM:
        return None
    motivo = f"LLM: {r.justificativa}".strip() if r.justificativa else "LLM"
    return Classificacao(r.categoria, round(r.confianca, 2), motivo)


def _mensagens(nome: str, grupo: Optional[str], tipos: Iterable[str]):
    from langchain_core.messages import HumanMessage, SystemMessage

    from prompts.agente_canvas_prompts import CLASSIFICADOR_ATIVIDADES_SYSTEM_PROMPT

    return [
        SystemMessage(content=CLASSIFICADOR_ATIVIDADES_SYSTEM_PROMPT),
        HumanMessage(content=(
            f"Nome: {nome}\n"
            f"Grupo no quadro de notas: {grupo or '(sem grupo)'}\n"
            f"Tipos de submissão: {', '.join(sorted(tipos)) or '(nenhum)'}"
        )),
    ]


def classificar_llm(atividade: dict, grupo: Optional[str] = None,
                    llm=None) -> tuple[Optional[Classificacao], bool]:
    """Pergunta à LLM. Nunca levanta exceção.

    Returns:
        (classificação ou None, respondeu). respondeu=False quando nenhum modelo
        respondeu (erro de API): não guarde em cache, tente de novo depois.
        (None, True): respondeu fora do formato ou com confiança baixa; pode ir
        para o cache para não gastar cota de novo.

    Args:
        llm: objeto com .invoke(mensagens) -> resposta com .content. Se None, usa a
            Groq (MODELOS_LLM, na ordem). Os testes passam um cliente simulado.
    """
    import os

    mensagens = _mensagens(atividade.get("nome") or "", grupo, _tipos(atividade))
    clientes = [llm] if llm is not None else [os.getenv("GROQ_MODEL_CLASSIFICADOR") or MODELO_PADRAO_LLM]
    for cliente in clientes:
        try:
            if isinstance(cliente, str):
                from langchain_groq import ChatGroq

                cliente = ChatGroq(model_name=cliente, temperature=0,
                                   groq_api_key=os.getenv("GROQ_API_KEY"), max_tokens=MAX_TOKENS_LLM)
            resposta = cliente.invoke(mensagens)
        except Exception as e:  # noqa: BLE001 - tenta o próximo modelo
            logger.warning("Erro na LLM ao classificar atividade: %s", e)
            continue
        conteudo = str(getattr(resposta, "content", resposta) or "")
        if not _OBJETO_JSON.search(conteudo):
            # Fora do formato (ex.: cortada): não vai para o cache, tenta de novo depois.
            logger.warning("Resposta da LLM sem JSON ao classificar atividade: %r", conteudo[:200])
            return None, False
        return interpretar_resposta(conteudo), True
    return None, False
