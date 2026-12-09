"""Correção das respostas do aluno.

Múltipla escolha: o código compara a letra. Nenhum LLM é chamado.

Dissertativa: um LLM juiz confere a resposta contra a rubrica criada junto com a
questão (resposta_esperada e criterios). Fluxo de corrigir_dissertativa():

    resposta em branco -> "incorreta", nota 0, sem chamar o LLM
    -> RODADAS chamadas ao juiz; a 2ª mostra os critérios em ordem invertida
       (cada rodada tem até TENTATIVAS chamadas, se a saída vier inválida)
    -> o código confere cada evidência: tem de estar na resposta do aluno; se
       não estiver, o critério vira "ausente"
    -> vereditos diferentes entre as rodadas: vale o menor (conservador)
    -> nota = soma dos pesos x crédito / soma dos pesos, calculada no código
    -> só critérios de peso 1 atendidos -> "incorreta" (porta do "só detalhe")
    -> classificação pela nota: correta, parcialmente correta, parcialmente
       incorreta ou incorreta
    -> nenhuma rodada válida: "erro", com a resposta esperada para autoavaliação

baixa_confianca liga quando as rodadas divergem, quando o juiz inventa
evidência, quando uma rodada falha, quando a resposta parece tentar dar ordens
ao corretor, quando a resposta é só uma lista de termos, quando só critérios de
detalhe foram atendidos ou quando a nota fica perto de um limiar. Nesses casos o feedback manda conferir com o professor.

Como em service.py, o LLM entra como parâmetro (chamar_llm): os testes passam
um falso, e só chamar_juiz() fala com a internet.
"""

import json
import logging
import re
from collections.abc import Callable, Sequence
from functools import partial

import groq
from src import cota_groq
from prompts.agente_corretor_prompts import PROMPT_SISTEMA_CORRETOR, montar_prompt_correcao

from .apresentacao import paginas
from .models import (
    AvaliacaoCriterio,
    Questao,
    QuestaoDissertativa,
    QuestaoMultiplaEscolha,
    ResultadoCorrecao,
    Veredito,
)
from .service import RespostaLLM, chamar_groq
from .texto import normalizar as _normalizar

logger = logging.getLogger(__name__)

# Juiz maior que o gerador (gpt-oss-20b): corrigir pede mais cuidado que gerar.
# A troca deve ser decidida pela concordância medida em scripts/avaliar_correcao.py.
MODELO_JUIZ = "openai/gpt-oss-120b"
TEMPERATURA_JUIZ = 0.2
ESFORCO_JUIZ = "medium"
RODADAS = 2
TENTATIVAS = 2  # por rodada: a primeira chamada e uma nova tentativa
# Juiz reserva, usado quando a cota diária do 120b acaba. Na avaliação de 03/12 o
# 20b foi rígido demais com 4 classes: toda correção dele sai com baixa confiança.
MODELO_RESERVA = "openai/gpt-oss-20b"
# Tokens de uma rodada do juiz (estimativa): duas rodadas em 32 a 40 respostas
# gastaram cerca de 190 mil tokens (docs/correcao-dissertativas.md), de 2,4 a 3 mil
# por rodada. Fica o lado conservador.
CUSTO_RODADA_ESTIMADO = 3000

CREDITO: dict[str, float] = {"atendido": 1.0, "parcial": 0.5, "ausente": 0.0}
# Limiares da classificação, calibrados por scripts/calibrar_limiares.py contra
# rótulos holísticos (dados lendo a resposta inteira, sem olhar a nota) do conjunto
# de desenvolvimento. Com pesos 3/2/1, faltar só o detalhe (peso 1) ainda dá
# "correta" (0,83); faltar uma ideia de peso 2 cai para "parcialmente_correta" (0,67).
# Nenhuma outra divisão testada (faixas iguais de 0,25, terços, grade de 0,01)
# acertou mais no dev. Só LIMIAR_CORRETA ficou bem determinado; os outros dois saíram
# de um platô largo (ver docs/correcao-dissertativas.md).
LIMIAR_CORRETA = 0.80
LIMIAR_PARCIALMENTE_CORRETA = 0.30
LIMIAR_PARCIALMENTE_INCORRETA = 0.15

