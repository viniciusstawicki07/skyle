# SPDX-License-Identifier: AGPL-3.0-or-later
"""Fase 23: tela Revisar, "Como testar", sugestão de fechar marco, versões e selos.

Cobre o parâmetro `testar` do `skyle_done`, a reabertura com motivo lida no
`skyle_start`, o "Concluir os N", o commit ligado na fila, a sugestão "A tag
vX já existe" com o "Agora não" que vale até a próxima tag, as versões da semana
e as mudanças de selo ocultas na Atividade.
"""

# pylint: disable=redefined-outer-name  # padrão de fixtures do pytest

import json
from collections.abc import Awaitable, Callable
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from mcp import Client
from mcp.types import Implementation
from sqlmodel import Session, select

from skyle.models import Ator, CommitCard, Evento, SnapshotAtividade, agora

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


def _cards(api: TestClient, slug: str = "catalogo-livros") -> dict[int, dict]:
    return {card["numero"]: card for card in api.get(f"/api/projetos/{slug}/cards").json()}


async def _em_testes(chamar: Chamar, slug: str, titulo: str, **extra) -> int:
    texto, erro = await chamar("skyle_start", projeto=slug, titulo=titulo)
    assert not erro, texto
    numero = int(texto.removeprefix("ok #"))
    texto, erro = await chamar(
        "skyle_done", projeto=slug, card=numero, resumo="Feito.", proximo="Testar.", **extra
    )
    assert not erro, texto
    return numero


@pytest.mark.anyio
async def test_skyle_done_guarda_como_testar_e_skyle_card_devolve(api, projeto, chamar):
    slug = projeto["slug"]
    passos = ["Abra a tela Revisar.", "  Aperte   C no primeiro card. "]
    numero = await _em_testes(chamar, slug, "Com passos", testar=passos)

    card = _cards(api)[numero]
    assert card["testar"] == ["Abra a tela Revisar.", "Aperte C no primeiro card."]
    texto, erro = await chamar("skyle_card", projeto=slug, card=numero)
    assert not erro
    assert "como testar:\n1. Abra a tela Revisar.\n2. Aperte C no primeiro card." in texto

    # Uma entrega nova sem `testar` não herda os passos da anterior.
    await chamar("skyle_start", projeto=slug, card=numero)
    await chamar("skyle_done", projeto=slug, card=numero, resumo="De novo.", proximo="Ver.")
    assert _cards(api)[numero]["testar"] == []


@pytest.mark.anyio
async def test_testar_recusa_mais_de_cinco_passos_ou_vazios(api, projeto, chamar):
    slug = projeto["slug"]
    texto, _ = await chamar("skyle_start", projeto=slug, titulo="Muitos passos")
    numero = int(texto.removeprefix("ok #"))
    texto, erro = await chamar(
        "skyle_done", projeto=slug, card=numero, resumo="r", proximo="p",
        testar=[f"passo {n}" for n in range(6)],
    )
    assert erro and "no máximo 5" in texto
    texto, erro = await chamar(
        "skyle_done", projeto=slug, card=numero, resumo="r", proximo="p", testar=["ok", " "],
    )
    assert erro and "vazio" in texto
    assert _cards(api)[numero]["coluna"] == "doing"


@pytest.mark.anyio
async def test_reabrir_pede_motivo_e_o_agente_le_no_skyle_start(api, projeto, chamar):
    slug = projeto["slug"]
    numero = await _em_testes(chamar, slug, "Reabrir", testar=["Teste."])
    card = _cards(api)[numero]

    assert api.post(f"/api/cards/{card['id']}/reabrir", json={"motivo": "  "}).status_code == 422
    resposta = api.post(
        f"/api/cards/{card['id']}/reabrir", json={"motivo": "O atalho R não abre o campo."}
    )
    assert resposta.status_code == 200, resposta.text
    reaberto = resposta.json()
    assert reaberto["coluna"] == "todo"
    assert reaberto["reaberto_vezes"] == 1
    assert reaberto["motivo_reabertura"] == "O atalho R não abre o campo."

    with Session(api.app.state.engine) as sessao:
        evento = sessao.exec(select(Evento).where(Evento.tipo == "card_reaberto")).one()
    assert evento.ator == Ator.VOCE
    assert "O atalho R não abre o campo." in evento.texto

    texto, erro = await chamar("skyle_start", projeto=slug, card=numero)
    assert not erro
    assert "reaberto pelo usuário: O atalho R não abre o campo." in texto
    texto, _ = await chamar("skyle_card", projeto=slug, card=numero)
    assert "reaberto pelo usuário: O atalho R não abre o campo." in texto

    # Fora de "Em testes" não reabre pela Revisar; a próxima entrega limpa o motivo.
    assert api.post(f"/api/cards/{card['id']}/reabrir", json={"motivo": "x"}).status_code == 409
    await chamar("skyle_done", projeto=slug, card=numero, resumo="Corrigido.", proximo="Ver.")
    assert _cards(api)[numero]["motivo_reabertura"] is None


