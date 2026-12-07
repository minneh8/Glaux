"""Busca de trechos relevantes para uma pergunta.

Interface pública consumida pelos agentes:

    buscar(pergunta: str, course_id: int, k: int = 5,
           categorias: list[str] | None = None) -> list[dict]

`categorias` restringe a busca às categorias de material do Agente Canvas
(metadata "categoria" dos chunks: slides, listas, trabalho, livros, outros).
O Tutor usa ["slides"]; o Gerador usa listas, slides e livros.

Cada item retornado tem as chaves:
    texto      (str)   conteúdo do trecho
    arquivo    (str)   nome do PDF de origem
    pagina     (int)   primeira página do trecho no PDF (começando em 1)
    pagina_fim (int)   última página do trecho
    score      (float) similaridade de cosseno (1 - distância); maior = mais relevante

Os itens vêm ordenados por score decrescente, com no máximo k elementos.

Busca vetorial pura no ChromaDB (data/chroma/), filtrada por course_id.
Ainda não há busca híbrida, reranking nem score mínimo: os k mais próximos
voltam sempre, mesmo quando a pergunta não tem relação com o material.
"""

import logging

from .embeddings import embedding_query
from .indexacao import obter_colecao

logger = logging.getLogger(__name__)

# Coleção usada por buscar(). rag_j1_s0 (A) = chunks de 1 página, sem
# sobreposição. Escolhida pela avaliação (scripts/avaliar.py, curso 93527,
# 18 perguntas com resposta): com k=5, A teve Recall@5 de 0,778 e MRR de
# 0,657, contra 0,778 e 0,611 de rag_j3_s1 (B), e cita 1 página por resultado
# (B cita cerca de 3,6). Com k=3, A também ficou à frente (0,778 contra 0,667).
COLECAO_PADRAO = "rag_j1_s0"


def _validar(pergunta: str, k: int, categorias) -> None:
    if not isinstance(pergunta, str) or not pergunta.strip():
        raise ValueError("A pergunta não pode ser vazia.")
    if k <= 0:
        raise ValueError("k deve ser maior que zero.")
    if categorias is not None:
        if isinstance(categorias, str) or not categorias \
                or not all(isinstance(c, str) and c for c in categorias):
            raise ValueError("categorias deve ser uma lista não vazia de nomes de categoria.")


def filtro_where(course_id: int, categorias=None) -> dict:
    """Filtro do Chroma: só course_id, ou $and de course_id e categoria $in."""
    if not categorias:
        return {"course_id": course_id}
    return {"$and": [
        {"course_id": course_id},
        {"categoria": {"$in": list(categorias)}},
    ]}


def buscar_na_colecao(pergunta: str, course_id: int, k: int, colecao: str,
                      categorias: list[str] | None = None) -> list[dict]:
    """Como buscar(), mas na coleção indicada. Útil para comparar configurações."""
    _validar(pergunta, k, categorias)

    col = obter_colecao(colecao)
    indexado = col is not None and col.get(
        where={"course_id": course_id}, limit=1, include=[])["ids"]
    if not indexado:
        logger.warning("Curso %s não está indexado na coleção %s.", course_id, colecao)
        return []

    resultado = col.query(
        query_embeddings=[embedding_query(pergunta.strip())],
        n_results=k,
        where=filtro_where(course_id, categorias),
        include=["documents", "metadatas", "distances"],
    )
    if categorias and not resultado["ids"][0]:
        logger.warning("Curso %s sem chunks das categorias %s na coleção %s.",
                       course_id, list(categorias), colecao)
    trechos = [
        {
            "texto": texto,
            "arquivo": meta["arquivo"],
            "pagina": meta["pagina"],
            "pagina_fim": meta["pagina_fim"],
            "score": 1 - distancia,
        }
        for texto, meta, distancia in zip(
            resultado["documents"][0], resultado["metadatas"][0], resultado["distances"][0])
    ]
    trechos.sort(key=lambda t: t["score"], reverse=True)
    return trechos