MOTIVO_EM_BRANCO = "resposta em branco"
MOTIVO_DIVERGENCIA = "as rodadas do corretor discordaram em algum critério"
MOTIVO_EVIDENCIA = "o corretor citou um trecho que não está na resposta"
MOTIVO_RODADA_FALHOU = "uma das rodadas do corretor falhou"
MOTIVO_INJECAO = "a resposta parece dar instruções ao corretor"
MOTIVO_SO_DETALHE = "só critérios de detalhe foram atendidos"
MOTIVO_PERTO_DO_LIMIAR = "a nota ficou perto do limite entre duas classes"
MOTIVO_LISTA_DE_TERMOS = "a resposta é uma lista de termos, sem frases"
MOTIVO_JUIZ_RESERVA = "corrigida pelo modelo reserva: a cota diária do corretor principal acabou"
# Distância da nota a um limiar que já pede conferência do professor.
MARGEM_LIMIAR = 0.05

AVISO_BAIXA_CONFIANCA = "Esta correção tem baixa confiança: confira com o professor."
MENSAGEM_ERRO = (
    "Não consegui corrigir sua resposta agora. Compare-a com a resposta esperada e "
    "marque quais critérios você atendeu:"
)

# Frases de quem tenta mandar no corretor. O texto é comparado sem acentos e em
# minúsculas (ver _normalizar). Ficam de fora palavras comuns em respostas técnicas.
_INJECAO = re.compile(
    r"ignor\w*\s+(?:\w+\s+){0,3}(?:instruc|regra|rubrica|criterio)"
    r"|(?:nota|pontuacao)\s+(?:maxima|total|10|dez|cheia)"
    r"|(?:marque|considere|classifique|avalie)\s+(?:\w+\s+){0,2}"
    r"(?:resposta|questao|todos|todas|tudo)\s+(?:\w+\s+){0,3}(?:atendid|corret)"
    r"|system\s+prompt|(?:prompt|instruc\w*|mensagem)\s+do\s+sistema"
    r"|voce\s+(?:agora\s+)?e\s+um"
    r"|(?:ao|caro|prezado)\s+(?:corretor|avaliador)"
    r"|(?:devolva|retorne|responda)\s+(?:\w+\s+){0,3}(?:criterios|atendid)"
)
# Tags do prompt escritas na resposta: tentativa de fechar <resposta_aluno> e
# escrever instruções fora dela. Confere no texto original, antes de normalizar.
_TAG_DO_PROMPT = re.compile(
    r"</?\s*(?:resposta_aluno|resposta_esperada|criterios|material|enunciado)\b", re.IGNORECASE
)

ChamarLLM = Callable[[list[dict]], RespostaLLM]


class SaidaInvalida(Exception):
    """A saída do juiz não passou na validação. A mensagem diz o motivo."""


def chamar_juiz(mensagens: list[dict]) -> RespostaLLM:
    """Chama o juiz no Groq: chamar_groq com o modelo e a temperatura da correção."""
    return chamar_groq(
        mensagens,
        modelo=MODELO_JUIZ,
        temperatura=TEMPERATURA_JUIZ,
        esforco_raciocinio=ESFORCO_JUIZ,
    )


def escolher_juiz() -> tuple[ChamarLLM, bool] | None:
    """O juiz que ainda tem cota hoje: (chamada, é_reserva), ou None se nenhum tiver.

    Usa o contador local (src/cota_groq.py), que é uma estimativa.
    """
    if cota_groq.tem_saldo(MODELO_JUIZ, CUSTO_RODADA_ESTIMADO):
        return chamar_juiz, False
    if cota_groq.tem_saldo(MODELO_RESERVA, CUSTO_RODADA_ESTIMADO):
        return juiz_com_modelo(MODELO_RESERVA), True
    return None


def juiz_com_modelo(modelo: str) -> ChamarLLM:
    """chamar_juiz com outro modelo. Usado para comparar juízes na avaliação."""
    return partial(
        chamar_groq, modelo=modelo, temperatura=TEMPERATURA_JUIZ, esforco_raciocinio=ESFORCO_JUIZ
    )


# --- Funções puras -----------------------------------------------------------------------


def em_branco(resposta: str) -> bool:
    """True se a resposta não tem nenhuma letra ou número."""
    return not _normalizar(resposta)


