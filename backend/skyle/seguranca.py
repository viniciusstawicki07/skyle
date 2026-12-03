# SPDX-License-Identifier: AGPL-3.0-or-later
"""Token de acesso da API e do MCP."""

from __future__ import annotations

import re
import secrets

from fastapi import Depends, HTTPException, Request, status
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlmodel import Session
from starlette.datastructures import Headers
from starlette.types import ASGIApp, Receive, Scope, Send

from skyle.models import Config

# Nome da chave na tabela config, não o segredo.
CHAVE_TOKEN = "token"  # nosec B105

_FORMATO_TOKEN = re.compile(r"[A-Za-z0-9_-]{20,256}")

_esquema_bearer = HTTPBearer(
    auto_error=False, description="Token gerado na primeira execução do Skyle."
)


def garantir_token(sessao: Session) -> tuple[str, bool]:
    """Devolve o token salvo; na primeira execução, gera e grava um novo.

    Retorna o token e se ele acabou de ser criado.
    """
    salvo = sessao.get(Config, CHAVE_TOKEN)
    if salvo is not None:
        return salvo.valor, False
    token = secrets.token_urlsafe(32)
    sessao.add(Config(chave=CHAVE_TOKEN, valor=token))
    sessao.commit()
    return token, True


def trocar_token(sessao: Session) -> str:
    """Gera e grava um token novo; o anterior deixa de valer assim que o app o adotar."""
    novo = secrets.token_urlsafe(32)
    salvo = sessao.get(Config, CHAVE_TOKEN) or Config(chave=CHAVE_TOKEN, valor="")
    salvo.valor = novo
    sessao.add(salvo)
    return novo


def token_aceitavel(token: str) -> bool:
    """Formato de um token do Skyle (o gerado é `token_urlsafe(32)`, 43 caracteres)."""
    return _FORMATO_TOKEN.fullmatch(token) is not None


def definir_token(sessao: Session, token: str) -> None:
    """Grava um token informado pelo usuário (o antigo, numa migração); quem chama confere."""
    if not token_aceitavel(token):
        raise ValueError("token em formato inválido")
    salvo = sessao.get(Config, CHAVE_TOKEN) or Config(chave=CHAVE_TOKEN, valor="")
    salvo.valor = token
    sessao.add(salvo)
    sessao.commit()


def token_confere(esperado: str, recebido: str) -> bool:
    """Compara em tempo constante."""
    return secrets.compare_digest(esperado.encode(), recebido.encode())


class ProtegerHost:
    """Recusa requisições cujo cabeçalho Host não seja o do próprio Skyle.

    Protege contra DNS rebinding: uma página maliciosa que aponte o próprio domínio para
    127.0.0.1 chega ao servidor com `Host: dominio-malicioso`, e recebe 421 antes de
    qualquer rota (inclusive a interface, /health e o MCP).
    """

    def __init__(self, app: ASGIApp, aceitos: frozenset[str]) -> None:
        self.app = app
        self.aceitos = frozenset(host.lower() for host in aceitos)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] in ("http", "websocket"):
            host = Headers(scope=scope).get("host", "").strip().lower()
            if host not in self.aceitos:
                if scope["type"] == "websocket":
                    await send({"type": "websocket.close", "code": 1008})
                    return
                resposta = JSONResponse(
                    {"detail": "cabeçalho Host recusado: use 127.0.0.1 ou localhost"},
                    status_code=status.HTTP_421_MISDIRECTED_REQUEST,
                )
                await resposta(scope, receive, send)
                return
        await self.app(scope, receive, send)


class ExigirTokenASGI:
    """Envolve o app ASGI do MCP com a mesma checagem de token da API.

    O SDK do MCP só oferece autenticação OAuth (com metadados do servidor de
    autorização); o Skyle usa um token fixo, então a checagem fica aqui.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http":
            esquema, _, credencial = Headers(scope=scope).get("authorization", "").partition(" ")
            esperado = scope["app"].state.token
            if esquema.lower() != "bearer" or not token_confere(esperado, credencial.strip()):
                resposta = JSONResponse(
                    {"detail": "token ausente ou inválido"},
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    headers={"WWW-Authenticate": "Bearer"},
                )
                await resposta(scope, receive, send)
                return
        await self.app(scope, receive, send)


def exigir_token(
    request: Request,
    credenciais: HTTPAuthorizationCredentials | None = Depends(_esquema_bearer),
) -> None:
    """Dependência das rotas /api: exige `Authorization: Bearer <token>`."""
    if credenciais is None or not token_confere(
        request.app.state.token, credenciais.credentials
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="token ausente ou inválido",
            headers={"WWW-Authenticate": "Bearer"},
        )


# Limite do corpo de cada requisição. Só os envios de arquivo passam do padrão.
LIMITE_CORPO_PADRAO = 2 * 1024 * 1024
LIMITES_CORPO = (
    # O hook manda o JSON do evento do agente, que pode trazer a saída de uma ferramenta.
    (re.compile(r"^/api/presenca/[a-z]+$"), 32 * 1024 * 1024),
    (re.compile(r"^/api/cards/\d+/anexos$"), 11 * 1024 * 1024),
    (re.compile(r"^/api/(backup/restaurar/envio|desktop/importar)$"), 1025 * 1024 * 1024),
)


def limite_do_corpo(caminho: str) -> int:
    """Bytes aceitos no corpo para o caminho."""
    for padrao, limite in LIMITES_CORPO:
        if padrao.match(caminho):
            return limite
    return LIMITE_CORPO_PADRAO


class LimitarCorpo:
    """Recusa com 413 um corpo maior que o limite da rota, antes de lê-lo inteiro.

    Confere o Content-Length e também conta os bytes recebidos (corpo sem tamanho
    declarado, em partes).
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        limite = limite_do_corpo(scope.get("path", ""))
        declarado = Headers(scope=scope).get("content-length", "")
        if declarado.isdigit() and int(declarado) > limite:
            await self._recusar(scope, receive, send, limite)
            return
        recebidos = 0
        respondeu = False
        recusou = False

        async def receber():
            nonlocal recebidos, recusou
            if recusou:
                return {"type": "http.disconnect"}
            mensagem = await receive()
            if mensagem["type"] == "http.request":
                recebidos += len(mensagem.get("body", b""))
                if recebidos > limite and not respondeu:
                    # Responde 413 na hora e, para o app, o cliente desconectou.
                    recusou = True
                    await self._recusar(scope, receive, send, limite)
                    return {"type": "http.disconnect"}
            return mensagem

        async def enviar(mensagem):
            nonlocal respondeu
            if recusou:
                return
            if mensagem["type"] == "http.response.start":
                respondeu = True
            await send(mensagem)

        try:
            await self.app(scope, receber, enviar)
        except Exception:  # pylint: disable=broad-exception-caught
            # Depois do 413, o app pode reclamar do cliente que "desconectou".
            if not recusou:
                raise

    @staticmethod
    async def _recusar(scope: Scope, receive: Receive, send: Send, limite: int) -> None:
        megas = limite // (1024 * 1024)
        resposta = JSONResponse(
            {"detail": f"corpo da requisição maior que {megas} MB"},
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
        )
        await resposta(scope, receive, send)
