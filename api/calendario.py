"""Eventos editáveis do calendário: aulas da rotina e eventos do aluno (ou do Tutor).

Uma *série* é uma linha de `rotina_aulas` (chave "r-<id>") ou de `eventos_usuario`
(chave "u-<id>"). Séries semanais geram uma ocorrência por semana; ocorrências
alteradas ou excluídas ficam em `eventos_excecao` (serie, data original).

O id de cada ocorrência no front é "<chave>-<YYYY-MM-DD>" (data original), e as
rotas de edição recebem o escopo: "ocorrencia", "proximas" ou "todas".

Toda mudança guarda o estado anterior das séries tocadas e devolve um token de
desfazer (`desfazer(token)` volta tudo como estava).
"""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Literal, Optional

from .db import Banco, agora_iso
from .texto import local_util

Escopo = Literal["ocorrencia", "proximas", "todas"]
TIPOS_USUARIO = ("estudo", "aula", "pessoal", "prova")
ORIGENS = ("aluno", "tutor")


class ErroEvento(ValueError):
    """Pedido inválido (vira 404/422 na rota)."""

    def __init__(self, status: int, mensagem: str, detalhe: str | None = None):
        super().__init__(mensagem)
        self.status, self.mensagem, self.detalhe = status, mensagem, detalhe


def _local(dt: datetime) -> datetime:
    return dt.astimezone()


def _dt(texto: str) -> datetime:
    return _local(datetime.fromisoformat(texto))


def _hhmm(texto: str) -> time:
    h, _, m = texto.partition(":")
    return time(int(h), int(m or 0))


def _dia_semana(d: date) -> int:
    """0 = domingo, como no front e na rotina."""
    return (d.weekday() + 1) % 7


@dataclass
class Serie:
    chave: str                # "r-3" | "u-ab12"
    tabela: str               # rotina_aulas | eventos_usuario
    id: object
    origem: str               # rotina | aluno | tutor
    tipo: str                 # aula | estudo | pessoal | prova
    titulo: Optional[str]     # None na rotina (usa o nome da matéria)
    materia_id: Optional[int]
    descricao: Optional[str]
    local: Optional[str]
    semanal: bool
    dia: int                  # dia da semana das ocorrências
    hora_inicio: time
    duracao: timedelta
    desde: Optional[date]     # primeira data possível
    ate: Optional[date]       # última data possível
    primeira: Optional[datetime] = None  # evento único: início exato

    def datas(self, de: date, ate: date):
        """Datas originais das ocorrências entre de e ate (inclusive)."""
        if not self.semanal:
            d = self.primeira.date()
            if de <= d <= ate:
                yield d
            return
        ini = max(de, self.desde) if self.desde else de
        fim = min(ate, self.ate) if self.ate else ate
        d = ini + timedelta(days=(self.dia - _dia_semana(ini)) % 7)
        while d <= fim:
            yield d
            d += timedelta(days=7)

    def horario(self, d: date) -> tuple[datetime, datetime]:
        if not self.semanal:
            return self.primeira, self.primeira + self.duracao
        comeco = datetime.combine(d, self.hora_inicio).astimezone()
        return comeco, comeco + self.duracao


def _serie_rotina(l: dict) -> Serie:
    ini, fim = _hhmm(l["inicio"]), _hhmm(l["fim"])
    dur = datetime.combine(date.today(), fim) - datetime.combine(date.today(), ini)
    return Serie(
        chave=f"r-{l['id']}", tabela="rotina_aulas", id=l["id"], origem="rotina", tipo="aula", titulo=None,
        materia_id=l["course_id"], descricao=None, local=l.get("local"), semanal=True, dia=l["dia"],
        hora_inicio=ini, duracao=dur,
        desde=date.fromisoformat(l["desde"]) if l.get("desde") else None,
        ate=date.fromisoformat(l["ate"]) if l.get("ate") else None,
    )


