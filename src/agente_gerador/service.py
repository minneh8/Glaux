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

from src import cota_groq
from src.performance_store import registrar_desempenho_simulado
from src.rag.busca import arquivos_da_materia, trechos_da_materia
from src.rag.busca import buscar_para_gerador as buscar_no_rag

from .checagem import Embutir, checar, palavras_de_conteudo
from .texto import normalizar
from .models import LETRAS, Questao, QuestaoMultiplaEscolha, ResultadoGeracao

logger = logging.getLogger(__name__)

TETO_QUESTOES = 10
SCORE_MINIMO = 0.80
# Busca: K_BUSCA trechos do RAG; depois de tirar páginas repetidas e trechos quase
# iguais (agenda repetida, capas parecidas: Jaccard das palavras >= CORTE_QUASE_IGUAL),
# vão ao LLM até MAX_TRECHOS. Medido no curso 94256 em 09/12: agendas e capas
# repetidas ficam entre 0,71 e 1,00; trechos diferentes, no máximo 0,45. Com só 10
# trechos, capas e ementa ocupavam todos em temas amplos ("conceitos básicos de
# comunicação de dados") e o conteúdo ficava de fora.
K_BUSCA = 30
MAX_TRECHOS = 20
CORTE_QUASE_IGUAL = 0.7
TIPOS_VALIDOS = ("multipla_escolha", "dissertativa")
DIFICULDADES = ("facil", "medio", "dificil")
DIFICULDADE_PADRAO = "medio"
# Campos que só o código preenche: o que o LLM escrever neles é ignorado.
CAMPOS_DO_CODIGO = frozenset({"aviso", "dificuldade", "tema"})
TENTATIVAS = 3

MODELO = "openai/gpt-oss-20b"
TEMPERATURA = 0.6
TOP_P = 0.95
LIMITE_TOKENS = 8000
ESFORCO_RACIOCINIO = "low"
TEMPO_LIMITE_S = 60
# Tokens de uma geração (estimativa), para o aviso de cota antes de chamar o Groq.
# Avaliação de 09/12: média de 4,2 mil (5 questões) e 5,7 mil (10 questões) por
# geração; o pior caso, com duas chamadas, foi 9,5 mil.
CUSTO_GERACAO_ESTIMADO = 10000
CAMINHO_ENV = Path(__file__).resolve().parents[2] / ".env"  # .env na raiz do projeto
# Limite de tokens por minuto do Groq (429): espera uma vez, se o Groq pedir no
# máximo isto. Esperas maiores falham na hora, e quem chama decide o que fazer
# (o gerador tenta de novo; a correção cai na autoavaliação).
# Limite por minuto do Groq (429 de TPM): espera o que o Groq pede, até este teto. Em
# 10/12, a chamada de completar logo depois da 1ª pediu esperas de 19 a 24 s, e uma 3ª
# tentativa depois de 2 JSON inválidos pediu 31,9 s; com tetos de 10 s e depois 30 s,
# essas chamadas falhavam. Vale também para o corretor (mesmo chamar_groq).
ESPERA_MAXIMA_429_S = 60.0
_TENTE_EM = re.compile(r"try again in (?:(\d+)m)?(\d+(?:\.\d+)?)s", re.IGNORECASE)
# A chamada que completa as questões que faltaram manda só os trechos ainda não usados
# pelas aceitas, até este número: pede menos tokens e cabe melhor no limite por minuto.
MAX_TRECHOS_COMPLETAR = 10
dormir = time.sleep  # trocado nos testes

