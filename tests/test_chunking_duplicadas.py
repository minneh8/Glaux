"""filtrar_paginas: página copiada de outro PDF fica uma vez; capa da disciplina sai."""

from src.rag.chunking import filtrar_paginas

RODAPE = "Computer Networks, Fifth Edition by Andrew Tanenbaum and David Wetherall"
CAPA = "21813 - Fundamentos de Comunicação de Dados e Redes de Computadores"


def pagina(arquivo, numero, *linhas):
    return {"texto": "\n".join(linhas), "arquivo": arquivo, "pagina": numero, "course_id": 1}


def conteudo(n):
    return (f"Linhas de energia elétrica número {n}.",
            f"Uma rede de dados que usa a fiação elétrica doméstica {n}.")


def motivos(descartadas):
    return {(d["arquivo"], d["pagina"]): d["motivo"] for d in descartadas}


def test_pagina_copiada_em_outro_pdf_fica_so_a_primeira():
    paginas = [
        pagina("a.pdf", 1, *conteudo(1), RODAPE),
        pagina("b.pdf", 1, *conteudo(1), RODAPE),  # o mesmo PDF baixado de novo
        pagina("c.pdf", 1, "Outro assunto com várias palavras aqui", RODAPE),
    ]
    mantidas, descartadas = filtrar_paginas(paginas)
    assert [(p["arquivo"], p["pagina"]) for p in mantidas] == [("a.pdf", 1), ("c.pdf", 1)]
    assert motivos(descartadas) == {("b.pdf", 1): "duplicada"}


def test_capa_repetida_em_3_pdfs_sai_de_todos():
    paginas = [pagina(f"{n}.pdf", 1, f"Capítulo {n}.", CAPA, "Eng. de Software – FAS - POLI")
               for n in "abc"]
    paginas += [pagina(f"{n}.pdf", 2, *conteudo(n)) for n in "abc"]
    mantidas, descartadas = filtrar_paginas(paginas)
    assert {(p["arquivo"], p["pagina"]) for p in mantidas} == {("a.pdf", 2), ("b.pdf", 2), ("c.pdf", 2)}
    assert set(motivos(descartadas).values()) == {"título"}


def test_copia_espalhada_por_2_pdfs_continua_titulo():
    # metade das linhas em b.pdf e a outra metade em c.pdf: não é a cópia de um PDF só
    paginas = [
        pagina("a.pdf", 1, "Primeira linha com quatro palavras", "Segunda linha com quatro palavras"),
        pagina("b.pdf", 1, "Primeira linha com quatro palavras", "Conteúdo próprio do arquivo b aqui"),
        pagina("c.pdf", 1, "Segunda linha com quatro palavras", "Conteúdo próprio do arquivo c aqui"),
    ]
    _, descartadas = filtrar_paginas(paginas)
    assert motivos(descartadas) == {("a.pdf", 1): "título"}