def _serie_usuario(l: dict) -> Serie:
    ini, fim = _dt(l["inicio"]), _dt(l["fim"])
    rec = json.loads(l["recorrencia"]) if l.get("recorrencia") else None
    return Serie(
        chave=f"u-{l['id']}", tabela="eventos_usuario", id=l["id"], origem=l["origem"], tipo=l["tipo"],
        titulo=l["titulo"], materia_id=l.get("materia_id"), descricao=l.get("descricao"), local=None,
        semanal=bool(rec), dia=_dia_semana(ini.date()), hora_inicio=ini.time().replace(tzinfo=None),
        duracao=fim - ini, desde=ini.date(),
        ate=date.fromisoformat(rec["ate"]) if rec and rec.get("ate") else None,
        primeira=ini,
    )


def series(banco: Banco) -> list[Serie]:
    return [_serie_rotina(l) for l in banco.rotina()] + [_serie_usuario(l) for l in banco.eventos_usuario()]


def _serie(banco: Banco, chave: str) -> Serie:
    tipo, _, sid = chave.partition("-")
    if tipo == "r" and sid.isdigit() and (l := banco.linha("rotina_aulas", int(sid))):
        return _serie_rotina(l)
    if tipo == "u" and (l := banco.linha("eventos_usuario", sid)):
        return _serie_usuario(l)
    raise ErroEvento(404, "Evento não encontrado.", f"Não há evento com a chave {chave}.")


def separar_id(evento_id: str) -> tuple[str, date]:
    """"u-ab12-2026-12-07" → ("u-ab12", date(2026, 12, 7))."""
    try:
        return evento_id[:-11], date.fromisoformat(evento_id[-10:])
    except ValueError:
        raise ErroEvento(404, "Evento não encontrado.", f"Id inválido: {evento_id}.") from None


# ---------------------------------------------------------------------------
# Leitura
# ---------------------------------------------------------------------------
DESCRICAO_AULA = "Aula de {nome} com {professor}."


def ocorrencias(banco: Banco, materias: list[dict], inicio: datetime, fim: datetime) -> list[dict]:
    """Eventos editáveis no período, já no formato do front."""
    por_id = {m["id"]: m for m in materias}
    excecoes: dict[str, dict[str, dict]] = {}
    for e in banco.excecoes():
        excecoes.setdefault(e["serie"], {})[e["data"]] = e
    saida = []
    # Uma semana de folga dos dois lados: ocorrências movidas podem entrar ou sair do período.
    de, ate = (inicio - timedelta(days=7)).date(), (fim + timedelta(days=7)).date()
    for s in series(banco):
        m = por_id.get(str(s.materia_id)) if s.materia_id is not None else None
        if s.origem == "rotina" and not m:
            continue  # matéria desmarcada: a aula some
        for d in s.datas(de, ate):
            exc = excecoes.get(s.chave, {}).get(d.isoformat())
            if exc and exc["excluida"]:
                continue
            comeco, termino = s.horario(d)
            if exc and exc["inicio"]:
                comeco, termino = _dt(exc["inicio"]), _dt(exc["fim"])
            if termino < inicio or comeco > fim:
                continue
            titulo = (exc and exc["titulo"]) or s.titulo or (f"Aula de {m['nome']}" if m else "Aula")
            descricao = (exc and exc["descricao"]) or s.descricao
            if descricao is None and s.origem == "rotina" and m:
                descricao = DESCRICAO_AULA.format(nome=m["nome"], professor=m["professor"])
                if local_util(s.local):
                    descricao += f" Local: {local_util(s.local)}."
            ev = {
                "id": f"{s.chave}-{d.isoformat()}",
                "serie": s.chave,
                "title": titulo,
                "subject": m["sigla"] if m else "",
                "subjectName": m["nome"] if m else "",
                "materiaId": m["id"] if m else None,
                "cor": m["cor"] if m else None,
                "type": s.tipo,
                "start": comeco.isoformat(),
                "end": termino.isoformat(),
                "description": descricao or "",
                "fonte": s.origem,
                "editavel": True,
                "recorrente": s.semanal,
            }
            if local_util(s.local):
                ev["local"] = local_util(s.local)
            saida.append(ev)
    return saida


# Janela das provas do aluno que viram prazo da matéria (avisos, semana, desempenho).
DIAS_PROVAS_ANTES, DIAS_PROVAS_DEPOIS = 30, 180


