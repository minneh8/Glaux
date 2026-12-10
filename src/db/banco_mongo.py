"""BancoMongo: a mesma interface de api.db.Banco (SQLite), gravando no MongoDB.

Rotas, autenticação e calendário chamam os mesmos métodos e recebem os mesmos formatos
(datas em ISO 8601, inteiros 0/1 onde o SQLite devolvia inteiros, materias em JSON).
Por dentro:
- datas que são instantes (criado_em, respondido_em, ultima, visto_em, inicio/fim dos
  eventos...) ficam como BSON Date em UTC e voltam em ISO na leitura;
- dias de calendário (desde, ate, data das exceções: "YYYY-MM-DD") e horários da rotina
  ("HH:MM") continuam texto: não são instantes, e passar para UTC trocaria o dia;
- ids de usuário e da rotina são inteiros vindos de um contador atômico (src.db.conexao).

Dados do aluno levam `usuario_id`; `do_usuario(uid)` devolve a visão presa a um usuário.
A visão 0 é a dos dados sem dono (de antes do login), como no SQLite.
Compartilhado entre alunos: `classificacao_llm`.
"""

import copy
import json
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from pymongo import ASCENDING, DESCENDING, ReturnDocument
from pymongo.database import Database
from pymongo.errors import DuplicateKeyError

from src.db.conexao import proximo_id

MEDIA_APROVACAO_PADRAO = 5.0
SEM_DONO = 0
MAX_TENTATIVAS = 20
MAX_DESFAZER = 50

# Coleções com dados do aluno (para migrar e para excluir a conta).
COLECOES_DO_ALUNO = ("kv", "cursos_usuario", "avisos_lidos", "classificacao_manual", "resumos", "sessoes",
                     "respostas", "rotina", "eventos", "eventos_excecoes", "eventos_desfazer",
                     "canvas_pessoal", "desempenho")
# Chave natural (além de usuario_id) das coleções com índice único por usuário.
_CHAVES = {
    "kv": ("chave",),
    "cursos_usuario": ("course_id",),
    "canvas_pessoal": ("course_id",),
    "desempenho": ("course_id",),
    "avisos_lidos": ("aviso_id",),
    "classificacao_manual": ("course_id", "assignment_id"),
    "eventos_excecoes": ("serie", "data"),
}
# O que conta como "dado sem dono" (como TABELAS_DO_ALUNO do SQLite, sem kv e avisos lidos).
_SEM_DONO_CONTA = ("cursos_usuario", "classificacao_manual", "resumos", "sessoes", "respostas", "rotina",
                   "eventos", "eventos_excecoes", "eventos_desfazer")
_KV_DO_ALUNO = ("perfil_nome", "perfil_avatar", "canvas_ok", "ultima_sync")
_KV_DATAS = {"ultima_sync"}

# Tabelas genéricas do SQLite (calendário) -> coleção, colunas e campos que são instantes.
_TABELAS = {
    "rotina_aulas": ("rotina", ("id", "course_id", "dia", "inicio", "fim", "local", "desde", "ate"), ()),
    "eventos_usuario": ("eventos", ("id", "titulo", "tipo", "materia_id", "inicio", "fim", "descricao",
                                    "recorrencia", "origem", "criado_em"), ("inicio", "fim", "criado_em")),
}
_CAMPOS_USUARIO = {"nome", "senha_hash", "curso", "semestre", "media_aprovacao", "materias",
                   "assistente_concluido", "canvas_token_cifrado", "canvas_usuario_id", "canvas_nome",
                   "canvas_avatar", "ultima_sync"}
_CANVAS = {"canvas_token_cifrado": "token_cifrado", "canvas_usuario_id": "usuario_id",
           "canvas_nome": "nome", "canvas_avatar": "avatar"}


# --- datas ----------------------------------------------------------------------
_relogio_lock = threading.Lock()
_ultimo_instante: datetime | None = None