MENSAGEM_RAG_VAZIO = (
    "Não encontrei slides, listas ou livros desta disciplina no Glaux. "
    "Tente de novo mais tarde ou avise o professor."
)
MENSAGEM_SEM_MATERIAL = (
    'Não encontrei material sobre "{tema}" nesta disciplina. '
    "Confira se o tema está escrito como nas aulas."
)
MENSAGEM_TEMA_FORA = (
    'Não encontrei no material desta disciplina as palavras "{faltam}" do tema '
    '"{tema}". Escreva o tema com os termos usados nas aulas.'
)
MENSAGEM_SUGESTOES = " Termos parecidos no material: {sugestoes}."
# Sugestão de termo para tema barrado: a palavra do material mais parecida (E5) com a
# que faltou, só se a similaridade for >= CORTE_SUGESTAO para TODAS as que faltaram.
# Medido em 10/12 no curso 94256: sinônimos reais ficaram entre 0,964 e 0,985
# ("gestão" -> "gerenciamento", "aplicativos" -> "aplicações"); a maioria das
# sugestões sem sentido ficou abaixo de 0,95, mas algumas passaram (0,96 a 0,97).
CORTE_SUGESTAO = 0.96
MAX_SUGESTOES = 2
MENSAGEM_LLM_RECUSOU = (
    'O material encontrado sobre "{tema}" não é suficiente para {quantidade} questões. '
    "Tente um tema mais específico ou peça menos questões."
)
MENSAGEM_ERRO = "Não consegui gerar as questões agora. Tente de novo em alguns minutos."
MENSAGEM_PARCIAL = "Só foi possível gerar {geradas} de {pedidas} questões."
# Sem tema: o simulado cobre todas as aulas da disciplina (trechos sorteados de todos
# os PDFs). ROTULO_TODOS é o nome do simulado; TEMA_PROMPT_TODOS vai no <tema>.
ROTULO_TODOS = "Todos os temas"
TEMA_PROMPT_TODOS = "vários assuntos da disciplina (os dos trechos abaixo)"
# Trechos sorteados (sem tema ou tema = nome do PDF): os com menos caracteres que isto
# costumam ser capa, agenda ou título de capítulo, e ficam de fora.
MIN_CARACTERES_TRECHO = 200
MENSAGEM_SEM_COTA = (
    "A cota diária do Groq para gerar questões acabou (ou está perto de acabar). "
    "Tente de novo amanhã."
)

_validar_questao = TypeAdapter(Questao).validate_python
# Alternativas que citam outras ou a posição: não podem ser embaralhadas. As letras
# só contam em maiúscula ("a alternativa a ser escolhida" não é a letra A).
# "Ambos A e B" apareceu na avaliação de 09/12 e só escapou porque outra alternativa
# dizia "anteriores".
_DEPENDE_DA_ORDEM = re.compile(
    r"(?i:\banteriores\b|\bacima\b|\bamb[oa]s\b)"
    r"|(?i:\balternativas?)\s+[A-D]\b"
    r"|\b[A-D](?:\s*,\s*[A-D])*\s+(?:e|ou)\s+[A-D]\b"
)


@dataclass(frozen=True)
class RespostaLLM:
    conteudo: str | None
    finish_reason: str | None
    tokens: int | None = None  # total (entrada + saída) informado pelo Groq


ChamarLLM = Callable[[list[dict]], RespostaLLM]
Buscar = Callable[..., list[dict]]
ListarTrechos = Callable[..., list[dict]]
ListarArquivos = Callable[[int], list[str]]


class SaidaInvalida(Exception):
    """A saída do LLM não pode ser usada (JSON, truncada, formato). A mensagem diz o motivo."""


@dataclass(frozen=True)
class Lote:
    """Questões válidas de uma resposta do LLM e o motivo de cada uma descartada."""

    questoes: list[Questao]
    descartes: list[str]


def selecionar_trechos(
    trechos: Sequence[dict], limiar: float = SCORE_MINIMO, maximo: int = MAX_TRECHOS
) -> list[dict]:
    """Os trechos acima do limiar, do maior score para o menor, sem repetição.

    Pula a mesma página, o mesmo texto e o trecho quase igual a um já escolhido
    (ver CORTE_QUASE_IGUAL). Devolve no máximo `maximo`.
    """
    validos = [t for t in trechos if t["score"] >= limiar and str(t["texto"]).strip()]
    escolhidos, paginas_vistas, textos_vistos = [], set(), set()
    palavras_escolhidas: list[set[str]] = []
    for trecho in sorted(validos, key=lambda t: t["score"], reverse=True):
        if len(escolhidos) >= maximo:
            break
        pagina = (trecho["arquivo"], trecho["pagina"])
        texto = _texto_normalizado(trecho["texto"])
        if pagina in paginas_vistas or texto in textos_vistos:
            continue
        palavras = palavras_de_conteudo(trecho["texto"])
        if any(_jaccard(palavras, outras) >= CORTE_QUASE_IGUAL for outras in palavras_escolhidas):
            continue
        paginas_vistas.add(pagina)
        textos_vistos.add(texto)
        palavras_escolhidas.append(palavras)
        escolhidos.append(trecho)
    return escolhidos


