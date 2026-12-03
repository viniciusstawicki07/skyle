# SPDX-License-Identifier: AGPL-3.0-or-later
"""Toda escrita pela API gera um evento com ator "voce"."""

from fastapi.testclient import TestClient
from sqlmodel import Session, select

from apoio_imagens import PNG

from skyle.models import Evento


def _eventos(api: TestClient) -> set[tuple]:
    with Session(api.app.state.engine) as sessao:
        return {(e.id, e.tipo, e.texto, e.ator) for e in sessao.exec(select(Evento))}


def test_cada_escrita_gera_um_evento_do_usuario(api: TestClient) -> None:
    escritas = [
        ("post", "/api/workspaces", {"json": {"nome": "Pessoal", "cor": "#2BB7A8"}}),
        ("patch", "/api/workspaces/1", {"json": {"cor": "#86CF6E"}}),
        ("post", "/api/workspaces", {"json": {"nome": "Vazio", "cor": "#2BB7A8"}}),
        ("delete", "/api/workspaces/2", {}),
        ("post", "/api/projetos", {"json": {"workspace_id": 1, "slug": "a", "nome": "A"}}),
        ("patch", "/api/projetos/a", {"json": {"nome": "A2"}}),
        ("post", "/api/projetos/a/marcos", {"json": {"nome": "v1"}}),
        ("patch", "/api/marcos/1", {"json": {"versao_alvo": "1.0.0"}}),
        ("post", "/api/projetos/a/cards", {"json": {"titulo": "Card"}}),
        ("post", "/api/projetos/a/cards", {"json": {"titulo": "Outro"}}),
        ("patch", "/api/cards/2", {"json": {"posicao": 0}}),
        ("patch", "/api/cards/1", {"json": {"coluna": "doing"}}),
        ("patch", "/api/cards/1", {"json": {"titulo": "Card 2"}}),
        ("post", "/api/projetos/a/bugs", {"json": {"titulo": "Bug"}}),
        ("patch", "/api/bugs/3", {"json": {"severidade": "alta"}}),
        ("post", "/api/cards/3/anexos", {"files": {"arquivo": ("p.png", PNG, "image/png")}}),
        ("delete", "/api/projetos/a", {}),
    ]

    for metodo, rota, argumentos in escritas:
        antes = _eventos(api)
        resposta = api.request(metodo, rota, **argumentos)
        assert resposta.status_code < 300, (rota, resposta.text)
        novos = _eventos(api) - antes
        assert novos, f"{metodo} {rota} não gerou evento"
        assert {ator for *_, ator in novos} == {"voce"}


def test_eventos_do_projeto_do_mais_recente_e_atualizam_atividade(
    api: TestClient, projeto: dict, novo_card
) -> None:
    slug = projeto["slug"]
    card = novo_card("Exportar PDF")
    api.patch(f"/api/cards/{card['id']}", json={"coluna": "testing"})

    eventos = api.get(f"/api/projetos/{slug}/eventos").json()

    assert [e["tipo"] for e in eventos] == ["card_movido", "card_criado", "projeto_criado"]
    assert eventos[0]["texto"] == "#1 movido para Em testes"
    assert eventos[0]["card_id"] == card["id"]
    assert eventos[0]["ator"] == "voce"
    assert api.get(f"/api/projetos/{slug}").json()["ultima_atividade_em"] == eventos[0]["em"]
    assert len(api.get(f"/api/projetos/{slug}/eventos", params={"limite": 1}).json()) == 1
    assert api.get(f"/api/projetos/{slug}/eventos", params={"limite": 0}).status_code == 422
