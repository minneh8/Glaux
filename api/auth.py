"""Contas do Glaux: cadastro, login (JWT em cookie httpOnly), token do Canvas e exclusão.

A sessão guarda (usuario_id, versao_sessao). Trocar a senha, "sair de todos os
dispositivos" e excluir a conta incrementam a versão no banco: todo JWT antigo deixa
de valer na próxima requisição.
"""

import logging
import re
from typing import Optional

from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from api import config, contas, dados, seguranca
from api.db import Banco
from api.erros import ErroAPI

logger = logging.getLogger("glaux.api")
router = APIRouter(prefix="/api/auth")

RE_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
MSG_LOGIN_INVALIDO = "E-mail ou senha incorretos"
MSG_TOKEN_INVALIDO = "Token inválido ou expirado. Gere um novo e tente de novo."
LEMBRETE_REVOGAR = ("Revogue também o token no Canvas: clique na sua foto (Conta) → Configurações → "
                    "Integrações aprovadas → Glaux → excluir.")

limite_login = seguranca.LimiteTentativas(maximo=5, janela=60)


def _banco_raiz(request: Request) -> Banco:
    return request.app.state.banco


def _ip(request: Request) -> str:
    return request.client.host if request.client else "?"


def normalizar_email(email: str) -> str:
    email = (email or "").strip().lower()
    if not RE_EMAIL.match(email) or len(email) > 254:
        raise ErroAPI(422, "E-mail inválido.", "Confira o endereço digitado.")
    return email


# ---------------------------------------------------------------------------
# Sessão
# ---------------------------------------------------------------------------
def usuario_atual(request: Request) -> dict:
    """Dependência das rotas protegidas: 401 sem sessão válida.

    Deixa em request.state o usuário e o banco já preso a ele (contas.banco_do_usuario).
    """
    nao_logado = ErroAPI(401, "Faça login para continuar.", "Sua sessão expirou ou você saiu da conta.")
    token = request.cookies.get(seguranca.COOKIE_SESSAO)
    if not token:
        raise nao_logado
    lido = seguranca.ler_jwt(token)
    if not lido:
        raise nao_logado
    uid, versao = lido
    banco = _banco_raiz(request)
    u = banco.usuario(uid)
    if not u or int(u["versao_sessao"]) != versao:
        raise nao_logado
    request.state.usuario = u
    request.state.banco = contas.banco_do_usuario(banco, uid)
    return u


def _abrir_sessao(response: Response, u: dict) -> None:
    response.set_cookie(
        seguranca.COOKIE_SESSAO, seguranca.criar_jwt(int(u["id"]), int(u["versao_sessao"])),
        max_age=int(seguranca.DURACAO_SESSAO.total_seconds()), httponly=True, samesite="lax",
        secure=seguranca.cookie_seguro(), path="/",
    )


def _fechar_sessao(response: Response) -> None:
    response.delete_cookie(seguranca.COOKIE_SESSAO, path="/", httponly=True, samesite="lax",
                           secure=seguranca.cookie_seguro())


def pode_importar(banco: Banco) -> bool:
    """Há dados de antes do login sem dono conhecido (senão eles migram sozinhos ao conectar o Canvas)."""
    return contas.dono_legado() is None and contas.tem_dados_sem_dono(banco)


def eu_json(banco: Banco, u: dict) -> dict:
    return {
        "id": u["id"],
        "nome": u["nome"],
        "email": u["email"],
        "curso": u["curso"],
        "semestre": u["semestre"],
        "canvasConectado": bool(u["canvas_token_cifrado"]),
        "canvasNome": u["canvas_nome"],
        "podeImportarDados": pode_importar(banco),
    }


# ---------------------------------------------------------------------------
# Cadastro, login e logout
# ---------------------------------------------------------------------------
class PedidoCadastro(BaseModel):
    nome: str = Field(min_length=2, max_length=120)
    email: str = Field(max_length=254)
    senha: str = Field(min_length=8, max_length=128)
    curso: Optional[str] = Field(default=None, max_length=120)
    semestre: Optional[int] = Field(default=None, ge=1, le=10)


class PedidoEntrar(BaseModel):
    email: str = Field(max_length=254)
    senha: str = Field(max_length=128)


MSG_CADASTRO_FECHADO = "O cadastro de novas contas está fechado."
DETALHE_CADASTRO_FECHADO = "Entre com uma conta já criada ou fale com o administrador do Glaux."