def agora() -> datetime:
    """Agora em UTC, na resolução do BSON Date (milissegundo) e sempre crescente no processo.

    O SQLite guardava microssegundos; o Mongo guarda milissegundos. Sem isso, duas gravações
    no mesmo milissegundo (ex.: "matéria vista" e a sincronização seguinte) ficariam com o
    mesmo horário e comparações como visto_em >= ultima_sync dariam o resultado errado.
    """
    global _ultimo_instante
    dt = datetime.now(timezone.utc)
    dt = dt.replace(microsecond=dt.microsecond // 1000 * 1000)
    with _relogio_lock:
        if _ultimo_instante is not None and dt <= _ultimo_instante:
            dt = _ultimo_instante + timedelta(milliseconds=1)
        _ultimo_instante = dt
    return dt


def para_data(valor: Any) -> datetime | None:
    """ISO 8601 (ou datetime) -> datetime em UTC. Sem fuso, vale a hora local (como calendario._dt)."""
    if valor is None or valor == "":
        return None
    if isinstance(valor, datetime):
        dt = valor
    else:
        dt = datetime.fromisoformat(str(valor).replace("Z", "+00:00"))
    return dt.astimezone(timezone.utc)


def para_iso(valor: Any) -> str | None:
    """Date do Mongo -> ISO 8601 em UTC ("...+00:00"), o formato que a API já devolvia."""
    if valor is None:
        return None
    if isinstance(valor, datetime):
        dt = valor if valor.tzinfo else valor.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc).isoformat()
    return str(valor)


def _json_ou_none(valor: Any) -> str | None:
    return json.dumps(valor) if valor is not None else None


def _chaves_validas(valor: Any) -> bool:
    """True se o Mongo aceita o objeto como subdocumento (chaves sem "$" no início e sem ".")."""
    if isinstance(valor, dict):
        return all(isinstance(k, str) and not k.startswith("$") and "." not in k and _chaves_validas(v)
                   for k, v in valor.items())
    if isinstance(valor, list):
        return all(_chaves_validas(v) for v in valor)
    return True


def _estrutura_entrada(estrutura: str | None) -> Any:
    """O JSON do resumo estruturado vira subdocumento; se não der, fica como texto."""
    if not estrutura:
        return estrutura
    try:
        obj = json.loads(estrutura)
    except (TypeError, ValueError):
        return estrutura
    return obj if isinstance(obj, dict) and _chaves_validas(obj) else estrutura


def _estrutura_saida(valor: Any) -> str | None:
    return valor if valor is None or isinstance(valor, str) else json.dumps(valor, ensure_ascii=False)