def provas_aluno(banco: Banco, hoje: datetime) -> dict[int, list[dict]]:
    """{course_id: [prazo]} das provas que o aluno criou no calendário com matéria.

    Cada prazo tem o formato dos prazos do Canvas (categoria "avaliacao") e fonte "aluno",
    com o id da ocorrência no calendário (o evento já existe; não é duplicado).
    """
    de = (hoje - timedelta(days=DIAS_PROVAS_ANTES)).date()
    ate = (hoje + timedelta(days=DIAS_PROVAS_DEPOIS)).date()
    excecoes: dict[str, dict] = {}
    for l in banco.excecoes():
        excecoes.setdefault(l["serie"], {})[l["data"]] = l
    saida: dict[int, list[dict]] = {}
    for s in series(banco):
        if s.tipo != "prova" or s.materia_id is None:
            continue
        for d in s.datas(de, ate):
            exc = excecoes.get(s.chave, {}).get(d.isoformat())
            if exc and exc["excluida"]:
                continue
            comeco, _ = s.horario(d)
            if exc and exc["inicio"]:
                comeco = _dt(exc["inicio"])
            saida.setdefault(int(s.materia_id), []).append({
                "id": f"{s.chave}-{d.isoformat()}",
                "titulo": (exc and exc["titulo"]) or s.titulo or "Prova",
                "tipo": "prova",
                "categoria": "avaliacao",
                "data": comeco.astimezone().isoformat(),
                "entregue": False,
                "fonte": "aluno",
            })
    return saida


# ---------------------------------------------------------------------------
# Desfazer
# ---------------------------------------------------------------------------
class _Registro:
    """Estado anterior das séries tocadas por uma ação."""

    def __init__(self, banco: Banco):
        self.banco = banco
        self.series: dict[str, dict] = {}
        self.criadas: list[list] = []

    def guardar(self, s: Serie) -> None:
        if s.chave not in self.series:
            self.series[s.chave] = {"tabela": s.tabela, "id": s.id, "linha": self.banco.linha(s.tabela, s.id),
                                    "excecoes": self.banco.excecoes(s.chave)}

    def criada(self, tabela: str, id_, chave: str) -> None:
        self.criadas.append([tabela, id_, chave])

    def salvar(self) -> str:
        token = uuid.uuid4().hex
        self.banco.salvar_desfazer(token, {"series": self.series, "criadas": self.criadas})
        return token


def desfazer(banco: Banco, token: str) -> None:
    estado = banco.pegar_desfazer(token)
    if estado is None:
        raise ErroEvento(404, "Não dá mais para desfazer.", "A ação já foi desfeita ou é antiga demais.")
    if estado.get("reprogramacao"):
        _gravar_reprogramacao(banco, *estado["reprogramacao"])
    for tabela, id_, chave in estado["criadas"]:
        banco.excluir(tabela, id_)
        banco.excluir_excecoes(chave)
    for chave, s in estado["series"].items():
        banco.excluir(s["tabela"], s["id"])
        if s["linha"]:
            banco.inserir(s["tabela"], s["linha"])
        banco.restaurar_excecoes(chave, s["excecoes"])


# ---------------------------------------------------------------------------
# Criar, alterar e excluir
# ---------------------------------------------------------------------------
def _recorrencia(repetir_ate: Optional[date]) -> Optional[str]:
    return json.dumps({"freq": "semanal", "ate": repetir_ate.isoformat()}) if repetir_ate else None


def criar(banco: Banco, *, titulo: str, tipo: str, inicio: datetime, fim: datetime,
          materia_id: Optional[int] = None, descricao: Optional[str] = None,
          repetir_ate: Optional[date] = None, origem: str = "aluno") -> tuple[str, str]:
    """Cria um evento do aluno. Devolve (id da primeira ocorrência, token de desfazer)."""
    inicio, fim = _local(inicio), _local(fim)
    if fim <= inicio:
        raise ErroEvento(422, "Horário inválido.", "O fim precisa ser depois do início.")
    if repetir_ate and repetir_ate < inicio.date():
        raise ErroEvento(422, "Repetição inválida.", "A data final da repetição é anterior ao evento.")
    id_ = uuid.uuid4().hex[:12]
    banco.inserir("eventos_usuario", {
        "id": id_, "titulo": titulo, "tipo": tipo, "materia_id": materia_id, "inicio": inicio.isoformat(),
        "fim": fim.isoformat(), "descricao": descricao, "recorrencia": _recorrencia(repetir_ate),
        "origem": origem, "criado_em": agora_iso(),
    })
    reg = _Registro(banco)
    reg.criada("eventos_usuario", id_, f"u-{id_}")
    return f"u-{id_}-{inicio.date().isoformat()}", reg.salvar()