def chave_arquivo(nome: str) -> str:
    """Nome do PDF sem extensão, sem acento e sem caixa, com "_" valendo espaço."""
    return normalizar(Path(nome).stem.replace("_", " "))


def arquivo_do_tema(tema: str, arquivos: Sequence[str]) -> str | None:
    """O PDF cujo nome (sem extensão) é o tema, como nos chips de aula ("Aula04",
    "aula08_api_fetch"); None se o tema não for nome de nenhum PDF."""
    chave = normalizar(tema.replace("_", " "))
    if not chave:
        return None
    return next((a for a in arquivos if chave_arquivo(a) == chave), None)


def aula_do_arquivo(nome: str) -> str:
    """Rótulo da aula de um PDF: o nome sem extensão."""
    return Path(nome).stem.strip() or nome


def escolher_trechos_espalhados(
    trechos: Sequence[dict], maximo: int, rng: random.Random
) -> list[dict]:
    """Até `maximo` trechos sorteados em rodízio entre os arquivos (uma aula de cada
    vez, em ordem sorteada), sem os curtos (capa, agenda) nem os repetidos."""
    longos = [
        t for t in trechos
        if t.get("caracteres", len(str(t["texto"]))) >= MIN_CARACTERES_TRECHO
    ] or list(trechos)
    por_arquivo: dict[str, list[dict]] = {}
    for trecho in longos:
        por_arquivo.setdefault(trecho["arquivo"], []).append(trecho)
    for lista in por_arquivo.values():
        rng.shuffle(lista)
    arquivos = list(por_arquivo)
    rng.shuffle(arquivos)
    ordem: list[dict] = []
    while any(por_arquivo.values()):
        for arquivo in arquivos:
            if por_arquivo[arquivo]:
                ordem.append(por_arquivo[arquivo].pop())
    # Todos têm score 1.0 e a ordenação de selecionar_trechos é estável: o rodízio fica.
    return selecionar_trechos(ordem, maximo=maximo)


def palavras_do_tema_ausentes(tema: str, trechos: Sequence[dict]) -> list[str]:
    """Palavras de conteúdo do tema que não começam nenhuma palavra dos trechos.

    Comparação sem acento e sem maiúsculas, pelo começo da palavra ("rede" acha
    "redes"; "bolo" não acha "símbolo"). Medido em 09/12 no curso 94256: barrou 10 de
    12 temas de fora e nenhum de 20 de dentro. Sinônimo que o material não usa
    ("gestão" quando as aulas dizem "gerência") também é barrado.
    """
    texto = " ".join(normalizar(t["texto"]) for t in trechos)
    return [
        p for p in sorted(palavras_de_conteudo(tema))
        if not re.search(r"\b" + re.escape(p), texto)
    ]


def sugerir_temas(
    tema: str,
    faltam: Sequence[str],
    trechos: Sequence[dict],
    embutir: Embutir,
    maximo: int = MAX_SUGESTOES,
) -> list[str]:
    """O tema reescrito com as palavras do material mais parecidas com as que faltaram.

    faltam vem de palavras_do_tema_ausentes (normalizadas). O E5 compara a palavra como
    o aluno escreveu (com acento: sem ele a comparação piora muito) com as palavras de
    conteúdo dos trechos. Devolve até `maximo` temas (a 1ª, a 2ª... palavra mais
    parecida), só enquanto todas as que faltaram têm parecida >= CORTE_SUGESTAO.
    """
    escritas = {normalizar(p): p for p in re.findall(r"\w+", tema)}
    do_tema = palavras_de_conteudo(tema)
    vocabulario: dict[str, str] = {}
    for trecho in trechos:
        for palavra in re.findall(r"\w+", str(trecho["texto"])):
            chave = normalizar(palavra)
            if (chave and not chave.isdigit() and chave not in do_tema
                    and chave in palavras_de_conteudo(palavra)):
                vocabulario.setdefault(chave, palavra.lower())
    if not faltam or not vocabulario:
        return []
    formas = list(vocabulario.values())
    vetores = embutir([escritas.get(f, f) for f in faltam] + formas)
    vetores_faltam, vetores_formas = vetores[: len(faltam)], vetores[len(faltam):]
    parecidas = []
    for vetor in vetores_faltam:
        ordem = sorted(((_cosseno(vetor, outro), forma)
                        for outro, forma in zip(vetores_formas, formas)), reverse=True)
        parecidas.append([forma for sim, forma in ordem[:maximo] if sim >= CORTE_SUGESTAO])
    temas = []
    for i in range(maximo):
        if any(len(opcoes) <= i for opcoes in parecidas):
            break
        troca = {f: opcoes[i] for f, opcoes in zip(faltam, parecidas)}
        temas.append(re.sub(r"\w+", lambda m: troca.get(normalizar(m.group()), m.group()), tema))
    return temas


