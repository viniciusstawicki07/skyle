# SPDX-License-Identifier: AGPL-3.0-or-later
"""Rota de saúde."""

from fastapi.testclient import TestClient

from skyle import __version__


def test_health_responde_ok(cliente: TestClient) -> None:
    resposta = cliente.get("/health")

    assert resposta.status_code == 200
    assert resposta.json() == {"status": "ok", "versao": __version__, "modo": "servidor"}
