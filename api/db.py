"""SQLite da API (data/glaux.db, fora do Git).

Guarda o que os agentes não guardam: resumos gerados, sessões de exercícios,
respostas do aluno (de onde saem os acertos por tópico e por semana), o
resultado da última sincronização de cada matéria e alguns valores soltos
(nome do aluno no Canvas etc.).
"""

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
CREATE TABLE IF NOT EXISTS sync_curso (
    course_id INTEGER PRIMARY KEY,
    ultima TEXT NOT NULL,
    anterior TEXT,
    novos INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS resumos (
    id TEXT PRIMARY KEY,
    course_id INTEGER NOT NULL,
    titulo TEXT NOT NULL,
    tema TEXT,
    conteudo TEXT NOT NULL,
    criado_em TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sessoes (
    id TEXT PRIMARY KEY,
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
    course_id INTEGER NOT NULL,
    assignment_id INTEGER NOT NULL,
    categoria TEXT NOT NULL,
    atualizado_em TEXT NOT NULL,
    PRIMARY KEY (course_id, assignment_id)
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
    course_id INTEGER NOT NULL,
    dia INTEGER NOT NULL,
    inicio TEXT NOT NULL,
    fim TEXT NOT NULL,
    local TEXT
);
CREATE TABLE IF NOT EXISTS materia_vista (
    course_id INTEGER PRIMARY KEY,
    visto_em TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS eventos_usuario (
    id TEXT PRIMARY KEY,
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
    excluida INTEGER NOT NULL DEFAULT 0,
    inicio TEXT,
    fim TEXT,
    titulo TEXT,
    descricao TEXT,
    PRIMARY KEY (serie, data)
);
CREATE TABLE IF NOT EXISTS eventos_desfazer (
    token TEXT PRIMARY KEY,
    estado TEXT NOT NULL,
    criado_em TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_respostas_curso ON respostas(course_id);
CREATE INDEX IF NOT EXISTS idx_resumos_curso ON resumos(course_id);
"""


MEDIA_APROVACAO_PADRAO = 5.0


def agora_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class Banco:
    """Acesso ao SQLite. Uma conexão compartilhada, protegida por lock (threads dos jobs)."""

    def __init__(self, caminho: Path):
        caminho.parent.mkdir(parents=True, exist_ok=True)
        self._con = sqlite3.connect(str(caminho), check_same_thread=False)
        self._con.row_factory = sqlite3.Row
        self._lock = threading.Lock()
        with self._lock:
            self._con.executescript(ESQUEMA)
            # Bancos antigos: a rotina ganhou o período de validade de cada linha.
            colunas = {l["name"] for l in self._con.execute("PRAGMA table_info(rotina_aulas)")}
            for coluna in ("desde", "ate"):
                if coluna not in colunas:
                    self._con.execute(f"ALTER TABLE rotina_aulas ADD COLUMN {coluna} TEXT")
            # Resumos ganharam a versão estruturada (JSON); os antigos ficam só com o markdown.
            if "estrutura" not in {l["name"] for l in self._con.execute("PRAGMA table_info(resumos)")}:
                self._con.execute("ALTER TABLE resumos ADD COLUMN estrutura TEXT")
            self._con.commit()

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
    def kv_get(self, chave: str) -> str | None:
        linhas = self._exec("SELECT valor FROM kv WHERE chave = ?", (chave,))
        return linhas[0]["valor"] if linhas else None

    def kv_set(self, chave: str, valor: str | None) -> None:
        self._exec(
            "INSERT INTO kv(chave, valor) VALUES(?, ?) "
            "ON CONFLICT(chave) DO UPDATE SET valor = excluded.valor",
            (chave, valor),
        )

    # --- sincronização --------------------------------------------------------
    def registrar_sync(self, course_id: int, novos: int) -> None:
        agora = agora_iso()
        self._exec(
            "INSERT INTO sync_curso(course_id, ultima, anterior, novos) VALUES(?, ?, NULL, ?) "
            "ON CONFLICT(course_id) DO UPDATE SET anterior = sync_curso.ultima, "
            "ultima = excluded.ultima, novos = excluded.novos",
            (course_id, agora, novos),
        )

    def syncs(self) -> dict[int, dict]:
        return {
            int(l["course_id"]): {"ultima": l["ultima"], "anterior": l["anterior"], "novos": l["novos"]}
            for l in self._exec("SELECT * FROM sync_curso")
        }

    # --- perfil do aluno e rotina de aulas ---------------------------------------
    def perfil(self) -> dict:
        """{curso, semestre, media_aprovacao, materias (lista de course_id | None), assistente_concluido}.
        materias=None: o aluno ainda não escolheu (todas aparecem)."""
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
        self._exec(
            "INSERT INTO perfil(id, curso, semestre, media_aprovacao, materias, assistente_concluido, atualizado_em) "
            "VALUES(1,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET curso = excluded.curso, "
            "semestre = excluded.semestre, media_aprovacao = excluded.media_aprovacao, "
            "materias = excluded.materias, assistente_concluido = excluded.assistente_concluido, "
            "atualizado_em = excluded.atualizado_em",
            (atual["curso"], atual["semestre"], atual["media_aprovacao"],
             json.dumps(atual["materias"]) if atual["materias"] is not None else None,
             int(bool(atual["assistente_concluido"])), agora_iso()),
        )
        return self.perfil()

    def rotina(self) -> list[dict]:
        """Linhas da rotina; `desde`/`ate` (YYYY-MM-DD ou None) limitam a validade de cada uma."""
        return [dict(l) for l in self._exec(
            "SELECT id, course_id, dia, inicio, fim, local, desde, ate FROM rotina_aulas ORDER BY dia, inicio")]

    def salvar_rotina(self, aulas: list[dict]) -> list[dict]:
        """Substitui toda a rotina (o assistente e as Configurações mandam a lista inteira).

        As alterações feitas no calendário em aulas avulsas deixam de valer.
        """
        with self._lock:
            self._con.execute("DELETE FROM rotina_aulas")
            self._con.execute("DELETE FROM eventos_excecao WHERE serie LIKE 'r-%'")
            self._con.executemany(
                "INSERT INTO rotina_aulas(course_id, dia, inicio, fim, local) VALUES(?,?,?,?,?)",
                [(a["course_id"], a["dia"], a["inicio"], a["fim"], a.get("local")) for a in aulas],
            )
            self._con.commit()
        return self.rotina()

    # --- linhas genéricas (eventos do calendário) ---------------------------------
    _TABELAS = {"rotina_aulas", "eventos_usuario"}

    def linha(self, tabela: str, id_: Any) -> dict | None:
        assert tabela in self._TABELAS
        linhas = self._exec(f"SELECT * FROM {tabela} WHERE id = ?", (id_,))
        return dict(linhas[0]) if linhas else None

    def inserir(self, tabela: str, campos: dict) -> Any:
        """Insere e devolve o id (o informado ou o gerado pelo SQLite)."""
        assert tabela in self._TABELAS
        nomes = list(campos)
        with self._lock:
            cur = self._con.execute(
                f"INSERT INTO {tabela}({', '.join(nomes)}) VALUES({', '.join('?' * len(nomes))})",
                [campos[n] for n in nomes])
            self._con.commit()
            return campos.get("id", cur.lastrowid)

    def atualizar(self, tabela: str, id_: Any, campos: dict) -> None:
        assert tabela in self._TABELAS
        if campos:
            self._exec(f"UPDATE {tabela} SET {', '.join(f'{n} = ?' for n in campos)} WHERE id = ?",
                       [*campos.values(), id_])

    def excluir(self, tabela: str, id_: Any) -> None:
        assert tabela in self._TABELAS
        self._exec(f"DELETE FROM {tabela} WHERE id = ?", (id_,))

    def eventos_usuario(self) -> list[dict]:
        return [dict(l) for l in self._exec("SELECT * FROM eventos_usuario ORDER BY inicio")]

    def excecoes(self, serie: str | None = None) -> list[dict]:
        if serie is None:
            return [dict(l) for l in self._exec("SELECT * FROM eventos_excecao")]
        return [dict(l) for l in self._exec("SELECT * FROM eventos_excecao WHERE serie = ?", (serie,))]

    def salvar_excecao(self, serie: str, data: str, **campos) -> None:
        """Cria ou substitui a exceção de uma ocorrência (campos: excluida, inicio, fim, titulo, descricao)."""
        atual = {"excluida": 0, "inicio": None, "fim": None, "titulo": None, "descricao": None}
        for l in self._exec("SELECT * FROM eventos_excecao WHERE serie = ? AND data = ?", (serie, data)):
            atual.update({k: l[k] for k in atual})
        atual.update(campos)
        self._exec(
            "INSERT OR REPLACE INTO eventos_excecao(serie, data, excluida, inicio, fim, titulo, descricao) "
            "VALUES(?,?,?,?,?,?,?)",
            (serie, data, int(bool(atual["excluida"])), atual["inicio"], atual["fim"], atual["titulo"],
             atual["descricao"]))

    def excluir_excecoes(self, serie: str, desde: str | None = None) -> None:
        if desde is None:
            self._exec("DELETE FROM eventos_excecao WHERE serie = ?", (serie,))
        else:
            self._exec("DELETE FROM eventos_excecao WHERE serie = ? AND data >= ?", (serie, desde))

    def restaurar_excecoes(self, serie: str, linhas: list[dict]) -> None:
        self.excluir_excecoes(serie)
        for l in linhas:
            self.salvar_excecao(serie, l["data"], **{k: l[k] for k in ("excluida", "inicio", "fim", "titulo",
                                                                       "descricao")})

    def salvar_desfazer(self, token: str, estado: dict) -> None:
        # Guarda só as últimas 50 ações: o "Desfazer" vale por poucos segundos.
        self._exec("INSERT INTO eventos_desfazer(token, estado, criado_em) VALUES(?,?,?)",
                   (token, json.dumps(estado), agora_iso()))
        self._exec("DELETE FROM eventos_desfazer WHERE token NOT IN "
                   "(SELECT token FROM eventos_desfazer ORDER BY criado_em DESC LIMIT 50)")

    def pegar_desfazer(self, token: str) -> dict | None:
        linhas = self._exec("SELECT estado FROM eventos_desfazer WHERE token = ?", (token,))
        if not linhas:
            return None
        self._exec("DELETE FROM eventos_desfazer WHERE token = ?", (token,))
        return json.loads(linhas[0]["estado"])

    # --- matérias vistas (badges de novidades) -----------------------------------
    def marcar_vista(self, course_id: int) -> None:
        self._exec("INSERT OR REPLACE INTO materia_vista(course_id, visto_em) VALUES(?, ?)",
                   (course_id, agora_iso()))

    def vistas(self) -> dict[int, str]:
        return {int(l["course_id"]): l["visto_em"] for l in self._exec("SELECT * FROM materia_vista")}

    # --- classificação das atividades do Canvas ---------------------------------
    def classificacoes_manuais(self, course_id: int) -> dict[int, str]:
        return {int(l["assignment_id"]): l["categoria"] for l in self._exec(
            "SELECT assignment_id, categoria FROM classificacao_manual WHERE course_id = ?", (course_id,))}

    def salvar_classificacao_manual(self, course_id: int, assignment_id: int, categoria: str) -> None:
        self._exec(
            "INSERT INTO classificacao_manual(course_id, assignment_id, categoria, atualizado_em) "
            "VALUES(?,?,?,?) ON CONFLICT(course_id, assignment_id) DO UPDATE SET "
            "categoria = excluded.categoria, atualizado_em = excluded.atualizado_em",
            (course_id, assignment_id, categoria, agora_iso()),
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
            "INSERT INTO resumos(id, course_id, titulo, tema, conteudo, criado_em, estrutura) VALUES(?,?,?,?,?,?,?)",
            (resumo_id, course_id, titulo, tema, conteudo, criado, estrutura),
        )
        return {"id": resumo_id, "titulo": titulo, "tema": tema, "criadoEm": criado, "conteudo": conteudo,
                "estrutura": estrutura, "course_id": course_id}

    def resumos(self, course_id: int | None = None) -> list[dict]:
        sql = "SELECT * FROM resumos"
        params: tuple = ()
        if course_id is not None:
            sql += " WHERE course_id = ?"
            params = (course_id,)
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
            "INSERT INTO sessoes(id, course_id, topico, tipo, criado_em) VALUES(?,?,?,?,?)",
            (sessao_id, course_id, topico, tipo, agora_iso()),
        )
        for ordem, q in enumerate(questoes):
            self._exec(
                "INSERT INTO questoes(id, sessao_id, ordem, dados) VALUES(?,?,?,?)",
                (q["id"], sessao_id, ordem, json.dumps(q, ensure_ascii=False)),
            )

    def sessao(self, sessao_id: str) -> dict | None:
        linhas = self._exec("SELECT * FROM sessoes WHERE id = ?", (sessao_id,))
        return dict(linhas[0]) if linhas else None

    def marcar_sessao_registrada(self, sessao_id: str) -> bool:
        """True só na primeira vez (evita registrar o mesmo simulado duas vezes)."""
        with self._lock:
            cur = self._con.execute(
                "UPDATE sessoes SET registrada = 1 WHERE id = ? AND registrada = 0", (sessao_id,))
            self._con.commit()
            return cur.rowcount == 1

    def questao(self, questao_id: str) -> dict | None:
        linhas = self._exec(
            "SELECT q.dados, q.sessao_id, s.course_id FROM questoes q "
            "JOIN sessoes s ON s.id = q.sessao_id WHERE q.id = ?",
            (questao_id,),
        )
        if not linhas:
            return None
        dados = json.loads(linhas[0]["dados"])
        return {"dados": dados, "sessao_id": linhas[0]["sessao_id"], "course_id": linhas[0]["course_id"]}

    def questoes_da_sessao(self, sessao_id: str) -> list[dict]:
        return [json.loads(l["dados"]) for l in
                self._exec("SELECT dados FROM questoes WHERE sessao_id = ? ORDER BY ordem", (sessao_id,))]

    def salvar_resposta(self, questao_id: str, sessao_id: str, course_id: int, assunto: str,
                        resposta: str, acertou: bool, nota: float, classificacao: str | None,
                        baixa_confianca: bool) -> None:
        self._exec(
            "INSERT INTO respostas(questao_id, sessao_id, course_id, assunto, resposta, acertou, nota, "
            "classificacao, baixa_confianca, respondido_em) VALUES(?,?,?,?,?,?,?,?,?,?) "
            "ON CONFLICT(questao_id) DO UPDATE SET resposta = excluded.resposta, "
            "acertou = excluded.acertou, nota = excluded.nota, classificacao = excluded.classificacao, "
            "baixa_confianca = excluded.baixa_confianca, respondido_em = excluded.respondido_em",
            (questao_id, sessao_id, course_id, assunto, resposta, int(acertou), nota,
             classificacao, int(baixa_confianca), agora_iso()),
        )

    def respostas_da_sessao(self, sessao_id: str) -> list[dict]:
        return [dict(l) for l in self._exec("SELECT * FROM respostas WHERE sessao_id = ?", (sessao_id,))]

    def acertos_por_topico(self) -> dict[int, list[dict]]:
        """{course_id: [{"nome", "acertos" (0-100)}]}, do pior para o melhor."""
        saida: dict[int, list[dict]] = {}
        linhas = self._exec(
            "SELECT course_id, assunto, AVG(nota) AS media FROM respostas "
            "GROUP BY course_id, assunto ORDER BY media ASC, assunto ASC"
        )
        for l in linhas:
            saida.setdefault(int(l["course_id"]), []).append(
                {"nome": l["assunto"], "acertos": round(float(l["media"]) * 100)}
            )
        return saida

    def respostas_desde(self, inicio: datetime) -> list[dict]:
        return [dict(l) for l in self._exec(
            "SELECT course_id, nota, respondido_em FROM respostas WHERE respondido_em >= ?",
            (inicio.astimezone(timezone.utc).isoformat(),),
        )]


def inicio_da_semana(d: datetime) -> datetime:
    """Domingo 00:00 (no fuso de d) da semana em que d cai."""
    base = d.replace(hour=0, minute=0, second=0, microsecond=0)
    return base - timedelta(days=(base.weekday() + 1) % 7)
