# SPDX-License-Identifier: AGPL-3.0-or-later
"""Fixtures comuns: ambiente isolado em pasta temporária."""

# pylint: disable=redefined-outer-name  # padrão de fixtures do pytest

from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from skyle.app import criar_app
from skyle.config import MODO_DESKTOP, Ambiente

# Os testes falam com o Skyle como o navegador, pelo Host 127.0.0.1:8420: o servidor
# recusa qualquer outro (ProtegerHost), inclusive o "testserver" padrão do TestClient.
_INIT_TESTCLIENT = TestClient.__init__


def _testclient_local(self, *args, base_url="http://127.0.0.1:8420", **kwargs):
    _INIT_TESTCLIENT(self, *args, base_url=base_url, **kwargs)


TestClient.__init__ = _testclient_local


@pytest.fixture
def ambiente(tmp_path: Path) -> Ambiente:
    """Banco e build da interface em pastas temporárias."""
    return Ambiente(
        data_dir=tmp_path / "dados", static_dir=tmp_path / "interface", intervalo_git=0
    )


@pytest.fixture
def cliente(ambiente: Ambiente) -> Iterator[TestClient]:
    """Cliente HTTP com o app já inicializado (migrações e token), sem token."""
    with TestClient(criar_app(ambiente)) as cliente_http:
        yield cliente_http


@pytest.fixture
def api(cliente: TestClient) -> TestClient:
    """Cliente HTTP autenticado com o token gerado na inicialização."""
    cliente.headers["Authorization"] = f"Bearer {cliente.app.state.token}"
    return cliente


@pytest.fixture
def workspace(api: TestClient) -> dict:
    """Um workspace pronto."""
    resposta = api.post("/api/workspaces", json={"nome": "Pessoal", "cor": "#2BB7A8"})
    assert resposta.status_code == 201, resposta.text
    return resposta.json()


@pytest.fixture
def novo_projeto(api: TestClient, workspace: dict) -> Callable[..., dict]:
    """Fábrica de projetos no workspace padrão."""

    def criar(slug: str = "catalogo-livros", **campos) -> dict:
        corpo = {"workspace_id": workspace["id"], "slug": slug, "nome": slug.title()}
        resposta = api.post("/api/projetos", json=corpo | campos)
        assert resposta.status_code == 201, resposta.text
        return resposta.json()

    return criar


@pytest.fixture
def projeto(novo_projeto: Callable[..., dict]) -> dict:
    """Um projeto pronto, slug catalogo-livros."""
    return novo_projeto()


@pytest.fixture
def novo_card(api: TestClient, projeto: dict) -> Callable[..., dict]:
    """Fábrica de cards no projeto padrão."""

    def criar(titulo: str = "Tarefa", **campos) -> dict:
        resposta = api.post(
            f"/api/projetos/{projeto['slug']}/cards", json={"titulo": titulo} | campos
        )
        assert resposta.status_code == 201, resposta.text
        return resposta.json()

    return criar


@pytest.fixture
def desktop(tmp_path: Path):
    """Cliente autenticado de um Skyle desktop vazio."""
    ambiente = Ambiente(
        data_dir=tmp_path / "desktop",
        static_dir=tmp_path / "interface",
        intervalo_git=0,
        modo=MODO_DESKTOP,
    )
    with TestClient(criar_app(ambiente)) as cliente_http:
        cliente_http.headers["Authorization"] = f"Bearer {cliente_http.app.state.token}"
        yield cliente_http
