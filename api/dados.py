"""Leitura dos dados locais (data/raw) e conversão para os tipos do frontend.

Nada aqui chama rede ou LLM: só lê o que os agentes já gravaram
(_arquivos.json, assignments.json) e o que salvar_extras_curso grava
(curso.json, notas.json, avisos.json), e junta com o SQLite da API.
"""

import json
import logging
import re
import unicodedata
from datetime import datetime, timedelta, timezone
from pathlib import Path

from src.agente_canvas.catalogo import ler_json, para_datetime
from src.agente_tutor.node import COURSE_MAP_LOCAL
from src.agente_tutor.service import TutorService, _limpar_nome_curso, _remover_html
from src.interface.acoes import cursos_locais

from api import config, mock_dados
from api.calendario import provas_aluno
from api.db import Banco, inicio_da_semana
from api.resumo_estruturado import resumo_json
from api.texto import formatar_nome, titulo_frase

logger = logging.getLogger("glaux.api")

CORES = ["azul", "teal", "violeta", "coral", "ambar", "rosa"]

# Categorias do Agente Canvas → categorias do front (slide | lista | livro).
CATEGORIA_FRONT = {
    "slides": "slide",
    "listas": "lista",
    "trabalho": "lista",
    "livros": "livro",
    "outros": "livro",
}

_MINUSCULAS = {"de", "da", "do", "das", "dos", "e", "a", "o", "as", "os", "às", "aos", "para", "em",
               "na", "no", "com", "ao", "à"}
_ROMANOS = {"i": 1, "ii": 2, "iii": 3, "iv": 4, "v": 5, "vi": 6, "vii": 7, "viii": 8}
_PRATICA = {"pratica", "prática"}
_SEM_SIGLA = _MINUSCULAS | _PRATICA | {"estudos"}
_RE_LISTA = re.compile(r"\b(lista|exerc[ií]cios?|atividade|quiz|question[áa]rio)\b", re.IGNORECASE)


