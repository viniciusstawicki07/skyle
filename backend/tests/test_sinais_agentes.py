# SPDX-License-Identifier: AGPL-3.0-or-later
"""Status de conexão dos agentes: último sinal de MCP e de hooks."""

# pylint: disable=redefined-outer-name  # padrão de fixtures do pytest

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from mcp import Client
from mcp.types import Implementation
from sqlmodel import Session, func, select

from skyle.app import criar_app
from skyle.config import Ambiente
from skyle.models import Ator, Config, Evento
from skyle.sinais import SinaisAgentes, chave_do_sinal


class RelogioFalso:
    """Relógio controlável, para testar o limite de gravação sem esperar."""

    def __init__(self) -> None:
        """Começa num instante UTC fixo."""
        self.instante = datetime(2026, 10, 10, 12, tzinfo=UTC)

    def __call__(self) -> datetime:
        """Instante atual do relógio falso."""
        return self.instante

    def avancar(self, segundos: int) -> None:
        """Avança o relógio sem aguardar tempo real."""
        self.instante += timedelta(seconds=segundos)


@pytest.fixture
def anyio_backend() -> str:
    """Os testes assíncronos rodam no asyncio."""
    return "asyncio"


@pytest.fixture
def relogio(api: TestClient) -> RelogioFalso:
    """Troca o relógio dos sinais do app por um controlável."""
    falso = RelogioFalso()
    api.app.state.sinais.relogio = falso
    return falso


def _gravado(api: TestClient, agente: str, canal: str) -> str | None:
    with Session(api.app.state.engine) as sessao:
        linha = sessao.get(Config, chave_do_sinal(Ator(agente), canal))
        return linha.valor if linha else None


def _status(api: TestClient) -> dict[str, dict]:
    resposta = api.get("/api/agentes/status")
    assert resposta.status_code == 200, resposta.text
    return {item["agente"]: item for item in resposta.json()["agentes"]}


def _eventos(api: TestClient) -> int:
    with Session(api.app.state.engine) as sessao:
        return sessao.exec(select(func.count()).select_from(Evento)).one()


def test_status_sem_sinal_mostra_nunca_conectado(api: TestClient) -> None:
    resposta = api.get("/api/agentes/status")

    assert resposta.status_code == 200
    corpo = resposta.json()
    assert corpo["agora"]
    assert corpo["agentes"] == [
        {"agente": "claude", "mcp_em": None, "hooks_em": None},
        {"agente": "codex", "mcp_em": None, "hooks_em": None},
        {"agente": "antigravity", "mcp_em": None, "hooks_em": None},
    ]


def test_status_exige_token(cliente: TestClient) -> None:
    assert cliente.get("/api/agentes/status").status_code == 401


def test_hook_registra_sinal_sem_evento_e_mesmo_sem_sessao(
    api: TestClient, relogio: RelogioFalso
) -> None:
    antes = _eventos(api)

    resposta = api.post("/api/presenca/codex", json={"hook_event_name": "Stop"})

    assert resposta.status_code == 204
    status = _status(api)
    assert status["codex"]["hooks_em"].startswith("2026-10-10T12:00:00")
    assert status["codex"]["mcp_em"] is None
    assert status["claude"]["hooks_em"] is None
    assert _eventos(api) == antes
    assert _gravado(api, "codex", "hooks") == relogio().isoformat()


def test_grava_no_maximo_uma_vez_por_minuto_por_agente(
    api: TestClient, relogio: RelogioFalso
) -> None:
    sinais = api.app.state.sinais
    sinais.registrar(Ator.CLAUDE, "hooks")
    primeiro = relogio().isoformat()

    relogio.avancar(30)
    sinais.registrar(Ator.CLAUDE, "hooks")

    # Memória acompanha o sinal; o banco espera completar um minuto.
    assert sinais.status()["claude"]["hooks"] == relogio()
    assert _gravado(api, "claude", "hooks") == primeiro

    relogio.avancar(30)
    sinais.registrar(Ator.CLAUDE, "hooks")

    assert _gravado(api, "claude", "hooks") == relogio().isoformat()


def test_primeiro_sinal_de_um_canal_grava_na_hora(
    api: TestClient, relogio: RelogioFalso
) -> None:
    sinais = api.app.state.sinais
    sinais.registrar(Ator.CLAUDE, "hooks")
    relogio.avancar(10)

    sinais.registrar(Ator.CLAUDE, "mcp")

    assert _gravado(api, "claude", "mcp") == relogio().isoformat()


def test_sinais_sobrevivem_a_reinicio(ambiente: Ambiente) -> None:
    with TestClient(criar_app(ambiente)) as primeiro:
        primeiro.headers["Authorization"] = f"Bearer {primeiro.app.state.token}"
        assert primeiro.post("/api/presenca/claude", json={}).status_code == 204

    with TestClient(criar_app(ambiente)) as segundo:
        segundo.headers["Authorization"] = f"Bearer {segundo.app.state.token}"
        status = _status(segundo)

    assert status["claude"]["hooks_em"] is not None
    assert status["codex"]["hooks_em"] is None


def test_agente_fora_da_lista_e_ignorado(api: TestClient) -> None:
    sinais: SinaisAgentes = api.app.state.sinais

    sinais.registrar(Ator.VOCE, "mcp")

    assert set(sinais.status()) == {"claude", "codex", "antigravity"}


@pytest.mark.anyio
@pytest.mark.parametrize("modo", ["legacy", "auto"])
async def test_ferramenta_mcp_registra_sinal_pelo_client_info(
    api: TestClient, modo: str
) -> None:
    async with Client(
        api.app.state.servidor_mcp,
        client_info=Implementation(name="codex-mcp-client", version="1.0"),
        mode=modo,
    ) as mcp:
        # Erro de regra (projeto inexistente) ainda é uma chamada autenticada.
        resultado = await mcp.call_tool("add_card", {"projeto": "nao-existe", "titulo": "x"})

    assert resultado.is_error
    status = _status(api)
    assert status["codex"]["mcp_em"] is not None
    assert status["claude"]["mcp_em"] is None


@pytest.mark.anyio
async def test_cliente_sem_nome_conhecido_nao_registra_sinal(api: TestClient) -> None:
    async with Client(
        api.app.state.servidor_mcp,
        client_info=Implementation(name="outro", version="1.0"),
        mode="legacy",
    ) as mcp:
        await mcp.call_tool("add_card", {"projeto": "x", "titulo": "x", "agente": "claude"})

    status = _status(api)
    assert status["claude"]["mcp_em"] is None
    assert status["codex"]["mcp_em"] is None