def _cosseno(a: Sequence[float], b: Sequence[float]) -> float:
    # Os vetores do E5 vêm normalizados: o produto escalar já é o cosseno.
    return sum(x * y for x, y in zip(a, b))


def _jaccard(a: set[str], b: set[str]) -> float:
    return len(a & b) / len(a | b) if a | b else 0.0


def _texto_normalizado(texto: str) -> str:
    return " ".join(str(texto).split()).casefold()


def _como_ja_feita(questao: Questao | Mapping[str, Any]) -> dict:
    """Enunciado, arquivo e página de uma questão aceita ou do histórico, para <ja_feitas>."""
    if isinstance(questao, Mapping):
        return {k: questao[k] for k in ("enunciado", "arquivo", "pagina") if k in questao}
    return {
        "enunciado": questao.enunciado,
        "arquivo": questao.trecho_referencia.arquivo,
        "pagina": questao.trecho_referencia.pagina,
    }


def montar_mensagens(
    tema: str,
    quantidade: int,
    tipos: Sequence[str],
    trechos: Sequence[dict],
    ja_feitas: Sequence[Questao | Mapping[str, Any]] = (),
    dificuldade: str = DIFICULDADE_PADRAO,
    foco: Sequence[str] = (),
) -> list[dict]:
    """Mensagens do pedido. ja_feitas (aceitas ou do histórico) o LLM não deve repetir;
    foco são subtemas a priorizar (simulado de revisão)."""
    feitas = [_como_ja_feita(q) for q in ja_feitas]
    usuario = montar_prompt_usuario(
        tema, quantidade, tipos, trechos, feitas, dificuldade, foco
    )
    return [
        {"role": "system", "content": PROMPT_SISTEMA_GERADOR},
        {"role": "user", "content": usuario},
    ]


def validar_saida(
    resposta: RespostaLLM, tipos: Sequence[str], trechos: Sequence[dict]
) -> Lote | None:
    """Confere a resposta do LLM e devolve as questões válidas, uma a uma.

    Lança SaidaInvalida quando a resposta inteira não serve: truncada, parou por
    outro motivo, JSON inválido, sem a lista "questoes" ou "sem_material" mal
    formado. Devolve None quando o LLM diz que o material não basta.

    Uma questão inválida (tipo não pedido, trecho não recuperado, campo errado)
    não derruba as outras: vai para Lote.descartes com o motivo. Quem chama
    decide se as válidas bastam (ver gerar_questoes).
    """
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
    # O gpt-oss-20b às vezes separa as questões com strings vazias ([{q1}, "", {q2}]):
    # elas não têm conteúdo, então são ignoradas em vez de contar como questão inválida.
    itens = [i for i in dados["questoes"] if not (isinstance(i, str) and not i.strip())]
    sem_material = dados.get("sem_material", False)
    if not isinstance(sem_material, bool):
        raise SaidaInvalida(f'"sem_material" deve ser true ou false, e veio {sem_material!r}')
    if sem_material:
        if itens:
            raise SaidaInvalida(
                f'"sem_material" é true, mas vieram {len(itens)} questões (deve ser tudo ou nada)'
            )
        return None

    originais = {(t["arquivo"], t["pagina"]): t for t in trechos}
    questoes, descartes = [], []
    for numero, item in enumerate(itens, start=1):
        try:
            questoes.append(_validar_item(numero, item, tipos, originais))
        except SaidaInvalida as erro:
            descartes.append(str(erro))
    return Lote(questoes=questoes, descartes=descartes)