@pytest.mark.anyio
async def test_concluir_os_n_conclui_so_os_mostrados_que_seguem_em_testes(
    api, projeto, novo_projeto, chamar
):
    slug = projeto["slug"]
    primeiro = await _em_testes(chamar, slug, "Primeiro")
    segundo = await _em_testes(chamar, slug, "Segundo")
    terceiro = await _em_testes(chamar, slug, "Terceiro, chegou depois")
    cards = _cards(api)
    outro = novo_projeto("outro-projeto")
    alheio = await _em_testes(chamar, outro["slug"], "De outro projeto")
    id_alheio = _cards(api, outro["slug"])[alheio]["id"]

    resposta = api.post(
        f"/api/projetos/{slug}/concluir-em-testes",
        json={"cards": [cards[primeiro]["id"], cards[segundo]["id"], id_alheio]},
    )
    assert resposta.status_code == 200, resposta.text
    assert resposta.json() == {"concluidos": [primeiro, segundo]}
    depois = _cards(api)
    assert depois[primeiro]["coluna"] == depois[segundo]["coluna"] == "done"
    assert depois[terceiro]["coluna"] == "testing"
    assert _cards(api, outro["slug"])[alheio]["coluna"] == "testing"
    vazio = api.post(f"/api/projetos/{slug}/concluir-em-testes", json={"cards": []})
    assert vazio.status_code == 422


@pytest.mark.anyio
async def test_fila_traz_tipo_do_projeto_e_o_commit_mais_recente(
    api, projeto, workspace, chamar
):
    slug = projeto["slug"]
    numero = await _em_testes(chamar, slug, "Com commit")
    sem_commit = await _em_testes(chamar, slug, "Sem commit")
    card_id = _cards(api)[numero]["id"]
    with Session(api.app.state.engine) as sessao:
        for hash_curto, minutos in (("aaaa111", 10), ("bbbb222", 1)):
            sessao.add(CommitCard(
                projeto_id=projeto["id"], card_id=card_id, hash=hash_curto * 4,
                hash_curto=hash_curto, titulo=f"feat: {hash_curto} (#{numero})",
                autor="Pessoa", em=agora() - timedelta(minutes=minutos),
            ))
        sessao.commit()

    fila = api.get(f"/api/workspaces/{workspace['id']}/aguardando").json()
    por_numero = {item["card"]["numero"]: item for item in fila}
    assert por_numero[numero]["commit"] == {
        "hash_curto": "bbbb222", "titulo": f"feat: bbbb222 (#{numero})"
    }
    assert por_numero[sem_commit]["commit"] is None
    assert por_numero[numero]["projeto_tipo"] == projeto["tipo"]


def _gravar_tags(api: TestClient, projeto_id: int, tags: list[str]) -> None:
    with Session(api.app.state.engine) as sessao:
        snapshot = sessao.get(SnapshotAtividade, projeto_id) or SnapshotAtividade(
            projeto_id=projeto_id, estado="{}"
        )
        snapshot.estado = json.dumps({"tags": tags, "tags_observadas": True})
        sessao.add(snapshot)
        sessao.commit()


