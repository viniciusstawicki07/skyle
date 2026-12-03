# SPDX-License-Identifier: AGPL-3.0-or-later
"""Estatísticas de uso (fase 12): aba do projeto, uso do card, visão geral e semana da home."""

# pylint: disable=redefined-outer-name  # padrão de fixtures do pytest

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from skyle.models import Ator, Card, Coluna, Evento, UsoMensagem, UsoTempo

AGORA = datetime.now(UTC).replace(microsecond=0)
PRECO_CLAUDE = {"entrada": 1, "saida": 10, "cache_lido": 0.1, "cache_criado": 2}


def gravar_uso(api: TestClient, **campos) -> None:
    """Uma mensagem de uso direto no banco (o coletor tem testes próprios)."""
    padrao = {
        "chave": uuid4().hex,
        "fonte": campos.get("agente", "claude"),
        "agente": "claude",
        "sessao_hash": "s",
        "modelo": "claude-teste",
        "em": AGORA - timedelta(hours=1),
        "entrada": 10,
        "saida": 100,
        "cache_lido": 1000,
        "cache_criado": 50,
        "raciocinio": 20,
    }
    with Session(api.app.state.engine) as sessao:
        sessao.add(UsoMensagem(**(padrao | campos)))
        sessao.commit()


def concluir(api: TestClient, card_id: int, agente: str, horas: float, reaberto: int = 0) -> None:
    """Marca o card como concluído pelo agente, `horas` depois de iniciado."""
    with Session(api.app.state.engine) as sessao:
        card = sessao.get(Card, card_id)
        card.agente_atual = Ator(agente)
        card.iniciado_em = AGORA - timedelta(hours=horas + 1)
        card.em_testes_em = AGORA - timedelta(hours=1)
        card.concluido_em = AGORA - timedelta(minutes=30)
        card.coluna = Coluna.DONE
        card.reaberto_vezes = reaberto
        sessao.add(card)
        sessao.commit()


@pytest.fixture
def projeto_com_uso(api: TestClient, projeto: dict, novo_card: Callable[..., dict]) -> dict:
    """Projeto com dois cards de Claude, um de Codex e uso sem card."""
    with Session(api.app.state.engine) as sessao:
        projeto_id = sessao.get(Card, novo_card("x")["id"]).projeto_id
    caro = novo_card("Card caro")
    barato = novo_card("Card barato", tipo="bug")
    do_codex = novo_card("Card do Codex")
    gravar_uso(api, projeto_id=projeto_id, card_id=caro["id"], entrada=1000, saida=5000)
    gravar_uso(api, projeto_id=projeto_id, card_id=caro["id"], agente="codex", modelo="gpt-teste")
    gravar_uso(api, projeto_id=projeto_id, card_id=barato["id"])
    gravar_uso(
        api, projeto_id=projeto_id, card_id=do_codex["id"], agente="codex", modelo="gpt-teste"
    )
    gravar_uso(api, projeto_id=projeto_id)
    gravar_uso(api, projeto_id=projeto_id, agente="ai-memory", modelo="mini", entrada=None,
               saida=None, cache_lido=None, cache_criado=None, raciocinio=None)
    concluir(api, caro["id"], "claude", horas=2)
    concluir(api, barato["id"], "claude", horas=4, reaberto=1)
    concluir(api, do_codex["id"], "codex", horas=3)
    api.put("/api/uso/precos/claude-teste", json=PRECO_CLAUDE)
    return {"slug": projeto["slug"], "id": projeto_id, "caro": caro, "barato": barato,
            "codex": do_codex}


def estatisticas(api: TestClient, slug: str, **params) -> dict:
    """GET da aba Estatísticas."""
    resposta = api.get(f"/api/projetos/{slug}/estatisticas", params=params)
    assert resposta.status_code == 200, resposta.text
    return resposta.json()


def test_resumo_por_tipo_sem_total_e_com_custo_so_dos_modelos_com_preco(
    api: TestClient, projeto_com_uso: dict
):
    dados = estatisticas(api, projeto_com_uso["slug"], dias=7)
    resumo = dados["resumo"]
    assert "total" not in resumo
    assert resumo["mensagens"] == 5  # o ai-memory fica separado
    assert resumo["entrada"] == 1000 + 10 * 4
    assert resumo["raciocinio"] == 20 * 5
    # gpt-teste não tem preço: os tokens dele ficam fora do custo.
    assert resumo["modelos_sem_preco"] == ["gpt-teste"]
    assert resumo["tokens_sem_preco"] == 2 * (10 + 100 + 1000 + 50)
    claude = (1000 + 10 * 2) * 1 + (5000 + 100 * 2) * 10 + 3000 * 0.1 + 150 * 2
    assert resumo["custo"] == pytest.approx(claude / 1_000_000)
    assert dados["taxa_cache"] == pytest.approx(5000 / (1040 + 5000 + 250))
    assert dados["sem_card"]["mensagens"] == 1
    assert dados["ai_memory"] == {
        "chamadas": 1,
        "chamadas_anterior": None,
        "modelos": ["mini"],
        "tokens_disponiveis": False,
    }