def garantir_conta(banco: Banco, nome: str, email: str, senha: str,
                   media_aprovacao: float | None = None) -> tuple[int, str]:
    """Cria a conta ou atualiza a existente (mesmo e-mail), com as validações e o hash do cadastro.

    Não apaga nada: numa conta que já existe, só troca o nome e a senha se mudaram (senha nova
    derruba as sessões abertas, como em "trocar senha"). A média de aprovação só é gravada na criação.
    Devolve (id, "criada" | "atualizada" | "sem mudanças"). Erros de validação: ValidationError ou ErroAPI.
    """
    pedido = PedidoCadastro(nome=nome, email=email, senha=senha)
    email = normalizar_email(pedido.email)
    nome = pedido.nome.strip()
    u = banco.usuario_por_email(email)
    if not u:
        uid = banco.criar_usuario(nome, email, seguranca.gerar_hash(pedido.senha), None, None)
        if media_aprovacao is not None:
            contas.banco_do_usuario(banco, uid).salvar_perfil(media_aprovacao=media_aprovacao)
        return uid, "criada"
    uid = int(u["id"])
    mudou = False
    if u["nome"] != nome:
        banco.atualizar_usuario(uid, nome=nome)
        mudou = True
    if not seguranca.senha_confere(u["senha_hash"], pedido.senha):
        banco.atualizar_usuario(uid, senha_hash=seguranca.gerar_hash(pedido.senha))
        banco.nova_versao_sessao(uid)
        mudou = True
    return uid, "atualizada" if mudou else "sem mudanças"


@router.get("/config")
def config_publica():
    """O que o front precisa saber antes do login (ex.: esconder o link de cadastro)."""
    return {"cadastroAberto": config.cadastro_aberto()}


@router.post("/cadastro", status_code=201)
def cadastro(pedido: PedidoCadastro, request: Request, response: Response):
    if not config.cadastro_aberto():
        raise ErroAPI(403, MSG_CADASTRO_FECHADO, DETALHE_CADASTRO_FECHADO)
    banco = _banco_raiz(request)
    email = normalizar_email(pedido.email)
    seguranca.criar_jwt(0, 0)  # falha cedo (503) se as chaves não estiverem no .env
    if banco.usuario_por_email(email):
        raise ErroAPI(409, "Já existe uma conta com este e-mail.", "Entre com sua senha ou use outro e-mail.")
    uid = banco.criar_usuario(pedido.nome.strip(), email, seguranca.gerar_hash(pedido.senha),
                              (pedido.curso or "").strip() or None, pedido.semestre)
    u = banco.usuario(uid)
    _abrir_sessao(response, u)
    return eu_json(banco, u)


@router.post("/entrar")
def entrar(pedido: PedidoEntrar, request: Request, response: Response):
    banco = _banco_raiz(request)
    email = (pedido.email or "").strip().lower()
    chave = f"{email}|{_ip(request)}"
    espera = limite_login.registrar(chave)
    if espera:
        raise ErroAPI(429, "Muitas tentativas de login.", f"Espere {espera} segundos e tente de novo.")
    u = banco.usuario_por_email(email)
    if not u:
        seguranca.gastar_tempo_de_hash(pedido.senha)  # mesmo tempo de resposta com e-mail inexistente
        raise ErroAPI(401, MSG_LOGIN_INVALIDO)
    if not seguranca.senha_confere(u["senha_hash"], pedido.senha):
        raise ErroAPI(401, MSG_LOGIN_INVALIDO)
    limite_login.limpar(chave)
    _abrir_sessao(response, u)
    return eu_json(banco, u)


@router.post("/sair", status_code=204)
def sair():
    resposta = Response(status_code=204)
    _fechar_sessao(resposta)
    return resposta


@router.post("/sair-de-todos", status_code=204)
def sair_de_todos(request: Request, u: dict = Depends(usuario_atual)):
    _banco_raiz(request).nova_versao_sessao(int(u["id"]))
    resposta = Response(status_code=204)
    _fechar_sessao(resposta)
    return resposta


@router.get("/eu")
def eu(request: Request, u: dict = Depends(usuario_atual)):
    return eu_json(_banco_raiz(request), u)


# ---------------------------------------------------------------------------
# Token do Canvas
# ---------------------------------------------------------------------------
class PedidoToken(BaseModel):
    token: str = Field(min_length=10, max_length=500)


