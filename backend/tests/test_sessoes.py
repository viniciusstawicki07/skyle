# SPDX-License-Identifier: AGPL-3.0-or-later
"""Resumo por sessão, passos de ferramenta dos hooks e página de sessão (dados sintéticos)."""

from datetime import timedelta

from fastapi.testclient import TestClient
from sqlmodel import Session, select

from skyle.models import UsoFerramenta, UsoMensagem, UsoSessao, agora
from skyle.sessoes import agregar_sessoes, eh_compactacao
from skyle.uso import hash_curto

SESSAO = "sessao-sintetica-1"
BASE = agora().replace(microsecond=0) - timedelta(hours=1)


def _mensagem(sessao: Session, sessao_id: str, segundos: int, contexto: int, saida: int, **campos):
    """Chamada sintética: o contexto vai quase todo no cache lido, como no uso real."""
    em = BASE + timedelta(seconds=segundos)
    agente = campos.pop("agente", "claude")
    sessao.add(
        UsoMensagem(
            chave=hash_curto(f"{sessao_id}:{segundos}"),
            fonte=agente,
            agente=agente,
            sessao_hash=hash_curto(sessao_id),
            modelo="modelo-teste",
            em=em,
            entrada=10,
            cache_lido=contexto - 110,
            cache_criado=100,
            saida=saida,
            raciocinio=0,
            **campos,
        )
    )


def test_compactacao_so_quando_o_contexto_cai_de_repente() -> None:
    assert eh_compactacao(100_000, 40_000)
    assert eh_compactacao(60_000, 30_000)
    assert not eh_compactacao(100_000, 60_000)
    assert not eh_compactacao(50_000, 10_000)
    assert not eh_compactacao(None, 10)


def test_agrega_sessao_com_compactacao_saida_baixa_e_cards(
    api: TestClient, projeto: dict, novo_card
) -> None:
    card = novo_card("Card da sessão")
    contextos = [50_000, 80_000, 120_000, 30_000, 40_000, 45_000]
    saidas = [500, 20, 10, 5, 400, 300]
    with Session(api.app.state.engine) as sessao:
        for indice, (tamanho, saida) in enumerate(zip(contextos, saidas, strict=True)):
            _mensagem(
                sessao,
                SESSAO,
                indice * 60,
                tamanho,
                saida,
                projeto_id=projeto["id"],
                card_id=card["id"] if indice >= 2 else None,
            )
        # ai-memory não tem tokens e não entra no resumo.
        sessao.add(
            UsoMensagem(
                chave=hash_curto("ai-memory:1"),
                fonte="ai-memory",
                agente="ai-memory",
                sessao_hash=hash_curto(SESSAO),
                em=agora(),
            )
        )
        sessao.commit()
        assert agregar_sessoes(sessao, saida_baixa=30) == 1
        resumo = sessao.get(UsoSessao, hash_curto(SESSAO))

    assert (resumo.chamadas, resumo.agente, resumo.projeto_id) == (6, "claude", projeto["id"])
    assert resumo.contexto_medio == round(sum(contextos) / 6)
    assert resumo.contexto_maximo == 120_000
    assert resumo.saida_total == sum(saidas)
    assert resumo.compactacoes == 1
    assert resumo.maior_trecho_sem_compactacao == 3
    assert resumo.maior_sequencia_saida_baixa == 3
    assert (resumo.card_id, resumo.cards) == (card["id"], 1)
    assert (resumo.fim_em - resumo.inicio_em) == timedelta(minutes=5)
    assert resumo.minutos_ativos == 5


def test_tempo_ativo_ignora_pausas_de_mais_de_30_minutos(api: TestClient) -> None:
    with Session(api.app.state.engine) as sessao:
        for segundos in (0, 600, 1_200, 3 * 86_400, 3 * 86_400 + 900):
            _mensagem(sessao, "retomada", segundos - 4 * 86_400, 1_000, 10)
        sessao.commit()
        agregar_sessoes(sessao, saida_baixa=30)
        resumo = sessao.get(UsoSessao, hash_curto("retomada"))
    assert resumo.minutos_ativos == 35
    assert (resumo.fim_em - resumo.inicio_em) > timedelta(days=3)


def test_recalculo_incremental_so_toca_sessoes_recentes(api: TestClient) -> None:
    with Session(api.app.state.engine) as sessao:
        _mensagem(sessao, "antiga", -10 * 86_400, 1_000, 10)
        _mensagem(sessao, "recente", 0, 1_000, 10)
        sessao.commit()
        assert agregar_sessoes(sessao, saida_baixa=30) == 2  # primeira vez: todas
        _mensagem(sessao, "recente", 60, 2_000, 10)
        sessao.commit()
        assert agregar_sessoes(sessao, saida_baixa=30) == 1
        assert sessao.get(UsoSessao, hash_curto("recente")).chamadas == 2


def test_posttooluse_grava_so_ferramenta_e_nome_do_arquivo(
    api: TestClient, novo_projeto
) -> None:
    alvo = novo_projeto("app", pasta_host=r"C:\Dev\App")
    payload = {
        "session_id": SESSAO,
        "cwd": r"C:\Dev\App\src",
        "hook_event_name": "PostToolUse",
        "tool_name": "Edit",
        "tool_input": {"file_path": r"C:\Dev\App\src\segredo.py", "old_string": "SEGREDO"},
    }
    for evento in ("PreToolUse", "PostToolUse", "Stop"):
        resposta = api.post("/api/presenca/claude", json=payload | {"hook_event_name": evento})
        assert resposta.status_code == 204
    api.post("/api/presenca/claude", json=payload | {"tool_name": "comando com espaço"})

    with Session(api.app.state.engine) as sessao:
        passos = sessao.exec(select(UsoFerramenta)).all()
    assert len(passos) == 1
    passo = passos[0]
    assert (passo.ferramenta, passo.arquivo, passo.agente) == ("Edit", "segredo.py", "claude")
    assert passo.sessao_hash == hash_curto(SESSAO)
    assert passo.projeto_id == alvo["id"]
    assert "SEGREDO" not in str(passo.model_dump())


def test_pagina_da_sessao_traz_linha_do_tempo_sem_conteudo(
    api: TestClient, projeto: dict, novo_card
) -> None:
    card = novo_card("Ligado")
    with Session(api.app.state.engine) as sessao:
        for indice, tamanho in enumerate((90_000, 100_000, 20_000)):
            _mensagem(
                sessao, SESSAO, indice * 60, tamanho, 50,
                projeto_id=projeto["id"], card_id=card["id"],
            )
        sessao.add(
            UsoFerramenta(
                agente="claude", sessao_hash=hash_curto(SESSAO), em=agora(), ferramenta="Read",
                arquivo="app.py",
            )
        )
        sessao.commit()
        agregar_sessoes(sessao, saida_baixa=30)

    resposta = api.get(f"/api/sessoes/{hash_curto(SESSAO)}")
    assert resposta.status_code == 200, resposta.text
    dados = resposta.json()
    assert dados["projeto_slug"] == projeto["slug"]
    assert [c["contexto"] for c in dados["linha"]] == [90_000, 100_000, 20_000]
    assert [c["compactacao"] for c in dados["linha"]] == [False, False, True]
    assert dados["cards"] == [
        {"id": card["id"], "numero": card["numero"], "titulo": "Ligado", "chamadas": 3}
    ]
    assert dados["ferramentas"][0]["ferramenta"] == "Read"
    assert dados["duracao_min"] == 2.0
    assert api.get(f"/api/sessoes/{'0' * 64}").status_code == 404
    assert api.get("/api/sessoes/nao-e-hash").status_code == 422
