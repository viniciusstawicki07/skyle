# SPDX-License-Identifier: AGPL-3.0-or-later
"""Tela Revisar refeita (#138): motivos rápidos, Desfazer sem rastro e a leitura da fila.

Cobre os motivos rápidos que vão para o card junto com o texto e chegam ao agente no
`skyle_start`, o Desfazer que devolve os cards para "Em testes" sem motivo, sem contar
a reabertura e sem os eventos, e a fila com o marco, todos os commits e os anexos.
"""

# pylint: disable=redefined-outer-name  # padrão de fixtures do pytest

from collections.abc import Awaitable, Callable
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from mcp import Client
from mcp.types import Implementation
from sqlmodel import Session, select

from skyle.models import Anexo, CommitCard, Evento, agora

Chamar = Callable[..., Awaitable[tuple[str, bool]]]


@pytest.fixture
def anyio_backend() -> str:
    """Os testes assíncronos rodam no asyncio."""
    return "asyncio"


@pytest.fixture
def chamar(api: TestClient) -> Chamar:
    """Chama uma ferramenta do MCP como o Claude Code e devolve (texto, é_erro)."""

    async def chamar_ferramenta(ferramenta: str, **argumentos) -> tuple[str, bool]:
        async with Client(
            api.app.state.servidor_mcp,
            client_info=Implementation(name="claude-code", version="1.0"),
        ) as mcp:
            resultado = await mcp.call_tool(ferramenta, argumentos)
        return "".join(bloco.text for bloco in resultado.content), resultado.is_error

    return chamar_ferramenta


def _cards(api: TestClient, slug: str) -> dict[int, dict]:
    return {card["numero"]: card for card in api.get(f"/api/projetos/{slug}/cards").json()}


async def _em_testes(chamar: Chamar, slug: str, titulo: str) -> int:
    texto, erro = await chamar("skyle_start", projeto=slug, titulo=titulo)
    assert not erro, texto
    numero = int(texto.removeprefix("ok #"))
    texto, erro = await chamar(
        "skyle_done", projeto=slug, card=numero, resumo="Feito.", proximo="Testar."
    )
    assert not erro, texto
    return numero


def _eventos(api: TestClient, card_id: int) -> list[str]:
    with Session(api.app.state.engine) as sessao:
        return [e.tipo for e in sessao.exec(select(Evento).where(Evento.card_id == card_id))]


@pytest.mark.anyio
async def test_motivos_rapidos_e_texto_vao_para_o_card_e_para_o_agente(api, projeto, chamar):
    slug = projeto["slug"]
    numero = await _em_testes(chamar, slug, "Motivos")
    card_id = _cards(api, slug)[numero]["id"]

    vazio = api.post(f"/api/cards/{card_id}/reabrir", json={"motivos": [], "motivo": " "})
    assert vazio.status_code == 422
    estranho = api.post(f"/api/cards/{card_id}/reabrir", json={"motivos": ["outro"]})
    assert estranho.status_code == 422

    resposta = api.post(
        f"/api/cards/{card_id}/reabrir",
        json={"motivos": ["nao_funciona", "erro_console"], "motivo": "O botão some."},
    )
    assert resposta.status_code == 200, resposta.text
    assert resposta.json()["motivo_reabertura"] == (
        "motivos: Não funciona, Erro no console\nO botão some."
    )
    texto, erro = await chamar("skyle_start", projeto=slug, card=numero)
    assert not erro
    assert "reaberto pelo usuário: motivos: Não funciona, Erro no console\nO botão some." in texto


@pytest.mark.anyio
async def test_so_motivo_rapido_basta(api, projeto, chamar):
    slug = projeto["slug"]
    numero = await _em_testes(chamar, slug, "Só chip")
    card_id = _cards(api, slug)[numero]["id"]
    resposta = api.post(f"/api/cards/{card_id}/reabrir", json={"motivos": ["visual_quebrado"]})
    assert resposta.status_code == 200, resposta.text
    assert resposta.json()["motivo_reabertura"] == "motivos: Visual quebrado"


