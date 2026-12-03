# SPDX-License-Identifier: AGPL-3.0-or-later
"""Insights do tempo das tarefas (fase 15) com trechos sintéticos: cada regra dispara e não."""

# pylint: disable=redefined-outer-name  # padrão de fixtures do pytest

from collections.abc import Callable
from datetime import timedelta
from itertools import count

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from skyle.insights import Achado, calcular, recalcular
from skyle.models import Card, Coluna, TipoCard, UsoTempo, agora
from skyle.uso import hash_curto

AGORA = agora().replace(microsecond=0)
_SEQUENCIA = count()
RESPOSTA = ("usuario", 2, {"motivo": "resposta"})


@pytest.fixture
def banco(api: TestClient) -> Session:
    """Sessão do banco do app de teste."""
    with Session(api.app.state.engine) as sessao:
        yield sessao


def trecho(  # pylint: disable=too-many-arguments
    sessao: Session,
    card_id: int,
    projeto_id: int,
    parte: str,
    minutos: float,
    *,
    horas_atras: float = 2,
    agente: str = "claude",
    **campos,
) -> None:
    """Um trecho sintético de `minutos` que termina `horas_atras` horas antes de agora."""
    fim = AGORA - timedelta(hours=horas_atras) - timedelta(seconds=next(_SEQUENCIA))
    sessao.add(
        UsoTempo(
            chave=hash_curto(f"tempo:{next(_SEQUENCIA)}"),
            fonte=agente,
            agente=agente,
            sessao_hash=hash_curto(f"sessao-{card_id}"),
            inicio_em=fim - timedelta(minutes=minutos),
            fim_em=fim,
            segundos=minutos * 60,
            parte=parte,
            projeto_id=projeto_id,
            card_id=card_id,
            **campos,
        )
    )


def rodar(sessao: Session, tipo: str) -> list[Achado]:
    """Roda as regras e devolve só os achados do tipo."""
    sessao.commit()
    return [achado for achado in calcular(sessao, AGORA) if achado.tipo == tipo]


@pytest.fixture
def card_com(banco: Session, projeto: dict, novo_card) -> Callable[..., int]:
    """Cria um card com trechos (parte, minutos) e coluna/agente/tipo dados."""

    def criar(
        partes: list[tuple[str, float]] | list[tuple[str, float, dict]],
        coluna: Coluna = Coluna.DONE,
        agente: str = "claude",
        tipo: TipoCard = TipoCard.FEATURE,
        horas_atras: float = 2,
    ) -> int:
        banco.commit()
        card_id = novo_card(f"Card {next(_SEQUENCIA)}", tipo=str(tipo))["id"]
        registro = banco.get(Card, card_id)
        registro.coluna, registro.agente_atual = coluna, agente
        banco.add(registro)
        for item in partes:
            parte, minutos, *extra = item
            trecho(
                banco, card_id, projeto["id"], parte, minutos, horas_atras=horas_atras,
                agente=agente, **(extra[0] if extra else {}),
            )
        banco.commit()
        return card_id

    return criar


def test_card_lento_compara_com_a_mediana_dos_terminados(banco: Session, card_com) -> None:
    for _ in range(5):
        card_com([("modelo", 10)])
    lento = card_com([("modelo", 40), ("pausa", 600)], coluna=Coluna.DOING)
    muito = card_com([("modelo", 70)], coluna=Coluna.DOING)
    # Fora da janela de 7 dias: não avisa.
    card_com([("modelo", 80)], coluna=Coluna.DOING, horas_atras=24 * 10)

    achados = {achado.card_id: achado for achado in rodar(banco, "card_lento")}

    assert set(achados) == {lento, muito}
    assert achados[lento].severidade == "atencao"
    assert achados[lento].valor == "4,0× a mediana de tempo ativo"
    assert achados[muito].severidade == "alerta"


def test_card_lento_exige_o_minimo_de_cards_terminados(banco: Session, card_com) -> None:
    for _ in range(4):
        card_com([("modelo", 10)])
    card_com([("modelo", 90)], coluna=Coluna.DOING)
    assert not rodar(banco, "card_lento")


