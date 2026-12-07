"""Geração de questões a partir do material da disciplina."""

import json
import logging
import os
import random
import re
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import groq
from dotenv import load_dotenv
from langchain_groq import ChatGroq
from prompts.agente_gerador_prompts import PROMPT_SISTEMA_GERADOR, montar_prompt_usuario
from pydantic import TypeAdapter, ValidationError

from src.performance_store import registrar_desempenho_simulado
from src.rag.busca import amostrar_para_gerador as amostrar_no_rag
from src.rag.busca import buscar_para_gerador as buscar_no_rag

from .models import LETRAS, Questao, QuestaoMultiplaEscolha, ResultadoGeracao

logger = logging.getLogger(__name__)

TETO_QUESTOES = 10
SCORE_MINIMO = 0.80
K_MINIMO = 10
# Trechos pedidos: max(K_MINIMO, 2 x quantidade), até K_MAXIMO (limite de tokens do prompt).
K_MAXIMO = 20
# Tema mostrado ao LLM quando o aluno não escreve tema: questões sobre todo o material.
TEMA_TODO_MATERIAL = "conteúdo geral da disciplina"
TIPOS_VALIDOS = ("multipla_escolha", "dissertativa")
TENTATIVAS = 2

MODELO = "openai/gpt-oss-20b"
TEMPERATURA = 0.6
TOP_P = 0.95
LIMITE_TOKENS = 8000
ESFORCO_RACIOCINIO = "low"
TEMPO_LIMITE_S = 60
CAMINHO_ENV = Path(__file__).resolve().parents[2] / ".env"  # .env na raiz do projeto
# Limite de tokens por minuto do Groq (429): espera uma vez, se o Groq pedir no
# máximo isto. Esperas maiores falham na hora, e quem chama decide o que fazer
# (o gerador tenta de novo; a correção cai na autoavaliação).
ESPERA_MAXIMA_429_S = 10.0
dormir = time.sleep  # trocado nos testes

MENSAGEM_RAG_VAZIO = (
    "Não encontrei slides, listas ou livros desta disciplina no Glaux. "
    "Tente de novo mais tarde ou avise o professor."
)
MENSAGEM_SEM_MATERIAL = (
    'Não encontrei material sobre "{tema}" nesta disciplina. '
    "Confira se o tema está escrito como nas aulas."
)
MENSAGEM_LLM_RECUSOU = (
    'O material encontrado sobre "{tema}" não é suficiente para {quantidade} questões. '
    "Tente um tema mais específico ou peça menos questões."
)
MENSAGEM_PARCIAL = (
    'O material sobre "{tema}" só sustenta {feitas} de {quantidade} questões: '
    "não há material para mais {faltam}."
)
MENSAGEM_ERRO = "Não consegui gerar as questões agora. Tente de novo em alguns minutos."

_validar_questao = TypeAdapter(Questao).validate_python
_DEPENDE_DA_ORDEM = re.compile(r"(?i:anteriores)|(?i:\balternativas?)\s+[A-D]\b")


@dataclass(frozen=True)
class RespostaLLM:
    conteudo: str | None
    finish_reason: str | None


ChamarLLM = Callable[[list[dict]], RespostaLLM]
Buscar = Callable[..., list[dict]]
Amostrar = Callable[..., list[dict]]


class SaidaInvalida(Exception):
    """A saída do LLM não passou na validação. A mensagem diz o motivo."""


def selecionar_trechos(trechos: Sequence[dict], limiar: float = SCORE_MINIMO) -> list[dict]:
    validos = [t for t in trechos if t["score"] >= limiar and str(t["texto"]).strip()]
    escolhidos, paginas_vistas, textos_vistos = [], set(), set()
    for trecho in sorted(validos, key=lambda t: t["score"], reverse=True):
        pagina = (trecho["arquivo"], trecho["pagina"])
        texto = _texto_normalizado(trecho["texto"])
        if pagina in paginas_vistas or texto in textos_vistos:
            continue
        paginas_vistas.add(pagina)
        textos_vistos.add(texto)
        escolhidos.append(trecho)
    return escolhidos


def _texto_normalizado(texto: str) -> str:
    return " ".join(str(texto).split()).casefold()


def montar_mensagens(
    tema: str, quantidade: int, tipos: Sequence[str], trechos: Sequence[dict]
) -> list[dict]:
    return [
        {"role": "system", "content": PROMPT_SISTEMA_GERADOR},
        {"role": "user", "content": montar_prompt_usuario(tema, quantidade, tipos, trechos)},
    ]


