"""Acrescenta ao .env as chaves do login do Glaux que estiverem faltando.

Uso (na raiz do repositório):
    .\\.venv\\Scripts\\python.exe scripts\\gerar_chaves.py

- APP_SECRET_KEY: assina o cookie de sessão (JWT).
- FERNET_KEY: cifra o token do Canvas de cada usuário no banco.
- PERMITIR_TOKEN_ENV e FRONT_ORIGIN: valores padrão de desenvolvimento.

O script só olha os NOMES das variáveis que já existem (o texto antes do "=") para
saber o que falta. Não imprime, não guarda e não altera nenhum valor existente:
só acrescenta linhas novas no fim do arquivo. Se o .env não existir, ele é criado.
"""

import secrets
import sys
from pathlib import Path

from cryptography.fernet import Fernet

ENV = Path(__file__).resolve().parents[1] / ".env"


def _nomes_existentes(caminho: Path) -> set[str]:
    nomes = set()
    if not caminho.exists():
        return nomes
    with caminho.open(encoding="utf-8") as f:
        for linha in f:
            linha = linha.strip()
            if linha and not linha.startswith("#") and "=" in linha:
                nome = linha.split("=", 1)[0].strip()
                if nome.startswith("export "):
                    nome = nome[len("export "):].strip()
                nomes.add(nome)  # só o nome; o valor é descartado sem ser lido para nada
    return nomes


def _termina_sem_quebra(caminho: Path) -> bool:
    """True se o último byte do arquivo não é uma quebra de linha (lê só esse byte)."""
    if not caminho.exists() or caminho.stat().st_size == 0:
        return False
    with caminho.open("rb") as f:
        f.seek(-1, 2)
        return f.read(1) != b"\n"


def main(caminho: Path = ENV) -> int:
    novas = {
        "APP_SECRET_KEY": lambda: secrets.token_urlsafe(48),
        "FERNET_KEY": lambda: Fernet.generate_key().decode(),
        "PERMITIR_TOKEN_ENV": lambda: "false",
        "FRONT_ORIGIN": lambda: "http://localhost:5173",
    }
    existentes = _nomes_existentes(caminho)
    faltando = [nome for nome in novas if nome not in existentes]
    if not faltando:
        print("Nada a fazer: o .env já tem " + ", ".join(novas) + ".")
        return 0

    termina_sem_quebra = _termina_sem_quebra(caminho)
    with caminho.open("a", encoding="utf-8", newline="\n") as f:
        if termina_sem_quebra:
            f.write("\n")
        f.write("\n# Login do Glaux (scripts/gerar_chaves.py)\n")
        for nome in faltando:
            f.write(f"{nome}={novas[nome]()}\n")
    print("Acrescentadas ao .env: " + ", ".join(faltando) + ". (Valores não exibidos.)")
    print("Reinicie a API para carregar as chaves.")
    return 0


if __name__ == "__main__":
    # Um caminho opcional serve para testar numa cópia; o padrão é o .env da raiz.
    sys.exit(main(Path(sys.argv[1]) if len(sys.argv) > 1 else ENV))
