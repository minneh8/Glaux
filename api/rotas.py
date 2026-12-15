"""Rotas da API. Contrato aprovado na Etapa 1 (ver api/README.md)."""

import logging
import uuid
from datetime import date, datetime, timedelta, timezone
from typing import Literal, Optional

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, Field, model_validator

from api import calendario, config, contas, dados, mock_dados, resumo_estruturado, seguranca
from api.auth import usuario_atual
from api.db import Banco
from api.erros import ErroAPI
from api.jobs import GerenciadorJobs, Job
from api.texto import avatar_util, formatar_nome, titulo_frase

logger = logging.getLogger("glaux.api")
# Todas as rotas daqui exigem login (401 sem sessão). As de conta ficam em api/auth.py.
router = APIRouter(prefix="/api", dependencies=[Depends(usuario_atual)])

AVISO_BAIXA_CONFIANCA = "Correção com baixa confiança. Confira com o professor."
MSG_SEM_INDICE = (
    "Esta matéria ainda não tem material indexado. Sincronize o Canvas e tente de novo."
)
MSG_SEM_RESUMO = "Não encontrei material suficiente sobre esse tema. Tente outro tema ou aula."
MSG_SEM_TEMAS_FRACOS = (
    "Ainda não há tema fraco nesta matéria. Faça um simulado; os temas com média abaixo "
    "de 8 entram na revisão."
)


# ---------------------------------------------------------------------------
# Acesso ao estado da aplicação
# ---------------------------------------------------------------------------
def _banco(request: Request) -> Banco:
    """Banco já preso ao usuário logado (ver auth.usuario_atual)."""
    return request.state.banco


def _usuario(request: Request) -> dict:
    return request.state.usuario


def _uid(request: Request) -> int:
    return int(request.state.usuario["id"])


def _jobs(request: Request) -> GerenciadorJobs:
    return request.app.state.jobs


def _servicos(request: Request):
    return request.app.state.servicos


def _materia_ou_404(request: Request, materia_id: str) -> int:
    """course_id da matéria, ou 404 se ela não existe ou não é do usuário logado."""
    cid = dados.course_id_de(materia_id, config.dir_raw(), _banco(request))
    if cid is None:
        raise ErroAPI(404, "Matéria não encontrada.", f"A matéria {materia_id} não está entre as suas.")
    return cid



# ---------------------------------------------------------------------------
# Perfil, matérias, eventos, avisos
# ---------------------------------------------------------------------------
@router.get("/perfil")
def perfil(request: Request):
    banco, u = _banco(request), _usuario(request)
    nome_canvas = u["canvas_nome"]
    syncs = banco.syncs()
    # None = esta conta nunca sincronizou (a data da pasta compartilhada é de outro aluno).
    ultima = banco.kv_get("ultima_sync") or max((s["ultima"] for s in syncs.values()), default=None)
    return {
        "nome": formatar_nome(nome_canvas or u["nome"]) or mock_dados.PERFIL_NOME_PADRAO,
        "avatarUrl": avatar_util(u["canvas_avatar"] or ""),
        "canvasConectado": bool(u["canvas_token_cifrado"]),
        "ultimaSincronizacao": ultima,
        **_perfil_aluno(banco),
        "fontes": {"nome": "canvas" if nome_canvas else "conta", "curso": "perfil", "semestre": "perfil"},
    }


def _perfil_aluno(banco: Banco) -> dict:
    p = banco.perfil()
    raw = config.dir_raw()
    tem_rotina = bool(banco.rotina())
    return {
        "curso": p["curso"],
        "semestre": p["semestre"],
        "mediaAprovacao": p["media_aprovacao"],
        # Inclui as matérias que chegaram depois da escolha (ver dados.cursos_visiveis).
        "materiasAcompanhadas": ([str(x) for x in dados.cursos_visiveis(raw, banco)]
                                 if p["materias"] is not None else None),
        "temRotina": tem_rotina,
        # Completo: curso, semestre e matérias escolhidas (horários são opcionais).
        "perfilCompleto": bool(p["curso"] and p["semestre"] and p["materias"] is not None
                               and p["assistente_concluido"]),
        "sugestoes": {"curso": dados.sugestao_curso(raw, banco), "semestre": dados.sugestao_semestre(raw, banco)},
    }


class PedidoPerfil(BaseModel):
    curso: Optional[str] = Field(default=None, max_length=120)
    semestre: Optional[int] = Field(default=None, ge=1, le=10)
    mediaAprovacao: Optional[float] = Field(default=None, ge=0, le=10)
    materiasAcompanhadas: Optional[list[str]] = None
    assistenteConcluido: Optional[bool] = None


@router.put("/perfil")
def salvar_perfil(pedido: PedidoPerfil, request: Request):
    banco = _banco(request)
    campos: dict = {}
    if pedido.curso is not None:
        campos["curso"] = pedido.curso.strip() or None
    if pedido.semestre is not None:
        campos["semestre"] = pedido.semestre
    if pedido.mediaAprovacao is not None:
        campos["media_aprovacao"] = round(pedido.mediaAprovacao, 1)
    if pedido.materiasAcompanhadas is not None:
        validas = {str(c) for c in dados.cursos(config.dir_raw(), banco)}
        invalidas = [m for m in pedido.materiasAcompanhadas if m not in validas]
        if invalidas:
            raise ErroAPI(422, "Matéria desconhecida.", f"Não há dados locais para: {', '.join(invalidas)}.")
        campos["materias"] = [int(m) for m in pedido.materiasAcompanhadas]
        dados.registrar_materias_conhecidas(config.dir_raw(), banco)
    if pedido.assistenteConcluido is not None:
        campos["assistente_concluido"] = pedido.assistenteConcluido
    banco.salvar_perfil(**campos)
    return perfil(request)


