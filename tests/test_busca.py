# tests/test_busca.py
"""Testes offline do filtro por categoria em src.rag.busca.

Usa uma coleção do ChromaDB em memória (sem data/chroma) e embeddings fixos
(sem carregar o modelo E5).
"""

import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pytest  # noqa: E402

from src.rag import busca  # noqa: E402

CURSO = 93527
OUTRO_CURSO = 93511


@pytest.fixture
def colecao(monkeypatch):
    import chromadb
    from chromadb.config import Settings

    cliente = chromadb.EphemeralClient(settings=Settings(anonymized_telemetry=False))
    col = cliente.create_collection(f"teste_{uuid.uuid4().hex}", metadata={"hnsw:space": "cosine"},
                                    embedding_function=None)
    chunks = [
        ("s1", "aula03.pdf", "slides", CURSO, [1.0, 0.0, 0.0]),
        ("s2", "aula04.pdf", "slides", CURSO, [0.9, 0.1, 0.0]),
        ("l1", "lista_exercicios_01.pdf", "listas", CURSO, [0.99, 0.01, 0.0]),
        ("t1", "roteiro.pdf", "trabalho", CURSO, [0.95, 0.05, 0.0]),
        ("x1", "pmbok.pdf", "livros", OUTRO_CURSO, [1.0, 0.0, 0.0]),
    ]
    col.add(
        ids=[c[0] for c in chunks],
        documents=[f"texto {c[0]}" for c in chunks],
        embeddings=[c[4] for c in chunks],
        metadatas=[{"arquivo": c[1], "pagina": 1, "pagina_fim": 1, "course_id": c[3],
                    "caracteres": 10, "categoria": c[2]} for c in chunks],
    )
    monkeypatch.setattr(busca, "obter_colecao", lambda nome: col)
    monkeypatch.setattr(busca, "embedding_query", lambda texto: [1.0, 0.0, 0.0])
    return col


def test_filtro_where_sem_categorias():
    assert busca.filtro_where(CURSO) == {"course_id": CURSO}
    assert busca.filtro_where(CURSO, None) == {"course_id": CURSO}


def test_filtro_where_com_categorias():
    assert busca.filtro_where(CURSO, ["slides", "listas"]) == {"$and": [
        {"course_id": CURSO},
        {"categoria": {"$in": ["slides", "listas"]}},
    ]}


def test_sem_categorias_busca_todas_do_curso(colecao):
    trechos = busca.buscar("pergunta", CURSO, k=10)
    assert {t["arquivo"] for t in trechos} == {
        "aula03.pdf", "aula04.pdf", "lista_exercicios_01.pdf", "roteiro.pdf"}


def test_categorias_slides_so_traz_slides(colecao):
    trechos = busca.buscar("pergunta", CURSO, k=10, categorias=["slides"])
    assert [t["arquivo"] for t in trechos] == ["aula03.pdf", "aula04.pdf"]


def test_varias_categorias(colecao):
    trechos = busca.buscar("pergunta", CURSO, k=10, categorias=["listas", "slides"])
    assert {t["arquivo"] for t in trechos} == {"aula03.pdf", "aula04.pdf", "lista_exercicios_01.pdf"}


def test_filtro_nao_vaza_outro_curso(colecao):
    assert busca.buscar("pergunta", CURSO, k=10, categorias=["livros"]) == []


def test_k_limita_depois_do_filtro(colecao):
    # Sem filtro, a lista (0.99) ficaria em 2º; com o filtro, o 2º é aula04.
    trechos = busca.buscar("pergunta", CURSO, k=2, categorias=["slides"])
    assert [t["arquivo"] for t in trechos] == ["aula03.pdf", "aula04.pdf"]


@pytest.mark.parametrize("categorias", [[], "slides", [""], [None]])
def test_categorias_invalidas(colecao, categorias):
    with pytest.raises(ValueError):
        busca.buscar("pergunta", CURSO, k=3, categorias=categorias)


# --- amostrar_material: trechos sem pergunta (tema vazio ou arquivo escolhido) ---------


@pytest.fixture
def material(monkeypatch):
    import chromadb
    from chromadb.config import Settings

    cliente = chromadb.EphemeralClient(settings=Settings(anonymized_telemetry=False))
    col = cliente.create_collection(f"amostra_{uuid.uuid4().hex}", embedding_function=None)
    chunks = [(f"a{p}", "aula01.pdf", "slides", CURSO, p) for p in range(1, 9)]
    chunks += [(f"l{p}", "lista01.pdf", "listas", CURSO, p) for p in range(1, 4)]
    chunks += [("t1", "roteiro.pdf", "trabalho", CURSO, 1), ("x1", "outro.pdf", "slides", OUTRO_CURSO, 1)]
    col.add(
        ids=[c[0] for c in chunks],
        embeddings=[[1.0, 0.0, 0.0]] * len(chunks),
        documents=[f"texto {c[0]}" for c in chunks],
        metadatas=[{"arquivo": c[1], "categoria": c[2], "course_id": c[3], "pagina": c[4],
                    "pagina_fim": c[4]} for c in chunks],
    )
    monkeypatch.setattr(busca, "obter_colecao", lambda nome: col)
    return col


def test_amostra_alterna_entre_arquivos_e_respeita_k(material):
    amostra = busca.amostrar_para_gerador(CURSO, 4)
    assert [t["arquivo"] for t in amostra] == ["aula01.pdf", "lista01.pdf"] * 2
    assert all(t["score"] == 1.0 and t["texto"] for t in amostra)


def test_amostra_espalha_as_paginas(material):
    paginas = [t["pagina"] for t in busca.amostrar_material(CURSO, 3, arquivos=["aula01.pdf"])]
    assert paginas[0] == 5 and len(set(paginas)) == 3  # começa no meio, não na página 1


def test_amostra_filtra_categoria_curso_e_arquivo(material):
    todos = busca.amostrar_para_gerador(CURSO, 50)
    assert {t["arquivo"] for t in todos} == {"aula01.pdf", "lista01.pdf"}  # sem trabalho
    assert len(todos) == 11
    assert busca.amostrar_para_gerador(CURSO, 5, arquivos=["nao_existe.pdf"]) == []
    assert busca.amostrar_para_gerador(OUTRO_CURSO, 5, arquivos=["aula01.pdf"]) == []


def test_amostra_sem_colecao(monkeypatch):
    monkeypatch.setattr(busca, "obter_colecao", lambda nome: None)
    assert busca.amostrar_material(CURSO, 5) == []


@pytest.mark.parametrize("k", [0, -1, 2.5, True])
def test_amostra_k_invalido(material, k):
    with pytest.raises(ValueError):
        busca.amostrar_material(CURSO, k)
