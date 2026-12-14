"""Modelos de dados do gerador de questões.

Pydantic valida os dados na hora de criar o objeto: se algo não bate (campo
vazio, chave faltando, valor fora da lista), lança ValidationError dizendo o
quê. É assim que o código confere a saída do LLM sem confiar nela.
"""

from typing import Annotated, Literal, Self

from pydantic import BaseModel, Field, StringConstraints, field_validator, model_validator

LETRAS = ("A", "B", "C", "D")

Dificuldade = Literal["facil", "medio", "dificil"]

Letra = Literal["A", "B", "C", "D"]

# Texto com pelo menos um caractere visível. Os espaços nas pontas são removidos.
TextoNaoVazio = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class TrechoReferencia(BaseModel):
    """Trecho do material que sustenta a questão.

    Arquivo, páginas e texto vêm do RAG. O LLM só indica arquivo e página
    (a primeira); pagina_fim e o texto são copiados do trecho original pelo
    código. Um trecho pode ocupar várias páginas: vai de pagina a pagina_fim.
    """

    arquivo: TextoNaoVazio
    pagina: int = Field(ge=1)
    pagina_fim: int = Field(ge=1)
    texto: TextoNaoVazio

    @model_validator(mode="after")
    def _paginas_em_ordem(self) -> Self:
        if self.pagina_fim < self.pagina:
            raise ValueError("pagina_fim não pode ser menor que pagina")
        return self


class QuestaoMultiplaEscolha(BaseModel):
    """Questão com 4 alternativas (A a D) e uma única correta."""

    id: TextoNaoVazio
    tipo: Literal["multipla_escolha"]
    enunciado: TextoNaoVazio
    alternativas: dict[Letra, TextoNaoVazio]
    correta: Letra
    assunto: TextoNaoVazio
    trecho_referencia: TrechoReferencia
    # Preenchidos pelo código, nunca pelo LLM: alerta da checagem para o aluno,
    # nível pedido e tema do pedido (o simulado de revisão mistura temas).
    aviso: str | None = None
    dificuldade: Dificuldade | None = None
    tema: str | None = None

    @field_validator("alternativas")
    @classmethod
    def _exatamente_a_ate_d(cls, alternativas: dict[str, str]) -> dict[str, str]:
        if set(alternativas) != set(LETRAS):
            raise ValueError("as alternativas devem ser exatamente A, B, C e D")
        textos = [texto.casefold() for texto in alternativas.values()]
        if len(set(textos)) != len(textos):
            raise ValueError("há alternativas com o mesmo texto")
        return {letra: alternativas[letra] for letra in LETRAS}


MAX_CRITERIOS = 5


class Criterio(BaseModel):
    """Um item da rubrica: UMA ideia que a resposta do aluno precisa conter.

    descricao traz só a exigência mínima. Detalhes, formas aceitas e casos
    particulares vão em exemplos: o juiz os recebe como "aceite também", nunca
    como exigência. Juntar duas exigências numa descrição ("X e Y", "X (com Y)")
    fazia o juiz tirar ponto de resposta certa (ver docs/correcao-dissertativas.md).

    O peso (1 a 3) diz quanto o item vale na nota. A nota é calculada no código
    (ver correcao.py), nunca pedida ao LLM.
    """

    descricao: TextoNaoVazio
    peso: int = Field(ge=1, le=3)
    exemplos: list[TextoNaoVazio] = Field(default_factory=list, max_length=4)


class QuestaoDissertativa(BaseModel):
    """Questão aberta, com a rubrica criada junto com ela.

    resposta_esperada e criterios são escritos pelo LLM na geração, a partir do
    trecho_referencia. Ficam prontos antes de o aluno responder: na correção, o
    juiz só confere a resposta contra eles e não inventa critério novo.
    """

    id: TextoNaoVazio
    tipo: Literal["dissertativa"]
    enunciado: TextoNaoVazio
    assunto: TextoNaoVazio
    resposta_esperada: TextoNaoVazio
    criterios: list[Criterio] = Field(min_length=2, max_length=MAX_CRITERIOS)
    trecho_referencia: TrechoReferencia
    dificuldade: Dificuldade | None = None  # preenchido pelo código
    tema: str | None = None  # preenchido pelo código

    @field_validator("criterios")
    @classmethod
    def _criterios_distintos(cls, criterios: list[Criterio]) -> list[Criterio]:
        textos = [c.descricao.casefold() for c in criterios]
        if len(set(textos)) != len(textos):
            raise ValueError("há critérios com o mesmo texto")
        return criterios