@router.put("/canvas-token")
def conectar_canvas(pedido: PedidoToken, request: Request, u: dict = Depends(usuario_atual)):
    """Testa o token no Canvas (GET /users/self), guarda cifrado e atualiza as matrículas.

    Se os dados de antes do login são deste mesmo usuário Canvas, eles migram agora.
    """
    from src.agente_canvas.service import CanvasAuthError, CanvasUnavailableError

    banco_raiz, servicos = _banco_raiz(request), request.app.state.servicos
    uid = int(u["id"])
    token = pedido.token.strip()
    cifrado = seguranca.cifrar(token)  # falha cedo (503) sem FERNET_KEY
    try:
        svc = servicos.canvas(token, uid)
        perfil = servicos.perfil_canvas(svc)
        cursos = servicos.cursos_canvas(svc)
    except CanvasAuthError:
        raise ErroAPI(422, MSG_TOKEN_INVALIDO) from None
    except CanvasUnavailableError:
        raise ErroAPI(503, "O Canvas não respondeu.", "Tente de novo em alguns instantes.") from None

    canvas_id = str(perfil.get("id") or "")
    banco_raiz.atualizar_usuario(uid, canvas_token_cifrado=cifrado, canvas_usuario_id=canvas_id or None,
                                 canvas_nome=perfil.get("nome"), canvas_avatar=perfil.get("avatar") or "")
    banco = contas.banco_do_usuario(banco_raiz, uid)
    banco.definir_matriculas({int(c.id): c.name for c in cursos})

    migrou = False
    if canvas_id and contas.dono_legado() == canvas_id and contas.tem_dados_sem_dono(banco_raiz):
        contas.assumir_dados_antigos(banco_raiz, uid)
        migrou = True
        logger.info("Dados de antes do login migrados para o usuário %s.", uid)
    return {**eu_json(banco_raiz, banco_raiz.usuario(uid)), "dadosMigrados": migrou}


@router.delete("/canvas-token")
def desconectar_canvas(request: Request, u: dict = Depends(usuario_atual)):
    banco = _banco_raiz(request)
    banco.atualizar_usuario(int(u["id"]), canvas_token_cifrado=None)
    return {**eu_json(banco, banco.usuario(int(u["id"]))), "lembrete": LEMBRETE_REVOGAR}


@router.post("/importar-dados")
def importar_dados(request: Request, u: dict = Depends(usuario_atual)):
    """Assume os dados de antes do login quando não dá para saber de quem eram."""
    banco_raiz = _banco_raiz(request)
    if not pode_importar(banco_raiz):
        raise ErroAPI(409, "Não há dados anteriores para importar.")
    uid = int(u["id"])
    contas.assumir_dados_antigos(banco_raiz, uid)
    banco = contas.banco_do_usuario(banco_raiz, uid)
    if not u["canvas_token_cifrado"]:
        # Sem Canvas conectado, as matrículas são as matérias que vieram junto (o token, depois, manda).
        pessoais = contas.raw_pessoal(uid)
        locais = set(dados.cursos(config.dir_raw()))
        ids = {int(p.name) for p in pessoais.iterdir() if p.is_dir() and p.name.isdigit()} if pessoais.is_dir() else set()
        banco.definir_matriculas({cid: dados.info_curso(cid, config.dir_raw())["nome"] for cid in ids & locais})
    return eu_json(banco_raiz, banco_raiz.usuario(uid))


# ---------------------------------------------------------------------------
# Senha e exclusão da conta
# ---------------------------------------------------------------------------
class PedidoSenha(BaseModel):
    atual: str = Field(max_length=128)
    nova: str = Field(min_length=8, max_length=128)


class PedidoExcluirConta(BaseModel):
    email: str = Field(max_length=254)


@router.put("/senha", status_code=204)
def trocar_senha(pedido: PedidoSenha, request: Request, u: dict = Depends(usuario_atual)):
    banco = _banco_raiz(request)
    uid = int(u["id"])
    chave = f"senha|{uid}"
    espera = limite_login.registrar(chave)
    if espera:
        raise ErroAPI(429, "Muitas tentativas.", f"Espere {espera} segundos e tente de novo.")
    if not seguranca.senha_confere(u["senha_hash"], pedido.atual):
        raise ErroAPI(422, "Senha atual incorreta.")
    limite_login.limpar(chave)
    banco.atualizar_usuario(uid, senha_hash=seguranca.gerar_hash(pedido.nova))
    banco.nova_versao_sessao(uid)  # derruba as outras sessões; esta ganha um cookie novo
    resposta = Response(status_code=204)
    _abrir_sessao(resposta, banco.usuario(uid))
    return resposta


@router.delete("/conta")
def excluir_conta(pedido: PedidoExcluirConta, request: Request, u: dict = Depends(usuario_atual)):
    if (pedido.email or "").strip().lower() != u["email"]:
        raise ErroAPI(422, "O e-mail não confere.", "Digite o e-mail da sua conta para confirmar.")
    banco = _banco_raiz(request)
    uid = int(u["id"])
    banco.nova_versao_sessao(uid)
    banco.excluir_usuario(uid)
    contas.excluir_pasta(uid)
    request.app.state.jobs.cancelar_do_dono(uid)
    resposta = JSONResponse({"lembrete": LEMBRETE_REVOGAR})
    _fechar_sessao(resposta)
    return resposta