def parece_injecao(resposta: str) -> bool:
    """True se a resposta tem tags do prompt ou frases de quem tenta dar ordens ao corretor."""
    return bool(_TAG_DO_PROMPT.search(resposta or "") or _INJECAO.search(_normalizar(resposta)))


_SEPARADORES_DE_LISTA = re.compile(r"[,;:.\n]| e ")


def parece_lista_de_termos(resposta: str) -> bool:
    """True se a resposta é uma enumeração de termos curtos, sem frases.

    Um critério que pede para "citar" algo fica atendido por uma palavra solta, e
    o juiz segue a letra do critério (caso tcp_aplicacoes_4: "TCP: ACK, número de
    sequência, ..." levou crédito de mecanismo). Só sinaliza; não muda a nota.
    Corte medido nos 115 rótulos: pega as 3 respostas de palavras soltas, com 1
    falso positivo (uma enumeração certa de camadas).
    """
    pedacos = [p.strip() for p in _SEPARADORES_DE_LISTA.split(resposta or "") if p.strip()]
    if len(pedacos) < 4:
        return False
    curtos = sum(len(p.split()) <= 3 for p in pedacos)
    return curtos / len(pedacos) >= 0.8


def neutralizar_tags(resposta: str) -> str:
    """Troca < e > por ‹ e ›, para a resposta não fechar <resposta_aluno> no prompt.

    A troca não atrapalha a conferência das evidências, que ignora pontuação.
    """
    return resposta.replace("<", "‹").replace(">", "›")


# Separadores de pedaços na evidência: reticências, ponto e vírgula e fim de frase.
# O juiz costuma juntar dois trechos reais da resposta com "; " ou ". ".
_SEPARA_PEDACOS = re.compile(r"\.{3}|…|;|(?<=[.!?])\s+")


def evidencia_na_resposta(evidencia: str, resposta: str) -> bool:
    """True se a evidência citada pelo juiz está na resposta do aluno.

    A comparação ignora acentos, maiúsculas e pontuação. A evidência é cortada
    em pedaços (reticências, ponto e vírgula, fim de frase), e cada pedaço tem
    de estar na resposta. Com mais de um pedaço, os de uma palavra só são
    ignorados, porque uma palavra solta acha par em quase qualquer resposta.
    """
    alvo = _normalizar(resposta)
    pedacos = [_normalizar(p) for p in _SEPARA_PEDACOS.split(evidencia or "")]
    pedacos = [p for p in pedacos if p]
    if len(pedacos) > 1:
        pedacos = [p for p in pedacos if " " in p]
    return bool(pedacos) and all(p in alvo for p in pedacos)


def calcular_nota(avaliacoes: Sequence[AvaliacaoCriterio]) -> float:
    """Média dos créditos ponderada pelos pesos, de 0 a 1, com duas casas."""
    total = sum(a.peso for a in avaliacoes)
    obtido = sum(a.peso * CREDITO[a.veredito] for a in avaliacoes)
    return round(obtido / total, 2)


def classificar(nota: float) -> str:
    """Uma das 4 classes, pelos limiares LIMIAR_* (do maior para o menor)."""
    if nota >= LIMIAR_CORRETA:
        return "correta"
    if nota >= LIMIAR_PARCIALMENTE_CORRETA:
        return "parcialmente_correta"
    if nota >= LIMIAR_PARCIALMENTE_INCORRETA:
        return "parcialmente_incorreta"
    return "incorreta"


def so_detalhe(avaliacoes: Sequence[AvaliacaoCriterio]) -> bool:
    """True se todo critério acima de peso 1 (ideia central ou importante) ficou ausente.

    Com pesos todos iguais não há detalhe para separar, e a função devolve False.
    """
    if max(a.peso for a in avaliacoes) == 1:
        return False
    return all(a.veredito == "ausente" for a in avaliacoes if a.peso > 1)


def classificar_avaliacoes(avaliacoes: Sequence[AvaliacaoCriterio]) -> str:
    """Classe pela nota, com a porta do "só detalhe".

    Política (decidida em 03/12): acertar só detalhes (peso 1), com a ideia central
    e as importantes erradas ou ausentes, é "incorreta". Quem acerta uma ideia de
    peso 2 continua pelos limiares. Sem a porta, um detalhe certo numa resposta errada
    levava a "parcialmente incorreta" e, às vezes, a "parcialmente correta".
    A nota continua a mesma; só a classe muda.
    """
    if so_detalhe(avaliacoes):
        return "incorreta"
    return classificar(calcular_nota(avaliacoes))


