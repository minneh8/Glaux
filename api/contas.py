"""Pastas de cada usuário e os dados de antes do login.

Por usuário (data/usuarios/<id>/):
- raw/<course_id>/assignments.json, atividades.json, notas.json: o que o Canvas devolve só
  para o dono do token (entregas e notas);
- canvas_state/<canvas_user_id>.json: até onde a sincronização dele já foi.

Compartilhado (data/raw/<course_id>/): PDFs, catálogo (_arquivos.json), curso.json e
avisos.json. O catálogo é por id do arquivo no Canvas, então um PDF que outro aluno já
baixou não é baixado de novo. O índice do RAG (data/chroma) também é por curso.

Dados antigos (sem dono): o banco com usuario_id = 0, os JSONs pessoais soltos em
data/raw/<course_id>/ e data/canvas_state/. Se data/canvas_state tem um único arquivo,
o nome dele é o id Canvas do dono: os dados migram quando alguém conectar o token desse
usuário Canvas. Sem dono conhecido, o aluno pode importar à mão (Configurações → Conta).
"""

import shutil
from pathlib import Path

from api import config
from api.db import Banco

ARQUIVOS_PESSOAIS = ("assignments.json", "atividades.json", "notas.json")


def pasta_usuario(uid: int) -> Path:
    return config.dir_dados() / "usuarios" / str(int(uid))


def raw_pessoal(uid: int) -> Path:
    return pasta_usuario(uid) / "raw"


def state_usuario(uid: int) -> Path:
    return pasta_usuario(uid) / "canvas_state"


def banco_do_usuario(banco: Banco, uid: int) -> Banco:
    return banco.do_usuario(uid, raw_pessoal(uid))


# --- dados antigos -------------------------------------------------------------
def _state_antigo() -> list[Path]:
    pasta = config.dir_dados() / "canvas_state"
    return sorted(pasta.glob("*.json")) if pasta.is_dir() else []


def _pessoais_antigos() -> list[Path]:
    raw = config.dir_raw()
    if not raw.is_dir():
        return []
    return [p for pasta in raw.iterdir() if pasta.is_dir() and pasta.name.isdigit()
            for p in (pasta / nome for nome in ARQUIVOS_PESSOAIS) if p.is_file()]


def dono_legado() -> str | None:
    """Id Canvas de quem sincronizou os dados antigos (None se não dá para saber)."""
    arquivos = _state_antigo()
    if len(arquivos) == 1 and arquivos[0].stem.isdigit():
        return arquivos[0].stem
    return None


def tem_dados_sem_dono(banco: Banco) -> bool:
    return bool(_pessoais_antigos() or _state_antigo()) or banco.tem_linhas_sem_dono()


def assumir_dados_antigos(banco: Banco, uid: int) -> None:
    """Passa para `uid` tudo o que não tem dono: linhas do banco e arquivos pessoais."""
    banco.migrar_sem_dono(uid)
    destino_raw = raw_pessoal(uid)
    for arquivo in _pessoais_antigos():
        destino = destino_raw / arquivo.parent.name / arquivo.name
        destino.parent.mkdir(parents=True, exist_ok=True)
        if not destino.exists():  # se o usuário já sincronizou, vale o arquivo dele
            shutil.move(str(arquivo), str(destino))
        else:
            arquivo.unlink()
    destino_state = state_usuario(uid)
    for arquivo in _state_antigo():
        destino_state.mkdir(parents=True, exist_ok=True)
        if not (destino_state / arquivo.name).exists():
            shutil.move(str(arquivo), str(destino_state / arquivo.name))
        else:
            arquivo.unlink()
    # MongoDB: a API lê do banco, então o que veio para a pasta do usuário entra lá também
    # (os arquivos ficam como cópia). No SQLite não há armazém: a pasta é a fonte.
    armazem = banco_do_usuario(banco, uid).armazem()
    if armazem is not None:
        armazem.importar_arquivos(destino_raw, destino_state, config.dir_raw())


def excluir_pasta(uid: int) -> None:
    pasta = pasta_usuario(uid)
    if pasta.is_dir():
        shutil.rmtree(pasta, ignore_errors=True)