def validar_saida(
    resposta: RespostaLLM, quantidade: int, tipos: Sequence[str], trechos: Sequence[dict]
) -> list[Questao] | None:
    if resposta.finish_reason == "length":
        raise SaidaInvalida("resposta truncada: acabou o limite de tokens (finish_reason=length)")
    if resposta.finish_reason != "stop":
        raise SaidaInvalida(f"o modelo parou por {resposta.finish_reason!r}, e não por 'stop'")

    try:
        dados = json.loads(resposta.conteudo or "")
    except json.JSONDecodeError as erro:
        raise SaidaInvalida(f"JSON inválido: {erro}") from erro
    if not isinstance(dados, dict) or not isinstance(dados.get("questoes"), list):
        raise SaidaInvalida('o JSON deve ser um objeto com a lista "questoes"')
    itens = dados["questoes"]
    sem_material = dados.get("sem_material", False)
    if not isinstance(sem_material, bool):
        raise SaidaInvalida(f'"sem_material" deve ser true ou false, e veio {sem_material!r}')
    if sem_material:
        if itens:
            raise SaidaInvalida(
                f'"sem_material" é true, mas vieram {len(itens)} questões (deve ser tudo ou nada)'
            )
        return None
    # Menos que o pedido é aceito (o material pode não sustentar todas); mais, não.
    if not 1 <= len(itens) <= quantidade:
        raise SaidaInvalida(f"vieram {len(itens)} questões, mas o pedido era de 1 a {quantidade}")

    originais = {(t["arquivo"], t["pagina"]): t for t in trechos}
    questoes = []
    for numero, item in enumerate(itens, start=1):
        if not isinstance(item, dict):
            raise SaidaInvalida(f"a questão {numero} não é um objeto JSON")
        if item.get("tipo") not in tipos:
            raise SaidaInvalida(
                f"a questão {numero} é do tipo {item.get('tipo')!r}, fora dos pedidos {list(tipos)}"
            )
        original = _trecho_citado(item.get("trecho_referencia"), originais)
        if original is None:
            raise SaidaInvalida(
                f"a questão {numero} cita um trecho que não foi recuperado: "
                f"{item.get('trecho_referencia')!r}"
            )
        completa = {
            **item,
            "id": f"q{numero}",
            "trecho_referencia": {
                "arquivo": original["arquivo"],
                "pagina": original["pagina"],
                "pagina_fim": original["pagina_fim"],
                "texto": original["texto"],
            },
        }
        try:
            questoes.append(_validar_questao(completa))
        except ValidationError as erro:
            raise SaidaInvalida(f"a questão {numero} é inválida: {_resumo(erro)}") from erro
    return questoes


def depende_da_ordem(questao: QuestaoMultiplaEscolha) -> bool:
    textos = [questao.enunciado, *questao.alternativas.values()]
    return any(_DEPENDE_DA_ORDEM.search(texto) for texto in textos)


def embaralhar_alternativas(questoes: Sequence[Questao], rng: random.Random) -> list[Questao]:
    resultado = []
    for questao in questoes:
        if not isinstance(questao, QuestaoMultiplaEscolha):
            resultado.append(questao)
            continue
        if depende_da_ordem(questao):
            logger.info("Gerador de questões: %s fica na ordem original", questao.id)
            resultado.append(questao)
            continue
        ordem = list(LETRAS)
        rng.shuffle(ordem)
        alternativas = {nova: questao.alternativas[antiga] for nova, antiga in zip(LETRAS, ordem)}
        correta = LETRAS[ordem.index(questao.correta)]
        embaralhada = {"alternativas": alternativas, "correta": correta}
        resultado.append(questao.model_copy(update=embaralhada))
    return resultado