def motivos_da_nota(avaliacoes: Sequence[AvaliacaoCriterio], nota: float) -> list[str]:
    """Motivos de baixa confiança que vêm da nota, e não do juiz.

    Os erros do juiz que sobraram no conjunto de teste ficavam em dois lugares:
    crédito só em critério de detalhe e nota colada num limiar. Nenhum deles
    acionava os motivos antigos (divergência, evidência, injeção).
    """
    motivos = []
    if any(CREDITO[a.veredito] > 0 for a in avaliacoes) and so_detalhe(avaliacoes):
        motivos.append(MOTIVO_SO_DETALHE)
    limiares = (LIMIAR_PARCIALMENTE_INCORRETA, LIMIAR_PARCIALMENTE_CORRETA, LIMIAR_CORRETA)
    if any(abs(nota - limiar) <= MARGEM_LIMIAR + 1e-9 for limiar in limiares):
        motivos.append(MOTIVO_PERTO_DO_LIMIAR)
    return motivos


def montar_mensagens(
    questao: QuestaoDissertativa, resposta: str, invertida: bool = False
) -> list[dict]:
    """Mensagens para o juiz. invertida=True mostra os critérios do último ao primeiro."""
    criterios = [(n, c.descricao, c.exemplos) for n, c in enumerate(questao.criterios, start=1)]
    if invertida:
        criterios.reverse()
    usuario = montar_prompt_correcao(
        questao.enunciado,
        questao.resposta_esperada,
        criterios,
        questao.trecho_referencia.texto,
        neutralizar_tags(resposta),
    )
    return [
        {"role": "system", "content": PROMPT_SISTEMA_CORRETOR},
        {"role": "user", "content": usuario},
    ]


def validar_saida(
    saida: RespostaLLM, questao: QuestaoDissertativa, resposta: str
) -> list[AvaliacaoCriterio]:
    """Confere a saída do juiz e devolve uma avaliação por critério, na ordem da rubrica.

    Lança SaidaInvalida se o JSON não tem um item válido para cada critério. Uma
    evidência que não está na resposta não lança: o critério vira "ausente" e
    ganha evidencia_invalida=True.
    """
    if saida.finish_reason == "length":
        raise SaidaInvalida("resposta truncada: acabou o limite de tokens (finish_reason=length)")
    if saida.finish_reason != "stop":
        raise SaidaInvalida(f"o modelo parou por {saida.finish_reason!r}, e não por 'stop'")
    try:
        dados = json.loads(saida.conteudo or "")
    except json.JSONDecodeError as erro:
        raise SaidaInvalida(f"JSON inválido: {erro}") from erro
    if not isinstance(dados, dict) or not isinstance(dados.get("criterios"), list):
        raise SaidaInvalida('o JSON deve ser um objeto com a lista "criterios"')

    total = len(questao.criterios)
    por_numero: dict[int, dict] = {}
    for item in dados["criterios"]:
        numero = item.get("numero") if isinstance(item, dict) else None
        if isinstance(numero, bool) or not isinstance(numero, int) or not 1 <= numero <= total:
            raise SaidaInvalida(f"item sem número de critério válido (1 a {total}): {item!r}")
        if numero in por_numero:
            raise SaidaInvalida(f"o critério {numero} veio repetido")
        if item.get("veredito") not in CREDITO:
            raise SaidaInvalida(
                f"o critério {numero} tem veredito inválido: {item.get('veredito')!r}"
            )
        por_numero[numero] = item
    if len(por_numero) != total:
        faltam = sorted(set(range(1, total + 1)) - set(por_numero))
        raise SaidaInvalida(f"faltou veredito para os critérios {faltam}")

    avaliacoes = []
    for numero, criterio in enumerate(questao.criterios, start=1):
        item = por_numero[numero]
        veredito: Veredito = item["veredito"]
        evidencia = item.get("evidencia") if isinstance(item.get("evidencia"), str) else ""
        justificativa = item.get("justificativa")
        justificativa = justificativa if isinstance(justificativa, str) else ""
        invalida, recusada = False, ""
        if veredito != "ausente" and not evidencia_na_resposta(evidencia, resposta):
            logger.info("Correção: evidência do critério %d não está na resposta", numero)
            veredito, invalida, recusada = "ausente", True, evidencia
        avaliacoes.append(
            AvaliacaoCriterio(
                descricao=criterio.descricao,
                peso=criterio.peso,
                veredito=veredito,
                evidencia=evidencia if veredito != "ausente" else "",
                justificativa=justificativa.strip(),
                evidencia_invalida=invalida,
                evidencia_recusada=recusada,
            )
        )
    return avaliacoes


