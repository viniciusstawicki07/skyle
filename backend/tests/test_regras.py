# SPDX-License-Identifier: AGPL-3.0-or-later
"""Regras derivadas da ilha."""

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest

from skyle.models import Coluna, TipoCard
from skyle.regras import (
    Atividade,
    aguardando_voce,
    atividade,
    estado_ilha,
    estagio,
    farol_bug,
    marco_atual,
    progresso,
)

AGORA = datetime(2026, 10, 9, 12, 0, tzinfo=UTC)


def _card(tipo=TipoCard.TAREFA, coluna=Coluna.TODO, marco_id=None):
    return SimpleNamespace(tipo=tipo, coluna=coluna, marco_id=marco_id)


def _marco(id_, ordem=0, concluido=False):
    return SimpleNamespace(id=id_, ordem=ordem, concluido_em=AGORA if concluido else None)


@pytest.mark.parametrize(
    ("passado", "esperado"),
    [
        (timedelta(0), Atividade.ATIVO),
        (timedelta(days=7) - timedelta(seconds=1), Atividade.ATIVO),
        (timedelta(days=7), Atividade.POUCO_MOVIMENTO),
        (timedelta(days=30), Atividade.POUCO_MOVIMENTO),
        (timedelta(days=30, seconds=1), Atividade.PARADO),
        (timedelta(days=400), Atividade.PARADO),
    ],
)
def test_atividade_pelos_limites_de_7_e_30_dias(passado, esperado) -> None:
    assert atividade(AGORA - passado, AGORA) == esperado


@pytest.mark.parametrize(
    ("fracao", "esperado"),
    [
        (None, 1),
        (0.0, 1),
        (0.2499, 1),
        (0.25, 2),
        (0.5, 2),
        (0.70, 2),
        (0.7001, 3),
        (1.0, 3),
    ],
)
def test_estagio_pelos_limites_de_25_e_70_por_cento(fracao, esperado) -> None:
    assert estagio(fracao) == esperado


def test_progresso_sem_cards_e_zero() -> None:
    assert progresso(0, 0) == 0.0
    assert progresso(3, 4) == 0.75


def test_farol_acende_so_com_bug_fora_de_concluido() -> None:
    assert not farol_bug([])
    assert not farol_bug([_card(TipoCard.TAREFA, Coluna.DOING)])
    assert not farol_bug([_card(TipoCard.BUG, Coluna.DONE)])
    assert farol_bug([_card(TipoCard.BUG, Coluna.TESTING)])


def test_aguardando_voce_com_card_em_testes() -> None:
    assert not aguardando_voce([_card(coluna=Coluna.DOING), _card(coluna=Coluna.DONE)])
    assert aguardando_voce([_card(coluna=Coluna.TESTING)])


def test_marco_atual_prioriza_marcado_e_tem_fallback_pela_ordem() -> None:
    marcos = [_marco(1, ordem=0, concluido=True), _marco(3, ordem=2), _marco(2, ordem=1)]

    assert marco_atual(marcos).id == 2
    assert marco_atual([_marco(1, concluido=True)]) is None

    for marco in marcos:
        marco.atual = marco.id == 3
    assert marco_atual(marcos).id == 3


def test_estado_ilha_usa_so_os_cards_do_marco_atual() -> None:
    marcos = [_marco(1)]
    cards = [
        _card(coluna=Coluna.DONE, marco_id=1),
        _card(coluna=Coluna.DONE, marco_id=1),
        _card(coluna=Coluna.DOING, marco_id=1),
        _card(coluna=Coluna.DONE, marco_id=None),
        _card(TipoCard.BUG, Coluna.TODO),
    ]

    ilha = estado_ilha(AGORA - timedelta(days=10), marcos, cards, AGORA)

    assert ilha.progresso == pytest.approx(2 / 3)
    assert ilha.estagio == 2
    assert ilha.atividade == Atividade.POUCO_MOVIMENTO
    assert ilha.farol_bug
    assert not ilha.aguardando_voce
    assert ilha.marco_atual_id == 1


def test_estado_ilha_usa_marco_atual_marcado_em_vez_da_ordem() -> None:
    primeiro = _marco(1, ordem=0)
    segundo = _marco(2, ordem=1)
    segundo.atual = True

    ilha = estado_ilha(
        AGORA,
        [primeiro, segundo],
        [_card(coluna=Coluna.DONE, marco_id=2), _card(marco_id=2)],
        AGORA,
    )

    assert ilha.marco_atual_id == 2
    assert ilha.progresso == pytest.approx(0.5)


def test_estado_ilha_sem_marco_fica_no_estagio_1() -> None:
    ilha = estado_ilha(AGORA, [], [_card(coluna=Coluna.DONE)], AGORA)

    assert ilha.progresso is None
    assert ilha.estagio == 1
    assert ilha.marco_atual_id is None