def chamar_groq(
    mensagens: list[dict],
    *,
    modelo: str = MODELO,
    temperatura: float = TEMPERATURA,
    esforco_raciocinio: str = ESFORCO_RACIOCINIO,
) -> RespostaLLM:
    """Chama o modelo no Groq pelo ChatGroq (langchain-groq), como o Tutor.

    Os padrões são os do gerador. A correção (correcao.py) usa a mesma função
    com outro modelo, outra temperatura e outro esforço de raciocínio.

    A chave vem de GROQ_API_KEY, lida do .env na raiz do projeto. O cliente não repete
    chamadas sozinho (max_retries=0): a nova tentativa é decidida em
    gerar_questoes, para serem no máximo TENTATIVAS chamadas por pedido.

    O ChatGroq só tem campo próprio para alguns parâmetros; top_p, o modo JSON,
    include_reasoning e max_completion_tokens vão em model_kwargs, que ele
    repassa sem mudar para o SDK groq. O finish_reason vem em
    response_metadata da resposta.
    """
    load_dotenv(CAMINHO_ENV)
    chave = os.getenv("GROQ_API_KEY", "")
    if not chave:
        raise RuntimeError(
            "GROQ_API_KEY não encontrada. Crie o arquivo .env na raiz do projeto "
            "(a pasta que tem src/ e prompts/) com a linha GROQ_API_KEY=<sua chave>."
        )
    llm = ChatGroq(
        model=modelo,
        api_key=chave,
        temperature=temperatura,
        reasoning_effort=esforco_raciocinio,
        timeout=TEMPO_LIMITE_S,
        max_retries=0,
        model_kwargs={
            "top_p": TOP_P,
            "max_completion_tokens": LIMITE_TOKENS,
            "response_format": {"type": "json_object"},
            "include_reasoning": False,
        },
    )
    try:
        resposta = llm.invoke(mensagens)
    except groq.RateLimitError as erro:
        espera = _espera_pedida(erro)
        if espera is None or espera > ESPERA_MAXIMA_429_S:
            raise
        logger.info("Groq pediu %.1f s de espera (429); tentando de novo", espera)
        dormir(espera)
        resposta = llm.invoke(mensagens)
    conteudo = resposta.content if isinstance(resposta.content, str) else None
    return RespostaLLM(
        conteudo=conteudo, finish_reason=resposta.response_metadata.get("finish_reason")
    )


def gerar_questoes(
    tema: str | None,
    course_id: int,
    quantidade: int = 5,
    tipos: Sequence[str] = TIPOS_VALIDOS,
    *,
    arquivos: Sequence[str] | None = None,
    buscar: Buscar = buscar_no_rag,
    amostrar: Amostrar = amostrar_no_rag,
    chamar_llm: ChamarLLM = chamar_groq,
    rng: random.Random | None = None,
) -> ResultadoGeracao:
    """Gera até `quantidade` questões.

    - tema escrito: busca no RAG os trechos mais próximos do tema;
    - arquivos (sugestão escolhida na interface): amostra só desses arquivos;
    - nem tema nem arquivos: amostra de todo o material (TEMA_TODO_MATERIAL).
    Se o material sustenta menos questões que o pedido, devolve as que deu com
    status "ok" e MENSAGEM_PARCIAL; nenhuma, "sem_material".
    """
    tipos = _validar_entrada(tema, course_id, quantidade, tipos)
    tema = (tema or "").strip()
    arquivos = [a for a in (arquivos or []) if str(a).strip()]
    k = min(K_MAXIMO, max(K_MINIMO, 2 * quantidade))

    if arquivos:
        recuperados = amostrar(course_id, k, arquivos=arquivos)
        tema = tema or ", ".join(nome_do_arquivo(a) for a in arquivos)
    elif tema:
        recuperados = buscar(tema, course_id, k=k)
    else:
        recuperados = amostrar(course_id, k)
        tema = TEMA_TODO_MATERIAL
    if not recuperados:
        return ResultadoGeracao(status="sem_material", mensagem=MENSAGEM_RAG_VAZIO)
    trechos = selecionar_trechos(recuperados)
    if not trechos:
        return ResultadoGeracao(
            status="sem_material", mensagem=MENSAGEM_SEM_MATERIAL.format(tema=tema)
        )

    mensagens = montar_mensagens(tema, quantidade, tipos, trechos)
    for tentativa in range(1, TENTATIVAS + 1):
        try:
            questoes = validar_saida(chamar_llm(mensagens), quantidade, tipos, trechos)
        except (SaidaInvalida, groq.GroqError) as erro:
            logger.warning(
                "Gerador de questões: tentativa %d de %d falhou: %s", tentativa, TENTATIVAS, erro
            )
            continue
        if questoes is None:
            return ResultadoGeracao(
                status="sem_material",
                mensagem=MENSAGEM_LLM_RECUSOU.format(tema=tema, quantidade=quantidade),
            )
        questoes = embaralhar_alternativas(questoes, rng or random.Random())
        mensagem = None
        if len(questoes) < quantidade:
            mensagem = MENSAGEM_PARCIAL.format(
                tema=tema,
                feitas=len(questoes),
                quantidade=quantidade,
                faltam=quantidade - len(questoes),
            )
        return ResultadoGeracao(status="ok", questoes=questoes, mensagem=mensagem)
    return ResultadoGeracao(status="erro", mensagem=MENSAGEM_ERRO)


def nome_do_arquivo(arquivo: str) -> str:
    """Nome legível de um PDF: sem extensão e sem _ ou - repetidos."""
    nome = re.sub(r"\.[A-Za-z0-9]{2,4}$", "", str(arquivo).strip())
    return " ".join(re.sub(r"[_]+", " ", nome).split())


