# SPDX-License-Identifier: AGPL-3.0-or-later
"""Token obrigatório em /api; /health aberto."""

import pytest
from fastapi.testclient import TestClient

ROTAS = [
    ("get", "/api/workspaces"),
    ("post", "/api/workspaces"),
    ("patch", "/api/workspaces/1"),
    ("delete", "/api/workspaces/1"),
    ("get", "/api/projetos"),
    ("post", "/api/projetos"),
    ("get", "/api/projetos/x"),
    ("patch", "/api/projetos/x"),
    ("delete", "/api/projetos/x"),
    ("get", "/api/projetos/x/resumo"),
    ("get", "/api/projetos/x/cards"),
    ("post", "/api/projetos/x/cards"),
    ("patch", "/api/cards/1"),
    ("get", "/api/projetos/x/bugs"),
    ("post", "/api/projetos/x/bugs"),
    ("patch", "/api/bugs/1"),
    ("post", "/api/cards/1/anexos"),
    ("get", "/api/anexos/1"),
    ("get", "/api/projetos/x/eventos"),
    ("get", "/api/workspaces/1/eventos"),
    ("get", "/api/workspaces/1/presencas"),
    ("post", "/api/presenca/claude"),
    ("get", "/api/projetos/x/marcos"),
    ("post", "/api/projetos/x/marcos"),
    ("patch", "/api/marcos/1"),
]


@pytest.mark.parametrize(("metodo", "rota"), ROTAS)
def test_rotas_da_api_exigem_token(cliente: TestClient, metodo: str, rota: str) -> None:
    resposta = cliente.request(metodo, rota)

    assert resposta.status_code == 401
    assert resposta.json() == {"detail": "token ausente ou inválido"}
    assert resposta.headers["WWW-Authenticate"] == "Bearer"


@pytest.mark.parametrize(
    "cabecalho", ["Bearer errado", "Basic dXN1YXJpbzpzZW5oYQ==", "Bearer ", "token"]
)
def test_token_errado_ou_mal_formado_e_recusado(cliente: TestClient, cabecalho: str) -> None:
    resposta = cliente.get("/api/workspaces", headers={"Authorization": cabecalho})

    assert resposta.status_code == 401


def test_token_certo_libera_a_api(cliente: TestClient) -> None:
    token = cliente.app.state.token

    resposta = cliente.get("/api/workspaces", headers={"Authorization": f"Bearer {token}"})

    assert resposta.status_code == 200


def test_health_continua_aberto(cliente: TestClient) -> None:
    assert cliente.get("/health").status_code == 200
