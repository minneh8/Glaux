"""SQLite da API (data/glaux.db, fora do Git).

Guarda o que os agentes não guardam: usuários, resumos gerados, sessões de exercícios,
respostas do aluno (de onde saem os acertos por tópico e por semana), o resultado da
última sincronização de cada matéria e alguns valores soltos.

Dados do aluno são separados por `usuario_id`. `banco.do_usuario(uid, ...)` devolve uma
visão do banco (mesma conexão) em que todas as leituras e escritas valem só para aquele
usuário. A visão padrão (uid 0) é a dos dados antigos, de antes do login, que ainda não
têm dono: `migrar_sem_dono` passa tudo isso para um usuário.

Continua compartilhado: `classificacao_llm` (cache da LLM por atividade do curso).
"""

import copy
import json
import sqlite3
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterable

ESQUEMA = """
CREATE TABLE IF NOT EXISTS kv (
    chave TEXT PRIMARY KEY,
    valor TEXT
);
CREATE TABLE IF NOT EXISTS usuarios (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nome TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    senha_hash TEXT NOT NULL,
    curso TEXT,
    semestre INTEGER,
    media_aprovacao REAL NOT NULL DEFAULT 5.0,
    materias TEXT,
    assistente_concluido INTEGER NOT NULL DEFAULT 0,
    canvas_token_cifrado TEXT,
    canvas_usuario_id TEXT,
    canvas_nome TEXT,
    canvas_avatar TEXT,
    ultima_sync TEXT,
    versao_sessao INTEGER NOT NULL DEFAULT 0,
    criado_em TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS matriculas (
    usuario_id INTEGER NOT NULL,
    course_id INTEGER NOT NULL,
    nome TEXT,
    PRIMARY KEY (usuario_id, course_id)
);
CREATE TABLE IF NOT EXISTS avisos_lidos (
    usuario_id INTEGER NOT NULL,
    aviso_id TEXT NOT NULL,
    lido_em TEXT NOT NULL,
    PRIMARY KEY (usuario_id, aviso_id)
);
CREATE TABLE IF NOT EXISTS sync_curso (
    usuario_id INTEGER NOT NULL DEFAULT 0,
    course_id INTEGER NOT NULL,
    ultima TEXT NOT NULL,
    anterior TEXT,
    novos INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (usuario_id, course_id)
);
CREATE TABLE IF NOT EXISTS resumos (
    id TEXT PRIMARY KEY,
    usuario_id INTEGER NOT NULL DEFAULT 0,
    course_id INTEGER NOT NULL,
    titulo TEXT NOT NULL,
    tema TEXT,
    conteudo TEXT NOT NULL,
    criado_em TEXT NOT NULL,
    estrutura TEXT
);
CREATE TABLE IF NOT EXISTS sessoes (
    id TEXT PRIMARY KEY,
    usuario_id INTEGER NOT NULL DEFAULT 0,
    course_id INTEGER NOT NULL,
    topico TEXT NOT NULL,
    tipo TEXT NOT NULL,
    criado_em TEXT NOT NULL,
    registrada INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS questoes (
    id TEXT PRIMARY KEY,
    sessao_id TEXT NOT NULL REFERENCES sessoes(id),
    ordem INTEGER NOT NULL,
    dados TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS respostas (
    questao_id TEXT PRIMARY KEY REFERENCES questoes(id),
    usuario_id INTEGER NOT NULL DEFAULT 0,
    sessao_id TEXT NOT NULL,
    course_id INTEGER NOT NULL,
    assunto TEXT NOT NULL,
    resposta TEXT NOT NULL,
    acertou INTEGER NOT NULL,
    nota REAL NOT NULL,
    classificacao TEXT,
    baixa_confianca INTEGER NOT NULL DEFAULT 0,
    respondido_em TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS classificacao_manual (
    usuario_id INTEGER NOT NULL DEFAULT 0,
    course_id INTEGER NOT NULL,
    assignment_id INTEGER NOT NULL,
    categoria TEXT NOT NULL,
    atualizado_em TEXT NOT NULL,
    PRIMARY KEY (usuario_id, course_id, assignment_id)
);
CREATE TABLE IF NOT EXISTS classificacao_llm (
    course_id INTEGER NOT NULL,
    assignment_id INTEGER NOT NULL,
    chave TEXT NOT NULL,
    categoria TEXT,
    confianca REAL,
    motivo TEXT,
    criado_em TEXT NOT NULL,
    PRIMARY KEY (course_id, assignment_id)
);
CREATE TABLE IF NOT EXISTS perfil (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    curso TEXT,
    semestre INTEGER,
    media_aprovacao REAL NOT NULL DEFAULT 5.0,
    materias TEXT,
    assistente_concluido INTEGER NOT NULL DEFAULT 0,
    atualizado_em TEXT
);
CREATE TABLE IF NOT EXISTS rotina_aulas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    usuario_id INTEGER NOT NULL DEFAULT 0,
    course_id INTEGER NOT NULL,
    dia INTEGER NOT NULL,
    inicio TEXT NOT NULL,
    fim TEXT NOT NULL,
    local TEXT,
    desde TEXT,
    ate TEXT
);
CREATE TABLE IF NOT EXISTS materia_vista (
    usuario_id INTEGER NOT NULL DEFAULT 0,
    course_id INTEGER NOT NULL,
    visto_em TEXT NOT NULL,
    PRIMARY KEY (usuario_id, course_id)
);
CREATE TABLE IF NOT EXISTS eventos_usuario (
    id TEXT PRIMARY KEY,
    usuario_id INTEGER NOT NULL DEFAULT 0,
    titulo TEXT NOT NULL,
    tipo TEXT NOT NULL,
    materia_id INTEGER,
    inicio TEXT NOT NULL,
    fim TEXT NOT NULL,
    descricao TEXT,
    recorrencia TEXT,
    origem TEXT NOT NULL DEFAULT 'aluno',
    criado_em TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS eventos_excecao (
    serie TEXT NOT NULL,
    data TEXT NOT NULL,
    usuario_id INTEGER NOT NULL DEFAULT 0,
    excluida INTEGER NOT NULL DEFAULT 0,
    inicio TEXT,
    fim TEXT,
    titulo TEXT,
    descricao TEXT,
    PRIMARY KEY (serie, data)
);
CREATE TABLE IF NOT EXISTS reprogramacao_canvas (
    usuario_id INTEGER NOT NULL,
    course_id INTEGER NOT NULL,
    assignment_id INTEGER NOT NULL,
    inicio TEXT NOT NULL,
    fim TEXT NOT NULL,
    PRIMARY KEY (usuario_id, course_id, assignment_id)
);
CREATE TABLE IF NOT EXISTS eventos_desfazer (
    token TEXT PRIMARY KEY,
    usuario_id INTEGER NOT NULL DEFAULT 0,
    estado TEXT NOT NULL,
    criado_em TEXT NOT NULL
);
"""

