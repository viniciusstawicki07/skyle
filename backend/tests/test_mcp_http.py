# SPDX-License-Identifier: AGPL-3.0-or-later
"""MCP pelo HTTP de verdade (Uvicorn numa thread): token e transporte."""

# pylint: disable=redefined-outer-name  # padrão de fixtures do pytest

import socket
import threading
import time
from collections.abc import Iterator
from dataclasses import dataclass, replace

import httpx2
import pytest
import uvicorn
from fastapi import FastAPI
from mcp import Client
from mcp.client.streamable_http import create_mcp_http_client, streamable_http_client
from mcp.types import Implementation

from skyle.app import criar_app
from skyle.config import Ambiente

INICIALIZAR = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "initialize",
    "params": {
        "protocolVersion": "2025-11-25",
        "capabilities": {},
        "clientInfo": {"name": "claude-code", "version": "1.0"},
    },
}
CABECALHOS_MCP = {"Accept": "application/json, text/event-stream"}


@dataclass
class ServidorReal:
    """Servidor rodando, com a URL base e o token gerado."""

    url: str
    app: FastAPI

    @property
    def token(self) -> str:
        """Token gerado na inicialização."""
        return self.app.state.token


@pytest.fixture
def anyio_backend() -> str:
    """Os testes assíncronos rodam no asyncio."""
    return "asyncio"


@pytest.fixture
def servidor(ambiente: Ambiente) -> Iterator[ServidorReal]:
    """Uvicorn numa porta livre de 127.0.0.1, como em produção."""
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        porta = sock.getsockname()[1]
    # O Host aceito é o da porta em que o servidor escuta.
    app = criar_app(replace(ambiente, port=porta))
    uvicorn_servidor = uvicorn.Server(
        uvicorn.Config(app, host="127.0.0.1", port=porta, log_level="warning")
    )
    thread = threading.Thread(target=uvicorn_servidor.run, daemon=True)
    thread.start()
    limite = time.monotonic() + 10
    while not uvicorn_servidor.started:
        assert time.monotonic() < limite, "servidor não subiu"
        time.sleep(0.05)
    yield ServidorReal(url=f"http://127.0.0.1:{porta}", app=app)
    uvicorn_servidor.should_exit = True
    thread.join(timeout=10)


@pytest.mark.parametrize("cabecalho", [None, "Bearer errado", "Basic abc", "Bearer"])
def test_mcp_recusa_sem_token_valido(servidor: ServidorReal, cabecalho: str | None) -> None:
    cabecalhos = CABECALHOS_MCP | ({"Authorization": cabecalho} if cabecalho else {})

    resposta = httpx2.post(f"{servidor.url}/mcp", json=INICIALIZAR, headers=cabecalhos)

    assert resposta.status_code == 401
    assert resposta.headers["WWW-Authenticate"] == "Bearer"
    assert resposta.json() == {"detail": "token ausente ou inválido"}


def test_mcp_aceita_token_valido(servidor: ServidorReal) -> None:
    cabecalhos = CABECALHOS_MCP | {"Authorization": f"Bearer {servidor.token}"}

    resposta = httpx2.post(f"{servidor.url}/mcp", json=INICIALIZAR, headers=cabecalhos)

    assert resposta.status_code == 200


@pytest.mark.anyio
@pytest.mark.parametrize("modo", ["legacy", "auto"])
async def test_chamada_completa_pelo_http(servidor: ServidorReal, modo: str) -> None:
    autorizacao = {"Authorization": f"Bearer {servidor.token}"}
    async with httpx2.AsyncClient(base_url=servidor.url, headers=autorizacao) as api:
        workspace = (
            await api.post("/api/workspaces", json={"nome": "Pessoal", "cor": "#2BB7A8"})
        ).json()
        await api.post(
            "/api/projetos",
            json={"workspace_id": workspace["id"], "slug": "notas", "nome": "Notas"},
        )

    async with create_mcp_http_client(headers=autorizacao) as http:
        transporte = streamable_http_client(f"{servidor.url}/mcp", http_client=http)
        async with Client(
            transporte, client_info=Implementation(name="claude-code", version="1.0"), mode=modo
        ) as mcp:
            ferramentas = {f.name for f in (await mcp.list_tools()).tools}
            criado = await mcp.call_tool("add_card", {"projeto": "notas", "titulo": "Via HTTP"})
            iniciado = await mcp.call_tool(
                "skyle_start",
                {"projeto": "notas", "card": 1, "passos": ["Ler", "Validar"]},
            )
            passo = await mcp.call_tool(
                "skyle_passo", {"projeto": "notas", "card": 1, "n": 2}
            )

    async with httpx2.AsyncClient(base_url=servidor.url, headers=autorizacao) as api:
        cards = (await api.get("/api/projetos/notas/cards")).json()

    assert len(ferramentas) == 7 and {"skyle_start", "skyle_card", "skyle_anexo"} <= ferramentas
    assert criado.content[0].text == "ok #1"
    assert iniciado.content[0].text.splitlines() == [
        "ok #1 · tarefa · Via HTTP",
        "checklist 0/2:",
        "[ ] 1. Ler",
        "[ ] 2. Validar",
    ]
    assert passo.content[0].text == "ok #1 1/2"
    assert cards[0]["passos"] == [
        {"texto": "Ler", "concluido": False},
        {"texto": "Validar", "concluido": True},
    ]