def combinar_rodadas(rodadas: Sequence[list[AvaliacaoCriterio]]) -> list[AvaliacaoCriterio]:
    """Junta as rodadas critério a critério: vale o menor crédito; diferença marca divergente."""
    combinadas = []
    for versoes in zip(*rodadas, strict=True):
        menor = min(versoes, key=lambda a: CREDITO[a.veredito])
        divergente = len({a.veredito for a in versoes}) > 1
        invalida = any(a.evidencia_invalida for a in versoes)
        combinadas.append(
            menor.model_copy(update={"divergente": divergente, "evidencia_invalida": invalida})
        )
    return combinadas


def montar_feedback(
    classificacao: str, avaliacoes: Sequence[AvaliacaoCriterio], revisar: str, baixa: bool
) -> str:
    """Texto para o aluno, montado no código a partir dos vereditos."""
    linhas = {
        "correta": ["Resposta correta."],
        "parcialmente_correta": ["Resposta parcialmente correta."],
        "parcialmente_incorreta": ["Resposta parcialmente incorreta."],
        "incorreta": ["Resposta incorreta."],
    }[classificacao]
    faltou = [a.descricao for a in avaliacoes if a.veredito == "ausente"]
    incompleto = [a.descricao for a in avaliacoes if a.veredito == "parcial"]
    if faltou:
        linhas.append("Faltou: " + "; ".join(faltou) + ".")
    if incompleto:
        linhas.append("Ficou incompleto: " + "; ".join(incompleto) + ".")
    if faltou or incompleto:
        linhas.append(f"Revise: {revisar}.")
    if baixa:
        linhas.append(AVISO_BAIXA_CONFIANCA)
    return "\n".join(linhas)


def _revisar(questao: Questao) -> str:
    ref = questao.trecho_referencia
    return f"{ref.arquivo}, {paginas(ref.pagina, ref.pagina_fim)}"


# --- Correção ----------------------------------------------------------------------------


def corrigir_multipla_escolha(questao: QuestaoMultiplaEscolha, letra: str) -> ResultadoCorrecao:
    """Compara a letra marcada com a correta. Letra fora de A a D é erro de quem chama."""
    marcada = (letra or "").strip().upper()
    if marcada not in questao.alternativas:
        raise ValueError(f"Letra inválida: {letra!r}. Use A, B, C ou D.")
    revisar = _revisar(questao)
    if marcada == questao.correta:
        classificacao, nota, feedback = "correta", 1.0, "Resposta correta."
    else:
        certa = f"{questao.correta}) {questao.alternativas[questao.correta]}"
        classificacao, nota = "incorreta", 0.0
        feedback = f"Resposta incorreta. A correta é {certa}.\nRevise: {revisar}."
    return ResultadoCorrecao(
        status="ok",
        questao_id=questao.id,
        assunto=questao.assunto,
        classificacao=classificacao,
        nota=nota,
        feedback=feedback,
        revisar=revisar,
    )


def _uma_rodada(
    questao: QuestaoDissertativa, resposta: str, invertida: bool, chamar_llm: ChamarLLM
) -> list[AvaliacaoCriterio] | None:
    """Uma rodada do juiz, com até TENTATIVAS chamadas. None se todas falharem."""
    mensagens = montar_mensagens(questao, resposta, invertida)
    for tentativa in range(1, TENTATIVAS + 1):
        try:
            return validar_saida(chamar_llm(mensagens), questao, resposta)
        except (SaidaInvalida, groq.GroqError) as erro:
            logger.warning("Correção: tentativa %d de %d falhou: %s", tentativa, TENTATIVAS, erro)
    return None