def test_sugestao_de_fechar_marco_vale_ate_a_proxima_tag(api, projeto, novo_card):
    slug = projeto["slug"]
    marco = api.post(
        f"/api/projetos/{slug}/marcos", json={"nome": "Primeira versão", "versao_alvo": "1.0.0"}
    ).json()
    novo_card("Em testes", marco_id=marco["id"])
    assert api.get(f"/api/projetos/{slug}/resumo").json()["sugestao_marco"] is None

    _gravar_tags(api, projeto["id"], ["v0.9.0", "v1.0.0"])
    sugestao = api.get(f"/api/projetos/{slug}/resumo").json()["sugestao_marco"]
    assert sugestao == {
        "marco_id": marco["id"], "marco_nome": "1.0.0 Primeira versão", "tag": "v1.0.0"
    }

    resposta = api.post(f"/api/marcos/{marco['id']}/dispensar-sugestao")
    assert resposta.status_code == 204
    assert api.get(f"/api/projetos/{slug}/resumo").json()["sugestao_marco"] is None

    _gravar_tags(api, projeto["id"], ["v0.9.0", "v1.0.0", "v1.0.1"])
    assert api.get(f"/api/projetos/{slug}/resumo").json()["sugestao_marco"]["tag"] == "v1.0.0"

    api.patch(f"/api/marcos/{marco['id']}", json={"concluido": True})
    assert api.get(f"/api/projetos/{slug}/resumo").json()["sugestao_marco"] is None


def test_sugestao_usa_versao_do_nome_e_tag_de_componente(api, projeto):
    slug = projeto["slug"]
    api.post(f"/api/projetos/{slug}/marcos", json={"nome": "1.3.0 Desktop"})
    _gravar_tags(api, projeto["id"], ["backend 1.3.0"])
    sugestao = api.get(f"/api/projetos/{slug}/resumo").json()["sugestao_marco"]
    assert sugestao["tag"] == "1.3.0"


def test_marco_conta_cards_em_testes(api, projeto, novo_card):
    slug = projeto["slug"]
    marco = api.post(f"/api/projetos/{slug}/marcos", json={"nome": "M"}).json()
    card = novo_card("Testando", marco_id=marco["id"])
    novo_card("A fazer", marco_id=marco["id"])
    api.patch(f"/api/cards/{card['id']}", json={"coluna": "testing"})
    lido = api.get(f"/api/projetos/{slug}/marcos").json()[0]
    assert (lido["cards_total"], lido["cards_em_testes"], lido["cards_concluidos"]) == (2, 1, 0)


def _evento(api: TestClient, projeto_id: int, tipo: str, texto: str, dias: int = 0) -> None:
    with Session(api.app.state.engine) as sessao:
        sessao.add(Evento(
            projeto_id=projeto_id, ator=Ator.SISTEMA, tipo=tipo, texto=texto,
            em=agora() - timedelta(days=dias),
        ))
        sessao.commit()


def test_versoes_recentes_sem_repetir_tag_e_secao(api, projeto, workspace):
    _evento(api, projeto["id"], "tag_criada", "Tag v1.3.0 criada")
    _evento(api, projeto["id"], "versao_publicada", "Versão 1.3.0 publicada no CHANGELOG")
    _evento(api, projeto["id"], "versao_publicada", "Versão backend 1.3.1 publicada no CHANGELOG")
    _evento(api, projeto["id"], "tag_criada", "Tag teste criada")
    _evento(api, projeto["id"], "tag_criada", "Tag v1.2.0 criada", dias=10)

    versoes = api.get(f"/api/workspaces/{workspace['id']}/versoes-recentes").json()
    assert [item["versao"] for item in versoes] == ["1.3.0", "1.3.1"]
    assert versoes[0]["projeto_nome"] == projeto["nome"]


def test_atividade_oculta_selos_menos_o_vermelho_e_conta_os_ocultos(api, projeto, workspace):
    _evento(api, projeto["id"], "selo_alterado", "Selo do CHANGELOG mudou de verde para amarelo: x")
    _evento(api, projeto["id"], "selo_alterado", "Selo do CHANGELOG mudou de amarelo para verde: y")
    vermelho = "Selo do CHANGELOG mudou de verde para vermelho: z"
    _evento(api, projeto["id"], "selo_alterado", vermelho)
    _evento(api, projeto["id"], "selo_alterado", "Selo do CHANGELOG mudou de verde para amarelo", 9)

    todos = api.get("/api/atividade", params={"workspace_id": workspace["id"]}).json()
    assert sum(e["tipo"] == "selo_alterado" for e in todos["eventos"]) == 3
    assert todos["selos_ocultos_semana"] is None

    sem_selos = api.get(
        "/api/atividade", params={"workspace_id": workspace["id"], "selos": "false", "limite": 1}
    ).json()
    assert sem_selos["selos_ocultos_semana"] == 2
    selos = [e for e in sem_selos["eventos"] if e["tipo"] == "selo_alterado"]
    assert [e["texto"] for e in selos] == ["Selo do CHANGELOG mudou de verde para vermelho: z"]
