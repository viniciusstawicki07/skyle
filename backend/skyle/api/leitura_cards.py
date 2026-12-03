# SPDX-License-Identifier: AGPL-3.0-or-later
"""Serialização em lote de cards com seus agentes participantes."""

from collections.abc import Iterable

from sqlmodel import Session

from skyle.api.esquemas import CardLeitura
from skyle.models import Card
from skyle.participantes import participantes_por_card


def cards_para_leitura(sessao: Session, cards: Iterable[Card]) -> list[CardLeitura]:
    """Converte cards em respostas da API, consultando participantes em lote."""
    lista = list(cards)
    participantes = participantes_por_card(sessao, lista)
    return [
        CardLeitura.model_validate(card).model_copy(
            update={"participantes": participantes.get(card.id, [])}
        )
        for card in lista
    ]


def card_para_leitura(sessao: Session, card: Card) -> CardLeitura:
    """Versão singular usada nas respostas de criação e edição."""
    return cards_para_leitura(sessao, [card])[0]