def _sem_acento(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", texto) if unicodedata.category(c) != "Mn")


def agora() -> datetime:
    return datetime.now().astimezone()


def iso(d: datetime | None) -> str | None:
    return d.astimezone(timezone.utc).isoformat().replace("+00:00", "Z") if d else None


# ---------------------------------------------------------------------------
# Nome e sigla das matérias
# ---------------------------------------------------------------------------
def nome_bonito(nome: str) -> str:
    """"ESTUDOS DE BANCO DE DADOS I - PRATICA" → "Estudos de Banco de Dados I (Prática)"."""
    palavras = (_limpar_nome_curso(nome) or nome or "").split()
    saida = []
    pratica = False
    for i, p in enumerate(palavras):
        pl = p.lower()
        if _sem_acento(pl) in _PRATICA and i == len(palavras) - 1 and i > 0:
            pratica = True
        elif pl in _ROMANOS:
            saida.append(p.upper())
        elif len(p) == 2 and p.isupper() and pl not in _MINUSCULAS:
            saida.append(p)  # siglas curtas: "TI"
        elif i > 0 and pl in _MINUSCULAS:
            saida.append(pl)
        else:
            saida.append(pl[:1].upper() + pl[1:])
    texto = " ".join(saida)
    return f"{texto} (Prática)" if pratica else texto


def sigla_de(nome: str) -> str:
    """Iniciais das palavras importantes até o numeral romano, + número e P de prática."""
    palavras = (_limpar_nome_curso(nome) or nome or "").split()
    iniciais, numero, pratica = "", "", False
    for p in palavras:
        pl = _sem_acento(p.lower())
        if pl in _PRATICA:
            pratica = True
        elif pl in _ROMANOS:
            numero = numero or str(_ROMANOS[pl])
        elif pl not in _SEM_SIGLA and not numero and len(iniciais) < 3 and p[:1].isalpha():
            iniciais += p[0].upper()
    return (iniciais or "M") + numero + ("P" if pratica else "")


def info_curso(course_id: int, raw: Path) -> dict:
    """{nome, professores, generico} de curso.json; senão do mapa local do Tutor; senão genérico."""
    dados = ler_json(raw / str(course_id) / "curso.json", {}) or {}
    nome = dados.get("nome") or COURSE_MAP_LOCAL.get(course_id)
    return {
        "nome": nome or f"Disciplina {course_id}",
        "professores": dados.get("professores") or [],
        "generico": not nome,
    }


def completar_nomes_cursos(raw: Path, nomes: dict[int, str]) -> None:
    """Grava curso.json com o nome do Canvas nas pastas locais que ainda não têm nome.

    O nome vem do token (matrículas) antes da primeira sincronização, que é quem grava o
    curso.json completo (com professores). Sem isso o assistente mostraria "Disciplina 93501".
    """
    from src.agente_canvas.catalogo import gravar_json_atomico

    for cid, nome in nomes.items():
        pasta = raw / str(cid)
        if not nome or not pasta.is_dir():
            continue
        atual = ler_json(pasta / "curso.json", {}) or {}
        if atual.get("nome"):
            continue
        try:
            gravar_json_atomico(pasta / "curso.json", {**atual, "id": int(cid), "nome": nome,
                                                       "professores": atual.get("professores") or []})
        except OSError as e:
            logger.info("Não deu para gravar o nome do curso %s: %s", cid, e)


def nome_exibido(course_id: int, raw: Path) -> str:
    info = info_curso(course_id, raw)
    return info["nome"] if info["generico"] else nome_bonito(info["nome"])


def cursos(raw: Path, banco: Banco | None = None) -> list[int]:
    """Cursos com pasta local; com um usuário, só os dele (matrículas vindas do token)."""
    ids = cursos_locais(str(raw))
    permitidos = banco.matriculas() if banco is not None else None
    return ids if permitidos is None else [c for c in ids if c in permitidos]


def pasta_pessoal(course_id: int, raw: Path, banco: Banco | None = None) -> Path:
    """Onde ficam assignments/atividades/notas do aluno (por usuário; sem usuário, a pasta raw)."""
    base = banco.pasta_raw_pessoal if banco is not None and banco.pasta_raw_pessoal else raw
    return base / str(course_id)


# ---------------------------------------------------------------------------
# Matérias
# ---------------------------------------------------------------------------
def _mtime_iso(*caminhos: Path) -> str | None:
    tempos = [c.stat().st_mtime for c in caminhos if c.exists()]
    return iso(datetime.fromtimestamp(max(tempos), tz=timezone.utc)) if tempos else None


def tipo_prazo(nome: str) -> str:
    if TutorService._REGEX_PROVA.search(nome or ""):
        return "prova"
    if _RE_LISTA.search(nome or ""):
        return "lista"
    return "trabalho"


def materiais(course_id: int, raw: Path) -> list[dict]:
    catalogo = ler_json(raw / str(course_id) / "_arquivos.json", {}) or {}
    itens = []
    for fid, e in catalogo.items():
        data = para_datetime(e.get("updated_at")) or para_datetime(e.get("baixado_em"))
        itens.append({
            "id": f"{course_id}-{fid}",
            "nome": e.get("nome") or e.get("nome_local") or "Arquivo sem nome",
            "categoria": CATEGORIA_FRONT.get(e.get("categoria"), "livro"),
            "publicadoEm": iso(data) or iso(agora()),
        })
    itens.sort(key=lambda m: m["publicadoEm"], reverse=True)
    return itens


def tarefas(course_id: int, raw: Path, banco: Banco | None = None) -> list[dict]:
    return ler_json(pasta_pessoal(course_id, raw, banco) / "assignments.json", []) or []


# ---------------------------------------------------------------------------
# Atividades do Canvas: tarefa, avaliação ou nota consolidada
# ---------------------------------------------------------------------------
CATEGORIAS_COM_PRAZO = ("tarefa", "avaliacao")
# componente_nota (participação, presença…) conta na média, mas nunca vira prazo nem evento.
CATEGORIAS_NA_MEDIA = ("tarefa", "avaliacao", "componente_nota")
_ESTADOS_ENTREGUE = {"submitted", "graded", "pending_review"}


def _dados_atividades(course_id: int, raw: Path, banco: Banco | None = None) -> dict:
    """atividades.json (salvar_extras_curso); se ainda não existir, monta do formato antigo
    (assignments.json + notas.json), sem tipos de submissão nem grupos."""
    pasta = pasta_pessoal(course_id, raw, banco)
    dados_ = ler_json(pasta / "atividades.json", None)
    if isinstance(dados_, dict) and isinstance(dados_.get("atividades"), list):
        return dados_
    notas = {n.get("id"): n for n in ler_json(pasta / "notas.json", []) or []}
    atividades_ = []
    for t in tarefas(course_id, raw, banco):
        n = notas.get(t.get("id")) or {}
        atividades_.append({
            "id": t.get("id"),
            "nome": t.get("name") or "",
            "grupo_id": None,
            "submission_types": [],
            "points_possible": n.get("points_possible"),
            "grading_type": None,
            "omit_from_final_grade": False,
            "due_at": t.get("due_at"),
            "publicada": True,
            "envio": {
                "estado": "graded" if n.get("score") is not None else ("submitted" if t.get("submitted") else None),
                "nota": n.get("score"),
                "avaliado_em": n.get("graded_at"),
            },
        })
    return {"aplicar_pesos_grupos": False, "grupos": [], "atividades": atividades_, "legado": True}


def atividades(course_id: int, raw: Path, banco: Banco | None = None) -> list[dict]:
    """Assignments publicados do curso, cada um com categoria, confianca, motivo e origem
    (regras | llm | manual). O override manual vence; o cache da LLM só vale para os
    ambíguos e enquanto nome, grupo e tipos não mudarem."""
    from src.agente_canvas.classificar_atividades import chave_cache, classificar

    d = _dados_atividades(course_id, raw, banco)
    grupos = {g.get("id"): g for g in d.get("grupos") or []}
    manuais = banco.classificacoes_manuais(course_id) if banco else {}
    cache = banco.classificacoes_llm(course_id) if banco else {}
    saida = []
    for a in d["atividades"]:
        if a.get("publicada") is False:
            continue
        g = grupos.get(a.get("grupo_id")) or {}
        nome_grupo = g.get("nome")
        c = classificar(a, nome_grupo)
        item = {**a, "grupo": nome_grupo, "peso_grupo": g.get("peso"), "categoria": c.categoria,
                "confianca": c.confianca, "motivo": c.motivo, "origem": "regras", "ambigua": c.ambigua}
        aid = a.get("id")
        llm = cache.get(aid)
        if aid in manuais:
            item.update(categoria=manuais[aid], confianca=1.0, motivo="definido por você",
                        origem="manual", ambigua=False)
        elif c.ambigua and llm and llm["chave"] == chave_cache(a, nome_grupo) and llm["categoria"]:
            item.update(categoria=llm["categoria"], confianca=llm["confianca"], motivo=llm["motivo"],
                        origem="llm", ambigua=False)
        saida.append(item)
    return saida


def resolver_ambiguas(course_id: int, raw: Path, banco: Banco, perguntar) -> int:
    """Pergunta à LLM só pelos ambíguos que ainda não estão no cache. Devolve quantos perguntou.

    Args:
        perguntar: (atividade, nome_do_grupo) -> (Classificacao | None, respondeu: bool).
    """
    from src.agente_canvas.classificar_atividades import chave_cache

    cache = banco.classificacoes_llm(course_id)
    perguntas = 0
    for a in atividades(course_id, raw, banco):
        if not a["ambigua"]:
            continue
        chave = chave_cache(a, a["grupo"])
        if (cache.get(a.get("id")) or {}).get("chave") == chave:
            continue  # já perguntou (mesmo que a LLM tenha ficado em dúvida)
        perguntas += 1
        c, respondeu = perguntar(a, a["grupo"])
        if respondeu:
            banco.salvar_classificacao_llm(course_id, a.get("id"), chave, c.categoria if c else None,
                                           c.confianca if c else None, c.motivo if c else None)
    return perguntas


def aplicar_pesos_grupos(course_id: int, raw: Path, banco: Banco | None = None) -> bool:
    return bool(_dados_atividades(course_id, raw, banco).get("aplicar_pesos_grupos"))


def entregue(a: dict) -> bool:
    envio = a.get("envio") or {}
    return bool(envio.get("enviado_em")) or envio.get("estado") in _ESTADOS_ENTREGUE


def _nota_0a10(a: dict) -> float | None:
    """Nota normalizada para 0–10 (score / points_possible × 10)."""
    envio = a.get("envio") or {}
    nota, pontos = envio.get("nota"), a.get("points_possible")
    if nota is None or envio.get("dispensado"):
        return None
    if pontos:
        return round(max(0.0, min(10.0, float(nota) / float(pontos) * 10)), 1)
    if a.get("categoria") == "nota_consolidada" and 0 <= float(nota) <= 10:
        return round(float(nota), 1)  # média lançada sem pontos: já está em 0–10
    return None


def prazos(course_id: int, raw: Path, banco: Banco | None = None) -> list[dict]:
    """Só tarefas e avaliações com due_at. Nota consolidada nunca vira prazo."""
    saida = []
    for a in atividades(course_id, raw, banco):
        due = para_datetime(a.get("due_at"))
        if not due or a["categoria"] not in CATEGORIAS_COM_PRAZO:
            continue
        nome = a.get("nome") or "Tarefa sem título"
        saida.append({
            "id": f"{course_id}-{a.get('id')}",
            "titulo": titulo_frase(nome),
            "tipo": "prova" if a["categoria"] == "avaliacao" else ("lista" if _RE_LISTA.search(nome) else "trabalho"),
            "categoria": a["categoria"],
            "data": iso(due),
            "entregue": entregue(a),
            "canvasUrl": config.url_canvas(course_id, a.get("id")),
        })
    saida.sort(key=lambda p: p["data"])
    return saida


# ---------------------------------------------------------------------------
# Perfil: matérias acompanhadas, turmas e sugestões do assistente
# ---------------------------------------------------------------------------
_RE_TURMA = re.compile(r"\b\d{4}-(\d{2})-\d{2}-\w+\b")
_RE_NAO_DISCIPLINA = re.compile(r"\b(profoco|canal|comunidade|ambientac\w*|monitoria|nivelamento|tutoria)\b")
CURSOS_CONHECIDOS = [
    "Engenharia de Software", "Ciência da Computação", "Sistemas de Informação", "Engenharia de Computação",
    "Análise e Desenvolvimento de Sistemas", "Inteligência Artificial", "Ciência de Dados",
    "Engenharia Elétrica", "Engenharia Civil", "Engenharia Mecânica", "Engenharia de Produção",
    "Engenharia Química", "Administração", "Direito", "Arquitetura e Urbanismo", "Psicologia",
    "Medicina", "Enfermagem", "Ciências Contábeis", "Jornalismo", "Publicidade e Propaganda",
]


def _norm(texto: str | None) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9]+", " ", _sem_acento((texto or "").lower()))).strip()


