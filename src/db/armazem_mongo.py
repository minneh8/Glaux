"""ArmazemMongo: o que os agentes gravavam em JSON, por usuário, no MongoDB.

Usado pelo Agente Canvas, pelo Gerador (performance_store) e pela leitura da API quando
o banco é o MongoDB. Sem armazém (CLI, Streamlit e API com SQLite), tudo continua nos
arquivos de sempre.

- estado incremental (era canvas_state/<id_canvas>.json): cursos_usuario.incremental;
- assignments/atividades/notas do aluno (eram <pasta pessoal>/<curso>/*.json): canvas_pessoal;
- avisos do curso (eram raw/<curso>/avisos.json), iguais para todos os alunos: avisos;
- desempenho nos simulados (era processed/student_performance.json, global): desempenho.

Continuam em disco: PDFs, catálogo (_arquivos.json), curso.json e o índice do RAG.
"""

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from pymongo.database import Database

from src.db.banco_mongo import _chaves_validas, agora, para_data, para_iso
from src.performance_store import atualizar_desempenho

# Nome do arquivo de antes -> campo do documento em canvas_pessoal.
CAMPOS_PESSOAIS = {"assignments.json": "tarefas", "atividades.json": "atividades", "notas.json": "notas"}


def _formato_canvas(valor: Any) -> str | None:
    """Date -> "2026-11-23T14:05:00Z", o formato que o Canvas usa (e o estado guardava)."""
    if valor is None:
        return None
    if isinstance(valor, datetime):
        dt = valor if valor.tzinfo else valor.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return str(valor)


def _entrada(dados: Any) -> dict:
    """Lista/objeto do Canvas como subdocumento; se tiver chave que o Mongo recusa, vai como JSON."""
    if _chaves_validas(dados):
        return {"valor": dados}
    return {"json": json.dumps(dados, ensure_ascii=False)}


def _saida(doc: dict | None) -> Any:
    if not doc:
        return None
    if "json" in doc:
        return json.loads(doc["json"])
    return doc.get("valor")