def _validar_entrada(
    tema: str | None, course_id: int, quantidade: int, tipos: Sequence[str]
) -> tuple[str, ...]:
    if tema is not None and not isinstance(tema, str):
        raise ValueError("O tema deve ser um texto (ou vazio, para todo o material).")
    if isinstance(course_id, bool) or not isinstance(course_id, int):
        raise ValueError("course_id deve ser um número inteiro.")
    if isinstance(quantidade, bool) or not isinstance(quantidade, int):
        raise ValueError("quantidade deve ser um número inteiro.")
    if not 1 <= quantidade <= TETO_QUESTOES:
        raise ValueError(f"quantidade deve estar entre 1 e {TETO_QUESTOES}.")
    if isinstance(tipos, str):
        raise ValueError('tipos deve ser uma lista ou tupla, por exemplo ("dissertativa",).')
    tipos = tuple(dict.fromkeys(tipos))
    if not tipos:
        raise ValueError("Peça pelo menos um tipo de questão.")
    desconhecidos = [t for t in tipos if t not in TIPOS_VALIDOS]
    if desconhecidos:
        raise ValueError(f"Tipos desconhecidos: {desconhecidos}. Use {list(TIPOS_VALIDOS)}.")
    return tipos


def _espera_pedida(erro: groq.RateLimitError) -> float | None:
    """Segundos do cabeçalho retry-after do 429, ou None se não vier um número."""
    try:
        return float(erro.response.headers.get("retry-after", ""))
    except (AttributeError, ValueError):
        return None


def _trecho_citado(referencia: object, originais: dict[tuple[str, int], dict]) -> dict | None:
    if not isinstance(referencia, dict):
        return None
    arquivo, pagina = referencia.get("arquivo"), referencia.get("pagina")
    if not isinstance(arquivo, str) or isinstance(pagina, bool) or not isinstance(pagina, int):
        return None
    return originais.get((arquivo, pagina))


def _resumo(erro: ValidationError) -> str:
    return "; ".join(
        f"{'.'.join(str(parte) for parte in e['loc'])}: {e['msg']}" for e in erro.errors()
    )


def avaliar_respostas_e_registrar(
    course_id: int,
    questoes: Sequence[Mapping[str, Any]],
    respostas_aluno: Mapping[str, str],
    processed_dir: str = "data/processed",
) -> dict[str, Any]:
    """Corrige as questões respondidas pelo aluno, calcula a nota (0 a 10)
    e grava a média + tópicos errados em student_performance.json para o Tutor.
    """
    avaliaveis = 0
    acertos = 0
    topicos_errados: list[str] = []
    detalhes: list[dict[str, Any]] = []

    for idx, q in enumerate(questoes, start=1):
        qid = str(q.get("id") or f"q{idx}")
        tipo = q.get("tipo")
        assunto = str(q.get("assunto") or "").strip()
        resposta_marcada = (respostas_aluno.get(qid) or "").strip()

        if tipo == "multipla_escolha":
            avaliaveis += 1
            correta = str(q.get("correta") or "").strip().upper()
            acertou = resposta_marcada.upper() == correta
            if acertou:
                acertos += 1
            elif assunto:
                topicos_errados.append(assunto)

            detalhes.append({
                "id": qid,
                "acertou": acertou,
                "resposta_aluno": resposta_marcada.upper() or "—",
                "correta": correta,
                "assunto": assunto,
            })
        elif resposta_marcada.upper() in ("ACERTOU", "ERROU"):
            avaliaveis += 1
            acertou = resposta_marcada.upper() == "ACERTOU"
            if acertou:
                acertos += 1
            elif assunto:
                topicos_errados.append(assunto)
            detalhes.append({
                "id": qid,
                "acertou": acertou,
                "resposta_aluno": resposta_marcada.upper(),
                "correta": "Autoavaliação",
                "assunto": assunto,
            })

    if avaliaveis == 0:
        return {
            "nota": None,
            "acertos": 0,
            "total": 0,
            "topicos_errados": [],
            "detalhes": detalhes,
            "performance_atualizada": None,
        }

    nota = round((acertos / avaliaveis) * 10.0, 2)
    perf_atualizada = registrar_desempenho_simulado(
        course_id=course_id,
        nota_obtida=nota,
        topicos_errados=topicos_errados,
        processed_dir=processed_dir,
    )

    return {
        "nota": nota,
        "acertos": acertos,
        "total": avaliaveis,
        "topicos_errados": topicos_errados,
        "detalhes": detalhes,
        "performance_atualizada": perf_atualizada,
    }