def _campos_serie(s: Serie, novo_inicio: datetime, novo_fim: datetime, dados: dict) -> dict:
    """Colunas da série para que as ocorrências passem a ter o novo horário (e os outros campos)."""
    if s.tabela == "rotina_aulas":
        campos = {"dia": _dia_semana(novo_inicio.date()), "inicio": novo_inicio.strftime("%H:%M"),
                  "fim": novo_fim.strftime("%H:%M")}
        if dados.get("materia_id") is not None:
            campos["course_id"] = dados["materia_id"]
        return campos
    campos = {"inicio": novo_inicio.isoformat(), "fim": novo_fim.isoformat()}
    for chave in ("titulo", "tipo", "descricao"):
        if chave in dados:
            campos[chave] = dados[chave]
    if "materia_id" in dados:
        campos["materia_id"] = dados["materia_id"]
    if "repetir_ate" in dados:
        campos["recorrencia"] = _recorrencia(dados["repetir_ate"])
    return campos


def alterar(banco: Banco, evento_id: str, escopo: Escopo, dados: dict) -> str:
    """Move, redimensiona ou edita. `dados`: inicio, fim, titulo, tipo, materia_id, descricao, repetir_ate."""
    chave, d = separar_id(evento_id)
    s = _serie(banco, chave)
    exc = {e["data"]: e for e in banco.excecoes(chave)}.get(d.isoformat())
    atual_ini, atual_fim = s.horario(d)
    if exc and exc["inicio"]:
        atual_ini, atual_fim = _dt(exc["inicio"]), _dt(exc["fim"])
    novo_ini = _local(dados["inicio"]) if dados.get("inicio") else atual_ini
    novo_fim = _local(dados["fim"]) if dados.get("fim") else atual_fim
    if novo_fim <= novo_ini:
        raise ErroEvento(422, "Horário inválido.", "O fim precisa ser depois do início.")
    if s.origem == "rotina" and novo_ini.date() != novo_fim.date():
        raise ErroEvento(422, "Horário inválido.", "Uma aula precisa começar e terminar no mesmo dia.")

    reg = _Registro(banco)
    reg.guardar(s)
    if not s.semanal or (escopo == "proximas" and s.desde and d <= s.desde):
        escopo = "todas"  # evento único, ou "próximas" a partir da primeira: é a série inteira

    if escopo == "ocorrencia":
        extras = {k: dados[k] for k in ("titulo", "descricao") if k in dados}
        banco.salvar_excecao(chave, d.isoformat(), excluida=0, inicio=novo_ini.isoformat(),
                             fim=novo_fim.isoformat(), **extras)
    elif escopo == "todas":
        if s.semanal and s.tabela == "eventos_usuario":
            # A série inteira anda o mesmo tanto que esta ocorrência andou.
            base_ini = s.primeira + (novo_ini - atual_ini)
            campos = _campos_serie(s, base_ini, base_ini + (novo_fim - novo_ini), dados)
        else:
            campos = _campos_serie(s, novo_ini, novo_fim, dados)
        if _dia_semana(novo_ini.date()) != _dia_semana(atual_ini.date()):
            banco.excluir_excecoes(chave)  # as datas originais mudaram
        banco.atualizar(s.tabela, s.id, campos)
    else:  # proximas: a série antiga acaba na véspera e começa uma nova
        antes = (d - timedelta(days=1)).isoformat()
        linha = banco.linha(s.tabela, s.id)
        nova = {k: v for k, v in linha.items() if k != "id"}
        nova.update(_campos_serie(s, novo_ini, novo_fim, dados))
        if s.tabela == "rotina_aulas":
            nova["desde"] = novo_ini.date().isoformat()
            banco.atualizar(s.tabela, s.id, {"ate": antes})
            novo_id = banco.inserir(s.tabela, nova)
            reg.criada(s.tabela, novo_id, f"r-{novo_id}")
        else:
            nova["id"] = uuid.uuid4().hex[:12]
            nova["criado_em"] = agora_iso()
            rec = json.loads(linha["recorrencia"]) if linha["recorrencia"] else {"freq": "semanal"}
            banco.atualizar(s.tabela, s.id, {"recorrencia": json.dumps({**rec, "ate": antes})})
            if "repetir_ate" not in dados:
                nova["recorrencia"] = linha["recorrencia"]
            banco.inserir(s.tabela, nova)
            reg.criada(s.tabela, nova["id"], f"u-{nova['id']}")
        banco.excluir_excecoes(chave, d.isoformat())
    return reg.salvar()