def turma_de(course_id: int, raw: Path) -> str | None:
    """"... (MAT) 0101-06-26-2s" → "06" (código da turma no nome do curso)."""
    achado = _RE_TURMA.search(info_curso(course_id, raw)["nome"])
    return achado.group(1) if achado else None


def _base_turma(course_id: int, raw: Path) -> str:
    """Nome da disciplina sem "prática", para achar turmas irmãs (teórica × prática)."""
    palavras = _norm(_limpar_nome_curso(info_curso(course_id, raw)["nome"])).split()
    return " ".join(p for p in palavras if p not in _PRATICA and p != "pratica")


def _eh_pratica(course_id: int, raw: Path) -> bool:
    return "pratica" in _norm(_limpar_nome_curso(info_curso(course_id, raw)["nome"])).split()


def turmas_irmas(raw: Path, ids: list[int] | None = None) -> dict[int, int]:
    """{course_id da turma prática: course_id da teórica} quando as duas existem."""
    ids = ids if ids is not None else cursos(raw)
    teoricas = {_base_turma(c, raw): c for c in ids if not _eh_pratica(c, raw)}
    return {c: teoricas[_base_turma(c, raw)] for c in ids
            if _eh_pratica(c, raw) and _base_turma(c, raw) in teoricas}


# Matérias que existiam quando o aluno escolheu as acompanhadas (kv, JSON de ids). As que
# chegam depois (sincronizadas mais tarde) aparecem sozinhas; só some o que ele desmarcou.
KV_MATERIAS_CONHECIDAS = "materias_conhecidas"