def _validar_item(
    numero: int, item: object, tipos: Sequence[str], originais: dict[tuple[str, int], dict]
) -> Questao:
    """Uma questão da resposta do LLM, validada, com o trecho original copiado do RAG."""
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
        **{chave: valor for chave, valor in item.items() if chave not in CAMPOS_DO_CODIGO},
        "id": f"q{numero}",
        "trecho_referencia": {
            "arquivo": original["arquivo"],
            "pagina": original["pagina"],
            "pagina_fim": original["pagina_fim"],
            "texto": original["texto"],
        },
    }
    try:
        return _validar_questao(completa)
    except ValidationError as erro:
        raise SaidaInvalida(f"a questão {numero} é inválida: {_resumo(erro)}") from erro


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


def _embutir_padrao() -> Embutir:
    """O E5 do RAG. Import tardio: só carrega o modelo quando a checagem precisa."""
    from src.rag.embeddings import embeddings_passages

    return embeddings_passages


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
        if cota_groq.eh_limite_diario(erro):
            cota_groq.marcar_esgotado(modelo)
            raise
        if espera is None or espera > ESPERA_MAXIMA_429_S:
            raise
        logger.info("Groq pediu %.1f s de espera (429); tentando de novo", espera)
        dormir(espera)
        try:
            resposta = llm.invoke(mensagens)
        except groq.RateLimitError as segundo:
            if cota_groq.eh_limite_diario(segundo):
                cota_groq.marcar_esgotado(modelo)
            raise
    conteudo = resposta.content if isinstance(resposta.content, str) else None
    uso = getattr(resposta, "usage_metadata", None) or {}
    tokens = uso.get("total_tokens")
    cota_groq.registrar(modelo, tokens)  # gasto do dia, para o aviso de cota
    return RespostaLLM(
        conteudo=conteudo,
        finish_reason=resposta.response_metadata.get("finish_reason"),
        tokens=tokens,
    )


