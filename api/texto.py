"""Formatação de textos vindos do Canvas (nomes e títulos em CAIXA ALTA)."""

import re

# Partículas que ficam minúsculas no meio de nomes de pessoas.
_PARTICULAS = {"de", "da", "do", "das", "dos", "e", "di", "du", "del", "van", "von"}

# Palavras que costumam ser siglas mesmo com 3+ letras.
_SIGLAS = {
    "ABNT", "PI", "TI", "TCC", "MF", "UML", "SQL", "API", "PUC", "IA", "AED", "POO", "LGPD",
    "PDF", "HTML", "CSS", "JS", "ODS", "ONU", "ENADE", "MEC", "RH", "BD", "SO", "ES", "EAD",
    "CPA", "PPC", "SI", "CC", "EC", "ADS", "USP", "IOT", "ML", "NLP", "LLM", "RAG", "GPT",
}

# Partículas de nome com apóstrofo (D'Ávila, O'Neil).
_RE_APOSTROFO = re.compile(r"^([dDoO])'(\w)")


def _capitalizar(palavra: str) -> str:
    """Primeira letra maiúscula em cada parte de nomes compostos ("ANA-CLARA" → "Ana-Clara")."""
    partes = palavra.lower().split("-")
    saida = []
    for p in partes:
        p = p[:1].upper() + p[1:]
        p = _RE_APOSTROFO.sub(lambda m: m.group(1).upper() + "'" + m.group(2).upper(), p)
        saida.append(p)
    return "-".join(saida)


def formatar_nome(nome: str | None) -> str:
    """"CAIO PECCINATO" → "Caio Peccinato"; "SÍLVIA CRISTINA DE MATOS" → "Sílvia Cristina de Matos".

    Só mexe em nomes inteiramente em maiúsculas ou minúsculas; "Ana McDonald" fica como está.
    """
    texto = re.sub(r"\s+", " ", (nome or "").strip())
    letras = [c for c in texto if c.isalpha()]
    if not letras or (any(c.isupper() for c in letras) and any(c.islower() for c in letras)):
        return texto
    palavras = texto.split(" ")
    return " ".join(
        p.lower() if 0 < i and p.lower() in _PARTICULAS else _capitalizar(p)
        for i, p in enumerate(palavras)
    )


def _eh_codigo(palavra: str) -> bool:
    """Siglas e códigos que mantêm as maiúsculas: H06, P1, 2S, A1-B, conhecidas da lista."""
    nucleo = re.sub(r"^[^\w]+|[^\w]+$", "", palavra)
    if not nucleo:
        return False
    if nucleo.upper() in _SIGLAS:
        return True
    tem_letra = any(c.isalpha() for c in nucleo)
    tem_digito = any(c.isdigit() for c in nucleo)
    return tem_letra and tem_digito


def titulo_frase(titulo: str | None) -> str:
    """Título inteiramente em maiúsculas → caixa de frase, preservando siglas e códigos.

    "AULA DIA 31 NO LABORATÓRIO H06" → "Aula dia 31 no laboratório H06".
    Títulos com maiúsculas e minúsculas misturadas voltam sem mudança.
    """
    texto = (titulo or "").strip()
    letras = [c for c in texto if c.isalpha()]
    if len(letras) < 4 or any(c.islower() for c in letras):
        return texto
    saida = []
    inicio_frase = True
    for palavra in texto.split(" "):
        if _eh_codigo(palavra):
            saida.append(palavra)  # o título já está em maiúsculas
        else:
            baixa = palavra.lower()
            if inicio_frase:
                i = next((k for k, c in enumerate(baixa) if c.isalpha()), None)
                if i is not None:
                    baixa = baixa[:i] + baixa[i].upper() + baixa[i + 1:]
            saida.append(baixa)
        if any(c.isalpha() or c.isdigit() for c in palavra):
            inicio_frase = palavra.endswith((".", "!", "?", ":"))
    return " ".join(saida)


# Locais que não dizem nada e não aparecem na descrição.
_LOCAIS_GENERICOS = {"", "-", "—", "?", "sala", "local", "a definir", "indefinido", "n/a", "na", "nenhum", "sem local"}


def local_util(local: str | None) -> str | None:
    """O local, ou None quando vazio ou genérico ("sala", "a definir", "-")."""
    texto = (local or "").strip()
    return None if texto.lower().strip(".") in _LOCAIS_GENERICOS else texto


def avatar_util(url: str | None) -> str:
    """A foto do aluno, ou "" quando o Canvas manda a silhueta padrão (avatar-50.png)."""
    texto = (url or "").strip()
    return "" if not texto or "/images/messages/avatar" in texto or "avatar-50.png" in texto else texto