# Criados depois das migrações (em bancos antigos a coluna usuario_id só existe depois delas).
INDICES = """
CREATE INDEX IF NOT EXISTS idx_respostas_usuario ON respostas(usuario_id, course_id);
CREATE INDEX IF NOT EXISTS idx_resumos_usuario ON resumos(usuario_id, course_id);
CREATE INDEX IF NOT EXISTS idx_eventos_usuario ON eventos_usuario(usuario_id);
CREATE INDEX IF NOT EXISTS idx_rotina_usuario ON rotina_aulas(usuario_id);
CREATE INDEX IF NOT EXISTS idx_excecao_usuario ON eventos_excecao(usuario_id);
"""

# Tabelas que ganharam usuario_id com ALTER TABLE (a chave primária não muda).
_COM_COLUNA = ("rotina_aulas", "eventos_usuario", "eventos_excecao", "eventos_desfazer",
               "resumos", "sessoes", "respostas")
# Tabelas em que usuario_id entra na chave primária: são recriadas copiando os dados.
_RECRIADAS = {
    "sync_curso": "course_id, ultima, anterior, novos",
    "materia_vista": "course_id, visto_em",
    "classificacao_manual": "course_id, assignment_id, categoria, atualizado_em",
}
# Tudo que é do aluno (para migrar e para excluir a conta).
TABELAS_DO_ALUNO = (*_COM_COLUNA, *_RECRIADAS, "matriculas", "avisos_lidos", "reprogramacao_canvas")
# Valores soltos que eram do único aluno de antes do login.
_KV_DO_ALUNO = ("perfil_nome", "perfil_avatar", "canvas_ok", "ultima_sync")

MEDIA_APROVACAO_PADRAO = 5.0
SEM_DONO = 0