def registrar_materias_conhecidas(raw: Path, banco: Banco) -> None:
    """Chamar ao salvar as matérias acompanhadas: as que ele viu e não marcou ficam ocultas."""
    banco.kv_set(KV_MATERIAS_CONHECIDAS, json.dumps(cursos(raw, banco)))


def cursos_visiveis(raw: Path, banco: Banco | None) -> list[int]:
    """As matérias que o aluno acompanha (todas, enquanto ele não escolheu), mais as que
    chegaram depois da escolha. Perfil salvo antes de existir o registro das conhecidas:
    só as marcadas contam como vistas, então as outras aparecem."""
    ids = cursos(raw, banco)
    escolhidas = banco.perfil()["materias"] if banco else None
    if escolhidas is None:
        return ids
    marcadas = {int(x) for x in escolhidas}
    texto = banco.kv_get(KV_MATERIAS_CONHECIDAS)
    conhecidas = {int(x) for x in json.loads(texto)} if texto else marcadas
    return [c for c in ids if c in marcadas or c not in conhecidas]


def sugestao_curso(raw: Path, banco: Banco | None = None) -> str | None:
    """Curso mais citado nos nomes das matérias (ex.: "… - ENGENHARIA DE SOFTWARE")."""
    nomes = [_norm(info_curso(c, raw)["nome"]) for c in cursos(raw, banco)]
    contagem = {curso: sum(_norm(curso) in n for n in nomes) for curso in CURSOS_CONHECIDOS}
    melhor = max(contagem, key=contagem.get) if contagem else None
    return melhor if melhor and contagem[melhor] > 0 else None


def _turma_principal(raw: Path, banco: Banco | None = None) -> str | None:
    turmas = [t for t in (turma_de(c, raw) for c in cursos(raw, banco)) if t]
    return max(set(turmas), key=turmas.count) if turmas else None


def sugestao_semestre(raw: Path, banco: Banco | None = None) -> int | None:
    """O código da turma mais comum ("06") costuma ser o semestre."""
    t = _turma_principal(raw, banco)
    return int(t) if t and 1 <= int(t) <= 10 else None


def candidatas_materias(raw: Path, banco: Banco) -> list[dict]:
    """Matérias do Canvas para o passo 2 do assistente, com a sugestão de marcar ou não."""
    todas = listar_materias(raw, banco, todas=True)
    por_id = {m["id"]: m for m in todas}
    irmas = turmas_irmas(raw, cursos(raw, banco))
    principal = _turma_principal(raw, banco)
    escolhidas = banco.perfil()["materias"]
    visiveis = {str(c) for c in cursos_visiveis(raw, banco)}
    saida = []
    for m in todas:
        cid = int(m["id"])
        n_mat, n_tar = len(m["materiais"]), len(tarefas(cid, raw, banco))
        sugerida, motivo, aviso, etiqueta = True, None, None, None
        if principal and turma_de(cid, raw) not in (None, principal):
            etiqueta = "outra turma"
        if cid in irmas and n_mat == 0:
            teoria = por_id.get(str(irmas[cid]))
            sugerida = False
            motivo = "turma prática sem materiais"
            nomes_teoria = {_norm(t.get("name")) for t in tarefas(irmas[cid], raw, banco)}
            if teoria and any(_norm(t.get("name")) in nomes_teoria for t in tarefas(cid, raw, banco)):
                motivo += f", tarefa repetida da {teoria['sigla']}"
        elif _RE_NAO_DISCIPLINA.search(_norm(m["nome"])):
            sugerida, motivo = False, "não parece ser uma disciplina"
        elif n_mat == 0 and n_tar == 0:
            sugerida, motivo = False, "sem materiais nem tarefas no Canvas"
        elif n_mat == 0:
            aviso = "ainda sem materiais no Canvas"
        saida.append({
            "id": m["id"], "nome": m["nome"], "sigla": m["sigla"], "cor": m["cor"],
            "materiais": n_mat, "tarefas": n_tar, "sugerida": sugerida, "motivo": motivo,
            "aviso": aviso, "etiqueta": etiqueta,
            "acompanhada": (m["id"] in visiveis) if escolhidas is not None else sugerida,
        })
    return saida