@pytest.mark.anyio
async def test_desfazer_volta_para_testes_sem_rastro(api, projeto, chamar):
    slug = projeto["slug"]
    concluido = await _em_testes(chamar, slug, "Concluir e desfazer")
    reaberto = await _em_testes(chamar, slug, "Reabrir e desfazer")
    antes = _cards(api, slug)
    id_c, id_r = antes[concluido]["id"], antes[reaberto]["id"]
    eventos_antes = {id_c: _eventos(api, id_c), id_r: _eventos(api, id_r)}

    assert api.patch(f"/api/cards/{id_c}", json={"coluna": "done"}).status_code == 200
    resposta = api.post(f"/api/cards/{id_r}/reabrir", json={"motivo": "Quebrou."})
    assert resposta.status_code == 200

    resposta = api.post(f"/api/projetos/{slug}/desfazer-revisao", json={"cards": [id_c, id_r]})
    assert resposta.status_code == 200, resposta.text
    assert sorted(resposta.json()["devolvidos"]) == sorted([concluido, reaberto])

    depois = _cards(api, slug)
    for numero in (concluido, reaberto):
        card = depois[numero]
        assert card["coluna"] == "testing"
        assert card["motivo_reabertura"] is None
        assert card["reaberto_vezes"] == 0
        assert card["concluido_em"] is None
        assert card["em_testes_em"] == antes[numero]["em_testes_em"]
    assert _eventos(api, id_c) == eventos_antes[id_c]
    assert _eventos(api, id_r) == eventos_antes[id_r]


@pytest.mark.anyio
async def test_desfazer_ignora_card_que_nao_saiu_pela_revisao(api, projeto, chamar):
    slug = projeto["slug"]
    numero = await _em_testes(chamar, slug, "Seguiu em testes")
    card_id = _cards(api, slug)[numero]["id"]
    resposta = api.post(f"/api/projetos/{slug}/desfazer-revisao", json={"cards": [card_id]})
    assert resposta.json() == {"devolvidos": []}

    # Concluído e depois mexido de novo: o Desfazer não vale mais.
    api.patch(f"/api/cards/{card_id}", json={"coluna": "done"})
    api.patch(f"/api/cards/{card_id}", json={"titulo": "Editado depois"})
    resposta = api.post(f"/api/projetos/{slug}/desfazer-revisao", json={"cards": [card_id]})
    assert resposta.json() == {"devolvidos": []}
    assert _cards(api, slug)[numero]["coluna"] == "done"


@pytest.mark.anyio
async def test_fila_traz_marco_commits_e_anexos(api, projeto, workspace, chamar):
    slug = projeto["slug"]
    marco = api.post(
        f"/api/projetos/{slug}/marcos", json={"nome": "Primeira versão", "versao_alvo": "1.0.0"}
    ).json()
    numero = await _em_testes(chamar, slug, "Com tudo")
    card_id = _cards(api, slug)[numero]["id"]
    api.patch(f"/api/cards/{card_id}", json={"marco_id": marco["id"]})
    with Session(api.app.state.engine) as sessao:
        for hash_curto, minutos in (("aaaa111", 10), ("bbbb222", 1)):
            sessao.add(CommitCard(
                projeto_id=projeto["id"], card_id=card_id, hash=hash_curto * 4,
                hash_curto=hash_curto, titulo=f"feat: {hash_curto} (#{numero})",
                autor="Pessoa", em=agora() - timedelta(minutes=minutos),
            ))
        sessao.add(Anexo(card_id=card_id, arquivo="x.png", mime="image/png"))
        sessao.commit()

    item = next(
        i for i in api.get(f"/api/workspaces/{workspace['id']}/aguardando").json()
        if i["card"]["numero"] == numero
    )
    assert item["marco_nome"] == "Primeira versão"
    assert [c["hash_curto"] for c in item["commits"]] == ["bbbb222", "aaaa111"]
    assert item["commit"]["hash_curto"] == "bbbb222"
    assert len(item["anexos"]) == 1 and item["anexos"][0]["mime"] == "image/png"