def excluir(banco: Banco, evento_id: str, escopo: Escopo) -> str:
    chave, d = separar_id(evento_id)
    s = _serie(banco, chave)
    reg = _Registro(banco)
    reg.guardar(s)
    primeira = not s.desde or d <= s.desde
    if not s.semanal or escopo == "todas" or (escopo == "proximas" and primeira):
        banco.excluir(s.tabela, s.id)
        banco.excluir_excecoes(chave)
    elif escopo == "ocorrencia":
        banco.salvar_excecao(chave, d.isoformat(), excluida=1)
    else:
        antes = (d - timedelta(days=1)).isoformat()
        if s.tabela == "rotina_aulas":
            banco.atualizar(s.tabela, s.id, {"ate": antes})
        else:
            linha = banco.linha(s.tabela, s.id)
            rec = json.loads(linha["recorrencia"])
            banco.atualizar(s.tabela, s.id, {"recorrencia": json.dumps({**rec, "ate": antes})})
        banco.excluir_excecoes(chave, d.isoformat())
    return reg.salvar()


# ---------------------------------------------------------------------------
# Reprogramar o que não é do aluno: itens do Canvas e revisões do Glaux
# ---------------------------------------------------------------------------
# Só o card muda de lugar no calendário. Nada vai para o Canvas, e prazos, avisos, "Sua semana"
# e Desempenho continuam saindo da data real (dados.prazos não lê estas tabelas).
_KV_REVISOES = "revisoes_reprogramadas"


def _revisoes(banco: Banco) -> dict[str, dict]:
    return json.loads(banco.kv_get(_KV_REVISOES) or "{}")


def reprogramacoes(banco: Banco) -> dict[str, dict]:
    """{chave: {"inicio", "fim"}}: "curso-assignment" (Canvas) ou o id do evento (revisão)."""
    return {**_revisoes(banco), **banco.reprogramacoes_canvas()}


def _gravar_reprogramacao(banco: Banco, chave: str, horario: Optional[dict]) -> None:
    """Grava o horário do card; None volta para a data original."""
    if "-revisao-" in chave:
        revisoes = _revisoes(banco)
        revisoes.pop(chave, None)
        if horario:
            revisoes[chave] = horario
        banco.kv_set(_KV_REVISOES, json.dumps(revisoes))
        return
    curso, assignment = (int(x) for x in chave.split("-"))
    if horario:
        banco.salvar_reprogramacao_canvas(curso, assignment, horario["inicio"], horario["fim"])
    else:
        banco.excluir_reprogramacao_canvas(curso, assignment)


def reprogramar(banco: Banco, evento: dict, inicio: Optional[datetime], fim: Optional[datetime]) -> str:
    """Muda só o horário do card no calendário (sem inicio e fim: volta para a data original).

    `evento`: o evento na data original (dados.listar_eventos sem reprogramações).
    """
    chave = evento.get("atividadeId") or evento["id"]
    horario = None
    if inicio and fim:
        inicio, fim = _local(inicio), _local(fim)
        if fim <= inicio:
            raise ErroEvento(422, "Horário inválido.", "O fim precisa ser depois do início.")
        if (inicio, fim) != (_dt(evento["start"]), _dt(evento["end"])):  # arrastou de volta: não é reprogramação
            horario = {"inicio": inicio.isoformat(), "fim": fim.isoformat()}
    antes = reprogramacoes(banco).get(chave)
    _gravar_reprogramacao(banco, chave, horario)
    token = uuid.uuid4().hex
    banco.salvar_desfazer(token, {"series": {}, "criadas": [], "reprogramacao": [chave, antes]})
    return token