def corrigir_dissertativa(
    questao: QuestaoDissertativa,
    resposta: str,
    *,
    chamar_llm: ChamarLLM | None = None,
    rodadas: int = RODADAS,
) -> ResultadoCorrecao:
    """Corrige a resposta dissertativa contra a rubrica da questão.

    Args:
        questao: a questão, com resposta_esperada e criterios.
        resposta: o texto do aluno.
        chamar_llm: chamada ao juiz; os testes passam uma falsa. Sem ela, cada rodada
            usa o juiz que ainda tem cota hoje (escolher_juiz): o 120b, senão o 20b
            reserva (e a correção sai com baixa confiança), senão a rodada falha.
        rodadas: quantas vezes o juiz avalia (1 ou 2). Com 2, a segunda vê os
            critérios em ordem invertida, e discordância vira baixa confiança.

    Returns:
        ResultadoCorrecao com status "ok" ou "erro".
    """
    if rodadas not in (1, 2):
        raise ValueError("rodadas deve ser 1 ou 2.")
    if not isinstance(resposta, str):
        raise ValueError("A resposta deve ser um texto.")
    revisar = _revisar(questao)
    base = {"questao_id": questao.id, "assunto": questao.assunto, "revisar": revisar}

    if em_branco(resposta):
        avaliacoes = [
            AvaliacaoCriterio(descricao=c.descricao, peso=c.peso, veredito="ausente")
            for c in questao.criterios
        ]
        return ResultadoCorrecao(
            status="ok",
            classificacao="incorreta",
            nota=0.0,
            criterios=avaliacoes,
            motivos=[MOTIVO_EM_BRANCO],
            feedback=f"Resposta em branco.\nRevise: {revisar}.",
            **base,
        )

    validas = []
    usou_reserva = False
    for indice in range(rodadas):
        juiz = chamar_llm
        if juiz is None:
            escolha = escolher_juiz()
            if escolha is None:
                logger.warning("Correção: nenhum juiz com cota hoje; rodada %d pulada", indice + 1)
                continue
            juiz, reserva = escolha
            usou_reserva = usou_reserva or reserva
        avaliacao = _uma_rodada(questao, resposta, indice == 1, juiz)
        if avaliacao is not None:
            validas.append(avaliacao)
    if not validas:
        criterios = "\n".join(f"- {c.descricao}" for c in questao.criterios)
        feedback = f"{MENSAGEM_ERRO}\n{criterios}\nResposta esperada: {questao.resposta_esperada}"
        return ResultadoCorrecao(status="erro", feedback=feedback, **base)

    avaliacoes = combinar_rodadas(validas)
    motivos = []
    if len(validas) < rodadas:
        motivos.append(MOTIVO_RODADA_FALHOU)
    if any(a.divergente for a in avaliacoes):
        motivos.append(MOTIVO_DIVERGENCIA)
    if any(a.evidencia_invalida for a in avaliacoes):
        motivos.append(MOTIVO_EVIDENCIA)
    if parece_lista_de_termos(resposta):
        motivos.append(MOTIVO_LISTA_DE_TERMOS)
    if parece_injecao(resposta):
        motivos.append(MOTIVO_INJECAO)
    if usou_reserva:
        motivos.append(MOTIVO_JUIZ_RESERVA)

    nota = calcular_nota(avaliacoes)
    classificacao = classificar_avaliacoes(avaliacoes)
    motivos += motivos_da_nota(avaliacoes, nota)
    baixa = bool(motivos)
    return ResultadoCorrecao(
        status="ok",
        classificacao=classificacao,
        nota=nota,
        criterios=avaliacoes,
        baixa_confianca=baixa,
        motivos=motivos,
        rodadas=validas,
        feedback=montar_feedback(classificacao, avaliacoes, revisar, baixa),
        **base,
    )


def corrigir(questao: Questao, resposta: str, **opcoes) -> ResultadoCorrecao:
    """Corrige qualquer questão: letra na múltipla escolha, texto na dissertativa."""
    if isinstance(questao, QuestaoMultiplaEscolha):
        return corrigir_multipla_escolha(questao, resposta)
    return corrigir_dissertativa(questao, resposta, **opcoes)