def test_sem_historico_nao_compara_e_com_historico_compara(api: TestClient, projeto_com_uso: dict):
    dados = estatisticas(api, projeto_com_uso["slug"], dias=7)
    assert dados["anterior"] is None
    assert dados["resumo_anterior"] is None
    gravar_uso(api, projeto_id=projeto_com_uso["id"], em=AGORA - timedelta(days=15), entrada=7)
    dados = estatisticas(api, projeto_com_uso["slug"], dias=7)
    assert dados["anterior"] is not None
    assert dados["resumo_anterior"]["mensagens"] == 0
    gravar_uso(api, projeto_id=projeto_com_uso["id"], em=AGORA - timedelta(days=10), entrada=5)
    dados = estatisticas(api, projeto_com_uso["slug"], dias=7)
    assert dados["resumo_anterior"]["entrada"] == 5
    # 14 dias pedem histórico desde 28 dias atrás: o registro mais antigo tem 15.
    assert estatisticas(api, projeto_com_uso["slug"], dias=14)["anterior"] is None


def test_serie_diaria_ate_14_dias_e_semanal_acima(api: TestClient, projeto_com_uso: dict):
    dados = estatisticas(api, projeto_com_uso["slug"], dias=7)
    assert dados["granularidade"] == "dia"
    assert len(dados["serie"]) == 7
    assert sum(p["mensagens"] for p in dados["serie"]) == 5
    assert dados["serie"][-1]["mensagens"] == 5
    dados = estatisticas(api, projeto_com_uso["slug"], dias=30)
    assert dados["granularidade"] == "semana"
    assert len(dados["serie"]) == 5  # 4 semanas e 2 dias
    assert dados["serie"][-1]["mensagens"] == 5


def test_periodo_personalizado_e_validacao(api: TestClient, projeto_com_uso: dict):
    slug = projeto_com_uso["slug"]
    desde = (AGORA - timedelta(days=3)).isoformat()
    ate = AGORA.isoformat()
    dados = estatisticas(api, slug, desde=desde, ate=ate)
    assert dados["periodo"]["dias"] == 3
    assert dados["resumo"]["mensagens"] == 5
    url = f"/api/projetos/{slug}/estatisticas"
    assert api.get(url, params={"desde": desde}).status_code == 422
    assert api.get(url, params={"desde": ate, "ate": desde}).status_code == 422
    longe = (AGORA - timedelta(days=400)).isoformat()
    assert api.get(url, params={"desde": longe, "ate": ate}).status_code == 422
    assert api.get("/api/projetos/nao-existe/estatisticas").status_code == 404


def test_cards_caros_e_mix_de_modelos(api: TestClient, projeto_com_uso: dict):
    dados = estatisticas(api, projeto_com_uso["slug"], dias=7)
    caros = dados["cards_caros"]
    assert [c["numero"] for c in caros] == [
        projeto_com_uso["caro"]["numero"],
        projeto_com_uso["barato"]["numero"],
        projeto_com_uso["codex"]["numero"],
    ]
    assert caros[0]["agentes"] == ["claude", "codex"]
    assert caros[0]["tokens"]["saida"] == 5100
    assert caros[2]["tokens"]["custo"] is None
    modelos = {(m["agente"], m["modelo"]): m for m in dados["modelos"]}
    assert set(modelos) == {("claude", "claude-teste"), ("codex", "gpt-teste")}
    assert modelos[("codex", "gpt-teste")]["tokens"]["modelos_sem_preco"] == ["gpt-teste"]


def test_benchmark_usa_medianas_por_card_concluido(api: TestClient, projeto_com_uso: dict):
    lados = {
        lado["agente"]: lado
        for lado in estatisticas(api, projeto_com_uso["slug"], dias=7)["benchmark"]["lados"]
    }
    claude, codex = lados["claude"], lados["codex"]
    assert claude["n"] == 2 and codex["n"] == 2
    # Card caro: 1000 de entrada (só a parte do Claude); card barato: 10.
    assert claude["mediana_entrada"] == pytest.approx((1000 + 10) / 2)
    assert claude["mediana_horas"] == pytest.approx(4)  # o card compartilhado não entra no relógio
    assert claude["taxa_reabertura"] == pytest.approx(0.5)
    assert claude["n_bugs"] == 1 and claude["bug_mediana_saida"] == 100
    assert claude["n_custo"] == 2
    assert codex["mediana_custo"] is None and codex["n_custo"] == 0
    assert codex["taxa_reabertura"] == 0


