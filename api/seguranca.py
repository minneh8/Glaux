"""Senha (argon2), token do Canvas cifrado (Fernet), sessão (JWT) e limite de tentativas.

As chaves vêm do ambiente (o .env é carregado por api.servicos):
- APP_SECRET_KEY assina o JWT do cookie de sessão;
- FERNET_KEY cifra o token do Canvas guardado no banco.
Gere as duas com scripts/gerar_chaves.py. Elas são lidas a cada uso (os testes trocam pelo ambiente).
"""

import os
import threading
import time
from collections import deque
from datetime import datetime, timedelta, timezone

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from cryptography.fernet import Fernet, InvalidToken

from api.erros import ErroAPI

COOKIE_SESSAO = "glaux_sessao"
DURACAO_SESSAO = timedelta(days=7)
MSG_SEM_CHAVES = "Rode .\\.venv\\Scripts\\python.exe scripts\\gerar_chaves.py e reinicie a API."

_hasher = PasswordHasher()


def _chave(nome: str) -> str:
    valor = (os.getenv(nome) or "").strip()
    if not valor:
        raise ErroAPI(503, "O login do Glaux ainda não foi configurado.", f"Falta {nome} no .env. {MSG_SEM_CHAVES}")
    return valor


def chaves_configuradas() -> bool:
    return bool((os.getenv("APP_SECRET_KEY") or "").strip() and (os.getenv("FERNET_KEY") or "").strip())


# --- senha -------------------------------------------------------------------
def gerar_hash(senha: str) -> str:
    return _hasher.hash(senha)


def senha_confere(senha_hash: str, senha: str) -> bool:
    try:
        return _hasher.verify(senha_hash, senha)
    except (VerificationError, InvalidHashError):
        return False


# Para não revelar pelo tempo de resposta se o e-mail existe: confere contra um hash qualquer.
_HASH_FALSO = _hasher.hash("glaux-senha-que-nao-existe")


def gastar_tempo_de_hash(senha: str) -> None:
    senha_confere(_HASH_FALSO, senha)


# --- token do Canvas -----------------------------------------------------------
def _fernet() -> Fernet:
    try:
        return Fernet(_chave("FERNET_KEY").encode())
    except ValueError as e:
        raise ErroAPI(503, "Chave de criptografia inválida.", f"FERNET_KEY não é uma chave Fernet. {MSG_SEM_CHAVES}") from e


def cifrar(texto: str) -> str:
    return _fernet().encrypt(texto.encode()).decode()


def decifrar(cifrado: str) -> str | None:
    """None se a FERNET_KEY mudou (o aluno precisa conectar o Canvas de novo)."""
    try:
        return _fernet().decrypt(cifrado.encode()).decode()
    except InvalidToken:
        return None


# --- sessão (JWT) --------------------------------------------------------------
def criar_jwt(usuario_id: int, versao_sessao: int) -> str:
    agora = datetime.now(timezone.utc)
    corpo = {"sub": str(usuario_id), "v": versao_sessao, "iat": agora, "exp": agora + DURACAO_SESSAO}
    return jwt.encode(corpo, _chave("APP_SECRET_KEY"), algorithm="HS256")


def ler_jwt(token: str) -> tuple[int, int] | None:
    """(usuario_id, versao_sessao), ou None se inválido/expirado."""
    try:
        corpo = jwt.decode(token, _chave("APP_SECRET_KEY"), algorithms=["HS256"], options={"require": ["sub", "exp"]})
        return int(corpo["sub"]), int(corpo.get("v", 0))
    except (jwt.InvalidTokenError, ValueError, TypeError):
        return None


def cookie_seguro() -> bool:
    return (os.getenv("COOKIE_SEGURO") or "").strip().lower() in ("1", "true", "sim")


# --- limite de tentativas -------------------------------------------------------
class LimiteTentativas:
    """No máximo `maximo` tentativas por chave (e-mail + IP) em `janela` segundos, em memória."""

    def __init__(self, maximo: int = 5, janela: float = 60.0):
        self.maximo = maximo
        self.janela = janela
        self._tentativas: dict[str, deque] = {}
        self._lock = threading.Lock()

    def registrar(self, chave: str) -> int | None:
        """Conta uma tentativa. Devolve os segundos de espera se passou do limite, senão None."""
        agora = time.monotonic()
        with self._lock:
            fila = self._tentativas.setdefault(chave, deque())
            while fila and agora - fila[0] > self.janela:
                fila.popleft()
            if len(fila) >= self.maximo:
                return max(1, int(self.janela - (agora - fila[0])) + 1)
            fila.append(agora)
            return None

    def limpar(self, chave: str) -> None:
        with self._lock:
            self._tentativas.pop(chave, None)