def buscar(pergunta: str, course_id: int, k: int = 5,
           categorias: list[str] | None = None) -> list[dict]:
    """Retorna os k trechos mais relevantes para a pergunta na disciplina.

    Args:
        pergunta: texto da pergunta do estudante. Não pode ser vazio.
        course_id: id da disciplina no Canvas.
        k: quantidade máxima de trechos retornados. Deve ser maior que zero.
        categorias: se informado, só trechos dessas categorias (ex.: ["slides"]).
            None (padrão) busca em todas.

    Returns:
        Lista de dicts com as chaves texto, arquivo, pagina, pagina_fim e
        score, ordenada por score decrescente. Lista vazia (com aviso no log)
        se o curso não estiver indexado em COLECAO_PADRAO.

    Raises:
        ValueError: se a pergunta for vazia (ou só espaços), se k <= 0 ou se
            categorias não for uma lista não vazia de strings.
    """
    return buscar_na_colecao(pergunta, course_id, k, COLECAO_PADRAO, categorias)


def buscar_para_gerador(pergunta: str, course_id: int, k: int = 5) -> list[dict]:
    """Recupera listas de exercícios e material de estudo da disciplina."""
    return buscar(pergunta, course_id, k=k, categorias=["listas", "slides", "livros"])


CATEGORIAS_GERADOR = ["listas", "slides", "livros"]


def amostrar_material(course_id: int, k: int, arquivos: list[str] | None = None,
                      categorias: list[str] | None = None, colecao: str = COLECAO_PADRAO,
                      ) -> list[dict]:
    """Trechos espalhados pelo material do curso, sem pergunta (sem embedding).

    Para gerar questões sem tema (todo o material) ou sobre um arquivo escolhido.
    Pega os chunks pelo filtro do Chroma e escolhe até k em rodízio entre os
    arquivos, com páginas espaçadas dentro de cada arquivo, para a amostra não
    ficar presa ao começo do primeiro PDF. Mesmo formato de buscar(), com
    score 1.0 (não houve consulta). Determinístico: a mesma coleção dá a mesma
    amostra.
    """
    if not isinstance(k, int) or isinstance(k, bool) or k < 1:
        raise ValueError("k deve ser um inteiro maior que zero.")
    col = obter_colecao(colecao)
    if col is None:
        logger.warning("Coleção %s não existe.", colecao)
        return []
    where = filtro_where(course_id, categorias)
    if arquivos:
        where = {"$and": [*where.get("$and", [where]), {"arquivo": {"$in": list(arquivos)}}]}
    resultado = col.get(where=where, include=["documents", "metadatas"])
    por_arquivo: dict[str, list[dict]] = {}
    for texto, meta in zip(resultado["documents"], resultado["metadatas"], strict=True):
        if not str(texto or "").strip():
            continue
        por_arquivo.setdefault(meta["arquivo"], []).append({
            "texto": texto,
            "arquivo": meta["arquivo"],
            "pagina": meta["pagina"],
            "pagina_fim": meta["pagina_fim"],
            "score": 1.0,
        })
    filas = []
    for nome in sorted(por_arquivo):
        trechos = sorted(por_arquivo[nome], key=lambda t: t["pagina"])
        filas.append(_espalhar(trechos))
    amostra: list[dict] = []
    while len(amostra) < k and any(filas):
        for fila in filas:
            if fila and len(amostra) < k:
                amostra.append(fila.pop(0))
    return amostra


def _espalhar(trechos: list[dict]) -> list[dict]:
    """Ordem que alterna entre partes distantes do arquivo: meio, quartos, oitavos..."""
    ordem, vistos = [], set()
    passo = len(trechos)
    while passo >= 1:
        for i in range(passo // 2, len(trechos), max(passo, 1)):
            if i not in vistos:
                vistos.add(i)
                ordem.append(trechos[i])
        if passo == 1:
            break
        passo //= 2
    ordem += [t for i, t in enumerate(trechos) if i not in vistos]
    return ordem


def amostrar_para_gerador(course_id: int, k: int, arquivos: list[str] | None = None,
                          ) -> list[dict]:
    """Amostra só de listas, slides e livros, como buscar_para_gerador."""
    return amostrar_material(course_id, k, arquivos=arquivos, categorias=CATEGORIAS_GERADOR)