def test_card_compartilhado_separa_tokens_e_tempo_por_agente(
    api: TestClient, projeto_com_uso: dict, novo_card: Callable[..., dict]
):
    card = novo_card("Trabalho de Claude e Codex")
    gravar_uso(
        api, projeto_id=projeto_com_uso["id"], card_id=card["id"], entrada=50, saida=500
    )
    gravar_uso(
        api, projeto_id=projeto_com_uso["id"], card_id=card["id"], agente="codex",
        entrada=1000, saida=9000,
    )
    concluir(api, card["id"], "codex", horas=6)
    with Session(api.app.state.engine) as sessao:
        sessao.add(
            Evento(
                projeto_id=projeto_com_uso["id"], card_id=card["id"], ator=Ator.CLAUDE,
                tipo="skyle_start", texto="Claude iniciou o trabalho",
            )
        )
        for agente, segundos in (("claude", 600), ("codex", 120)):
            sessao.add(
                UsoTempo(
                    chave=uuid4().hex,
                    fonte=agente,
                    agente=agente,
                    sessao_hash=uuid4().hex,
                    inicio_em=AGORA - timedelta(hours=1),
                    fim_em=AGORA - timedelta(hours=1) + timedelta(seconds=segundos),
                    segundos=segundos,
                    parte="modelo",
                    projeto_id=projeto_com_uso["id"],
                    card_id=card["id"],
                )
            )
        sessao.commit()

    cards = api.get(f"/api/projetos/{projeto_com_uso['slug']}/cards").json()
    compartilhado = next(item for item in cards if item["id"] == card["id"])
    assert compartilhado["autor"] == "voce"
    assert compartilhado["agente_atual"] == "codex"
    assert compartilhado["participantes"] == ["claude", "codex"]

    dados = estatisticas(api, projeto_com_uso["slug"], dias=7)
    lados = {lado["agente"]: lado for lado in dados["benchmark"]["lados"]}
    assert lados["claude"]["n"] == 3
    assert lados["codex"]["n"] == 3
    assert lados["claude"]["mediana_entrada"] == 50
    assert lados["codex"]["mediana_entrada"] == 10
    assert lados["claude"]["mediana_horas"] == 4
    assert lados["codex"]["mediana_horas"] == 3
    assert lados["claude"]["mediana_minutos_ativos"] == 10
    assert lados["codex"]["mediana_minutos_ativos"] == 2

    tempo = {item["agente"]: item for item in dados["tempo"]["agentes"]}
    assert (tempo["claude"]["n"], tempo["claude"]["mediana_ativo"]) == (1, 600)
    assert (tempo["codex"]["n"], tempo["codex"]["mediana_ativo"]) == (1, 120)
    assert tempo["claude"]["por_minuto"]["entrada"] == 5
    assert tempo["codex"]["por_minuto"]["entrada"] == 500


def test_uso_do_card_por_tipo_e_por_agente(api: TestClient, projeto_com_uso: dict):
    resposta = api.get(f"/api/cards/{projeto_com_uso['caro']['id']}/uso")
    assert resposta.status_code == 200, resposta.text
    dados = resposta.json()
    assert set(dados["por_agente"]) == {"claude", "codex"}
    assert dados["total"]["saida"] == 5100
    assert dados["por_agente"]["codex"]["custo"] is None
    assert dados["total"]["tokens_sem_preco"] == 10 + 100 + 1000 + 50
    assert api.get("/api/cards/99999/uso").status_code == 404


def test_visao_geral_inclui_fora_dos_projetos(api: TestClient, projeto_com_uso: dict):
    gravar_uso(api, projeto_id=None, entrada=3)
    resposta = api.get("/api/uso/projetos", params={"dias": 7})
    assert resposta.status_code == 200, resposta.text
    dados = resposta.json()
    nomes = {linha["nome"]: linha for linha in dados["projetos"]}
    assert "fora dos projetos" in nomes and nomes["fora dos projetos"]["slug"] is None
    assert nomes["fora dos projetos"]["tokens"]["entrada"] == 3
    (do_projeto,) = [l for l in dados["projetos"] if l["slug"] == projeto_com_uso["slug"]]
    assert do_projeto["workspace"] == "Pessoal"
    assert do_projeto["ai_memory_chamadas"] == 1
    assert dados["total"]["entrada"] == 1040 + 3


def test_semana_do_workspace(api: TestClient, projeto_com_uso: dict, workspace: dict):
    gravar_uso(api, projeto_id=projeto_com_uso["id"], em=AGORA - timedelta(days=9), entrada=999)
    resposta = api.get(f"/api/workspaces/{workspace['id']}/uso-semana")
    assert resposta.status_code == 200, resposta.text
    dados = resposta.json()
    assert dados["total"]["entrada"] == 1040
    assert dados["projetos"] == [
        {"slug": projeto_com_uso["slug"], "tokens": dados["total"]},
    ]
    assert api.get("/api/workspaces/9999/uso-semana").status_code == 404


def test_estatisticas_exigem_token(cliente: TestClient):
    assert cliente.get("/api/projetos/x/estatisticas").status_code == 401
    assert cliente.get("/api/uso/projetos").status_code == 401
