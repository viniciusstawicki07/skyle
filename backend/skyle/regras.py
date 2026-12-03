# SPDX-License-Identifier: AGPL-3.0-or-later
"""Regras derivadas da ilha (seção 3 do HANDOFF): calculadas, nunca gravadas.

Funções puras sobre valores simples, para testar sem banco.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum
from typing import Protocol

from skyle.models import Coluna, TipoCard

LIMITE_ATIVO = timedelta(days=7)
LIMITE_POUCO_MOVIMENTO = timedelta(days=30)
LIMITE_ESTAGIO_2 = 0.25
LIMITE_ESTAGIO_3 = 0.70


class Atividade(StrEnum):
    """Estado da ilha pela última atividade."""

    ATIVO = "ativo"  # cores vivas e cachoeira
    POUCO_MOVIMENTO = "pouco_movimento"  # cores mais secas
    PARADO = "parado"  # acinzentada e coberta de nuvens


class _CardResumo(Protocol):
    tipo: TipoCard
    coluna: Coluna
    marco_id: int | None


class _MarcoResumo(Protocol):
    id: int | None
    ordem: int
    concluido_em: datetime | None


def atividade(ultima: datetime, agora: datetime) -> Atividade:
    """Menos de 7 dias: ativo; até 30 dias: pouco movimento; mais: parado."""
    passado = agora - ultima
    if passado < LIMITE_ATIVO:
        return Atividade.ATIVO
    if passado <= LIMITE_POUCO_MOVIMENTO:
        return Atividade.POUCO_MOVIMENTO
    return Atividade.PARADO


def progresso(concluidos: int, total: int) -> float:
    """Fração de cards concluídos; marco sem cards tem progresso 0."""
    return concluidos / total if total else 0.0


def estagio(fracao: float | None) -> int:
    """Andaime (1) abaixo de 25%, prédio (2) até 70%, cidade (3) acima.

    Sem marco atual (`None`), a ilha fica no estágio 1.
    """
    if fracao is None or fracao < LIMITE_ESTAGIO_2:
        return 1
    if fracao <= LIMITE_ESTAGIO_3:
        return 2
    return 3


def farol_bug(cards: Iterable[_CardResumo]) -> bool:
    """Farol vermelho: existe card do tipo bug fora de "Concluído"."""
    return any(c.tipo == TipoCard.BUG and c.coluna != Coluna.DONE for c in cards)


def aguardando_voce(cards: Iterable[_CardResumo]) -> bool:
    """Selo "aguardando você": existe card em "Em testes"."""
    return any(c.coluna == Coluna.TESTING for c in cards)


def marco_atual[M: _MarcoResumo](marcos: Iterable[M]) -> M | None:
    """Marco aberto marcado como atual, com fallback legado pela ordem."""
    abertos = [m for m in marcos if m.concluido_em is None]
    marcados = [m for m in abertos if getattr(m, "atual", False)]
    if marcados:
        return min(marcados, key=lambda m: (m.ordem, m.id or 0))
    return min(abertos, key=lambda m: (m.ordem, m.id or 0), default=None)


@dataclass(frozen=True)
class EstadoIlha:
    """Tudo o que a ilha precisa para se desenhar."""

    atividade: Atividade
    estagio: int
    progresso: float | None
    farol_bug: bool
    aguardando_voce: bool
    marco_atual_id: int | None


def estado_ilha(
    ultima_atividade: datetime,
    marcos: Sequence[_MarcoResumo],
    cards: Sequence[_CardResumo],
    agora: datetime,
) -> EstadoIlha:
    """Junta as regras acima para um projeto."""
    marco = marco_atual(marcos)
    fracao = None
    if marco is not None:
        do_marco = [c for c in cards if c.marco_id == marco.id]
        concluidos = sum(1 for c in do_marco if c.coluna == Coluna.DONE)
        fracao = progresso(concluidos, len(do_marco))
    return EstadoIlha(
        atividade=atividade(ultima_atividade, agora),
        estagio=estagio(fracao),
        progresso=fracao,
        farol_bug=farol_bug(cards),
        aguardando_voce=aguardando_voce(cards),
        marco_atual_id=marco.id if marco else None,
    )
