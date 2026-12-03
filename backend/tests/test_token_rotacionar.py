# SPDX-License-Identifier: AGPL-3.0-or-later
"""Troca do token pela interface: o anterior para de valer na hora.

Roda só no banco temporário dos testes; o token real nunca é tocado.
Nenhuma asserção imprime o valor de um token.
"""

from fastapi.testclient import TestClient
from sqlmodel import Session, select
from test_mcp_http import INICIALIZAR

from skyle.app import criar_app
from skyle.config import Ambiente
from skyle.models import Config, Evento
from skyle.seguranca import CHAVE_TOKEN

# O SDK do MCP recusa (421) o Host "testserver"; em produção chega 127.0.0.1.
CABECALHOS_MCP = {"Accept": "application/json, text/event-stream", "Host": "127.0.0.1:8420"}


def _rotacionar(api: TestClient) -> tuple[str, str]:
    antigo = api.app.state.token
    resposta = api.post("/api/token/rotacionar")
    assert resposta.status_code == 200
    assert resposta.headers["Cache-Control"] == "no-store"
    novo = resposta.json()["token"]
    return antigo, novo


def _bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_rotacionar_gera_token_novo_e_grava_no_banco(api: TestClient) -> None:
    antigo, novo = _rotacionar(api)

    assert len(novo) >= 40
    assert (novo == antigo) is False
    with Session(api.app.state.engine) as sessao:
        assert (sessao.get(Config, CHAVE_TOKEN).valor == novo) is True
    assert (api.app.state.token == novo) is True


def test_token_antigo_e_recusado_na_api_logo_apos_a_troca(api: TestClient) -> None:
    antigo, novo = _rotacionar(api)

    assert api.get("/api/workspaces", headers=_bearer(antigo)).status_code == 401
    assert api.get("/api/workspaces", headers=_bearer(novo)).status_code == 200


def test_token_antigo_e_recusado_nos_hooks(api: TestClient) -> None:
    antigo, novo = _rotacionar(api)

    assert api.post("/api/presenca/claude", json={}, headers=_bearer(antigo)).status_code == 401
    assert api.post("/api/presenca/claude", json={}, headers=_bearer(novo)).status_code == 204


def test_token_antigo_e_recusado_no_mcp(api: TestClient) -> None:
    antigo, novo = _rotacionar(api)

    recusado = api.post(
        "/mcp", json=INICIALIZAR, headers=CABECALHOS_MCP | _bearer(antigo)
    )
    aceito = api.post("/mcp", json=INICIALIZAR, headers=CABECALHOS_MCP | _bearer(novo))

    assert recusado.status_code == 401
    assert aceito.status_code == 200


def test_troca_exige_o_token_atual(cliente: TestClient) -> None:
    assert cliente.post("/api/token/rotacionar").status_code == 401
    assert cliente.post(
        "/api/token/rotacionar", headers=_bearer("qualquer-coisa")
    ).status_code == 401


def test_evento_registra_a_troca_sem_o_valor(api: TestClient) -> None:
    antigo, novo = _rotacionar(api)

    with Session(api.app.state.engine) as sessao:
        eventos = sessao.exec(select(Evento).where(Evento.tipo == "token_trocado")).all()
        textos = [evento.texto for evento in eventos]
        atores = [evento.ator for evento in eventos]

    assert textos == ["Token de acesso trocado"]
    assert atores == ["voce"]
    vazou = any(antigo in texto or novo in texto for texto in textos)
    assert vazou is False


def test_token_trocado_vale_depois_de_reiniciar(ambiente: Ambiente) -> None:
    with TestClient(criar_app(ambiente)) as primeiro:
        primeiro.headers.update(_bearer(primeiro.app.state.token))
        _, novo = _rotacionar(primeiro)

    with TestClient(criar_app(ambiente)) as reiniciado:
        assert (reiniciado.app.state.token == novo) is True
        assert reiniciado.get("/api/workspaces", headers=_bearer(novo)).status_code == 200