def gerar_questoes(
    tema: str,
    course_id: int,
    quantidade: int = 5,
    tipos: Sequence[str] = TIPOS_VALIDOS,
    *,
    buscar: Buscar = buscar_no_rag,
    chamar_llm: ChamarLLM = chamar_groq,
    rng: random.Random | None = None,
    embutir: Embutir | None = None,
    dificuldade: str = DIFICULDADE_PADRAO,
    anteriores: Sequence[Mapping[str, Any]] = (),
    foco: Sequence[str] = (),
    listar_trechos: ListarTrechos | None = None,
    listar_arquivos: ListarArquivos | None = None,
) -> ResultadoGeracao:
    """Gera até `quantidade` questões sobre `tema` com o material do curso.

    Tema vazio: trechos sorteados de todas as aulas; cada questão leva no campo tema a
    aula (PDF) de onde saiu. Tema igual ao nome de um PDF da disciplina: só trechos
    desse PDF. Nesses dois casos não há a barreira de palavras do tema.
    Se depois das tentativas vierem menos questões que o pedido (mas pelo menos uma),
    devolve "ok" com as que vieram e a mensagem MENSAGEM_PARCIAL.
    listar_trechos / listar_arquivos: trechos_da_materia / arquivos_da_materia do RAG
    (com `buscar` trocado nos testes, o padrão é não achar nada).

    anteriores: questões de simulados anteriores do mesmo tema ({"enunciado",
    "arquivo", "pagina"}, ver historico.questoes_anteriores). Vão para <ja_feitas>,
    seus trechos vão para o fim da lista e a checagem descarta enunciados repetidos.
    foco: subtemas a priorizar (os assuntos errados, no simulado de revisão).
    """
    tipos = _validar_entrada(tema, course_id, quantidade, tipos, dificuldade)
    tema = tema.strip()
    rng = rng or random.Random()
    rag_real = buscar is buscar_no_rag
    if listar_trechos is None:
        listar_trechos = trechos_da_materia if rag_real else (lambda *a, **k: [])
    if listar_arquivos is None:
        listar_arquivos = arquivos_da_materia if rag_real else (lambda *a, **k: [])

    rotulo = tema or ROTULO_TODOS
    arquivo = arquivo_do_tema(tema, listar_arquivos(course_id)) if tema else None
    if not tema or arquivo:
        todos = listar_trechos(course_id, arquivo=arquivo)
        if not todos:
            return ResultadoGeracao(status="sem_material", mensagem=MENSAGEM_RAG_VAZIO)
        trechos = escolher_trechos_espalhados(todos, max(MAX_TRECHOS, quantidade), rng)
        tema_prompt = (
            f"o conteúdo do material {aula_do_arquivo(arquivo)}" if arquivo
            else TEMA_PROMPT_TODOS
        )
    else:
        recuperados = buscar(tema, course_id, k=max(K_BUSCA, 2 * quantidade))
        if not recuperados:
            return ResultadoGeracao(status="sem_material", mensagem=MENSAGEM_RAG_VAZIO)
        trechos = selecionar_trechos(recuperados, maximo=max(MAX_TRECHOS, quantidade))
        tema_prompt = tema
    if not trechos:
        return ResultadoGeracao(
            status="sem_material", mensagem=MENSAGEM_SEM_MATERIAL.format(tema=rotulo)
        )
    faltam = palavras_do_tema_ausentes(tema, trechos) if tema and not arquivo else []
    if faltam:
        # O E5 dá score parecido a temas de fora ("gestão da qualidade" ~ "gerência
        # de redes"); sem as palavras do tema nos trechos, nem chama o LLM.
        sugestoes = sugerir_temas(tema, faltam, trechos, embutir or _embutir_padrao())
        mensagem = MENSAGEM_TEMA_FORA.format(faltam=", ".join(faltam), tema=tema)
        if sugestoes:
            mensagem += MENSAGEM_SUGESTOES.format(sugestoes="; ".join(sugestoes))
        return ResultadoGeracao(status="sem_material", mensagem=mensagem, sugestoes=sugestoes)
    trechos = trechos_novos_primeiro(trechos, anteriores)
    enunciados_anteriores = [str(a.get("enunciado") or "") for a in anteriores]

    # Cortar e completar: questões a mais são cortadas; se faltar alguma, a próxima
    # tentativa pede só as que faltam, mostrando as já aceitas para não repetir.
    aceitas: list[Questao] = []
    sem_cota = False
    for tentativa in range(1, TENTATIVAS + 1):
        faltam = quantidade - len(aceitas)
        da_vez = trechos_para_completar(trechos, aceitas) if aceitas else trechos
        mensagens = montar_mensagens(
            tema_prompt, faltam, tipos, da_vez, [*anteriores, *aceitas], dificuldade, foco
        )
        try:
            lote = validar_saida(chamar_llm(mensagens), tipos, da_vez)
        except (SaidaInvalida, groq.GroqError) as erro:
            logger.warning(
                "Gerador de questões: tentativa %d de %d falhou: %s", tentativa, TENTATIVAS, erro
            )
            if isinstance(erro, groq.GroqError) and cota_groq.eh_limite_diario(erro):
                # Acabou a cota do dia: tentar de novo só gastaria tempo. As que já
                # vieram são entregues (parcial).
                sem_cota = True
                break
            continue
        if lote is None:
            if not aceitas:
                return ResultadoGeracao(
                    status="sem_material",
                    mensagem=MENSAGEM_LLM_RECUSOU.format(tema=rotulo, quantidade=quantidade),
                )
            logger.warning(
                "Gerador de questões: tentativa %d de %d falhou: o LLM recusou completar",
                tentativa, TENTATIVAS,
            )
            continue
        for motivo in lote.descartes:
            logger.warning(
                "Gerador de questões: tentativa %d de %d: %s (descartada)",
                tentativa, TENTATIVAS, motivo,
            )
        checagem = checar(
            lote.questoes,
            aceitas,
            embutir=embutir or _embutir_padrao(),
            historico=[e for e in enunciados_anteriores if e],
        )
        for motivo in checagem.descartes:
            logger.warning(
                "Gerador de questões: tentativa %d de %d: %s (descartada)",
                tentativa, TENTATIVAS, motivo,
            )
        aceitas += checagem.aprovadas[:faltam]
        if len(aceitas) == quantidade:
            break
        logger.warning(
            "Gerador de questões: tentativa %d de %d: vieram %d questões válidas, "
            "mas o pedido era %d",
            tentativa, TENTATIVAS, len(checagem.aprovadas), faltam,
        )
    if not aceitas:
        return ResultadoGeracao(
            status="erro", mensagem=MENSAGEM_SEM_COTA if sem_cota else MENSAGEM_ERRO
        )
    numeradas = [
        q.model_copy(update={
            "id": f"q{n}",
            "dificuldade": dificuldade,
            "tema": rotulo if tema else aula_do_arquivo(q.trecho_referencia.arquivo),
        })
        for n, q in enumerate(aceitas, start=1)
    ]
    questoes = embaralhar_alternativas(numeradas, rng)
    mensagem = None
    if len(questoes) < quantidade:
        mensagem = MENSAGEM_PARCIAL.format(geradas=len(questoes), pedidas=quantidade)
    return ResultadoGeracao(status="ok", questoes=questoes, mensagem=mensagem)