@router.get("/perfil/materias")
def materias_do_perfil(request: Request):
    """Todas as matérias do Canvas, com a sugestão de acompanhar ou não (assistente, passo 2)."""
    return dados.candidatas_materias(config.dir_raw(), _banco(request))


class AulaRotina(BaseModel):
    materiaId: str
    dia: int = Field(ge=0, le=6, description="0 = domingo")
    inicio: str = Field(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    fim: str = Field(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    local: Optional[str] = Field(default=None, max_length=80)


def _rotina_json(banco: Banco) -> list[dict]:
    # Só as linhas que ainda valem (as encerradas pelo calendário, com "esta e as próximas", ficam de fora).
    hoje = dados.agora().date().isoformat()
    return [{"id": a["id"], "materiaId": str(a["course_id"]), "dia": a["dia"], "inicio": a["inicio"],
             "fim": a["fim"], "local": a["local"]} for a in banco.rotina() if not a["ate"] or a["ate"] >= hoje]


@router.get("/rotina")
def rotina(request: Request):
    return _rotina_json(_banco(request))


@router.put("/rotina")
def salvar_rotina(aulas: list[AulaRotina], request: Request):
    validas = {str(c) for c in dados.cursos(config.dir_raw(), _banco(request))}
    for a in aulas:
        if a.materiaId not in validas:
            raise ErroAPI(422, "Matéria desconhecida.", f"Não há dados locais para a matéria {a.materiaId}.")
        if a.fim <= a.inicio:
            raise ErroAPI(422, "Horário inválido.", f"O fim ({a.fim}) precisa ser depois do início ({a.inicio}).")
    banco = _banco(request)
    banco.salvar_rotina([{"course_id": int(a.materiaId), "dia": a.dia, "inicio": a.inicio, "fim": a.fim,
                          "local": (a.local or "").strip() or None} for a in aulas])
    return _rotina_json(banco)


@router.get("/materias")
def materias(request: Request):
    return dados.listar_materias(config.dir_raw(), _banco(request))


@router.get("/materias/{materia_id}")
def materia(materia_id: str, request: Request):
    _materia_ou_404(request, materia_id)
    for m in dados.listar_materias(config.dir_raw(), _banco(request), todas=True):
        if m["id"] == materia_id:
            return m
    raise ErroAPI(404, "Matéria não encontrada.")


@router.get("/eventos")
def eventos(request: Request, inicio: Optional[datetime] = None, fim: Optional[datetime] = None):
    hoje = dados.agora()
    inicio = (inicio or hoje - timedelta(days=14)).astimezone()
    fim = (fim or hoje + timedelta(days=35)).astimezone()
    if fim < inicio:
        raise ErroAPI(422, "Período inválido.", "A data de fim é anterior à de início.")
    banco = _banco(request)
    materias_ = dados.listar_materias(config.dir_raw(), banco)
    return dados.listar_eventos(materias_, inicio, fim, calendario.ocorrencias(banco, materias_, inicio, fim),
                                calendario.reprogramacoes(banco))


@router.get("/avisos")
def avisos(request: Request):
    return dados.listar_avisos(config.dir_raw(), _banco(request))


@router.get("/materias/{materia_id}/avisos")
def avisos_da_materia(materia_id: str, request: Request):
    """Anúncios do professor daquela matéria (os avisos do Glaux são montados no front)."""
    return dados.avisos_do_curso(_materia_ou_404(request, materia_id), config.dir_raw())


@router.get("/desempenho/base")
def desempenho_base(request: Request):
    return dados.base_desempenho(config.dir_raw(), _banco(request))


# ---------------------------------------------------------------------------
# Atividades do Canvas: classificação (tarefa | avaliacao | nota_consolidada)
# ---------------------------------------------------------------------------
class PedidoCategoria(BaseModel):
    categoria: Literal["tarefa", "avaliacao", "componente_nota", "nota_consolidada"]


def _atividade_ou_404(request: Request, atividade_id: str) -> tuple[int, int]:
    """"93496-272230" → (course_id, assignment_id)."""
    curso, _, aid = atividade_id.partition("-")
    cid = dados.course_id_de(curso, config.dir_raw(), _banco(request))
    if cid is None or not aid.isdigit():
        raise ErroAPI(404, "Atividade não encontrada.", f"Id inválido: {atividade_id}.")
    if not any(str(a.get("id")) == aid for a in dados.atividades(cid, config.dir_raw(), _banco(request))):
        raise ErroAPI(404, "Atividade não encontrada.", "Sincronize o Canvas e tente de novo.")
    return cid, int(aid)


def _atividade_json(cid: int, a: dict) -> dict:
    return {"id": f"{cid}-{a.get('id')}", "materiaId": str(cid), "nome": titulo_frase(a.get("nome")),
            "grupo": a.get("grupo"), "categoria": a["categoria"], "confianca": a["confianca"],
            "motivo": a["motivo"], "origem": a["origem"], "canvasUrl": config.url_canvas(cid, a.get("id"))}


@router.get("/materias/{materia_id}/atividades")
def atividades_da_materia(materia_id: str, request: Request):
    cid = _materia_ou_404(request, materia_id)
    return [_atividade_json(cid, a) for a in dados.atividades(cid, config.dir_raw(), _banco(request))]


@router.patch("/atividades/{atividade_id}")
def corrigir_categoria(atividade_id: str, pedido: PedidoCategoria, request: Request):
    cid, aid = _atividade_ou_404(request, atividade_id)
    banco = _banco(request)
    banco.salvar_classificacao_manual(cid, aid, pedido.categoria)
    a = next(a for a in dados.atividades(cid, config.dir_raw(), banco) if a.get("id") == aid)
    return _atividade_json(cid, a)


# ---------------------------------------------------------------------------
# Jobs
# ---------------------------------------------------------------------------
@router.get("/jobs/{job_id}")
def job(job_id: str, request: Request):
    j = _jobs(request).obter(job_id, dono=_uid(request))
    if not j:
        raise ErroAPI(404, "Tarefa não encontrada.", "Ela pode ter expirado. Tente de novo.")
    return j.para_json()


@router.delete("/jobs/{job_id}")
def cancelar_job(job_id: str, request: Request):
    j = _jobs(request).cancelar(job_id, dono=_uid(request))
    if not j:
        raise ErroAPI(404, "Tarefa não encontrada.")
    return j.para_json()


# ---------------------------------------------------------------------------
# Sincronização (Agente Canvas)
# ---------------------------------------------------------------------------
class PedidoSync(BaseModel):
    completo: bool = False
    # "tudo": materiais, tarefas, notas e avisos. "avisos": só os avisos dos professores (rápido).
    escopo: Literal["tudo", "avisos"] = "tudo"


def _token_canvas(u: dict) -> str | None:
    """Token do Canvas do usuário (decifrado). None = usar o CANVAS_API_KEY do .env (só com
    PERMITIR_TOKEN_ENV=true). Sem token e sem fallback: 409 pedindo para conectar."""
    from api.servicos import token_env_permitido

    if u["canvas_token_cifrado"]:
        token = seguranca.decifrar(u["canvas_token_cifrado"])
        if token is None:
            raise ErroAPI(409, "Reconecte o Canvas.",
                          "Não foi possível ler o token salvo. Cole um novo em Configurações → Conta.")
        return token
    if token_env_permitido():
        return None
    raise ErroAPI(409, "Conecte o Canvas para sincronizar.", "Cole seu token em Configurações → Conta.")


def _tarefa_sync(request: Request, apenas: Optional[int]):
    servicos, banco, u = _servicos(request), _banco(request), _usuario(request)
    uid = int(u["id"])
    token = _token_canvas(u)
    banco_raiz = request.app.state.banco

    def tarefa(job: Job) -> dict:
        job.informar(materia="Conectando ao Canvas", indice=0, total=0)
        svc = servicos.canvas(token, uid)
        try:
            p = servicos.perfil_canvas(svc)
            if p.get("nome"):
                banco_raiz.atualizar_usuario(uid, canvas_nome=p["nome"], canvas_avatar=p.get("avatar") or "")
        except Exception as e:  # noqa: BLE001 - perfil é opcional; erro de token aparece abaixo
            logger.info("Perfil indisponível na sincronização: %s", e)
        cursos = servicos.cursos_canvas(svc)
        if apenas is None:
            # Matrículas = o que o token enxerga hoje (controle de acesso das rotas por matéria).
            banco.definir_matriculas({int(c.id): c.name for c in cursos})
        else:
            cursos = [c for c in cursos if c.id == apenas]
            if not cursos:
                raise ErroAPI(404, "Matéria não encontrada no Canvas.",
                              "Ela pode ter sido encerrada ou removida da sua conta.")
        total_novos = 0
        for i, curso in enumerate(cursos, start=1):
            if job.cancelado:
                break
            job.informar(materia=dados.nome_bonito(curso.name), indice=i, total=len(cursos))
            r = servicos.sincronizar_curso(svc, curso.id)
            novos = len(r.get("novos", [])) + len(r.get("atualizados", [])) + len(r.get("recuperados", []))
            total_novos += novos
            banco.registrar_sync(curso.id, novos)
            try:
                dados.resolver_ambiguas(curso.id, config.dir_raw(), banco, servicos.classificar_atividade_llm)
            except Exception as e:  # noqa: BLE001 - a classificação não derruba a sincronização
                logger.warning("Falha ao classificar atividades do curso %s: %s", curso.id, e)
        banco.kv_set("ultima_sync", dados.iso(dados.agora()))
        return {"novos": total_novos, "materias": len(cursos)}

    return tarefa


def _tarefa_sync_avisos(request: Request):
    """Só os avisos das matérias que o aluno acompanha (uma chamada ao Canvas por matéria)."""
    servicos, banco, u = _servicos(request), _banco(request), _usuario(request)
    uid = int(u["id"])
    token = _token_canvas(u)
    ids = dados.cursos_visiveis(config.dir_raw(), banco)

    def tarefa(job: Job) -> dict:
        job.informar(materia="Conectando ao Canvas", indice=0, total=len(ids))
        svc = servicos.canvas(token, uid)
        atualizadas = 0
        for i, cid in enumerate(ids, start=1):
            if job.cancelado:
                break
            job.informar(materia=dados.nome_exibido(cid, config.dir_raw()), indice=i, total=len(ids))
            if servicos.sincronizar_avisos(svc, cid):
                atualizadas += 1
        return {"novos": 0, "materias": atualizadas, "escopo": "avisos"}

    return tarefa


@router.post("/sync", status_code=202)
def sincronizar(request: Request, pedido: PedidoSync | None = None):
    jobs = _jobs(request)
    em_andamento = jobs.rodando("sync", dono=_uid(request))
    if em_andamento:
        return {"job_id": em_andamento.id}
    if pedido is not None and pedido.escopo == "avisos":
        return {"job_id": jobs.criar("sync", _tarefa_sync_avisos(request), dono=_uid(request)).id}
    return {"job_id": jobs.criar("sync", _tarefa_sync(request, None), dono=_uid(request)).id}


@router.post("/sync/materias/{materia_id}", status_code=202)
def sincronizar_materia(materia_id: str, request: Request):
    jobs = _jobs(request)
    if jobs.rodando("sync", dono=_uid(request)):
        raise ErroAPI(409, "Já existe uma sincronização em andamento.", "Espere ela terminar.")
    cid = _materia_ou_404(request, materia_id)
    return {"job_id": jobs.criar("sync_materia", _tarefa_sync(request, cid), dono=_uid(request)).id}


# ---------------------------------------------------------------------------
# Resumos (Agente Tutor + RAG)
# ---------------------------------------------------------------------------
MAX_TEMAS = 4


def juntar_temas(temas: list[str]) -> str:
    """["Normalização", "Junções", "Índices"] → "Normalização, Junções e Índices"."""
    return temas[0] if len(temas) == 1 else f"{', '.join(temas[:-1])} e {temas[-1]}"


def _lista_de_temas(unico: Optional[str], varios: Optional[list[str]], campo: str) -> list[str]:
    """Temas sem repetição (ignora maiúsculas), na ordem escolhida; aceita o campo antigo (um tema só)."""
    brutos = list(varios or []) or ([unico] if unico else [])
    saida, vistos = [], set()
    for t in brutos:
        t = " ".join((t or "").split())
        if len(t) >= 2 and t.lower() not in vistos:
            vistos.add(t.lower())
            saida.append(t)
    if not saida:
        raise ValueError(f"Informe pelo menos um {campo} (2 letras ou mais).")
    if len(saida) > MAX_TEMAS:
        raise ValueError(f"Escolha no máximo {MAX_TEMAS} {campo}s.")
    return saida


class PedidoResumo(BaseModel):
    materia_id: str
    tema: Optional[str] = Field(default=None, max_length=200)
    # Vários temas num resumo só (o campo `tema` continua valendo para um tema).
    temas: Optional[list[str]] = Field(default=None, max_length=MAX_TEMAS * 2)
    lista: list[str] = Field(default_factory=list, exclude=True)

    @model_validator(mode="after")
    def _normalizar(self):
        self.lista = _lista_de_temas(self.tema, self.temas, "tema")
        if any(len(t) > 200 for t in self.lista):
            raise ValueError("Cada tema pode ter até 200 caracteres.")
        return self


def so_recusa(texto: str, recusa: str) -> bool:
    """True se toda seção do resumo diz só que o material não cobre o tema.

    O Tutor às vezes devolve os títulos das seções com a recusa em cada uma; sem
    esta checagem, um resumo vazio seria salvo como se fosse um resumo de verdade.
    """
    marca = recusa.rstrip(".").lower()
    linhas, na_fonte = [], False
    for linha in texto.splitlines():
        s = linha.strip()
        if not s:
            continue
        if s.startswith("#"):
            na_fonte = "fonte" in s.lower()
            continue
        if not na_fonte:
            linhas.append(s.lower())
    return all(marca in l for l in linhas)


@router.get("/resumos")
def todos_resumos(request: Request):
    return [resumo_estruturado.resumo_json(r, com_materia=True) for r in _banco(request).resumos()]


@router.get("/materias/{materia_id}/resumos")
def resumos_da_materia(materia_id: str, request: Request):
    cid = _materia_ou_404(request, materia_id)
    return [resumo_estruturado.resumo_json(r) for r in _banco(request).resumos(cid)]


@router.post("/resumos", status_code=202)
def gerar_resumo(pedido: PedidoResumo, request: Request):
    from src.agente_tutor.service import MSG_RECUSA
    from src.agente_tutor.service import MSG_SEM_RESUMO as MSG_TUTOR_SEM_RESUMO

    cid = _materia_ou_404(request, pedido.materia_id)
    servicos, banco = _servicos(request), _banco(request)
    processed = contas.processed_usuario(_uid(request))
    tema = juntar_temas(pedido.lista)
    nome_canvas = dados.info_curso(cid, config.dir_raw())["nome"]

    def tarefa(job: Job) -> dict:
        job.informar(etapa="Buscando o material da aula")
        resumo = servicos.gerar_resumo(cid, nome_canvas, tema, pessoal_dir=banco.pasta_raw_pessoal,
                                       processed_dir=processed, temas=pedido.lista)
        if resumo.topic_title == "Matéria não indexada":
            raise ErroAPI(422, "Material ainda não indexado.", MSG_SEM_INDICE)
        texto = (resumo.summary_text or "").strip()
        if not texto or texto in (MSG_RECUSA, MSG_TUTOR_SEM_RESUMO) or so_recusa(texto, MSG_RECUSA):
            raise ErroAPI(422, "Não foi possível gerar o resumo.", MSG_SEM_RESUMO)
        conteudo = dados.formatar_resumo(texto, resumo.sources_used)
        job.informar(etapa="Organizando o resumo")
        try:
            resposta = servicos.estruturar_resumo(texto, resumo.sources_used)
        except Exception as e:  # noqa: BLE001 - sem a estrutura, vale o markdown
            logger.warning("Falha ao estruturar o resumo: %s", e)
            resposta = ""
        estrutura = resumo_estruturado.validar_json(resposta, texto, resumo.sources_used, tema)
        titulo = estrutura.titulo if estrutura else resumo_estruturado.limpar_titulo(tema)
        salvo = banco.salvar_resumo(f"r-{uuid.uuid4().hex[:10]}", cid, titulo, tema, conteudo,
                                    estrutura.model_dump_json() if estrutura else None)
        return resumo_estruturado.resumo_json(salvo, com_materia=True)

    return {"job_id": _jobs(request).criar("resumo", tarefa, dono=_uid(request)).id}


# ---------------------------------------------------------------------------
# Exercícios (Agente Gerador + RAG)
# ---------------------------------------------------------------------------
TIPOS = {
    "multipla_escolha": ("multipla_escolha",),
    "dissertativa": ("dissertativa",),
    "misto": ("multipla_escolha", "dissertativa"),
}


# Tópico em branco: o gerador sorteia trechos de todas as aulas (ver gerar_questoes do
# Agente Gerador); a sessão fica com este nome.
TOPICO_TODOS = "Todos os temas"
MENSAGEM_PARCIAL = "Só foi possível gerar {geradas} de {pedidas} questões."


class PedidoQuestoes(BaseModel):
    materia_id: str
    # Um tópico (campo antigo) ou vários (a quantidade é dividida entre eles).
    # Os dois vazios = todos os temas da matéria.
    topico: Optional[str] = Field(default="", max_length=200)
    topicos: Optional[list[str]] = Field(default=None, max_length=MAX_TEMAS * 2)
    quantidade: int = Field(5, ge=1, le=10)  # o gerador faz no máximo 10 por chamada
    tipo: Literal["multipla_escolha", "dissertativa", "misto"] = "multipla_escolha"
    dificuldade: Literal["facil", "medio", "dificil"] = "medio"
    lista: list[str] = Field(default_factory=list, exclude=True)

    @model_validator(mode="after")
    def _normalizar(self):
        informados = [t for t in (self.topicos or [self.topico]) if (t or "").strip()]
        if not informados:
            self.lista = []  # tópico em branco: todos os temas
            return self
        # Um tópico de 1 letra só (sem outro válido) é recusado aqui.
        self.lista = _lista_de_temas(self.topico, self.topicos, "tópico")
        if any(len(t) > 200 for t in self.lista):
            raise ValueError("Cada tópico pode ter até 200 caracteres.")
        return self


def dividir_quantidade(total: int, partes: int) -> list[int]:
    """10 questões em 3 tópicos → [4, 3, 3]."""
    base, resto = divmod(total, partes)
    return [base + (1 if i < resto else 0) for i in range(partes)]


class PedidoRevisao(BaseModel):
    materia_id: str
    quantidade: int = Field(5, ge=1, le=10)  # o gerador faz no máximo 10 por chamada
    tipo: Literal["multipla_escolha", "dissertativa", "misto"] = "multipla_escolha"
    dificuldade: Literal["facil", "medio", "dificil"] = "medio"


class PedidoResposta(BaseModel):
    resposta: str = Field(max_length=5000)
    autoavaliacao: Optional[Literal["acertou", "errou"]] = None


def _referencia(q: dict, com_texto: bool) -> dict:
    t = q.get("trecho_referencia") or {}
    ref = {"arquivo": t.get("arquivo"), "pagina": t.get("pagina"), "paginaFim": t.get("pagina_fim")}
    if com_texto:
        ref["texto"] = t.get("texto")
    return ref


def questao_publica(q: dict) -> dict:
    """O que o aluno vê antes de responder: sem a correta e sem o trecho."""
    pub = {"id": q["id"], "tipo": q["tipo"], "enunciado": q["enunciado"], "assunto": q["assunto"],
           "referencia": _referencia(q, com_texto=False)}
    if q["tipo"] == "multipla_escolha":
        pub["alternativas"] = [{"letra": l, "texto": t} for l, t in q["alternativas"].items()]
    return pub


def _revisar(q: dict) -> str:
    ref = _referencia(q, com_texto=False)
    if not ref["arquivo"]:
        return ""
    pags = f"p. {ref['pagina']}" if ref["paginaFim"] in (None, ref["pagina"]) \
        else f"p. {ref['pagina']}–{ref['paginaFim']}"
    return f"Revise: {ref['arquivo']}, {pags}."


@router.post("/questoes", status_code=202)
def gerar_questoes(pedido: PedidoQuestoes, request: Request):
    cid = _materia_ou_404(request, pedido.materia_id)
    servicos, banco = _servicos(request), _banco(request)
    topicos = pedido.lista
    topico = juntar_temas(topicos) if topicos else TOPICO_TODOS

    def tarefa(job: Job) -> dict:
        job.informar(etapa="Buscando trechos do material")
        if len(topicos) <= 1:
            resultado = servicos.gerar_questoes(topicos[0] if topicos else "", cid,
                                                pedido.quantidade, TIPOS[pedido.tipo],
                                                dificuldade=pedido.dificuldade)
            if resultado.status == "erro":
                raise ErroAPI(502, "Não foi possível gerar as questões.", resultado.mensagem)
            if resultado.status != "ok":
                return {"status": resultado.status, "mensagem": resultado.mensagem,
                        "sessao_id": None, "questoes": []}
            # Com status "ok", a mensagem (se houver) avisa que vieram menos questões.
            return _criar_sessao(banco, cid, topico, pedido.tipo,
                                 resultado.questoes, mensagem=resultado.mensagem)

        # Vários tópicos: uma geração por tópico, numa sessão só. Com menos questões
        # que tópicos, os últimos ficam sem parte e não são gerados.
        partes = [(t, q) for t, q in zip(topicos, dividir_quantidade(pedido.quantidade, len(topicos)))
                  if q > 0]
        servicos.conferir_cota_geracoes(len(partes))
        geradas, falhas, sem_resultado = [], [], None
        for t, qtd in partes:
            if job.cancelado:
                break
            job.informar(etapa=f"Gerando questões sobre {t}")
            resultado = servicos.gerar_questoes(t, cid, qtd, TIPOS[pedido.tipo],
                                                dificuldade=pedido.dificuldade)
            if resultado.status == "ok":
                geradas += list(resultado.questoes)
            else:
                # Um tópico que não rende questões não derruba os outros.
                falhas.append(t)
                sem_resultado = sem_resultado or resultado
        if geradas and not job.cancelado:
            geradas = _completar(servicos, job, cid, [t for t, _ in partes if t not in falhas],
                                 pedido.quantidade - len(geradas), TIPOS[pedido.tipo],
                                 pedido.dificuldade, geradas)
        if not geradas:
            if sem_resultado is not None and sem_resultado.status == "erro":
                raise ErroAPI(502, "Não foi possível gerar as questões.", sem_resultado.mensagem)
            return {"status": sem_resultado.status if sem_resultado else "sem_material",
                    "mensagem": sem_resultado.mensagem if sem_resultado else None,
                    "sessao_id": None, "questoes": []}
        avisos = []
        if falhas:
            avisos.append(f"Sem questões de: {', '.join(falhas)}. As outras completam a rodada.")
        if len(geradas) < pedido.quantidade:
            avisos.append(MENSAGEM_PARCIAL.format(geradas=len(geradas), pedidas=pedido.quantidade))
        return _criar_sessao(banco, cid, topico, pedido.tipo, geradas,
                             mensagem=" ".join(avisos) or None)

    return {"job_id": _jobs(request).criar("questoes", tarefa, dono=_uid(request)).id}


def _completar(servicos, job: Job, cid: int, temas_ok: list[str], faltam: int, tipos, dificuldade: str,
               geradas: list, foco_por_tema: Optional[dict] = None) -> list:
    """Uma rodada extra quando um tema falhou (ex.: limite por minuto do Groq): pede o que
    faltou aos temas que deram certo, um de cada vez, sem repetir enunciado."""
    if faltam <= 0 or not temas_ok:
        return geradas
    vistos = {" ".join(str(getattr(q, "enunciado", "") or "").lower().split()) for q in geradas}
    for tema in temas_ok:
        if faltam <= 0 or job.cancelado:
            break
        job.informar(etapa=f"Completando com questões de {tema}")
        resultado = servicos.gerar_questoes(tema, cid, faltam, tipos, dificuldade=dificuldade,
                                            foco=(foco_por_tema or {}).get(tema, ()))
        if resultado.status != "ok":
            continue
        for q in resultado.questoes:
            chave = " ".join(str(getattr(q, "enunciado", "") or "").lower().split())
            if faltam > 0 and chave not in vistos:
                vistos.add(chave)
                geradas.append(q)
                faltam -= 1
    return geradas


def _criar_sessao(banco: Banco, cid: int, topico: str, tipo: str, questoes_geradas,
                  mensagem: Optional[str] = None) -> dict:
    """Grava a sessão (ids únicos: <sessão>-q1, q2...) e devolve o corpo do job."""
    sessao_id = f"s-{uuid.uuid4().hex[:10]}"
    questoes = []
    for numero, q in enumerate(questoes_geradas, start=1):
        d = q.model_dump() if hasattr(q, "model_dump") else dict(q)
        d["id_original"] = d["id"]
        d["id"] = f"{sessao_id}-q{numero}"
        questoes.append(d)
    banco.criar_sessao(sessao_id, cid, topico, tipo, questoes)
    return {"status": "ok", "mensagem": mensagem, "sessao_id": sessao_id,
            "materiaId": str(cid), "topico": topico,
            "questoes": [questao_publica(q) for q in questoes]}


def _temas_para_revisao(request: Request, cid: int) -> list[dict]:
    from src.performance_store import temas_para_revisao

    return temas_para_revisao(cid, str(contas.processed_usuario(_uid(request))))


@router.get("/materias/{materia_id}/revisao")
def temas_da_revisao(materia_id: str, request: Request):
    """Os até 3 temas de pior média (abaixo de 8) que o simulado de revisão vai cobrir."""
    cid = _materia_ou_404(request, materia_id)
    return {"temas": [{"tema": t["tema"], "media": t["media"]}
                      for t in _temas_para_revisao(request, cid)]}


@router.post("/questoes/revisao", status_code=202)
def gerar_revisao(pedido: PedidoRevisao, request: Request):
    """Simulado com os temas fracos: uma geração por tema, numa sessão só."""
    cid = _materia_ou_404(request, pedido.materia_id)
    servicos, banco = _servicos(request), _banco(request)
    temas = _temas_para_revisao(request, cid)[: pedido.quantidade]

    def tarefa(job: Job) -> dict:
        if not temas:
            return {"status": "sem_material", "mensagem": MSG_SEM_TEMAS_FRACOS,
                    "sessao_id": None, "questoes": []}
        servicos.conferir_cota_geracoes(len(temas))
        geradas, falhas = [], []
        for i, (tema, parte) in enumerate(
            zip(temas, dividir_quantidade(pedido.quantidade, len(temas))), start=1
        ):
            job.informar(etapa=f"Gerando questões de {tema['tema']} ({i} de {len(temas)})")
            resultado = servicos.gerar_questoes(
                tema["tema"], cid, parte, TIPOS[pedido.tipo],
                dificuldade=pedido.dificuldade, foco=tema["assuntos_errados"],
            )
            if resultado.status == "ok":
                geradas += resultado.questoes
            else:
                falhas.append(tema["tema"])
        if geradas and not job.cancelado:
            geradas = _completar(servicos, job, cid, [t["tema"] for t in temas if t["tema"] not in falhas],
                                 pedido.quantidade - len(geradas), TIPOS[pedido.tipo],
                                 pedido.dificuldade, list(geradas),
                                 {t["tema"]: t["assuntos_errados"] for t in temas})
        topico = "Revisão: " + ", ".join(t["tema"] for t in temas)
        if not geradas:
            return {"status": "sem_material", "sessao_id": None, "questoes": [],
                    "mensagem": "Não consegui gerar questões para os temas da revisão "
                                f"({', '.join(falhas)}). Tente de novo em alguns minutos."}
        avisos = []
        if falhas:
            avisos.append(f"Sem questões de: {', '.join(falhas)}. Os outros temas completam a revisão.")
        if len(geradas) < pedido.quantidade:
            avisos.append(MENSAGEM_PARCIAL.format(geradas=len(geradas),
                                                  pedidas=pedido.quantidade))
        aviso = " ".join(avisos) or None
        return _criar_sessao(banco, cid, topico, pedido.tipo, geradas, mensagem=aviso)

    return {"job_id": _jobs(request).criar("questoes", tarefa, dono=_uid(request)).id}


def _salvar_e_resumir(request: Request, q: dict, sessao_id: str, cid: int, resposta: str,
                      acertou: bool, nota: float, classificacao: str, baixa: bool,
                      explicacao: str) -> dict:
    banco = _banco(request)
    banco.salvar_resposta(q["id"], sessao_id, cid, q["assunto"], resposta, acertou, nota,
                          classificacao, baixa)
    _registrar_se_terminou(request, sessao_id, cid)
    corpo = {
        "estado": "corrigida",
        "questao_id": q["id"],
        "tipo": q["tipo"],
        "acertou": acertou,
        "classificacao": classificacao,
        "nota": nota,
        "explicacao": explicacao,
        "referencia": _referencia(q, com_texto=True),
        "baixa_confianca": baixa,
        "aviso": AVISO_BAIXA_CONFIANCA if baixa else None,
    }
    if q["tipo"] == "multipla_escolha":
        corpo["correta"] = q["correta"]
    return corpo


def _registrar_se_terminou(request: Request, sessao_id: str, cid: int) -> None:
    """Quando todas as questões têm resposta, grava o simulado para o Tutor (uma vez só)."""
    banco = _banco(request)
    questoes = banco.questoes_da_sessao(sessao_id)
    respostas = {r["questao_id"]: r for r in banco.respostas_da_sessao(sessao_id)}
    if len(respostas) < len(questoes) or not banco.marcar_sessao_registrada(sessao_id):
        return
    mapa = {}
    for q in questoes:
        r = respostas[q["id"]]
        # Dissertativa vale a nota da correção (parcial conta parcialmente no Tutor).
        mapa[q["id"]] = r["resposta"] if q["tipo"] == "multipla_escolha" \
            else {"nota": r["nota"], "classificacao": r["classificacao"]}
    try:
        _servicos(request).registrar_simulado(cid, questoes, mapa,
                                              processed_dir=contas.processed_usuario(_uid(request)))
    except Exception as e:  # noqa: BLE001 - não impede o aluno de ver a correção
        logger.warning("Falha ao registrar o simulado %s: %s", sessao_id, e)


@router.post("/questoes/{questao_id}/resposta")
def responder(questao_id: str, pedido: PedidoResposta, request: Request, response: Response):
    banco = _banco(request)
    achada = banco.questao(questao_id)
    if not achada:
        raise ErroAPI(404, "Questão não encontrada.", "Gere as questões de novo.")
    q, sessao_id, cid = achada["dados"], achada["sessao_id"], achada["course_id"]
    resposta = pedido.resposta.strip()

    if q["tipo"] == "multipla_escolha":
        letra = resposta.upper()
        if letra not in q["alternativas"]:
            raise ErroAPI(422, "Resposta inválida.", "Escolha uma das alternativas de A a D.")
        acertou = letra == q["correta"]
        if acertou:
            explicacao = "Resposta correta."
        else:
            explicacao = f"Resposta incorreta. A correta é {q['correta']}) {q['alternativas'][q['correta']]}."
        revisar = _revisar(q)
        if revisar and not acertou:
            explicacao += f"\n{revisar}"
        return _salvar_e_resumir(request, q, sessao_id, cid, letra, acertou, 1.0 if acertou else 0.0,
                                 "correta" if acertou else "incorreta", False, explicacao)

    # Dissertativa
    if not resposta:
        raise ErroAPI(422, "Resposta em branco.", "Escreva sua resposta antes de enviar.")
    def pedir_autoavaliacao(mensagem: str) -> dict:
        return {
            "estado": "autoavaliar",
            "questao_id": q["id"],
            "tipo": q["tipo"],
            "referencia": _referencia(q, com_texto=True),
            "mensagem": mensagem,
        }

    corretor = _servicos(request).corretor_dissertativa()
    if corretor is not None and pedido.autoavaliacao is None:
        def tarefa(job: Job) -> dict:
            job.informar(etapa="Corrigindo sua resposta")
            r = corretor(q, resposta)
            if r.status != "ok":
                # O juiz falhou: corrigir() devolve status "erro" para o aluno se autoavaliar.
                return pedir_autoavaliacao("Não consegui corrigir automaticamente agora. "
                                           "Compare sua resposta com o trecho do material e diga se acertou.")
            acertou = r.classificacao in ("correta", "parcialmente_correta")
            return _salvar_e_resumir(request, q, sessao_id, cid, resposta, acertou, float(r.nota),
                                     r.classificacao, r.baixa_confianca, r.feedback)

        response.status_code = 202
        return {"job_id": _jobs(request).criar("correcao", tarefa, dono=_uid(request)).id}

    # Sem o corretor automático (ou quando ele falhou): autoavaliação.
    if pedido.autoavaliacao is None:
        return pedir_autoavaliacao("Compare sua resposta com o trecho do material e diga se acertou.")
    acertou = pedido.autoavaliacao == "acertou"
    explicacao = "Autoavaliação registrada. " + (_revisar(q) or "")
    return _salvar_e_resumir(request, q, sessao_id, cid, resposta, acertou, 1.0 if acertou else 0.0,
                             "correta" if acertou else "incorreta", True, explicacao.strip())


@router.get("/sessoes/{sessao_id}/resultado")
def resultado_sessao(sessao_id: str, request: Request):
    banco = _banco(request)
    sessao = banco.sessao(sessao_id)
    if not sessao:
        raise ErroAPI(404, "Sessão não encontrada.")
    questoes = banco.questoes_da_sessao(sessao_id)
    respostas = {r["questao_id"]: r for r in banco.respostas_da_sessao(sessao_id)}
    por_topico: dict[str, dict] = {}
    for q in questoes:
        t = por_topico.setdefault(q["assunto"], {"nome": q["assunto"], "acertos": 0, "total": 0})
        t["total"] += 1
        r = respostas.get(q["id"])
        if r and r["acertou"]:
            t["acertos"] += 1
    return {
        "sessao_id": sessao_id,
        "materiaId": str(sessao["course_id"]),
        "topico": sessao["topico"],
        "total": len(questoes),
        "respondidas": len(respostas),
        "acertos": sum(1 for r in respostas.values() if r["acertou"]),
        "porTopico": sorted(por_topico.values(), key=lambda t: t["acertos"] / t["total"]),
        "erradas": [q["id"] for q in questoes if q["id"] in respostas and not respostas[q["id"]]["acertou"]],
    }


# ---------------------------------------------------------------------------
# Novidades por matéria (badges da sincronização)
# ---------------------------------------------------------------------------
@router.post("/materias/{materia_id}/visto", status_code=204)
def marcar_materia_vista(materia_id: str, request: Request):
    """O aluno abriu a matéria: o badge de novidades dela some."""
    _banco(request).marcar_vista(_materia_ou_404(request, materia_id))
    return Response(status_code=204)


# ---------------------------------------------------------------------------
# Eventos editáveis do calendário (api/calendario.py)
# ---------------------------------------------------------------------------
EscopoEvento = Literal["ocorrencia", "proximas", "todas"]


class PedidoEvento(BaseModel):
    titulo: str = Field(min_length=1, max_length=120)
    tipo: Literal["estudo", "aula", "pessoal", "prova"] = "estudo"
    materiaId: Optional[str] = None
    inicio: datetime
    fim: datetime
    descricao: Optional[str] = Field(default=None, max_length=2000)
    repetirAte: Optional[date] = None
    origem: Literal["aluno", "tutor"] = "aluno"


class PedidoAlterarEvento(BaseModel):
    escopo: EscopoEvento = "ocorrencia"
    inicio: Optional[datetime] = None
    fim: Optional[datetime] = None
    titulo: Optional[str] = Field(default=None, min_length=1, max_length=120)
    tipo: Optional[Literal["estudo", "aula", "pessoal", "prova"]] = None
    materiaId: Optional[str] = None
    descricao: Optional[str] = Field(default=None, max_length=2000)
    repetirAte: Optional[date] = None


def _materia_opcional(request: Request, materia_id: Optional[str]) -> Optional[int]:
    return _materia_ou_404(request, materia_id) if materia_id else None


def _evento(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except calendario.ErroEvento as e:
        raise ErroAPI(e.status, e.mensagem, e.detalhe) from None


@router.post("/eventos", status_code=201)
def criar_evento(pedido: PedidoEvento, request: Request):
    evento_id, token = _evento(
        calendario.criar, _banco(request), titulo=pedido.titulo.strip(), tipo=pedido.tipo,
        inicio=pedido.inicio, fim=pedido.fim, materia_id=_materia_opcional(request, pedido.materiaId),
        descricao=(pedido.descricao or "").strip() or None, repetir_ate=pedido.repetirAte, origem=pedido.origem)
    return {"id": evento_id, "desfazer": token}


@router.patch("/eventos/{evento_id}")
def alterar_evento(evento_id: str, pedido: PedidoAlterarEvento, request: Request):
    """Move, redimensiona ou edita. Só os campos enviados mudam."""
    enviados = pedido.model_dump(exclude_unset=True)
    dados_ = {k: enviados[k] for k in ("inicio", "fim", "tipo") if k in enviados}
    if "titulo" in enviados:
        dados_["titulo"] = pedido.titulo.strip()
    if "descricao" in enviados:
        dados_["descricao"] = (pedido.descricao or "").strip() or None
    if "materiaId" in enviados:
        dados_["materia_id"] = _materia_opcional(request, pedido.materiaId)
    if "repetirAte" in enviados:
        dados_["repetir_ate"] = pedido.repetirAte
    token = _evento(calendario.alterar, _banco(request), evento_id, pedido.escopo, dados_)
    return {"desfazer": token}


@router.delete("/eventos/{evento_id}")
def excluir_evento(evento_id: str, request: Request, escopo: EscopoEvento = "ocorrencia"):
    return {"desfazer": _evento(calendario.excluir, _banco(request), evento_id, escopo)}


class PedidoReprogramar(BaseModel):
    inicio: datetime
    fim: datetime


def _evento_fixo(request: Request, evento_id: str) -> dict:
    """Item do Canvas (ou revisão do Glaux) do usuário, na data original; 404 se não existir."""
    sempre = datetime(1971, 1, 1, tzinfo=timezone.utc), datetime(9000, 1, 1, tzinfo=timezone.utc)
    materias_ = dados.listar_materias(config.dir_raw(), _banco(request))
    for e in dados.listar_eventos(materias_, *sempre):
        if e["id"] == evento_id:
            return e
    raise ErroAPI(404, "Evento não encontrado.", f"Não há item do Canvas com o id {evento_id}.")


@router.put("/eventos/{evento_id}/reprogramacao")
def reprogramar_evento(evento_id: str, pedido: PedidoReprogramar, request: Request):
    """Muda o card de lugar só no calendário do aluno. O Canvas e os prazos não mudam."""
    evento = _evento_fixo(request, evento_id)
    return {"desfazer": _evento(calendario.reprogramar, _banco(request), evento, pedido.inicio, pedido.fim)}


@router.delete("/eventos/{evento_id}/reprogramacao")
def restaurar_evento(evento_id: str, request: Request):
    """Volta o card para a data original."""
    evento = _evento_fixo(request, evento_id)
    return {"desfazer": _evento(calendario.reprogramar, _banco(request), evento, None, None)}


@router.post("/eventos/desfazer/{token}", status_code=204)
def desfazer_evento(token: str, request: Request):
    _evento(calendario.desfazer, _banco(request), token)
    return Response(status_code=204)

# ---------------------------------------------------------------------------
# Avisos lidos (por usuário; antes ficavam no localStorage do navegador)
# ---------------------------------------------------------------------------
class PedidoAvisosLidos(BaseModel):
    ids: list[str] = Field(max_length=500)


@router.get("/avisos/lidos")
def avisos_lidos(request: Request):
    return _banco(request).avisos_lidos()


@router.post("/avisos/lidos", status_code=204)
def marcar_avisos_lidos(pedido: PedidoAvisosLidos, request: Request):
    _banco(request).marcar_avisos_lidos([i[:120] for i in pedido.ids if i])
    return Response(status_code=204)