def listar_materias(raw: Path, banco: Banco, todas: bool = False) -> list[dict]:
    """Matérias com pasta em data/raw, no formato `Materia` do front.

    Por padrão só as que o aluno acompanha; `todas=True` (assistente) traz todas. As
    siglas e cores são calculadas sobre todas, para não mudarem quando ele desmarca uma.
    Tarefas com o mesmo nome na turma prática e na teórica aparecem só na teórica.
    """
    completar_nomes_cursos(raw, banco.nomes_matriculas())
    ids = cursos(raw, banco)
    visiveis = set(ids if todas else cursos_visiveis(raw, banco))
    syncs = banco.syncs()
    vistas = banco.vistas()
    topicos = banco.acertos_por_topico()
    resumos = banco.resumos()
    provas = provas_aluno(banco, agora())
    siglas_usadas: dict[str, int] = {}
    saida = []
    for idx, cid in enumerate(ids):
        info = info_curso(cid, raw)
        sigla = f"D{idx + 1}" if info["generico"] else sigla_de(info["nome"])
        siglas_usadas[sigla] = siglas_usadas.get(sigla, 0) + 1
        if siglas_usadas[sigla] > 1:
            sigla = f"{sigla}{siglas_usadas[sigla]}"
        sync = syncs.get(cid) or {}
        pasta = raw / str(cid)
        ultima = sync.get("ultima") or _mtime_iso(pasta / "_arquivos.json", pasta_pessoal(cid, raw, banco) / "assignments.json") \
            or iso(agora())
        base_acesso = para_datetime(sync.get("anterior")) or (para_datetime(ultima) - timedelta(days=7))
        saida.append({
            "id": str(cid),
            "sigla": sigla,
            "nome": info["nome"] if info["generico"] else nome_bonito(info["nome"]),
            "professor": formatar_nome(info["professores"][0]) if info["professores"] else "Professor não informado",
            "cor": CORES[idx % len(CORES)],
            "topicos": topicos.get(cid, []),
            "materiais": materiais(cid, raw),
            "prazos": sorted(prazos(cid, raw, banco) + provas.get(cid, []), key=lambda p: para_datetime(p["data"])),
            "resumos": [resumo_json(r) for r in resumos if r["course_id"] == cid],
            "ultimoAcesso": iso(base_acesso),
            "novosMateriais": int(sync.get("novos") or 0),
            # Badge: novidades da última sincronização que o aluno ainda não viu.
            "novidades": 0 if (vistas.get(cid) and sync.get("ultima") and vistas[cid] >= sync["ultima"])
            else int(sync.get("novos") or 0),
            "ultimaSincronizacao": ultima,
            "canvasUrl": config.url_canvas(cid),
        })
    saida = [m for m in saida if int(m["id"]) in visiveis]
    # Turma prática + teórica acompanhadas: a tarefa repetida fica só na teórica.
    por_id = {m["id"]: m for m in saida}
    for pratica, teoria in turmas_irmas(raw, [int(m["id"]) for m in saida]).items():
        m_p, m_t = por_id[str(pratica)], por_id[str(teoria)]
        titulos = {_norm(p["titulo"]) for p in m_t["prazos"]}
        m_p["prazos"] = [p for p in m_p["prazos"] if _norm(p["titulo"]) not in titulos]
    return saida


def course_id_de(materia_id: str, raw: Path, banco: Banco | None = None) -> int | None:
    """Converte o id do front ("93491") no course_id, se a matéria existir localmente
    e (com um usuário) se ele estiver matriculado nela."""
    try:
        cid = int(materia_id)
    except (TypeError, ValueError):
        return None
    return cid if cid in cursos(raw, banco) else None


# ---------------------------------------------------------------------------
# Avisos dos professores
# ---------------------------------------------------------------------------
def avisos_do_curso(cid: int, raw: Path) -> list[dict]:
    """Anúncios do Canvas de um curso, do mais recente ao mais antigo.

    `html` é a mensagem original do Canvas: o front sanitiza (DOMPurify) antes de mostrar.
    `texto` é a mesma mensagem sem HTML (resumos e leitores de tela).
    """
    info = info_curso(cid, raw)
    saida = []
    for a in ler_json(raw / str(cid) / "avisos.json", []) or []:
        postado = para_datetime(a.get("posted_at"))
        saida.append({
            "id": f"{cid}-{a.get('id')}",
            "titulo": titulo_frase(a.get("title")) or "Aviso sem título",
            "texto": _remover_html(a.get("message")),
            "html": a.get("message") or "",
            "professor": formatar_nome(a.get("author") or (info["professores"][0] if info["professores"] else "Professor")),
            "materiaId": str(cid),
            "publicadoEm": iso(postado) or iso(agora()),
            "lido": False,
        })
    saida.sort(key=lambda a: a["publicadoEm"], reverse=True)
    return saida