class ArmazemMongo:
    def __init__(self, db: Database, usuario_id: int):
        self.db = db
        self.uid = int(usuario_id)

    def _f(self, **filtro) -> dict:
        return {"usuario_id": self.uid, **filtro}

    # --- estado da sincronização incremental ----------------------------------------
    def ler_estado(self, canvas_id: str | None = None) -> dict[str, dict]:
        """{course_id (str): {ultimo_updated_at, ultimo_file_id, sincronizado_em}}, como o JSON de antes.

        Com `canvas_id`, só o estado gravado por essa conta do Canvas (trocar de conta recomeça).
        """
        saida = {}
        for d in self.db.cursos_usuario.find(self._f(incremental={"$exists": True}), {"course_id": 1, "incremental": 1}):
            inc = d["incremental"]
            if canvas_id is not None and str(inc.get("canvas_id")) != str(canvas_id):
                continue
            saida[str(d["course_id"])] = {
                "ultimo_updated_at": _formato_canvas(inc.get("ultimo_updated_at")),
                "ultimo_file_id": inc.get("ultimo_file_id"),
                "sincronizado_em": _formato_canvas(inc.get("sincronizado_em")),
            }
        return saida

    def gravar_estado_curso(self, course_id, ultimo_updated_at, ultimo_file_id, canvas_id: str | None = None,
                            sincronizado_em=None) -> dict:
        momento = para_data(sincronizado_em) or agora()
        self.db.cursos_usuario.update_one(self._f(course_id=int(course_id)), {"$set": {"incremental": {
            "ultimo_updated_at": para_data(ultimo_updated_at), "ultimo_file_id": ultimo_file_id,
            "sincronizado_em": momento, "canvas_id": str(canvas_id) if canvas_id is not None else None,
        }}}, upsert=True)
        return {"ultimo_updated_at": ultimo_updated_at, "ultimo_file_id": ultimo_file_id,
                "sincronizado_em": _formato_canvas(momento)}

    # --- dados pessoais do Canvas (tarefas, atividades e notas) ----------------------------
    def gravar_pessoal(self, course_id: int, nome: str, dados: Any) -> None:
        campo = CAMPOS_PESSOAIS[nome]
        self.db.canvas_pessoal.update_one(
            self._f(course_id=int(course_id)),
            {"$set": {campo: _entrada(dados), "atualizado_em": agora()}}, upsert=True)

    def ler_pessoal(self, course_id: int, nome: str) -> Any:
        """O mesmo conteúdo que o JSON tinha; None se nunca foi gravado."""
        campo = CAMPOS_PESSOAIS[nome]
        doc = self.db.canvas_pessoal.find_one(self._f(course_id=int(course_id)), {campo: 1})
        return _saida((doc or {}).get(campo))

    def atualizado_em(self, course_id: int) -> str | None:
        doc = self.db.canvas_pessoal.find_one(self._f(course_id=int(course_id)), {"atualizado_em": 1})
        return para_iso((doc or {}).get("atualizado_em"))

    def cursos_pessoais(self) -> set[int]:
        return {int(d["course_id"]) for d in self.db.canvas_pessoal.find(self._f(), {"course_id": 1})}

    # --- avisos do curso (compartilhados entre os alunos) -----------------------------------
    def gravar_avisos(self, course_id: int, avisos: list[dict]) -> None:
        self.db.avisos.update_one({"_id": int(course_id)},
                                  {"$set": {**_entrada(avisos), "atualizado_em": agora()}}, upsert=True)

    def ler_avisos(self, course_id: int) -> list[dict] | None:
        return _saida(self.db.avisos.find_one({"_id": int(course_id)}))

    # --- importação dos arquivos de antes -----------------------------------------------------
    def importar_arquivos(self, pasta_pessoal: Path | None = None, pasta_estado: Path | None = None,
                          raw_dir: Path | None = None, simular: bool = False) -> dict[str, int]:
        """Traz para o banco os JSONs deste usuário, sem apagar nenhum arquivo.

        - pasta_pessoal/<curso>/{assignments,atividades,notas}.json -> canvas_pessoal;
        - pasta_estado/<id_canvas>.json -> estado incremental (o nome do arquivo é o id do Canvas);
        - raw_dir/<curso>/avisos.json dos cursos importados -> avisos.
        O que já está no banco vale mais (rodar de novo não muda nada). `simular`: só conta.
        Devolve quantos itens entraram (ou entrariam) por tipo.
        """
        from src.agente_canvas.catalogo import ler_json

        contagem = {"pessoais": 0, "estado": 0, "avisos": 0}
        cursos: set[int] = set()
        if pasta_pessoal is not None and Path(pasta_pessoal).is_dir():
            for pasta in sorted(Path(pasta_pessoal).iterdir()):
                if not (pasta.is_dir() and pasta.name.isdigit()):
                    continue
                cid = int(pasta.name)
                for nome in CAMPOS_PESSOAIS:
                    arquivo = pasta / nome
                    dados = ler_json(arquivo, None) if arquivo.is_file() else None
                    if dados is None:
                        continue
                    cursos.add(cid)
                    if self.ler_pessoal(cid, nome) is None:
                        contagem["pessoais"] += 1
                        if not simular:
                            self.gravar_pessoal(cid, nome, dados)
        if pasta_estado is not None and Path(pasta_estado).is_dir():
            for arquivo in sorted(Path(pasta_estado).glob("*.json")):
                canvas_id = arquivo.stem
                ja = self.ler_estado(canvas_id)
                for cid, e in (ler_json(arquivo, {}) or {}).items():
                    if not (str(cid).isdigit() and isinstance(e, dict)) or str(cid) in ja:
                        continue
                    contagem["estado"] += 1
                    if not simular:
                        self.gravar_estado_curso(cid, e.get("ultimo_updated_at"), e.get("ultimo_file_id"),
                                                 canvas_id=canvas_id, sincronizado_em=e.get("sincronizado_em"))
        if raw_dir is not None:
            for cid in sorted(cursos):
                avisos = ler_json(Path(raw_dir) / str(cid) / "avisos.json", None)
                if isinstance(avisos, list) and self.ler_avisos(cid) is None:
                    contagem["avisos"] += 1
                    if not simular:
                        self.gravar_avisos(cid, avisos)
        return contagem

    # --- desempenho nos simulados do Gerador (lido pelo Tutor) -------------------------------
    def registrar_desempenho(self, course_id: int, nota: float, topicos_errados: list[str] | None = None) -> dict:
        doc = self.db.desempenho.find_one(self._f(course_id=int(course_id))) or {}
        atual = {"canvas_avg": doc.get("canvas_avg"), "generator_quiz_avg": doc.get("generator_quiz_avg"),
                 "quiz_count": doc.get("quiz_count", 0), "weak_topics": doc.get("weak_topics", [])}
        novo = atualizar_desempenho(atual, nota, topicos_errados)
        self.db.desempenho.update_one(self._f(course_id=int(course_id)),
                                      {"$set": {**novo, "atualizado_em": agora()}}, upsert=True)
        return novo

    def ler_desempenho(self) -> dict[str, dict]:
        """{course_id (str): {...}}, o formato de student_performance.json."""
        return {str(d["course_id"]): {k: d.get(k) for k in ("canvas_avg", "generator_quiz_avg", "quiz_count",
                                                             "weak_topics")}
                for d in self.db.desempenho.find(self._f())}