def trechos_novos_primeiro(
    trechos: Sequence[dict], anteriores: Sequence[Mapping[str, Any]]
) -> list[dict]:
    """Os trechos que nenhuma questão anterior usou vêm antes; os usados vão para o fim.

    Não remove nenhum: com pouco material, um trecho já usado ainda pode render
    uma pergunta diferente.
    """
    usados = {(a.get("arquivo"), a.get("pagina")) for a in anteriores}
    novos = [t for t in trechos if (t["arquivo"], t["pagina"]) not in usados]
    return novos + [t for t in trechos if (t["arquivo"], t["pagina"]) in usados]


def _validar_entrada(
    tema: str, course_id: int, quantidade: int, tipos: Sequence[str], dificuldade: str
) -> tuple[str, ...]:
    if not isinstance(tema, str):
        raise ValueError("O tema deve ser texto (vazio = todos os temas).")
    if isinstance(course_id, bool) or not isinstance(course_id, int):
        raise ValueError("course_id deve ser um número inteiro.")
    if isinstance(quantidade, bool) or not isinstance(quantidade, int):
        raise ValueError("quantidade deve ser um número inteiro.")
    if not 1 <= quantidade <= TETO_QUESTOES:
        raise ValueError(f"quantidade deve estar entre 1 e {TETO_QUESTOES}.")
    if isinstance(tipos, str):
        raise ValueError('tipos deve ser uma lista ou tupla, por exemplo ("dissertativa",).')
    if dificuldade not in DIFICULDADES:
        raise ValueError(f"dificuldade deve ser uma de {list(DIFICULDADES)}.")
    tipos = tuple(dict.fromkeys(tipos))
    if not tipos:
        raise ValueError("Peça pelo menos um tipo de questão.")
    desconhecidos = [t for t in tipos if t not in TIPOS_VALIDOS]
    if desconhecidos:
        raise ValueError(f"Tipos desconhecidos: {desconhecidos}. Use {list(TIPOS_VALIDOS)}.")
    return tipos


def _espera_pedida(erro: groq.RateLimitError) -> float | None:
    """Segundos de espera do 429: o cabeçalho retry-after ou, sem ele, o "try again in
    1m2.5s" da mensagem. None se nenhum dos dois trouxer um número."""
    try:
        return float(erro.response.headers.get("retry-after", ""))
    except (AttributeError, ValueError):
        pass
    achado = _TENTE_EM.search(str(erro))
    if achado is None:
        return None
    return int(achado.group(1) or 0) * 60 + float(achado.group(2))


def trechos_para_completar(trechos: Sequence[dict], aceitas: Sequence[Questao]) -> list[dict]:
    """Os trechos que nenhuma questão aceita usou (todos, se já usaram todos), até
    MAX_TRECHOS_COMPLETAR, na ordem em que estavam."""
    usados = {(q.trecho_referencia.arquivo, q.trecho_referencia.pagina) for q in aceitas}
    novos = [t for t in trechos if (t["arquivo"], t["pagina"]) not in usados]
    return (novos or list(trechos))[:MAX_TRECHOS_COMPLETAR]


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