def listar_avisos(raw: Path, banco: Banco | None = None) -> list[dict]:
    saida = [a for cid in cursos_visiveis(raw, banco) for a in avisos_do_curso(cid, raw)]
    saida.sort(key=lambda a: a["publicadoEm"], reverse=True)
    return saida


# ---------------------------------------------------------------------------
# Eventos do calendário
# ---------------------------------------------------------------------------
DESCRICOES = {
    "aula": "Aula de {nome} com {professor}.",
    "revisao": "Revisão de véspera de {nome}: releia os resumos e refaça as questões que você errou.",
    "prova": "Avaliação de {nome}, conforme o Canvas.",
    "entrega": "Entrega de {nome}, conforme o Canvas.",
}
# Duração do bloco de uma entrega no calendário (termina no horário do prazo).
MINUTOS_ENTREGA = 30


def _hora(texto: str) -> tuple[int, int]:
    h, _, m = (texto or "0:0").partition(":")
    return int(h), int(m or 0)


def listar_eventos(materias_: list[dict], inicio: datetime, fim: datetime,
                   editaveis: list[dict] | None = None,
                   reprogramados: dict[str, dict] | None = None) -> list[dict]:
    """Aulas da rotina cadastrada; entregas e avaliações do Canvas; revisão na véspera da avaliação.

    Sem eventos de exemplo: sem rotina, não há aulas. Blocos de estudo só quando o
    Tutor gerar de verdade (ainda não gera).

    `reprogramados` (calendario.reprogramacoes): cards que o aluno arrastou. `start`/`end` são o
    novo horário; `inicioReal`/`fimReal` e `prazoReal` guardam o original, que é o que vale.
    """
    eventos: list[dict] = []
    reprogramados = reprogramados or {}
    por_id = {m["id"]: m for m in materias_}

    def add(m: dict, tipo: str, titulo: str, comeco: datetime, fim_: datetime, chave: str, fonte: str,
            descricao: str | None = None, prazo: str | None = None, **extra):
        id_ = f"{m['id']}-{tipo}-{chave}"
        novo = reprogramados.get(extra.get("atividadeId") or id_)
        if novo:
            extra.update(reprogramado=True, inicioReal=iso(comeco), fimReal=iso(fim_), prazoReal=prazo)
            comeco, fim_ = para_datetime(novo["inicio"]), para_datetime(novo["fim"])
        eventos.append({
            **{k: v for k, v in extra.items() if v is not None},
            "id": id_,
            "title": titulo,
            "subject": m["sigla"],
            "subjectName": m["nome"],
            "materiaId": m["id"],
            "cor": m["cor"],
            "type": tipo,
            "start": iso(comeco),
            "end": iso(fim_),
            "description": descricao or DESCRICOES[tipo].format(nome=m["nome"], professor=m["professor"]),
            "fonte": fonte,
            "editavel": False,
        })

    # Entregas e avaliações do Canvas (nota consolidada e componente da nota nunca viram evento).
    for m in materias_:
        for p in m["prazos"]:
            data = para_datetime(p["data"]).astimezone()
            if p["tipo"] == "prova":
                comeco = data - timedelta(hours=2) if data.hour >= 22 else data
                if p.get("fonte") == "aluno":  # o evento do aluno já está no calendário: só a revisão
                    vespera = (data - timedelta(days=1)).replace(hour=16, minute=0, second=0, microsecond=0)
                    add(m, "revisao", f"Revisão para {p['titulo']}", vespera, vespera + timedelta(hours=1.5),
                        p["id"], "glaux")
                    continue
                add(m, "prova", f"{p['titulo']} de {m['nome']}", comeco, comeco + timedelta(hours=2),
                    p["id"], "canvas", prazo=p["data"], atividadeId=p["id"], canvasUrl=p.get("canvasUrl"))
                vespera = (data - timedelta(days=1)).replace(hour=16, minute=0, second=0, microsecond=0)
                add(m, "revisao", f"Revisão para {p['titulo']}", vespera, vespera + timedelta(hours=1.5),
                    p["id"], "glaux")
            else:
                add(m, "entrega", p["titulo"], data - timedelta(minutes=MINUTOS_ENTREGA), data, p["id"], "canvas",
                    prazo=p["data"], atividadeId=p["id"], entregue=bool(p.get("entregue")),
                    canvasUrl=p.get("canvasUrl"))

    # Aulas da rotina e eventos do aluno (api/calendario.py), já no formato do front.
    eventos += editaveis or []

    def no_periodo(comeco: str, termino: str) -> bool:
        return para_datetime(termino) >= inicio and para_datetime(comeco) <= fim

    # O reprogramado entra pelo horário novo ou pelo real: avisos e agenda precisam dos dois.
    eventos = [e for e in eventos if no_periodo(e["start"], e["end"])
               or (e.get("reprogramado") and no_periodo(e["inicioReal"], e["fimReal"]))]
    eventos.sort(key=lambda e: e["start"])
    return eventos