# União discriminada: o Pydantic olha o campo "tipo" para escolher a classe.
Questao = Annotated[QuestaoMultiplaEscolha | QuestaoDissertativa, Field(discriminator="tipo")]


class ResultadoGeracao(BaseModel):
    """O que gerar_questoes devolve.

    status "ok": questoes traz as questões validadas; mensagem, se houver, avisa que
    vieram menos questões que o pedido (ver service.MENSAGEM_PARCIAL).
    status "sem_material" ou "erro": questoes vazia e mensagem para o aluno.
    """

    status: Literal["ok", "sem_material", "erro"]
    questoes: list[Questao] = Field(default_factory=list)
    mensagem: str | None = None
    # Temas reescritos com termos do material, quando o tema foi barrado por ter
    # palavras que o material não usa (ver service.sugerir_temas).
    sugestoes: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _status_coerente(self) -> Self:
        if self.status == "ok" and not self.questoes:
            raise ValueError('status "ok" precisa de pelo menos uma questão')
        if self.status != "ok" and self.questoes:
            raise ValueError(f'status "{self.status}" não pode trazer questões')
        if self.status != "ok" and not self.mensagem:
            raise ValueError(f'status "{self.status}" precisa de mensagem para o aluno')
        return self


# --- Correção (ver correcao.py) ---

Veredito = Literal["atendido", "parcial", "ausente"]
# Múltipla escolha só usa "correta" e "incorreta".
Classificacao = Literal["correta", "parcialmente_correta", "parcialmente_incorreta", "incorreta"]


class AvaliacaoCriterio(BaseModel):
    """Veredito de um critério da rubrica para a resposta do aluno.

    divergente: as rodadas do juiz deram vereditos diferentes; vale o menor.
    evidencia_invalida: o juiz citou um trecho que não está na resposta do aluno;
    o critério virou "ausente" no código.
    """

    descricao: TextoNaoVazio
    peso: int = Field(ge=1, le=3)
    veredito: Veredito
    evidencia: str = ""
    justificativa: str = ""
    divergente: bool = False
    evidencia_invalida: bool = False
    evidencia_recusada: str = ""  # o trecho que o juiz citou e não está na resposta


class ResultadoCorrecao(BaseModel):
    """O que corrigir() devolve.

    status "ok": classificacao e nota preenchidas (nota de 0 a 1).
    status "erro": o juiz falhou; classificacao e nota ficam None e o feedback
    traz a resposta esperada e os critérios, para o aluno se autoavaliar.
    baixa_confianca: a correção deve ser conferida com o professor; motivos diz
    por quê.
    """

    status: Literal["ok", "erro"]
    questao_id: TextoNaoVazio
    assunto: TextoNaoVazio
    classificacao: Classificacao | None = None
    nota: float | None = Field(default=None, ge=0, le=1)
    criterios: list[AvaliacaoCriterio] = Field(default_factory=list)
    baixa_confianca: bool = False
    motivos: list[str] = Field(default_factory=list)
    # Vereditos de cada rodada do juiz, antes de combinar. Para diagnóstico e
    # revisão do professor; o aluno vê só criterios e feedback.
    rodadas: list[list[AvaliacaoCriterio]] = Field(default_factory=list)
    feedback: TextoNaoVazio
    revisar: TextoNaoVazio

    @model_validator(mode="after")
    def _status_coerente(self) -> Self:
        if self.status == "ok" and (self.classificacao is None or self.nota is None):
            raise ValueError('status "ok" precisa de classificacao e nota')
        if self.status == "erro" and (self.classificacao is not None or self.nota is not None):
            raise ValueError('status "erro" não pode trazer classificacao nem nota')
        return self
