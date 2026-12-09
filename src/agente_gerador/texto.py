"""Normalização de texto usada pela correção e pela checagem das questões."""

import re
import unicodedata


def normalizar(texto: str) -> str:
    """Sem acentos, minúsculas, só letras, números e um espaço entre as palavras."""
    sem_acento = unicodedata.normalize("NFKD", texto or "")
    sem_acento = "".join(c for c in sem_acento if not unicodedata.combining(c))
    return " ".join(re.sub(r"[^\w]+", " ", sem_acento.casefold()).split())