# ---------------------------------------------------------------------------
# Desempenho e panorama (dados brutos; as contas ficam no front)
# ---------------------------------------------------------------------------
SEMANAS_HISTORICO = 16


def semanas(hoje: datetime) -> list[datetime]:
    atual = inicio_da_semana(hoje)
    return [atual - timedelta(weeks=SEMANAS_HISTORICO - 1 - i) for i in range(SEMANAS_HISTORICO)]


def _data_nota(a: dict) -> datetime:
    envio = a.get("envio") or {}
    return para_datetime(envio.get("avaliado_em")) or para_datetime(a.get("due_at")) or agora()


def avaliacoes(raw: Path, banco: Banco | None = None,
               por_curso: dict[int, list[dict]] | None = None) -> list[dict]:
    """Notas lançadas no que conta na média, em 0–10 (médias consolidadas ficam de fora)."""
    saida = []
    for cid in (list(por_curso) if por_curso is not None else cursos(raw, banco)):
        lista = por_curso[cid] if por_curso is not None else atividades(cid, raw, banco)
        for a in lista:
            nota = _nota_0a10(a)
            if nota is None or a["categoria"] not in CATEGORIAS_NA_MEDIA:
                continue
            saida.append({
                "id": f"{cid}-{a.get('id')}",
                "materiaId": str(cid),
                "nome": titulo_frase(a.get("nome")) or "Avaliação",
                "categoria": a["categoria"],
                "data": iso(_data_nota(a)),
                "nota": nota,
            })
    saida.sort(key=lambda a: a["data"])
    return saida


def medias_publicadas(raw: Path, por_curso: dict[int, list[dict]]) -> list[dict]:
    """Média/nota final publicada pelo professor (nota_consolidada com nota), a mais recente por matéria."""
    saida = {}
    for cid in por_curso:
        for a in por_curso[cid]:
            nota = _nota_0a10(a)
            if a["categoria"] != "nota_consolidada" or nota is None:
                continue
            data = _data_nota(a)
            atual = saida.get(cid)
            if atual is None or data >= para_datetime(atual["data"]):
                saida[cid] = {"id": f"{cid}-{a.get('id')}", "materiaId": str(cid),
                              "nome": titulo_frase(a.get("nome")) or "Média", "nota": nota, "data": iso(data)}
    return list(saida.values())


def _conta_na_media(a: dict) -> bool:
    envio = a.get("envio") or {}
    pontos = a.get("points_possible")
    return (a["categoria"] in CATEGORIAS_NA_MEDIA and not a.get("omit_from_final_grade")
            and not envio.get("dispensado") and a.get("grading_type") != "not_graded"
            and (pontos is None or float(pontos) > 0))  # None: formato antigo, sem a informação


def _pontos(a: dict) -> float:
    return float(a.get("points_possible") or 1)


def pesos_do_curso(itens: list[dict], aplicar_grupos: bool) -> tuple[dict, str]:
    """Peso (0–1, soma 1) de cada atividade que conta na média.

    Com apply_assignment_group_weights: peso do grupo dividido entre os itens do grupo
    na proporção dos pontos (como o Canvas). Sem isso: pesos iguais.

    Returns:
        ({assignment_id: peso}, fonte) com fonte "canvas" ou "igual".
    """
    if not itens:
        return {}, "igual"
    if aplicar_grupos and any((a.get("peso_grupo") or 0) > 0 for a in itens):
        pontos_grupo: dict = {}
        for a in itens:
            pontos_grupo[a.get("grupo_id")] = pontos_grupo.get(a.get("grupo_id"), 0) + _pontos(a)
        brutos = {a.get("id"): float(a.get("peso_grupo") or 0) * _pontos(a)
                  / pontos_grupo[a.get("grupo_id")] for a in itens}
        total = sum(brutos.values())
        if total > 0:
            return {k: v / total for k, v in brutos.items()}, "canvas"
    return {a.get("id"): 1 / len(itens) for a in itens}, "igual"


def plano(raw: Path, materias_: list[dict], banco: Banco | None = None,
          por_curso: dict[int, list[dict]] | None = None) -> tuple[list[dict], dict[str, str]]:
    """Itens que contam na média (tarefas e avaliações), com o peso real de cada um.

    Returns:
        (itens, {materiaId: "canvas" | "igual"}) — a fonte dos pesos por matéria.
    """
    fracos = {m["id"]: [t["nome"] for t in m["topicos"][:3]] for m in materias_}
    agora_utc = datetime.now(timezone.utc)
    saida, fontes = [], {}
    for cid in (list(por_curso) if por_curso is not None else cursos(raw, banco)):
        lista = por_curso[cid] if por_curso is not None else atividades(cid, raw, banco)
        itens = [a for a in lista if _conta_na_media(a)]
        pesos, fontes[str(cid)] = pesos_do_curso(itens, aplicar_pesos_grupos(cid, raw, banco))
        itens.sort(key=lambda a: (a.get("due_at") is None, a.get("due_at") or ""))
        provas = 0
        for a in itens:
            due = para_datetime(a.get("due_at"))
            if a["categoria"] == "avaliacao":
                provas += 1
                grupo = "p1" if provas == 1 else "p2"
            else:
                grupo = "listas"
            futuro = due is not None and due > agora_utc
            saida.append({
                "id": f"{cid}-{a.get('id')}",
                "materiaId": str(cid),
                "nome": titulo_frase(a.get("nome")) or "Atividade",
                "grupo": grupo,
                "categoria": a["categoria"],
                "data": iso(due),
                "peso": round(pesos.get(a.get("id"), 0.0), 4),
                "topicos": fracos.get(str(cid), []) if futuro else [],
            })
    return saida, fontes