# Classes da dissertativa que marcam o assunto como fraco para o Tutor.
CLASSES_FRACAS = ("parcialmente_incorreta", "incorreta")


def avaliar_respostas_e_registrar(
    course_id: int,
    questoes: Sequence[Mapping[str, Any]],
    respostas_aluno: Mapping[str, Any],
    processed_dir: str = "data/processed",
) -> dict[str, Any]:
    """Soma o desempenho do simulado (nota de 0 a 10) e grava em student_performance.json.

    respostas_aluno, por id de questão:
    - múltipla escolha: a letra marcada (vale 1 ou 0);
    - dissertativa: {"nota": 0 a 1, "classificacao": ...} da correção; vale a nota,
      então uma resposta parcialmente correta conta parcialmente. O assunto vira
      tópico fraco quando a classe está em CLASSES_FRACAS. "ACERTOU"/"ERROU"
      (formato antigo) ainda vale 1 ou 0.
    Questão sem resposta fica de fora.
    """
    avaliaveis = 0
    pontos = 0.0
    topicos_errados: list[str] = []
    detalhes: list[dict[str, Any]] = []
    # Por tema pedido (questões geradas antes de 09/12 não têm "tema" e ficam de fora).
    por_tema: dict[str, dict[str, Any]] = {}

    for idx, q in enumerate(questoes, start=1):
        qid = str(q.get("id") or f"q{idx}")
        assunto = str(q.get("assunto") or "").strip()
        resposta = respostas_aluno.get(qid)

        if q.get("tipo") == "multipla_escolha":
            marcada = str(resposta or "").strip().upper()
            if not marcada:
                continue
            correta = str(q.get("correta") or "").strip().upper()
            credito, fraco = (1.0, False) if marcada == correta else (0.0, True)
            detalhe = {"resposta_aluno": marcada, "correta": correta}
        elif isinstance(resposta, Mapping) and resposta.get("nota") is not None:
            credito = min(max(float(resposta["nota"]), 0.0), 1.0)
            fraco = resposta.get("classificacao") in CLASSES_FRACAS
            detalhe = {"classificacao": resposta.get("classificacao"), "correta": "Rubrica"}
        elif isinstance(resposta, str) and resposta.strip().upper() in ("ACERTOU", "ERROU"):
            # Formato antigo (autoavaliação sem nota): vale 1 ou 0.
            acertou = resposta.strip().upper() == "ACERTOU"
            credito, fraco = (1.0, False) if acertou else (0.0, True)
            detalhe = {
                "classificacao": "correta" if acertou else "incorreta",
                "correta": "Autoavaliação",
            }
        else:
            continue

        avaliaveis += 1
        pontos += credito
        if fraco and assunto:
            topicos_errados.append(assunto)
        tema = str(q.get("tema") or "").strip()
        if tema:
            registro = por_tema.setdefault(tema, {"pontos": 0.0, "n": 0, "assuntos_errados": []})
            registro["pontos"] += credito
            registro["n"] += 1
            if fraco and assunto:
                registro["assuntos_errados"].append(assunto)
        detalhes.append(
            {"id": qid, "acertou": not fraco, "nota": credito, "assunto": assunto, **detalhe}
        )

    if avaliaveis == 0:
        return {
            "nota": None,
            "acertos": 0,
            "total": 0,
            "topicos_errados": [],
            "detalhes": detalhes,
            "performance_atualizada": None,
        }

    nota = round((pontos / avaliaveis) * 10.0, 2)
    perf_atualizada = registrar_desempenho_simulado(
        course_id=course_id,
        nota_obtida=nota,
        topicos_errados=topicos_errados,
        processed_dir=processed_dir,
        por_tema=por_tema,
    )

    return {
        "nota": nota,
        "acertos": round(pontos, 2),
        "total": avaliaveis,
        "topicos_errados": topicos_errados,
        "detalhes": detalhes,
        "performance_atualizada": perf_atualizada,
    }
