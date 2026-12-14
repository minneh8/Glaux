"""Cria (ou atualiza) as duas contas da apresentação: Caio Peccinato e Lucas Minneh.

Lê do .env: DEMO_CAIO_EMAIL, DEMO_CAIO_SENHA, DEMO_LUCAS_EMAIL e DEMO_LUCAS_SENHA.
Usa as mesmas validações e o mesmo hash (argon2) do cadastro da API (api.auth.garantir_conta).

Pode rodar quantas vezes quiser: não duplica conta nem apaga dados. Se a senha mudou no
.env, a conta ganha a senha nova (e as sessões abertas dela caem). Nunca imprime senha.

Rodar a partir da raiz do repositório:
    Linux/macOS: .venv/bin/python scripts/criar_contas_demo.py
    Windows:     .\\.venv\\Scripts\\python.exe scripts\\criar_contas_demo.py
"""

import os
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from dotenv import load_dotenv  # noqa: E402
from pydantic import ValidationError  # noqa: E402

from api import config  # noqa: E402
from api.auth import garantir_conta  # noqa: E402
from api.db import Banco  # noqa: E402
from api.erros import ErroAPI  # noqa: E402

MEDIA_APROVACAO = 5.0
CONTAS = (
    ("Caio Peccinato", "DEMO_CAIO_EMAIL", "DEMO_CAIO_SENHA"),
    ("Lucas Minneh", "DEMO_LUCAS_EMAIL", "DEMO_LUCAS_SENHA"),
)


def _ler_contas() -> list[tuple[str, str, str]]:
    faltando = [var for _, *vars_ in CONTAS for var in vars_ if not (os.getenv(var) or "").strip()]
    if faltando:
        raise SystemExit(f"Preencha no .env: {', '.join(faltando)}")
    return [(nome, os.environ[email].strip(), os.environ[senha]) for nome, email, senha in CONTAS]


def _motivo(erro: Exception) -> str:
    """Mensagem do erro de validação, sem repetir o valor digitado (pode ser a senha)."""
    if isinstance(erro, ValidationError):
        return "; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in erro.errors())
    return f"{erro.erro} {erro.detalhe or ''}".strip()


def main() -> int:
    load_dotenv(RAIZ / ".env")
    contas = _ler_contas()
    banco = Banco(config.caminho_db())
    erros = 0
    try:
        for nome, email, senha in contas:
            try:
                _, situacao = garantir_conta(banco, nome, email, senha, MEDIA_APROVACAO)
            except (ValidationError, ErroAPI) as e:
                print(f"conta {nome} ({email}) não foi criada: {_motivo(e)}", file=sys.stderr)
                erros += 1
                continue
            print(f"conta {nome} ({email.lower()}) {situacao}")
    finally:
        banco.fechar()
    return 1 if erros else 0


if __name__ == "__main__":
    raise SystemExit(main())