def agora_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class Banco:
    """Acesso ao SQLite. Uma conexão compartilhada, protegida por lock (threads dos jobs).

    `uid` é o usuário da visão (0 = dados antigos sem dono). `pasta_raw_pessoal` é onde ficam
    os JSONs pessoais do Canvas (assignments, atividades, notas); None = a pasta raw antiga.
    """

    def __init__(self, caminho: Path):
        caminho.parent.mkdir(parents=True, exist_ok=True)
        self.caminho = caminho
        self.uid = SEM_DONO
        self.pasta_raw_pessoal: Path | None = None
        self._con = sqlite3.connect(str(caminho), check_same_thread=False)
        self._con.row_factory = sqlite3.Row
        self._lock = threading.Lock()
        with self._lock:
            self._migrar_esquema()

    def do_usuario(self, uid: int, pasta_raw_pessoal: Path | None = None) -> "Banco":
        """Visão do banco presa a um usuário (mesma conexão e mesmo lock)."""
        visao = copy.copy(self)
        visao.uid = uid
        visao.pasta_raw_pessoal = pasta_raw_pessoal
        return visao

    # --- esquema --------------------------------------------------------------
    def _colunas(self, tabela: str) -> set[str]:
        return {l["name"] for l in self._con.execute(f"PRAGMA table_info({tabela})")}

    def _migrar_esquema(self) -> None:
        tabelas = {l["name"] for l in self._con.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        antigo = "kv" in tabelas and "usuarios" not in tabelas
        if antigo:
            self._backup("antes-usuarios")
        self._con.executescript(ESQUEMA)
        # Bancos antigos: a rotina ganhou o período de validade de cada linha.
        colunas = self._colunas("rotina_aulas")
        for coluna in ("desde", "ate"):
            if coluna not in colunas:
                self._con.execute(f"ALTER TABLE rotina_aulas ADD COLUMN {coluna} TEXT")
        # Resumos ganharam a versão estruturada (JSON); os antigos ficam só com o markdown.
        if "estrutura" not in self._colunas("resumos"):
            self._con.execute("ALTER TABLE resumos ADD COLUMN estrutura TEXT")
        # Login: os dados de antes ficam com usuario_id = 0 (sem dono) até alguém assumir.
        for tabela in _COM_COLUNA:
            if "usuario_id" not in self._colunas(tabela):
                self._con.execute(f"ALTER TABLE {tabela} ADD COLUMN usuario_id INTEGER NOT NULL DEFAULT 0")
        for tabela, campos in _RECRIADAS.items():
            if "usuario_id" not in self._colunas(tabela):
                self._recriar_com_usuario(tabela, campos)
        self._con.executescript(INDICES)
        self._con.commit()

    def _recriar_com_usuario(self, tabela: str, campos: str) -> None:
        criar = next(b for b in ESQUEMA.split(";") if f"CREATE TABLE IF NOT EXISTS {tabela} (" in b)
        self._con.execute(f"ALTER TABLE {tabela} RENAME TO {tabela}_antiga")
        self._con.execute(criar)
        self._con.execute(f"INSERT INTO {tabela}(usuario_id, {campos}) SELECT 0, {campos} FROM {tabela}_antiga")
        self._con.execute(f"DROP TABLE {tabela}_antiga")

    def _backup(self, motivo: str) -> Path:
        """Cópia do banco em data/_backup/ antes de uma mudança de esquema."""
        pasta = self.caminho.parent / "_backup"
        pasta.mkdir(parents=True, exist_ok=True)
        destino = pasta / f"glaux-{motivo}-{datetime.now():%Y%m%d-%H%M%S}.db"
        copia = sqlite3.connect(str(destino))
        try:
            self._con.backup(copia)
        finally:
            copia.close()
        return destino

    def fechar(self) -> None:
        with self._lock:
            self._con.close()

    def _exec(self, sql: str, params: Iterable[Any] = ()) -> list[sqlite3.Row]:
        with self._lock:
            cur = self._con.execute(sql, tuple(params))
            linhas = cur.fetchall()
            self._con.commit()
            return linhas

    # --- valores soltos -------------------------------------------------------
    def _chave_kv(self, chave: str) -> str:
        return f"u{self.uid}:{chave}" if self.uid else chave

    def kv_get(self, chave: str) -> str | None:
        linhas = self._exec("SELECT valor FROM kv WHERE chave = ?", (self._chave_kv(chave),))
        return linhas[0]["valor"] if linhas else None

    def kv_set(self, chave: str, valor: str | None) -> None:
        self._exec(
            "INSERT INTO kv(chave, valor) VALUES(?, ?) "
            "ON CONFLICT(chave) DO UPDATE SET valor = excluded.valor",
            (self._chave_kv(chave), valor),
        )

    # --- usuários ---------------------------------------------------------------
    def criar_usuario(self, nome: str, email: str, senha_hash: str, curso: str | None,
                      semestre: int | None) -> int:
        with self._lock:
            cur = self._con.execute(
                "INSERT INTO usuarios(nome, email, senha_hash, curso, semestre, criado_em) VALUES(?,?,?,?,?,?)",
                (nome, email, senha_hash, curso, semestre, agora_iso()))
            self._con.commit()
            return int(cur.lastrowid)

    def usuario(self, uid: int) -> dict | None:
        linhas = self._exec("SELECT * FROM usuarios WHERE id = ?", (uid,))
        return dict(linhas[0]) if linhas else None

    def usuario_por_email(self, email: str) -> dict | None:
        linhas = self._exec("SELECT * FROM usuarios WHERE email = ?", (email,))
        return dict(linhas[0]) if linhas else None

    _CAMPOS_USUARIO = {"nome", "senha_hash", "curso", "semestre", "media_aprovacao", "materias",
                       "assistente_concluido", "canvas_token_cifrado", "canvas_usuario_id", "canvas_nome",
                       "canvas_avatar", "ultima_sync"}

    def atualizar_usuario(self, uid: int, **campos) -> None:
        campos = {k: v for k, v in campos.items() if k in self._CAMPOS_USUARIO}
        if campos:
            self._exec(f"UPDATE usuarios SET {', '.join(f'{k} = ?' for k in campos)} WHERE id = ?",
                       [*campos.values(), uid])

    def nova_versao_sessao(self, uid: int) -> int:
        """Invalida todas as sessões abertas do usuário (o JWT guarda a versão antiga)."""
        self._exec("UPDATE usuarios SET versao_sessao = versao_sessao + 1 WHERE id = ?", (uid,))
        u = self.usuario(uid)
        return int(u["versao_sessao"]) if u else 0

    def excluir_usuario(self, uid: int) -> None:
        with self._lock:
            sessoes = "SELECT id FROM sessoes WHERE usuario_id = ?"
            self._con.execute(f"DELETE FROM questoes WHERE sessao_id IN ({sessoes})", (uid,))
            for tabela in TABELAS_DO_ALUNO:
                self._con.execute(f"DELETE FROM {tabela} WHERE usuario_id = ?", (uid,))
            self._con.execute("DELETE FROM kv WHERE chave LIKE ?", (f"u{uid}:%",))
            self._con.execute("DELETE FROM usuarios WHERE id = ?", (uid,))
            self._con.commit()

    # --- matrículas (cursos que o token do usuário enxerga) ------------------------
    def definir_matriculas(self, cursos: dict[int, str]) -> None:
        with self._lock:
            self._con.execute("DELETE FROM matriculas WHERE usuario_id = ?", (self.uid,))
            self._con.executemany("INSERT INTO matriculas(usuario_id, course_id, nome) VALUES(?,?,?)",
                                  [(self.uid, int(cid), nome) for cid, nome in cursos.items()])
            self._con.commit()

    def nomes_matriculas(self) -> dict[int, str]:
        """{course_id: nome no Canvas} das matrículas do usuário (vazio na visão sem dono)."""
        if not self.uid:
            return {}
        return {int(l["course_id"]): l["nome"] for l in self._exec(
            "SELECT course_id, nome FROM matriculas WHERE usuario_id = ?", (self.uid,)) if l["nome"]}

    def matriculas(self) -> set[int] | None:
        """Cursos do usuário; None na visão sem dono (dados antigos: todos os cursos locais)."""
        if not self.uid:
            return None
        return {int(l["course_id"]) for l in self._exec(
            "SELECT course_id FROM matriculas WHERE usuario_id = ?", (self.uid,))}

    # --- dados antigos (de antes do login) ---------------------------------------
    def tem_linhas_sem_dono(self) -> bool:
        for tabela in _COM_COLUNA + tuple(_RECRIADAS):
            if self._exec(f"SELECT 1 FROM {tabela} WHERE usuario_id = 0 LIMIT 1"):
                return True
        return bool(self._exec("SELECT 1 FROM perfil LIMIT 1"))

    def migrar_sem_dono(self, uid: int) -> None:
        """Passa os dados sem dono (usuario_id = 0, perfil e valores soltos antigos) para `uid`."""
        legado = self.do_usuario(SEM_DONO).perfil()
        tinha_perfil = bool(self._exec("SELECT 1 FROM perfil LIMIT 1"))
        with self._lock:
            for tabela in _COM_COLUNA + tuple(_RECRIADAS):
                # OR IGNORE: se o usuário já tem a mesma chave, vale a dele; o resto antigo sai.
                self._con.execute(f"UPDATE OR IGNORE {tabela} SET usuario_id = ? WHERE usuario_id = 0", (uid,))
                self._con.execute(f"DELETE FROM {tabela} WHERE usuario_id = 0")
            if tinha_perfil:
                atual = self._con.execute("SELECT curso, semestre FROM usuarios WHERE id = ?", (uid,)).fetchone()
                self._con.execute(
                    "UPDATE usuarios SET curso = ?, semestre = ?, media_aprovacao = ?, materias = ?, "
                    "assistente_concluido = ? WHERE id = ?",
                    ((atual["curso"] if atual else None) or legado["curso"],
                     (atual["semestre"] if atual else None) or legado["semestre"],
                     legado["media_aprovacao"],
                     json.dumps(legado["materias"]) if legado["materias"] is not None else None,
                     int(legado["assistente_concluido"]), uid))
                self._con.execute("DELETE FROM perfil")
            for chave in _KV_DO_ALUNO:
                linha = self._con.execute("SELECT valor FROM kv WHERE chave = ?", (chave,)).fetchone()
                if linha is not None:
                    self._con.execute("INSERT OR REPLACE INTO kv(chave, valor) VALUES(?, ?)",
                                      (f"u{uid}:{chave}", linha["valor"]))
                    self._con.execute("DELETE FROM kv WHERE chave = ?", (chave,))
            self._con.commit()

    # --- sincronização --------------------------------------------------------
    def registrar_sync(self, course_id: int, novos: int) -> None:
        self._exec(
            "INSERT INTO sync_curso(usuario_id, course_id, ultima, anterior, novos) VALUES(?, ?, ?, NULL, ?) "
            "ON CONFLICT(usuario_id, course_id) DO UPDATE SET anterior = sync_curso.ultima, "
            "ultima = excluded.ultima, novos = excluded.novos",
            (self.uid, course_id, agora_iso(), novos),
        )

    def syncs(self) -> dict[int, dict]:
        return {
            int(l["course_id"]): {"ultima": l["ultima"], "anterior": l["anterior"], "novos": l["novos"]}
            for l in self._exec("SELECT * FROM sync_curso WHERE usuario_id = ?", (self.uid,))
        }

    # --- perfil do aluno e rotina de aulas ---------------------------------------
    def perfil(self) -> dict:
        """{curso, semestre, media_aprovacao, materias (lista de course_id | None), assistente_concluido}.
        materias=None: o aluno ainda não escolheu (todas aparecem)."""
        if self.uid:
            linhas = self._exec("SELECT * FROM usuarios WHERE id = ?", (self.uid,))
        else:
            linhas = self._exec("SELECT * FROM perfil WHERE id = 1")
        if not linhas:
            return {"curso": None, "semestre": None, "media_aprovacao": MEDIA_APROVACAO_PADRAO,
                    "materias": None, "assistente_concluido": False}
        l = linhas[0]
        return {
            "curso": l["curso"],
            "semestre": l["semestre"],
            "media_aprovacao": float(l["media_aprovacao"]),
            "materias": json.loads(l["materias"]) if l["materias"] is not None else None,
            "assistente_concluido": bool(l["assistente_concluido"]),
        }

    def salvar_perfil(self, **campos) -> dict:
        """Atualiza só os campos passados (curso, semestre, media_aprovacao, materias, assistente_concluido)."""
        atual = self.perfil()
        atual.update({k: v for k, v in campos.items() if k in atual})
        valores = (atual["curso"], atual["semestre"], atual["media_aprovacao"],
                   json.dumps(atual["materias"]) if atual["materias"] is not None else None,
                   int(bool(atual["assistente_concluido"])))
        if self.uid:
            self._exec("UPDATE usuarios SET curso = ?, semestre = ?, media_aprovacao = ?, materias = ?, "
                       "assistente_concluido = ? WHERE id = ?", (*valores, self.uid))
        else:
            self._exec(
                "INSERT INTO perfil(id, curso, semestre, media_aprovacao, materias, assistente_concluido, "
                "atualizado_em) VALUES(1,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET curso = excluded.curso, "
                "semestre = excluded.semestre, media_aprovacao = excluded.media_aprovacao, "
                "materias = excluded.materias, assistente_concluido = excluded.assistente_concluido, "
                "atualizado_em = excluded.atualizado_em",
                (*valores, agora_iso()),
            )
        return self.perfil()

    def rotina(self) -> list[dict]:
        """Linhas da rotina; `desde`/`ate` (YYYY-MM-DD ou None) limitam a validade de cada uma."""
        return [dict(l) for l in self._exec(
            "SELECT id, course_id, dia, inicio, fim, local, desde, ate FROM rotina_aulas "
            "WHERE usuario_id = ? ORDER BY dia, inicio", (self.uid,))]

    def salvar_rotina(self, aulas: list[dict]) -> list[dict]:
        """Substitui toda a rotina (o assistente e as Configurações mandam a lista inteira).

        As alterações feitas no calendário em aulas avulsas deixam de valer.
        """
        with self._lock:
            self._con.execute("DELETE FROM rotina_aulas WHERE usuario_id = ?", (self.uid,))
            self._con.execute("DELETE FROM eventos_excecao WHERE serie LIKE 'r-%' AND usuario_id = ?", (self.uid,))
            self._con.executemany(
                "INSERT INTO rotina_aulas(usuario_id, course_id, dia, inicio, fim, local) VALUES(?,?,?,?,?,?)",
                [(self.uid, a["course_id"], a["dia"], a["inicio"], a["fim"], a.get("local")) for a in aulas],
            )
            self._con.commit()
        return self.rotina()

    # --- linhas genéricas (eventos do calendário) ---------------------------------
    _TABELAS = {"rotina_aulas", "eventos_usuario"}

    def linha(self, tabela: str, id_: Any) -> dict | None:
        assert tabela in self._TABELAS
        linhas = self._exec(f"SELECT * FROM {tabela} WHERE id = ? AND usuario_id = ?", (id_, self.uid))
        if not linhas:
            return None
        saida = dict(linhas[0])
        saida.pop("usuario_id", None)
        return saida

    def inserir(self, tabela: str, campos: dict) -> Any:
        """Insere e devolve o id (o informado ou o gerado pelo SQLite)."""
        assert tabela in self._TABELAS
        campos = {**{k: v for k, v in campos.items() if k != "usuario_id"}, "usuario_id": self.uid}
        nomes = list(campos)
        with self._lock:
            cur = self._con.execute(
                f"INSERT INTO {tabela}({', '.join(nomes)}) VALUES({', '.join('?' * len(nomes))})",
                [campos[n] for n in nomes])
            self._con.commit()
            return campos.get("id", cur.lastrowid)

    def atualizar(self, tabela: str, id_: Any, campos: dict) -> None:
        assert tabela in self._TABELAS
        campos = {k: v for k, v in campos.items() if k != "usuario_id"}
        if campos:
            self._exec(f"UPDATE {tabela} SET {', '.join(f'{n} = ?' for n in campos)} "
                       "WHERE id = ? AND usuario_id = ?", [*campos.values(), id_, self.uid])

    def excluir(self, tabela: str, id_: Any) -> None:
        assert tabela in self._TABELAS
        self._exec(f"DELETE FROM {tabela} WHERE id = ? AND usuario_id = ?", (id_, self.uid))

    def eventos_usuario(self) -> list[dict]:
        return [{k: l[k] for k in l.keys() if k != "usuario_id"} for l in self._exec(
            "SELECT * FROM eventos_usuario WHERE usuario_id = ? ORDER BY inicio", (self.uid,))]

    def excecoes(self, serie: str | None = None) -> list[dict]:
        if serie is None:
            linhas = self._exec("SELECT * FROM eventos_excecao WHERE usuario_id = ?", (self.uid,))
        else:
            linhas = self._exec("SELECT * FROM eventos_excecao WHERE serie = ? AND usuario_id = ?", (serie, self.uid))
        return [{k: l[k] for k in l.keys() if k != "usuario_id"} for l in linhas]

    def salvar_excecao(self, serie: str, data: str, **campos) -> None:
        """Cria ou substitui a exceção de uma ocorrência (campos: excluida, inicio, fim, titulo, descricao)."""
        atual = {"excluida": 0, "inicio": None, "fim": None, "titulo": None, "descricao": None}
        for l in self._exec("SELECT * FROM eventos_excecao WHERE serie = ? AND data = ? AND usuario_id = ?",
                            (serie, data, self.uid)):
            atual.update({k: l[k] for k in atual})
        atual.update(campos)
        self._exec(
            "INSERT OR REPLACE INTO eventos_excecao(serie, data, usuario_id, excluida, inicio, fim, titulo, "
            "descricao) VALUES(?,?,?,?,?,?,?,?)",
            (serie, data, self.uid, int(bool(atual["excluida"])), atual["inicio"], atual["fim"],
             atual["titulo"], atual["descricao"]))

    def excluir_excecoes(self, serie: str, desde: str | None = None) -> None:
        if desde is None:
            self._exec("DELETE FROM eventos_excecao WHERE serie = ? AND usuario_id = ?", (serie, self.uid))
        else:
            self._exec("DELETE FROM eventos_excecao WHERE serie = ? AND data >= ? AND usuario_id = ?",
                       (serie, desde, self.uid))

    def restaurar_excecoes(self, serie: str, linhas: list[dict]) -> None:
        self.excluir_excecoes(serie)
        for l in linhas:
            self.salvar_excecao(serie, l["data"], **{k: l[k] for k in ("excluida", "inicio", "fim", "titulo",
                                                                       "descricao")})

    # --- itens do Canvas reprogramados no calendário (o Canvas não muda) -------------
    def reprogramacoes_canvas(self) -> dict[str, dict]:
        """{"curso-assignment": {"inicio", "fim"}} do usuário."""
        return {f"{l['course_id']}-{l['assignment_id']}": {"inicio": l["inicio"], "fim": l["fim"]}
                for l in self._exec("SELECT * FROM reprogramacao_canvas WHERE usuario_id = ?", (self.uid,))}

    def salvar_reprogramacao_canvas(self, course_id: int, assignment_id: int, inicio: str, fim: str) -> None:
        self._exec("INSERT OR REPLACE INTO reprogramacao_canvas(usuario_id, course_id, assignment_id, inicio, fim) "
                   "VALUES(?,?,?,?,?)", (self.uid, course_id, assignment_id, inicio, fim))

    def excluir_reprogramacao_canvas(self, course_id: int, assignment_id: int) -> None:
        self._exec("DELETE FROM reprogramacao_canvas WHERE usuario_id = ? AND course_id = ? AND assignment_id = ?",
                   (self.uid, course_id, assignment_id))

    def salvar_desfazer(self, token: str, estado: dict) -> None:
        # Guarda só as últimas 50 ações de cada aluno: o "Desfazer" vale por poucos segundos.
        self._exec("INSERT INTO eventos_desfazer(token, usuario_id, estado, criado_em) VALUES(?,?,?,?)",
                   (token, self.uid, json.dumps(estado), agora_iso()))
        self._exec("DELETE FROM eventos_desfazer WHERE usuario_id = ? AND token NOT IN "
                   "(SELECT token FROM eventos_desfazer WHERE usuario_id = ? ORDER BY criado_em DESC LIMIT 50)",
                   (self.uid, self.uid))

    def pegar_desfazer(self, token: str) -> dict | None:
        linhas = self._exec("SELECT estado FROM eventos_desfazer WHERE token = ? AND usuario_id = ?",
                            (token, self.uid))
        if not linhas:
            return None
        self._exec("DELETE FROM eventos_desfazer WHERE token = ? AND usuario_id = ?", (token, self.uid))
        return json.loads(linhas[0]["estado"])

    # --- matérias vistas (badges de novidades) e avisos lidos ------------------------
    def marcar_vista(self, course_id: int) -> None:
        self._exec("INSERT OR REPLACE INTO materia_vista(usuario_id, course_id, visto_em) VALUES(?, ?, ?)",
                   (self.uid, course_id, agora_iso()))

    def vistas(self) -> dict[int, str]:
        return {int(l["course_id"]): l["visto_em"] for l in self._exec(
            "SELECT * FROM materia_vista WHERE usuario_id = ?", (self.uid,))}

    def avisos_lidos(self) -> list[str]:
        return [l["aviso_id"] for l in self._exec(
            "SELECT aviso_id FROM avisos_lidos WHERE usuario_id = ? ORDER BY lido_em", (self.uid,))]

    def marcar_avisos_lidos(self, ids: list[str]) -> None:
        agora = agora_iso()
        with self._lock:
            self._con.executemany("INSERT OR IGNORE INTO avisos_lidos(usuario_id, aviso_id, lido_em) VALUES(?,?,?)",
                                  [(self.uid, i, agora) for i in ids])
            self._con.commit()

    # --- classificação das atividades do Canvas ---------------------------------
    def classificacoes_manuais(self, course_id: int) -> dict[int, str]:
        return {int(l["assignment_id"]): l["categoria"] for l in self._exec(
            "SELECT assignment_id, categoria FROM classificacao_manual WHERE course_id = ? AND usuario_id = ?",
            (course_id, self.uid))}

    def salvar_classificacao_manual(self, course_id: int, assignment_id: int, categoria: str) -> None:
        self._exec(
            "INSERT INTO classificacao_manual(usuario_id, course_id, assignment_id, categoria, atualizado_em) "
            "VALUES(?,?,?,?,?) ON CONFLICT(usuario_id, course_id, assignment_id) DO UPDATE SET "
            "categoria = excluded.categoria, atualizado_em = excluded.atualizado_em",
            (self.uid, course_id, assignment_id, categoria, agora_iso()),
        )

    def classificacoes_llm(self, course_id: int) -> dict[int, dict]:
        return {int(l["assignment_id"]): dict(l) for l in self._exec(
            "SELECT assignment_id, chave, categoria, confianca, motivo FROM classificacao_llm "
            "WHERE course_id = ?", (course_id,))}

    def salvar_classificacao_llm(self, course_id: int, assignment_id: int, chave: str,
                                 categoria: str | None, confianca: float | None, motivo: str | None) -> None:
        self._exec(
            "INSERT INTO classificacao_llm(course_id, assignment_id, chave, categoria, confianca, motivo, "
            "criado_em) VALUES(?,?,?,?,?,?,?) ON CONFLICT(course_id, assignment_id) DO UPDATE SET "
            "chave = excluded.chave, categoria = excluded.categoria, confianca = excluded.confianca, "
            "motivo = excluded.motivo, criado_em = excluded.criado_em",
            (course_id, assignment_id, chave, categoria, confianca, motivo, agora_iso()),
        )

    # --- resumos --------------------------------------------------------------
    def salvar_resumo(self, resumo_id: str, course_id: int, titulo: str, tema: str | None,
                      conteudo: str, estrutura: str | None = None) -> dict:
        criado = agora_iso()
        self._exec(
            "INSERT INTO resumos(id, usuario_id, course_id, titulo, tema, conteudo, criado_em, estrutura) "
            "VALUES(?,?,?,?,?,?,?,?)",
            (resumo_id, self.uid, course_id, titulo, tema, conteudo, criado, estrutura),
        )
        return {"id": resumo_id, "titulo": titulo, "tema": tema, "criadoEm": criado, "conteudo": conteudo,
                "estrutura": estrutura, "course_id": course_id}

    def resumos(self, course_id: int | None = None) -> list[dict]:
        sql = "SELECT * FROM resumos WHERE usuario_id = ?"
        params: tuple = (self.uid,)
        if course_id is not None:
            sql += " AND course_id = ?"
            params += (course_id,)
        sql += " ORDER BY criado_em DESC"
        return [
            {"id": l["id"], "titulo": l["titulo"], "criadoEm": l["criado_em"],
             "conteudo": l["conteudo"], "course_id": l["course_id"], "tema": l["tema"],
             "estrutura": l["estrutura"]}
            for l in self._exec(sql, params)
        ]

    # --- exercícios -----------------------------------------------------------
    def criar_sessao(self, sessao_id: str, course_id: int, topico: str, tipo: str,
                     questoes: list[dict]) -> None:
        self._exec(
            "INSERT INTO sessoes(id, usuario_id, course_id, topico, tipo, criado_em) VALUES(?,?,?,?,?,?)",
            (sessao_id, self.uid, course_id, topico, tipo, agora_iso()),
        )
        for ordem, q in enumerate(questoes):
            self._exec(
                "INSERT INTO questoes(id, sessao_id, ordem, dados) VALUES(?,?,?,?)",
                (q["id"], sessao_id, ordem, json.dumps(q, ensure_ascii=False)),
            )

    def sessao(self, sessao_id: str) -> dict | None:
        linhas = self._exec("SELECT * FROM sessoes WHERE id = ? AND usuario_id = ?", (sessao_id, self.uid))
        return dict(linhas[0]) if linhas else None

    def marcar_sessao_registrada(self, sessao_id: str) -> bool:
        """True só na primeira vez (evita registrar o mesmo simulado duas vezes)."""
        with self._lock:
            cur = self._con.execute(
                "UPDATE sessoes SET registrada = 1 WHERE id = ? AND registrada = 0 AND usuario_id = ?",
                (sessao_id, self.uid))
            self._con.commit()
            return cur.rowcount == 1

    def questao(self, questao_id: str) -> dict | None:
        linhas = self._exec(
            "SELECT q.dados, q.sessao_id, s.course_id FROM questoes q "
            "JOIN sessoes s ON s.id = q.sessao_id WHERE q.id = ? AND s.usuario_id = ?",
            (questao_id, self.uid),
        )
        if not linhas:
            return None
        dados = json.loads(linhas[0]["dados"])
        return {"dados": dados, "sessao_id": linhas[0]["sessao_id"], "course_id": linhas[0]["course_id"]}

    def questoes_da_sessao(self, sessao_id: str) -> list[dict]:
        return [json.loads(l["dados"]) for l in self._exec(
            "SELECT q.dados FROM questoes q JOIN sessoes s ON s.id = q.sessao_id "
            "WHERE q.sessao_id = ? AND s.usuario_id = ? ORDER BY q.ordem", (sessao_id, self.uid))]

    def salvar_resposta(self, questao_id: str, sessao_id: str, course_id: int, assunto: str,
                        resposta: str, acertou: bool, nota: float, classificacao: str | None,
                        baixa_confianca: bool) -> None:
        self._exec(
            "INSERT INTO respostas(questao_id, usuario_id, sessao_id, course_id, assunto, resposta, acertou, "
            "nota, classificacao, baixa_confianca, respondido_em) VALUES(?,?,?,?,?,?,?,?,?,?,?) "
            "ON CONFLICT(questao_id) DO UPDATE SET resposta = excluded.resposta, "
            "acertou = excluded.acertou, nota = excluded.nota, classificacao = excluded.classificacao, "
            "baixa_confianca = excluded.baixa_confianca, respondido_em = excluded.respondido_em "
            "WHERE respostas.usuario_id = excluded.usuario_id",
            (questao_id, self.uid, sessao_id, course_id, assunto, resposta, int(acertou), nota,
             classificacao, int(baixa_confianca), agora_iso()),
        )

    def respostas_da_sessao(self, sessao_id: str) -> list[dict]:
        return [dict(l) for l in self._exec(
            "SELECT * FROM respostas WHERE sessao_id = ? AND usuario_id = ?", (sessao_id, self.uid))]

    def acertos_por_topico(self) -> dict[int, list[dict]]:
        """{course_id: [{"nome", "acertos" (0-100)}]}, do pior para o melhor."""
        saida: dict[int, list[dict]] = {}
        linhas = self._exec(
            "SELECT course_id, assunto, AVG(nota) AS media FROM respostas WHERE usuario_id = ? "
            "GROUP BY course_id, assunto ORDER BY media ASC, assunto ASC", (self.uid,)
        )
        for l in linhas:
            saida.setdefault(int(l["course_id"]), []).append(
                {"nome": l["assunto"], "acertos": round(float(l["media"]) * 100)}
            )
        return saida

    def respostas_desde(self, inicio: datetime) -> list[dict]:
        return [dict(l) for l in self._exec(
            "SELECT course_id, nota, respondido_em FROM respostas WHERE respondido_em >= ? AND usuario_id = ?",
            (inicio.astimezone(timezone.utc).isoformat(), self.uid),
        )]


def inicio_da_semana(d: datetime) -> datetime:
    """Domingo 00:00 (no fuso de d) da semana em que d cai."""
    base = d.replace(hour=0, minute=0, second=0, microsecond=0)
    return base - timedelta(days=(base.weekday() + 1) % 7)