def test_raciocinio_dominante_aponta_modelo_e_esforco(banco: Session, card_com) -> None:
    modelo = {"modelo": "modelo-grande", "esforco": "xhigh"}
    pensando = card_com([("modelo", 14, modelo), ("ferramenta", 4), RESPOSTA])
    card_com([("modelo", 10), ("ferramenta", 10)])
    card_com([("modelo", 8)])  # tempo ativo abaixo do mínimo de 10 min

    achados = rodar(banco, "raciocinio_dominante")

    assert [achado.card_id for achado in achados] == [pensando]
    assert achados[0].valor == "70% do tempo ativo"
    assert "modelo-grande, esforço xhigh" in achados[0].explicacao


def test_espera_por_aprovacao_conta_so_a_aprovacao(banco: Session, card_com) -> None:
    aprovacao = {"motivo": "aprovacao"}
    esperou = card_com(
        [("modelo", 10), ("usuario", 4, aprovacao), ("usuario", 6, {"motivo": "resposta"})]
    )
    card_com([("modelo", 10), ("usuario", 10, {"motivo": "resposta"})])

    achados = rodar(banco, "espera_aprovacao")

    assert [achado.card_id for achado in achados] == [esperou]
    assert achados[0].valor == "20% do tempo ativo"
    assert "aprovações automáticas" in achados[0].acao


def test_ferramenta_lenta_soma_por_executavel(banco: Session, card_com) -> None:
    pytest_ = {"ferramenta": "Bash", "executavel": "pytest"}
    lento = card_com(
        [("modelo", 10), ("ferramenta", 4, pytest_), ("ferramenta", 4, pytest_),
         ("ferramenta", 2, {"ferramenta": "Read"})]
    )
    card_com(
        [("modelo", 15), ("ferramenta", 3, pytest_), ("ferramenta", 2, {"ferramenta": "Edit"})]
    )

    achados = rodar(banco, "ferramenta_lenta")

    assert [achado.card_id for achado in achados] == [lento]
    assert achados[0].titulo.startswith("pytest lento")
    assert "rodou 2 vezes" in achados[0].explicacao


def test_comparacao_entre_agentes_no_mesmo_tipo(banco: Session, card_com) -> None:
    for _ in range(3):
        card_com([("modelo", 10)], agente="claude", tipo=TipoCard.BUG)
        card_com([("modelo", 25)], agente="codex", tipo=TipoCard.BUG)
        card_com([("modelo", 10)], agente="claude")
        card_com([("modelo", 12)], agente="codex")

    achados = rodar(banco, "comparacao")

    assert len(achados) == 1
    assert achados[0].agente == "codex"
    assert achados[0].titulo == "Codex mais lento em bug"
    assert achados[0].valor == "2,5× a mediana do Claude Code"
    assert achados[0].severidade == "info"


def test_comparacao_usa_tempo_de_cada_agente_em_card_compartilhado(
    banco: Session, card_com, projeto: dict
) -> None:
    card_com([("modelo", 10)], agente="claude", tipo=TipoCard.BUG)
    card_com([("modelo", 50)], agente="claude", tipo=TipoCard.BUG)
    card_com([("modelo", 25)], agente="codex", tipo=TipoCard.BUG)
    card_com([("modelo", 25)], agente="codex", tipo=TipoCard.BUG)
    compartilhado = card_com([("modelo", 90)], agente="claude", tipo=TipoCard.BUG)
    registro = banco.get(Card, compartilhado)
    registro.agente_atual = "codex"
    trecho(
        banco, compartilhado, projeto["id"], "modelo", 5, agente="codex", horas_atras=2
    )

    achados = rodar(banco, "comparacao")

    assert len(achados) == 1
    assert achados[0].titulo == "Claude Code mais lento em bug"
    assert achados[0].valor == "2,0× a mediana do Codex"
    assert "(3 cards)" in achados[0].explicacao


def test_comparacao_exige_n_minimo_de_cada_lado(banco: Session, card_com) -> None:
    for _ in range(3):
        card_com([("modelo", 10)], agente="claude")
    for _ in range(2):
        card_com([("modelo", 50)], agente="codex")
    assert not rodar(banco, "comparacao")


def test_insights_de_tempo_aparecem_na_api(api: TestClient, banco: Session, card_com) -> None:
    card_com([("modelo", 14), ("ferramenta", 4), RESPOSTA])
    recalcular(banco)
    lista = api.get("/api/insights").json()
    assert any(item["tipo"] == "raciocinio_dominante" for item in lista)
    limiares = {item["chave"] for item in api.get("/api/insights/limiares").json()}
    assert {"card_lento_multiplo", "raciocinio_pct", "espera_aprovacao_pct"} <= limiares