def base_desempenho(raw: Path, banco: Banco) -> dict:
    hoje = agora()
    materias_ = listar_materias(raw, banco)
    por_curso = {cid: atividades(cid, raw, banco) for cid in cursos_visiveis(raw, banco)}
    itens_plano, fontes_pesos = plano(raw, materias_, banco, por_curso=por_curso)
    lista_semanas = semanas(hoje)
    rotulos = [s.date().isoformat() for s in lista_semanas]

    # Acertos do Glaux por semana e matéria, das respostas salvas.
    soma: dict[tuple[str, str], list[float]] = {}
    # Questões respondidas por dia e matéria (dado real: sequência de estudo e contagem).
    por_dia: dict[tuple[str, str], int] = {}
    for r in banco.respostas_desde(lista_semanas[0]):
        quando = para_datetime(r["respondido_em"]).astimezone()
        semana = inicio_da_semana(quando).date().isoformat()
        soma.setdefault((semana, str(r["course_id"])), []).append(float(r["nota"]))
        chave = (quando.date().isoformat(), str(r["course_id"]))
        por_dia[chave] = por_dia.get(chave, 0) + 1
    pontos = [
        {"semana": s, "materiaId": mid, "acertosGlaux": round(sum(v) / len(v) * 100)}
        for (s, mid), v in sorted(soma.items())
    ]

    return {
        "materias": materias_,
        "semanas": rotulos,
        "pontos": pontos,
        "avaliacoes": avaliacoes(raw, por_curso=por_curso),
        "mediasPublicadas": medias_publicadas(raw, por_curso),
        "horas": [{"semana": s, "horas": h} for s, h in zip(rotulos, mock_dados.HORAS_SEMANA)],
        "plano": itens_plano,
        "pesosFonte": fontes_pesos,
        "mediaAprovacao": banco.perfil()["media_aprovacao"],
        "horasDiarias": mock_dados.horas_diarias([m["id"] for m in materias_], hoje),
        "atividadeDiaria": [{"dia": d, "materiaId": mid, "questoes": n}
                            for (d, mid), n in sorted(por_dia.items())],
        # Só usado se um item do plano vier sem peso (não acontece com dados do Canvas).
        "pesos": mock_dados.PESOS,
        "fontes": {
            "materias": "canvas",
            "pontos": "glaux",
            "avaliacoes": "canvas",
            "horas": "mock",
            "plano": "canvas",
            "horasDiarias": "mock",
            "atividadeDiaria": "glaux",
            "pesos": "canvas",
        },
    }


# ---------------------------------------------------------------------------
# Resumos do Tutor → markdown do front
# ---------------------------------------------------------------------------
_TITULOS_RESUMO = {
    "visao geral": "Visão Geral da Aula",
    "visao geral da aula": "Visão Geral da Aula",
    "conceitos-chave": "Conceitos-Chave",
    "conceitos chave": "Conceitos-Chave",
    "aplicacao pratica": "Aplicações",
    "aplicacoes praticas": "Aplicações",
    "aplicacoes": "Aplicações",
    "o que costuma cair em provas": "O que costuma cair em provas",
}
_TITULO = re.compile(r"^\s*#{1,6}\s*(.+?)\s*#*\s*$")
_MARCADOR = re.compile(r"^\s*[*•]\s+")
_INICIO_NAO_LETRA = re.compile(r"^[^0-9A-Za-zÀ-ÿ]+")


def formatar_resumo(texto: str, fontes: list[dict]) -> str:
    """Títulos do Tutor ("# 📌 Visão Geral") viram "## Visão Geral da Aula"; "*" vira "-"."""
    linhas = []
    for linha in (texto or "").splitlines():
        m = _TITULO.match(linha)
        if m:
            titulo = _INICIO_NAO_LETRA.sub("", m.group(1)).strip().strip("*").strip()
            chave = _sem_acento(titulo.lower()).rstrip(":")
            linhas.append(f"## {_TITULOS_RESUMO.get(chave, titulo)}")
            continue
        linhas.append(_MARCADOR.sub("- ", linha.rstrip()))
    vistos = []
    for f in fontes or []:
        arquivo = f.get("arquivo")
        if not arquivo:
            continue
        ini, fim = f.get("pagina"), f.get("pagina_fim")
        pags = f"p. {ini}" if not fim or fim == ini else f"p. {ini}–{fim}"
        item = f"- {arquivo}, {pags}" if ini else f"- {arquivo}"
        if item not in vistos:
            vistos.append(item)
    if vistos:
        linhas += ["", "## Fontes", *vistos]
    return "\n".join(linhas).strip()