class BancoMongo:
    """Acesso ao MongoDB com a interface de api.db.Banco.

    `uid` é o usuário da visão (0 = dados sem dono). `pasta_raw_pessoal` é onde ficam os
    JSONs pessoais do Canvas (assignments, atividades, notas); None = a pasta raw antiga.
    """

    def __init__(self, db: Database, fechar_cliente: bool = False):
        self.db = db
        self.uid = SEM_DONO
        self.pasta_raw_pessoal: Path | None = None
        self._fechar_cliente = fechar_cliente
        # Leitura-e-gravação que o SQLite fazia numa transação (ex.: anterior = ultima).
        self._lock = threading.Lock()

    def do_usuario(self, uid: int, pasta_raw_pessoal: Path | None = None) -> "BancoMongo":
        visao = copy.copy(self)
        visao.uid = uid
        visao.pasta_raw_pessoal = pasta_raw_pessoal
        return visao

    def fechar(self) -> None:
        if self._fechar_cliente:
            self.db.client.close()

    def armazem(self):
        """Onde os agentes gravam o que era JSON (estado, tarefas, notas, avisos, desempenho)."""
        from src.db.armazem_mongo import ArmazemMongo

        return ArmazemMongo(self.db, self.uid)

    def _f(self, **filtro) -> dict:
        """Filtro já preso ao usuário da visão."""
        return {"usuario_id": self.uid, **filtro}

    # --- valores soltos -------------------------------------------------------
    def kv_get(self, chave: str) -> str | None:
        doc = self.db.kv.find_one(self._f(chave=chave))
        if not doc:
            return None
        return para_iso(doc["valor"]) if chave in _KV_DATAS else doc["valor"]

    def kv_set(self, chave: str, valor: str | None) -> None:
        if chave in _KV_DATAS and valor is not None:
            valor = para_data(valor)
        self.db.kv.update_one(self._f(chave=chave), {"$set": {"valor": valor}}, upsert=True)

    # --- usuários ---------------------------------------------------------------
    def criar_usuario(self, nome: str, email: str, senha_hash: str, curso: str | None,
                      semestre: int | None) -> int:
        uid = proximo_id(self.db, "usuarios")
        self.db.usuarios.insert_one({
            "_id": uid, "nome": nome, "email": email, "senha_hash": senha_hash, "curso": curso,
            "semestre": semestre, "media_aprovacao": MEDIA_APROVACAO_PADRAO, "materias": None,
            "assistente_concluido": False,
            "canvas": {"token_cifrado": None, "usuario_id": None, "nome": None, "avatar": None},
            "ultima_sync": None, "versao_sessao": 0, "criado_em": agora(),
        })
        return uid

    @staticmethod
    def _usuario_linha(doc: dict | None) -> dict | None:
        """Documento -> o mesmo dicionário que a linha do SQLite devolvia."""
        if not doc:
            return None
        canvas = doc.get("canvas") or {}
        return {
            "id": doc["_id"], "nome": doc["nome"], "email": doc["email"], "senha_hash": doc["senha_hash"],
            "curso": doc.get("curso"), "semestre": doc.get("semestre"),
            "media_aprovacao": float(doc.get("media_aprovacao", MEDIA_APROVACAO_PADRAO)),
            "materias": _json_ou_none(doc.get("materias")),
            "assistente_concluido": int(bool(doc.get("assistente_concluido"))),
            "canvas_token_cifrado": canvas.get("token_cifrado"),
            "canvas_usuario_id": canvas.get("usuario_id"),
            "canvas_nome": canvas.get("nome"),
            "canvas_avatar": canvas.get("avatar"),
            "ultima_sync": para_iso(doc.get("ultima_sync")),
            "versao_sessao": int(doc.get("versao_sessao", 0)),
            "criado_em": para_iso(doc.get("criado_em")),
        }

    def usuario(self, uid: int) -> dict | None:
        return self._usuario_linha(self.db.usuarios.find_one({"_id": int(uid)}))

    def usuario_por_email(self, email: str) -> dict | None:
        return self._usuario_linha(self.db.usuarios.find_one({"email": email}))

    def atualizar_usuario(self, uid: int, **campos) -> None:
        novos: dict[str, Any] = {}
        for k, v in campos.items():
            if k not in _CAMPOS_USUARIO:
                continue
            if k in _CANVAS:
                novos[f"canvas.{_CANVAS[k]}"] = v
            elif k == "materias":
                novos[k] = json.loads(v) if isinstance(v, str) else v
            elif k == "assistente_concluido":
                novos[k] = bool(v)
            elif k == "ultima_sync":
                novos[k] = para_data(v)
            else:
                novos[k] = v
        if novos:
            self.db.usuarios.update_one({"_id": int(uid)}, {"$set": novos})

    def nova_versao_sessao(self, uid: int) -> int:
        """Invalida todas as sessões abertas do usuário (o JWT guarda a versão antiga)."""
        doc = self.db.usuarios.find_one_and_update(
            {"_id": int(uid)}, {"$inc": {"versao_sessao": 1}}, return_document=ReturnDocument.AFTER)
        return int(doc["versao_sessao"]) if doc else 0

    def excluir_usuario(self, uid: int) -> None:
        for nome in COLECOES_DO_ALUNO:
            self.db[nome].delete_many({"usuario_id": int(uid)})
        self.db.usuarios.delete_one({"_id": int(uid)})

    # --- matrículas (cursos que o token do usuário enxerga) ------------------------
    def definir_matriculas(self, cursos: dict[int, str]) -> None:
        ids = [int(c) for c in cursos]
        self.db.cursos_usuario.update_many(self._f(course_id={"$nin": ids}), {"$set": {"matriculado": False}})
        # update_one em laço (poucas matérias); bulk_write com UpdateOne não roda no mongomock dos testes.
        for cid, nome in cursos.items():
            self.db.cursos_usuario.update_one(self._f(course_id=int(cid)),
                                              {"$set": {"matriculado": True, "nome": nome}}, upsert=True)

    def matriculas(self) -> set[int] | None:
        """Cursos do usuário; None na visão sem dono (dados antigos: todos os cursos locais)."""
        if not self.uid:
            return None
        return {int(d["course_id"]) for d in self.db.cursos_usuario.find(self._f(matriculado=True), {"course_id": 1})}

    # --- dados antigos (de antes do login) ---------------------------------------
    def tem_linhas_sem_dono(self) -> bool:
        for nome in _SEM_DONO_CONTA:
            if self.db[nome].find_one({"usuario_id": SEM_DONO}, {"_id": 1}):
                return True
        return self.db.perfil_legado.find_one({"_id": 1}, {"_id": 1}) is not None

    def migrar_sem_dono(self, uid: int) -> None:
        """Passa os dados sem dono (usuario_id = 0, perfil e valores soltos antigos) para `uid`."""
        uid = int(uid)
        legado = self.do_usuario(SEM_DONO).perfil()
        tinha_perfil = self.db.perfil_legado.find_one({"_id": 1}) is not None
        for nome in COLECOES_DO_ALUNO:
            if nome == "kv":
                continue  # só as chaves do aluno migram (abaixo)
            chaves = _CHAVES.get(nome)
            if not chaves:
                self.db[nome].update_many({"usuario_id": SEM_DONO}, {"$set": {"usuario_id": uid}})
                continue
            # Se o usuário já tem a mesma chave, vale o que é dele; o antigo só completa os campos
            # que faltam (em cursos_usuario, matrícula, sync e "vista" dividem o documento).
            for doc in list(self.db[nome].find({"usuario_id": SEM_DONO})):
                filtro = {"usuario_id": uid, **{k: doc.get(k) for k in chaves}}
                dele = self.db[nome].find_one(filtro)
                if dele is None:
                    self.db[nome].update_one({"_id": doc["_id"]}, {"$set": {"usuario_id": uid}})
                    continue
                faltam = {k: v for k, v in doc.items() if k not in ("_id", "usuario_id") and k not in dele}
                if faltam:
                    self.db[nome].update_one({"_id": dele["_id"]}, {"$set": faltam})
                self.db[nome].delete_one({"_id": doc["_id"]})
        if tinha_perfil:
            atual = self.db.usuarios.find_one({"_id": uid}) or {}
            self.db.usuarios.update_one({"_id": uid}, {"$set": {
                "curso": atual.get("curso") or legado["curso"],
                "semestre": atual.get("semestre") or legado["semestre"],
                "media_aprovacao": legado["media_aprovacao"],
                "materias": legado["materias"],
                "assistente_concluido": bool(legado["assistente_concluido"]),
            }})
            self.db.perfil_legado.delete_many({})
        for chave in _KV_DO_ALUNO:
            doc = self.db.kv.find_one({"usuario_id": SEM_DONO, "chave": chave})
            if doc is not None:
                self.db.kv.update_one({"usuario_id": uid, "chave": chave}, {"$set": {"valor": doc["valor"]}},
                                      upsert=True)
                self.db.kv.delete_one({"_id": doc["_id"]})

    # --- sincronização --------------------------------------------------------
    def registrar_sync(self, course_id: int, novos: int) -> None:
        with self._lock:
            atual = self.db.cursos_usuario.find_one(self._f(course_id=int(course_id)), {"sync": 1}) or {}
            anterior = (atual.get("sync") or {}).get("ultima")
            self.db.cursos_usuario.update_one(
                self._f(course_id=int(course_id)),
                {"$set": {"sync": {"ultima": agora(), "anterior": anterior, "novos": int(novos)}}},
                upsert=True)

    def syncs(self) -> dict[int, dict]:
        return {
            int(d["course_id"]): {"ultima": para_iso(d["sync"]["ultima"]), "anterior": para_iso(d["sync"].get("anterior")),
                                  "novos": int(d["sync"].get("novos", 0))}
            for d in self.db.cursos_usuario.find(self._f(sync={"$exists": True}), {"course_id": 1, "sync": 1})
        }

    # --- perfil do aluno e rotina de aulas ---------------------------------------
    def perfil(self) -> dict:
        """{curso, semestre, media_aprovacao, materias (lista de course_id | None), assistente_concluido}.
        materias=None: o aluno ainda não escolheu (todas aparecem)."""
        doc = self.db.usuarios.find_one({"_id": self.uid}) if self.uid else self.db.perfil_legado.find_one({"_id": 1})
        if not doc:
            return {"curso": None, "semestre": None, "media_aprovacao": MEDIA_APROVACAO_PADRAO,
                    "materias": None, "assistente_concluido": False}
        return {
            "curso": doc.get("curso"),
            "semestre": doc.get("semestre"),
            "media_aprovacao": float(doc.get("media_aprovacao", MEDIA_APROVACAO_PADRAO)),
            "materias": doc.get("materias"),
            "assistente_concluido": bool(doc.get("assistente_concluido")),
        }

    def salvar_perfil(self, **campos) -> dict:
        """Atualiza só os campos passados (curso, semestre, media_aprovacao, materias, assistente_concluido)."""
        atual = self.perfil()
        atual.update({k: v for k, v in campos.items() if k in atual})
        atual["assistente_concluido"] = bool(atual["assistente_concluido"])
        if self.uid:
            self.db.usuarios.update_one({"_id": self.uid}, {"$set": atual})
        else:
            self.db.perfil_legado.update_one({"_id": 1}, {"$set": {**atual, "atualizado_em": agora()}}, upsert=True)
        return self.perfil()

    def rotina(self) -> list[dict]:
        """Linhas da rotina; `desde`/`ate` (YYYY-MM-DD ou None) limitam a validade de cada uma."""
        return [self._linha_saida("rotina_aulas", d) for d in
                self.db.rotina.find(self._f()).sort([("dia", ASCENDING), ("inicio", ASCENDING), ("_id", ASCENDING)])]

    def salvar_rotina(self, aulas: list[dict]) -> list[dict]:
        """Substitui toda a rotina (o assistente e as Configurações mandam a lista inteira).

        As alterações feitas no calendário em aulas avulsas deixam de valer.
        """
        self.db.rotina.delete_many(self._f())
        self.db.eventos_excecoes.delete_many(self._f(serie={"$regex": "^r-"}))
        if aulas:
            ultimo = proximo_id(self.db, "rotina", len(aulas))
            primeiro = ultimo - len(aulas) + 1
            self.db.rotina.insert_many([
                {"_id": primeiro + i, "usuario_id": self.uid, "course_id": a["course_id"], "dia": a["dia"],
                 "inicio": a["inicio"], "fim": a["fim"], "local": a.get("local"), "desde": None, "ate": None}
                for i, a in enumerate(aulas)
            ])
        return self.rotina()

    # --- linhas genéricas (eventos do calendário) ---------------------------------
    @staticmethod
    def _linha_saida(tabela: str, doc: dict) -> dict:
        _, colunas, datas = _TABELAS[tabela]
        saida = {c: doc.get(c) for c in colunas if c != "id"}
        for c in datas:
            saida[c] = para_iso(saida[c])
        return {"id": doc["_id"], **saida}

    @staticmethod
    def _campos_entrada(tabela: str, campos: dict) -> dict:
        _, colunas, datas = _TABELAS[tabela]
        saida = {k: v for k, v in campos.items() if k in colunas and k not in ("id", "usuario_id")}
        for c in datas:
            if c in saida:
                saida[c] = para_data(saida[c])
        return saida

    def linha(self, tabela: str, id_: Any) -> dict | None:
        assert tabela in _TABELAS
        doc = self.db[_TABELAS[tabela][0]].find_one(self._f(_id=id_))
        return self._linha_saida(tabela, doc) if doc else None

    def inserir(self, tabela: str, campos: dict) -> Any:
        """Insere e devolve o id (o informado ou o gerado pelo contador)."""
        assert tabela in _TABELAS
        colecao, colunas, _ = _TABELAS[tabela]
        id_ = campos.get("id")
        if id_ is None:
            id_ = proximo_id(self.db, colecao)
        doc = {c: None for c in colunas if c != "id"}
        doc.update(self._campos_entrada(tabela, campos))
        self.db[colecao].insert_one({"_id": id_, "usuario_id": self.uid, **doc})
        return id_

    def atualizar(self, tabela: str, id_: Any, campos: dict) -> None:
        assert tabela in _TABELAS
        novos = self._campos_entrada(tabela, campos)
        if novos:
            self.db[_TABELAS[tabela][0]].update_one(self._f(_id=id_), {"$set": novos})

    def excluir(self, tabela: str, id_: Any) -> None:
        assert tabela in _TABELAS
        self.db[_TABELAS[tabela][0]].delete_one(self._f(_id=id_))

    def eventos_usuario(self) -> list[dict]:
        return [self._linha_saida("eventos_usuario", d)
                for d in self.db.eventos.find(self._f()).sort([("inicio", ASCENDING), ("_id", ASCENDING)])]

    @staticmethod
    def _excecao_saida(doc: dict) -> dict:
        return {"serie": doc["serie"], "data": doc["data"], "excluida": int(bool(doc.get("excluida"))),
                "inicio": para_iso(doc.get("inicio")), "fim": para_iso(doc.get("fim")),
                "titulo": doc.get("titulo"), "descricao": doc.get("descricao")}

    def excecoes(self, serie: str | None = None) -> list[dict]:
        filtro = self._f() if serie is None else self._f(serie=serie)
        return [self._excecao_saida(d) for d in self.db.eventos_excecoes.find(filtro)]

    def salvar_excecao(self, serie: str, data: str, **campos) -> None:
        """Cria ou substitui a exceção de uma ocorrência (campos: excluida, inicio, fim, titulo, descricao)."""
        atual = {"excluida": 0, "inicio": None, "fim": None, "titulo": None, "descricao": None}
        doc = self.db.eventos_excecoes.find_one(self._f(serie=serie, data=data))
        if doc:
            saida = self._excecao_saida(doc)
            atual.update({k: saida[k] for k in atual})
        atual.update(campos)
        self.db.eventos_excecoes.update_one(self._f(serie=serie, data=data), {"$set": {
            "excluida": bool(atual["excluida"]), "inicio": para_data(atual["inicio"]),
            "fim": para_data(atual["fim"]), "titulo": atual["titulo"], "descricao": atual["descricao"],
        }}, upsert=True)

    def excluir_excecoes(self, serie: str, desde: str | None = None) -> None:
        filtro = self._f(serie=serie)
        if desde is not None:
            filtro["data"] = {"$gte": desde}
        self.db.eventos_excecoes.delete_many(filtro)

    def restaurar_excecoes(self, serie: str, linhas: list[dict]) -> None:
        self.excluir_excecoes(serie)
        for l in linhas:
            self.salvar_excecao(serie, l["data"], **{k: l[k] for k in ("excluida", "inicio", "fim", "titulo",
                                                                       "descricao")})

    def salvar_desfazer(self, token: str, estado: dict) -> None:
        # Guarda só as últimas 50 ações de cada aluno (e o TTL apaga as de mais de um dia).
        # O estado é um retrato opaco das linhas: fica como JSON, como no SQLite.
        self.db.eventos_desfazer.insert_one({"_id": token, "usuario_id": self.uid,
                                             "estado": json.dumps(estado), "criado_em": agora()})
        antigos = [d["_id"] for d in self.db.eventos_desfazer.find(self._f(), {"_id": 1})
                   .sort([("criado_em", DESCENDING), ("_id", DESCENDING)]).skip(MAX_DESFAZER)]
        if antigos:
            self.db.eventos_desfazer.delete_many(self._f(_id={"$in": antigos}))

    def pegar_desfazer(self, token: str) -> dict | None:
        doc = self.db.eventos_desfazer.find_one_and_delete(self._f(_id=token))
        return json.loads(doc["estado"]) if doc else None

    # --- matérias vistas (badges de novidades) e avisos lidos ------------------------
    def marcar_vista(self, course_id: int) -> None:
        self.db.cursos_usuario.update_one(self._f(course_id=int(course_id)), {"$set": {"visto_em": agora()}},
                                          upsert=True)

    def vistas(self) -> dict[int, str]:
        return {int(d["course_id"]): para_iso(d["visto_em"]) for d in
                self.db.cursos_usuario.find(self._f(visto_em={"$exists": True}), {"course_id": 1, "visto_em": 1})}

    def avisos_lidos(self) -> list[str]:
        return [d["aviso_id"] for d in self.db.avisos_lidos.find(self._f(), {"aviso_id": 1})
                .sort([("lido_em", ASCENDING), ("ordem", ASCENDING)])]

    def marcar_avisos_lidos(self, ids: list[str]) -> None:
        if not ids:
            return
        momento = agora()
        ultimo = proximo_id(self.db, "avisos_lidos", len(ids))
        for i, aviso in enumerate(ids):
            self.db.avisos_lidos.update_one(
                self._f(aviso_id=aviso), {"$setOnInsert": {"lido_em": momento, "ordem": ultimo - len(ids) + 1 + i}},
                upsert=True)

    # --- classificação das atividades do Canvas ---------------------------------
    def classificacoes_manuais(self, course_id: int) -> dict[int, str]:
        return {int(d["assignment_id"]): d["categoria"] for d in
                self.db.classificacao_manual.find(self._f(course_id=int(course_id)))}

    def salvar_classificacao_manual(self, course_id: int, assignment_id: int, categoria: str) -> None:
        self.db.classificacao_manual.update_one(
            self._f(course_id=int(course_id), assignment_id=int(assignment_id)),
            {"$set": {"categoria": categoria, "atualizado_em": agora()}}, upsert=True)

    def classificacoes_llm(self, course_id: int) -> dict[int, dict]:
        return {int(d["assignment_id"]): {k: d.get(k) for k in ("assignment_id", "chave", "categoria", "confianca",
                                                                 "motivo")}
                for d in self.db.classificacao_llm.find({"course_id": int(course_id)})}

    def salvar_classificacao_llm(self, course_id: int, assignment_id: int, chave: str,
                                 categoria: str | None, confianca: float | None, motivo: str | None) -> None:
        self.db.classificacao_llm.update_one(
            {"course_id": int(course_id), "assignment_id": int(assignment_id)},
            {"$set": {"chave": chave, "categoria": categoria, "confianca": confianca, "motivo": motivo,
                      "criado_em": agora()}}, upsert=True)

    # --- resumos --------------------------------------------------------------
    def salvar_resumo(self, resumo_id: str, course_id: int, titulo: str, tema: str | None,
                      conteudo: str, estrutura: str | None = None) -> dict:
        criado = agora()
        self.db.resumos.insert_one({
            "_id": resumo_id, "usuario_id": self.uid, "course_id": int(course_id), "titulo": titulo, "tema": tema,
            "conteudo": conteudo, "estrutura": _estrutura_entrada(estrutura), "criado_em": criado,
            "ordem": proximo_id(self.db, "resumos"),
        })
        return {"id": resumo_id, "titulo": titulo, "tema": tema, "criadoEm": para_iso(criado), "conteudo": conteudo,
                "estrutura": estrutura, "course_id": int(course_id)}

    def resumos(self, course_id: int | None = None) -> list[dict]:
        filtro = self._f() if course_id is None else self._f(course_id=int(course_id))
        return [
            {"id": d["_id"], "titulo": d["titulo"], "criadoEm": para_iso(d["criado_em"]),
             "conteudo": d["conteudo"], "course_id": d["course_id"], "tema": d.get("tema"),
             "estrutura": _estrutura_saida(d.get("estrutura"))}
            for d in self.db.resumos.find(filtro).sort([("criado_em", DESCENDING), ("ordem", DESCENDING)])
        ]

    # --- exercícios -----------------------------------------------------------
    def criar_sessao(self, sessao_id: str, course_id: int, topico: str, tipo: str,
                     questoes: list[dict]) -> None:
        self.db.sessoes.insert_one({
            "_id": sessao_id, "usuario_id": self.uid, "course_id": int(course_id), "topico": topico, "tipo": tipo,
            "criado_em": agora(), "registrada": False,
            "questoes": [{"id": q["id"], "ordem": ordem, "dados": q} for ordem, q in enumerate(questoes)],
        })

    def sessao(self, sessao_id: str) -> dict | None:
        doc = self.db.sessoes.find_one(self._f(_id=sessao_id), {"questoes": 0})
        if not doc:
            return None
        return {"id": doc["_id"], "usuario_id": doc["usuario_id"], "course_id": doc["course_id"],
                "topico": doc["topico"], "tipo": doc["tipo"], "criado_em": para_iso(doc["criado_em"]),
                "registrada": int(bool(doc.get("registrada")))}

    def marcar_sessao_registrada(self, sessao_id: str) -> bool:
        """True só na primeira vez (evita registrar o mesmo simulado duas vezes)."""
        r = self.db.sessoes.update_one(self._f(_id=sessao_id, registrada=False), {"$set": {"registrada": True}})
        return r.modified_count == 1

    def questao(self, questao_id: str) -> dict | None:
        doc = self.db.sessoes.find_one(self._f(**{"questoes.id": questao_id}))
        if not doc:
            return None
        q = next(q for q in doc["questoes"] if q["id"] == questao_id)
        return {"dados": q["dados"], "sessao_id": doc["_id"], "course_id": doc["course_id"]}

    def questoes_da_sessao(self, sessao_id: str) -> list[dict]:
        doc = self.db.sessoes.find_one(self._f(_id=sessao_id), {"questoes": 1})
        if not doc:
            return []
        return [q["dados"] for q in sorted(doc["questoes"], key=lambda q: q["ordem"])]

    def salvar_resposta(self, questao_id: str, sessao_id: str, course_id: int, assunto: str,
                        resposta: str, acertou: bool, nota: float, classificacao: str | None,
                        baixa_confianca: bool) -> None:
        """A última resposta fica nos campos de cima; cada envio entra em `tentativas` (até 20)."""
        momento = agora()
        tentativa = {"resposta": resposta, "acertou": bool(acertou), "nota": float(nota),
                     "classificacao": classificacao, "baixa_confianca": bool(baixa_confianca),
                     "respondido_em": momento}
        try:
            self.db.respostas.update_one(
                {"_id": questao_id, "usuario_id": self.uid},
                {"$set": {"sessao_id": sessao_id, "course_id": int(course_id), "assunto": assunto, **tentativa},
                 "$push": {"tentativas": {"$each": [tentativa], "$slice": -MAX_TENTATIVAS}}},
                upsert=True)
        except DuplicateKeyError:
            pass  # a questão é de outro usuário: nada muda (como o WHERE do upsert no SQLite)

    @staticmethod
    def _resposta_saida(doc: dict) -> dict:
        return {"questao_id": doc["_id"], "usuario_id": doc["usuario_id"], "sessao_id": doc["sessao_id"],
                "course_id": doc["course_id"], "assunto": doc["assunto"], "resposta": doc["resposta"],
                "acertou": int(bool(doc["acertou"])), "nota": float(doc["nota"]),
                "classificacao": doc.get("classificacao"), "baixa_confianca": int(bool(doc.get("baixa_confianca"))),
                "respondido_em": para_iso(doc["respondido_em"])}

    def respostas_da_sessao(self, sessao_id: str) -> list[dict]:
        return [self._resposta_saida(d) for d in self.db.respostas.find(self._f(sessao_id=sessao_id))]

    def acertos_por_topico(self) -> dict[int, list[dict]]:
        """{course_id: [{"nome", "acertos" (0-100)}]}, do pior para o melhor."""
        saida: dict[int, list[dict]] = {}
        grupos = self.db.respostas.aggregate([
            {"$match": {"usuario_id": self.uid}},
            {"$group": {"_id": {"course_id": "$course_id", "assunto": "$assunto"}, "media": {"$avg": "$nota"}}},
            {"$sort": {"media": 1, "_id.assunto": 1}},
        ])
        for g in grupos:
            saida.setdefault(int(g["_id"]["course_id"]), []).append(
                {"nome": g["_id"]["assunto"], "acertos": round(float(g["media"]) * 100)})
        return saida

    def respostas_desde(self, inicio: datetime) -> list[dict]:
        return [{"course_id": d["course_id"], "nota": float(d["nota"]), "respondido_em": para_iso(d["respondido_em"])}
                for d in self.db.respostas.find(self._f(respondido_em={"$gte": para_data(inicio)}),
                                                {"course_id": 1, "nota": 1, "respondido_em": 1})]
