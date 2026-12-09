"""Formatação de nomes e títulos vindos do Canvas."""

from api.texto import avatar_util, formatar_nome, local_util, titulo_frase


def test_formatar_nome():
    assert formatar_nome("CAIO PECCINATO") == "Caio Peccinato"
    assert formatar_nome("SÍLVIA CRISTINA DE MATOS SOARES") == "Sílvia Cristina de Matos Soares"
    assert formatar_nome("ana dos santos e silva") == "Ana dos Santos e Silva"
    assert formatar_nome("Ana McDonald") == "Ana McDonald"  # já misturado: não mexe
    assert formatar_nome(None) == ""


def test_titulo_frase_preserva_siglas_e_codigos():
    assert titulo_frase("RELATÓRIO FINAL DA CURRICULARIZAÇÃO DA EXTENSÃO") == "Relatório final da curricularização da extensão"
    assert titulo_frase("AULA DIA 31 NO LABORATÓRIO H06") == "Aula dia 31 no laboratório H06"
    assert titulo_frase("ENTREGA DO PI - NORMAS ABNT") == "Entrega do PI - normas ABNT"
    assert titulo_frase("PROVA P1: TI E MF") == "Prova P1: TI e MF"


def test_titulo_misturado_nao_muda():
    assert titulo_frase("Parte feita EM AULA") == "Parte feita EM AULA"
    assert titulo_frase("Lista 3 de SQL") == "Lista 3 de SQL"


def test_local_e_avatar():
    assert local_util("  ") is None and local_util("Sala") is None and local_util("a definir") is None
    assert local_util("H15") == "H15"
    assert avatar_util("https://x.instructure.com/images/messages/avatar-50.png") == ""
    assert avatar_util("https://cdn/foto.jpg") == "https://cdn/foto.jpg"
