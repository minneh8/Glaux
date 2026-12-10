"""Aplicação FastAPI do Glaux.

Rodar a partir da raiz do repositório:
    .\\.venv\\Scripts\\python.exe -m uvicorn api.main:app --reload --port 8000
"""

import logging
import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from api import config, dados
from api.auth import router as router_auth
from api.db import abrir_banco
from api.erros import corpo_erro, instalar_tratadores
from api.jobs import GerenciadorJobs
from api.rotas import router

logger = logging.getLogger("glaux.api")


def completar_nomes(servicos) -> None:
    """Cursos locais sem curso.json (sincronizados antes da API) ganham o nome vindo do Canvas.

    Roda uma vez, em segundo plano, ao subir a API. Sem rede ou sem token, não faz nada
    (com PERMITIR_TOKEN_ENV=false não há token: os nomes chegam na sincronização do aluno).
    """
    from src.agente_canvas.catalogo import gravar_json_atomico

    raw = config.dir_raw()
    faltando = [cid for cid in dados.cursos(raw) if not (raw / str(cid) / "curso.json").exists()]
    if not faltando:
        return
    try:
        cursos = {c.id: c.name for c in servicos.cursos_canvas(servicos.canvas())}
    except Exception as e:  # noqa: BLE001
        logger.info("Nomes das matérias ficam genéricos até a próxima sincronização: %s", e)
        return
    for cid in faltando:
        if cid in cursos:
            gravar_json_atomico(raw / str(cid) / "curso.json",
                                {"id": cid, "nome": cursos[cid], "professores": []})


def criar_app(servicos=None, jobs: GerenciadorJobs | None = None, buscar_nomes: bool = True,
              fabrica_banco=None) -> FastAPI:
    """`fabrica_banco`: função sem argumentos que devolve o banco (os testes usam SQLite ou mongomock).
    Sem ela, vale abrir_banco: MongoDB se MONGODB_URI estiver no .env, senão data/glaux.db."""
    if servicos is None:
        from api.servicos import Servicos

        servicos = Servicos()

    @asynccontextmanager
    async def ciclo(app: FastAPI):
        app.state.banco = fabrica_banco() if fabrica_banco else abrir_banco(config.caminho_db())
        logger.info("Banco de dados: %s", type(app.state.banco).__name__)
        app.state.jobs = jobs or GerenciadorJobs()
        app.state.servicos = servicos
        if buscar_nomes:
            threading.Thread(target=completar_nomes, args=(servicos,), daemon=True).start()
        yield
        app.state.jobs.encerrar()
        app.state.banco.fechar()

    app = FastAPI(title="Glaux API", version="0.1.0", lifespan=ciclo)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=config.origens_front(),
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Content-Type"],
    )

    @app.middleware("http")
    async def bloquear_csrf(request: Request, call_next):
        """Escrita só vinda do front: o cookie de sessão vai junto em qualquer requisição do navegador."""
        if request.method in ("POST", "PUT", "PATCH", "DELETE") and request.url.path.startswith("/api/"):
            origem = (request.headers.get("origin") or "").rstrip("/")
            if origem not in config.origens_front():
                return JSONResponse(corpo_erro("Requisição recusada.", "Origem não permitida."), status_code=403)
        return await call_next(request)

    instalar_tratadores(app)
    app.include_router(router_auth)
    app.include_router(router)

    @app.get("/api/saude")
    def saude():
        return {"ok": True}

    return app


app = criar_app()
