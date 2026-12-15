"""Checagem das questões geradas, sem chamar LLM.

Roda depois da validação de formato (service.validar_saida) e antes de aceitar a
questão. Três regras:

- enunciado repetido (texto igual depois de normalizar, ou significado quase
  igual pelo E5) em relação às questões já aceitas ou ao histórico: descartada;
- múltipla escolha com duas alternativas quase iguais (E5): descartada;
- múltipla escolha cuja alternativa correta não tem nenhuma palavra de conteúdo
  do trecho: aceita, com um aviso para o aluno. Paráfrase legítima também cai
  nesta regra, por isso ela não descarta.

As descartadas são repostas pela 2ª chamada de gerar_questoes (cortar e completar).
O E5 entra como parâmetro (embutir): os testes passam um falso.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from itertools import combinations

from .models import Questao, QuestaoMultiplaEscolha
from .texto import normalizar

Embutir = Callable[[list[str]], list[list[float]]]

# Cortes de similaridade de cosseno do E5 (vetores normalizados), medidos nas 42
# questões de múltipla escolha e 180 pares de enunciados da avaliação de 09/12
# (avaliacao/gerador_resultados_antes.md). O E5 comprime tudo: pares de enunciados
# DIFERENTES no mesmo simulado foram de 0,858 a 0,979, e alternativas legítimas
# ("Camada de Rede" x "Camada de Enlace") chegaram a 0,977. Nenhum par repetido de
# verdade apareceu. Os cortes ficam acima de todo par legítimo medido: só pegam texto
# quase idêntico. A proteção principal contra repetição é o texto normalizado igual.
CORTE_ENUNCIADO = 0.985
CORTE_ALTERNATIVAS = 0.985

AVISO_CORRETA_SEM_APOIO = (
    "A alternativa correta não usa nenhum termo do material citado. "
    "Confira a fonte antes de confiar nesta questão."
)

# Palavras curtas ou comuns demais para mostrar apoio no trecho.
TAMANHO_MINIMO = 4
_STOPWORDS = frozenset(
    """
    para pela pelo pelas pelos como mais menos entre sobre sem com uma umas uns
    esse essa esses essas este esta estes estas isso isto aquele aquela aquilo
    quando onde qual quais quem porque pois cada todo toda todos todas outro
    outra outros outras mesmo mesma tambem apenas ainda muito muita muitos
    muitas sendo seja sejam ser sao esta estao foram fazer feito podem pode
    deve devem tem tendo havia sempre nunca nenhum nenhuma algum alguma
    """.split()
)


@dataclass(frozen=True)
class ResultadoChecagem:
    aprovadas: list[Questao]
    descartes: list[str]


def palavras_de_conteudo(texto: str) -> set[str]:
    """Palavras normalizadas com TAMANHO_MINIMO letras ou mais, fora as comuns, e números."""
    return {
        p
        for p in normalizar(texto).split()
        if p.isdigit() or (len(p) >= TAMANHO_MINIMO and p not in _STOPWORDS)
    }


def correta_sem_apoio(questao: QuestaoMultiplaEscolha) -> bool:
    """True se a alternativa correta não divide nenhuma palavra de conteúdo com o trecho."""
    correta = palavras_de_conteudo(questao.alternativas[questao.correta])
    return bool(correta) and not correta & palavras_de_conteudo(questao.trecho_referencia.texto)


def _cosseno(a: Sequence[float], b: Sequence[float]) -> float:
    return sum(x * y for x, y in zip(a, b, strict=True))


def maior_similaridade_alternativas(
    questao: QuestaoMultiplaEscolha, embutir: Embutir
) -> float:
    """Maior cosseno entre dois textos de alternativas da questão."""
    vetores = embutir(list(questao.alternativas.values()))
    return max(_cosseno(a, b) for a, b in combinations(vetores, 2))


def checar(
    novas: Sequence[Questao],
    ja_aceitas: Sequence[Questao],
    *,
    embutir: Embutir,
    historico: Sequence[str] = (),
) -> ResultadoChecagem:
    """Aplica as três regras às novas questões, na ordem, e devolve as aprovadas.

    Args:
        novas: questões que passaram na validação de formato.
        ja_aceitas: questões já aceitas neste simulado.
        embutir: função que devolve o embedding normalizado de cada texto (o E5).
        historico: enunciados de simulados anteriores do mesmo curso e tema.
    """
    if not novas:
        return ResultadoChecagem(aprovadas=[], descartes=[])
    anteriores = [q.enunciado for q in ja_aceitas] + list(historico)
    vetores = embutir([q.enunciado for q in novas] + anteriores)
    vetores_novas, vetores_anteriores = vetores[: len(novas)], vetores[len(novas) :]
    textos_vistos = {normalizar(t) for t in anteriores}

    aprovadas, descartes = [], []
    vetores_aprovadas: list[Sequence[float]] = []
    for questao, vetor in zip(novas, vetores_novas, strict=True):
        texto = normalizar(questao.enunciado)
        comparar = list(vetores_anteriores) + vetores_aprovadas
        if texto in textos_vistos or any(
            _cosseno(vetor, outro) >= CORTE_ENUNCIADO for outro in comparar
        ):
            descartes.append(f"a questão {questao.id} repete o enunciado de outra")
            continue
        if isinstance(questao, QuestaoMultiplaEscolha):
            similaridade = maior_similaridade_alternativas(questao, embutir)
            if similaridade >= CORTE_ALTERNATIVAS:
                descartes.append(f"a questão {questao.id} tem alternativas quase iguais "
                                 f"(similaridade {similaridade:.3f})")
                continue
            if correta_sem_apoio(questao):
                questao = questao.model_copy(update={"aviso": AVISO_CORRETA_SEM_APOIO})
        aprovadas.append(questao)
        vetores_aprovadas.append(vetor)
        textos_vistos.add(texto)
    return ResultadoChecagem(aprovadas=aprovadas, descartes=descartes)
