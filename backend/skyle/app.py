# SPDX-License-Identifier: AGPL-3.0-or-later
"""Aplicação FastAPI: saúde, API, MCP, banco e interface compilada."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import PurePath

from fastapi import FastAPI
from fastapi.responses import PlainTextResponse
from fastapi.staticfiles import StaticFiles
from sqlmodel import Session
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.routing import Route
from starlette.types import Scope

from skyle import __version__, erros, git, licenca
from skyle.api import router as api_router
from skyle.backup.destino import destino_padrao
from skyle.backup.servico import Backup
from skyle.config_desktop import pastas_sugeridas
from skyle.api.varredura import LimiteVarredura
from skyle.alinhamento import alinhar_pastas_cadastradas
from skyle.config import Ambiente
from skyle.backup.pacote import ErroPacote
from skyle.db import MigracaoFalhou, criar_engine, migrar, registrar_falha
from skyle.presenca import Presencas
from skyle.preferencias import preservar_legado
from skyle.provedores import CacheProvedores
from skyle.seguranca import ExigirTokenASGI, LimitarCorpo, ProtegerHost, garantir_token
from skyle.servidor_mcp import criar_servidor_mcp
from skyle.sinais import SinaisAgentes
from skyle.uso import ColetorUso
from skyle.tarefas import iniciar_tarefas, parar_tarefas
from skyle.verificador import Verificador

logger = logging.getLogger("skyle")


_PREFIXOS_SEM_SPA = {"api", "mcp", "health"}


class ArquivosSPA(StaticFiles):
    """Serve o build do React; rotas da interface caem no index.html."""

    async def get_response(self, path: str, scope: Scope):
        resposta = await self._resposta(path, scope)
        # O index.html muda a cada versão e aponta para arquivos com hash no nome: sem
        # "no-cache", o WebView2 do desktop reaproveitava o da versão anterior depois de uma
        # atualização e pedia arquivos que não existem mais (tela cinza). Os de /assets
        # nunca mudam de conteúdo com o mesmo nome e podem ficar guardados.
        if PurePath(path).parts[:1] == ("assets",):
            resposta.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        elif str(resposta.headers.get("content-type", "")).startswith("text/html"):
            resposta.headers["Cache-Control"] = "no-cache"
        return resposta

    async def _resposta(self, path: str, scope: Scope):
        try:
            return await super().get_response(path, scope)
        except StarletteHTTPException as erro:
            caminho = PurePath(path)  # o Starlette entrega com o separador do sistema
            eh_rota_da_interface = (
                erro.status_code == 404
                and not caminho.suffix
                and (not caminho.parts or caminho.parts[0] not in _PREFIXOS_SEM_SPA)
            )
            if not eh_rota_da_interface:
                raise
            return await super().get_response("index.html", scope)


def _migrar_com_seguranca(app_: FastAPI, ambiente: Ambiente) -> None:
    """Backup antes de uma migração pendente; se ela falhar, o servidor não abre.

    O banco volta à cópia de antes (nada fica pela metade) e a falha é gravada em
    `migracao-falhou.json`, que o aplicativo desktop mostra com os passos para restaurar.
    """

    def backup_antes(de: str | None, para: str | None):
        logger.warning("Migração pendente (%s → %s): fazendo backup antes", de or "base", para)
        try:
            arquivo, _ = app_.state.backup.fazer_sem_trava("antes-de-migrar")
        except (ErroPacote, OSError) as erro:
            logger.warning("Backup antes da migração falhou (%s); segue com a cópia do banco", erro)
            return None
        return arquivo

    try:
        migrar(app_.state.engine, antes=backup_antes)
    except MigracaoFalhou as falha:
        registrar_falha(ambiente.data_dir, falha)
        logger.error(
            "A migração do banco falhou e o Skyle não vai abrir. O banco voltou ao estado de "
            "antes (cópia em %s; backup completo em %s). Para continuar: reinstale a versão "
            "que você usava e, se faltar algo, restaure esse backup em Configurações › Backup "
            "› Restaurar. Erro: %s",
            falha.copia,
            falha.pacote or "não gerado",
            falha.erro,
        )
        raise
    registrar_falha(ambiente.data_dir, None)


def criar_app(ambiente: Ambiente | None = None) -> FastAPI:
    """Monta o app. Sem argumento, lê a configuração das variáveis SKYLE_*."""
    ambiente = ambiente or Ambiente.carregar()
    engine = criar_engine(ambiente)
    sinais = SinaisAgentes(engine)
    servidor_mcp = criar_servidor_mcp(
        engine, sinais, ambiente.raiz, ambiente.data_dir / "anexos"
    )
    # O SDK devolve um app Starlette com uma única rota em /mcp; ela entra
    # direto no FastAPI, antes da interface (montada em "/").
    (rota_mcp,) = servidor_mcp.streamable_http_app(streamable_http_path="/mcp").routes

    @asynccontextmanager
    async def ciclo_de_vida(app_: FastAPI) -> AsyncIterator[None]:
        git.configurar_raiz(ambiente.raiz_projetos)
        _migrar_com_seguranca(app_, ambiente)
        with Session(engine) as sessao:
            token, novo = garantir_token(sessao)
            alinhar_pastas_cadastradas(sessao, ambiente)
            preservar_legado(sessao, fonte_memoria=ambiente.fonte_ai_memory is not None)
        app_.state.token = token
        if novo and ambiente.desktop:
            # No desktop o aplicativo entrega o token à janela; o log fica em arquivo.
            logger.warning("Token de acesso gerado; consulte em Configurações › Token de acesso")
        elif novo:
            logger.warning(
                "Token de acesso gerado (aparece só desta vez; a API e o MCP "
                "vão exigi-lo): %s",
                token,
            )
        app_.state.backup.limpar_sobras()
        iniciar_tarefas(app_)
        # Montado em outro app, o MCP depende do lifespan de quem está no topo.
        async with servidor_mcp.session_manager.run():
            yield
        await parar_tarefas(app_)
        engine.dispose()

    app = FastAPI(title="Skyle", version=__version__, lifespan=ciclo_de_vida)
    app.state.ambiente = ambiente
    app.state.engine = engine
    app.state.servidor_mcp = servidor_mcp
    app.state.presencas = Presencas()
    app.state.cache_provedores = CacheProvedores()
    app.state.verificador = Verificador()
    app.state.limite_varredura = LimiteVarredura()
    app.state.coletor_uso = ColetorUso(engine, ambiente.fontes_de_uso)
    app.state.sinais = sinais
    # Preenchidos pelo aplicativo desktop: quem instala e qual arquivo da release serve.
    app.state.aplicador = None
    app.state.padrao_instalador = None
    app.state.backup = Backup(
        engine,
        ambiente.data_dir,
        destino_padrao(ambiente.data_dir, ambiente.backup_dir, ambiente.backup_host),
        pastas=lambda: pastas_sugeridas(ambiente),
    )

    @app.get("/health")
    def saude() -> dict[str, str]:
        # `modo` diz à interface se vale pedir o token ao aplicativo desktop.
        return {"status": "ok", "versao": __version__, "modo": ambiente.modo}

    @app.get("/README.md", response_class=PlainTextResponse)
    def readme() -> PlainTextResponse:
        """Instruções de instalação, sem token: é o mesmo texto do repositório."""
        if ambiente.readme is None or not ambiente.readme.is_file():
            return PlainTextResponse("README não encontrado.", status_code=404)
        return PlainTextResponse(ambiente.readme.read_text(encoding="utf-8"))

    def servir_documento(nome: str) -> None:
        """LICENSE, marca e avisos de terceiros, ao lado do README e sem token (AGPL)."""

        def documento() -> PlainTextResponse:
            arquivo = ambiente.readme.with_name(nome) if ambiente.readme else None
            if arquivo is None or not arquivo.is_file():
                return PlainTextResponse(f"{nome} não encontrado.", status_code=404)
            return PlainTextResponse(arquivo.read_text(encoding="utf-8"))

        app.add_api_route(f"/{nome}", documento, methods=["GET"], response_class=PlainTextResponse)

    for nome_documento in licenca.ARQUIVOS_PUBLICOS:
        servir_documento(nome_documento)

    app.include_router(api_router)
    app.router.routes.append(Route("/mcp", endpoint=ExigirTokenASGI(rota_mcp.endpoint)))

    # Sem CORSMiddleware de propósito: nenhuma origem de fora recebe Access-Control-Allow-*.
    # A última adicionada roda primeiro: o Host é conferido antes de ler qualquer corpo.
    app.add_middleware(LimitarCorpo)
    app.add_middleware(ProtegerHost, aceitos=ambiente.hosts_aceitos)
    erros.instalar(app)

    if (ambiente.static_dir / "index.html").is_file():
        app.mount("/", ArquivosSPA(directory=ambiente.static_dir, html=True), name="interface")
    else:
        logger.info("Interface não encontrada em %s", ambiente.static_dir)

        @app.get("/", response_class=PlainTextResponse)
        def sem_interface() -> str:
            return (
                "Interface não compilada. Rode `npm run build` em frontend/ "
                "ou use o servidor do Vite (npm run dev)."
            )

    return app
