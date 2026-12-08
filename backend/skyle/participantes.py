# SPDX-License-Identifier: AGPL-3.0-or-later
"""Participantes de um card a partir do histórico que já é persistido."""

from collections.abc import Iterable

from sqlmodel import Session, col, select

from skyle.models import Ator, Card, Evento, UsoMensagem, UsoTempo

AGENTES = (Ator.CLAUDE, Ator.CODEX, Ator.ANTIGRAVITY)
EVENTOS_DE_TRABALHO = ("skyle_start", "next_bug", "skyle_done", "skyle_passo")


def participantes_por_card(sessao: Session, cards: Iterable[Card]) -> dict[int, list[Ator]]:
    """Lista os agentes que trabalharam em cada card, sem contar quem só o criou.

    Eventos de trabalho e registros de uso são evidências históricas. `agente_atual`
    também é evidência persistida e cobre cards antigos sem eventos completos. Sets
    deduplicam chamadas repetidas e alternância entre as fontes.
    """
    lista = list(cards)
    ids = {card.id for card in lista if card.id is not None}
    por_card: dict[int, set[Ator]] = {card_id: set() for card_id in ids}
    if not ids:
        return {}

    eventos = sessao.exec(
        select(Evento.card_id, Evento.ator).where(
            col(Evento.card_id).in_(ids),
            col(Evento.tipo).in_(EVENTOS_DE_TRABALHO),
            col(Evento.ator).in_(AGENTES),
        ).distinct()
    )
    for card_id, ator in eventos:
        por_card[card_id].add(Ator(ator))

    for modelo in (UsoMensagem, UsoTempo):
        # O agente é filtrado aqui, não no SQL: com `agente IN (...)` o SQLite escolhia o
        # índice por agente e lia o uso inteiro (77 ms com 200 mil trechos); pelo card, 1 ms.
        registros = sessao.exec(
            select(modelo.card_id, modelo.agente).where(col(modelo.card_id).in_(ids)).distinct()
        )
        for card_id, agente in registros:
            if agente in AGENTES:
                por_card[card_id].add(Ator(agente))

    for card in lista:
        if card.id is not None and card.agente_atual in AGENTES:
            por_card[card.id].add(Ator(card.agente_atual))

    return {
        card_id: [agente for agente in AGENTES if agente in agentes]
        for card_id, agentes in por_card.items()
    }
