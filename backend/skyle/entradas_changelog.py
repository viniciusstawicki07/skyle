# SPDX-License-Identifier: AGPL-3.0-or-later
"""Entradas de um CHANGELOG prontas para achar a entrada de um card (verificação, #4).

Um card tem entrada quando o arquivo o cita (`(#24)`, ou `(SK-24)` com prefixo; os cards
anteriores ao prefixo valem também como `#24`) ou repete a linha do `skyle_done`.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime

from skyle.changelog import ItemChangelog, ler_changelog
from skyle.models import Card


# `(#24)`, `(#12, SK-24)`, `(SK-24 SK-25)`: a lista de citações no fim da linha.
_CITACAO = r"(?:#|[A-Za-z][A-Za-z0-9]{0,9}-)\d+"
_CARDS_NO_FIM = re.compile(rf"\s*\({_CITACAO}(?:\s*[,\s]\s*{_CITACAO})*\)\s*$")


def _normalizar(texto: str) -> str:
    texto = re.sub(r"^\s*[-*+]\s+", "", texto)
    texto = _CARDS_NO_FIM.sub("", texto)
    return " ".join(texto.split()).casefold()


@dataclass(frozen=True)
class Entradas:
    """Entradas de um CHANGELOG, prontas para procurar a linha de um card.

    Com o prefixo dos cards ligado (`SK-24`), os cards criados antes de `desde` valem também
    como `#24`: as entradas antigas foram escritas assim.
    """

    textos: frozenset[str]
    cards: frozenset[int]
    antigos: frozenset[int] = frozenset()
    desde: datetime | None = None
    # Número do card → a primeira entrada que o cita, como está no arquivo.
    linhas: dict[int, str] = field(default_factory=dict, compare=False, hash=False)
    linhas_antigas: dict[int, str] = field(default_factory=dict, compare=False, hash=False)

    @classmethod
    def de(
        cls, texto: str | None, prefixo: str | None = None, desde: datetime | None = None
    ) -> Entradas:
        """Entradas de todas as versões do texto (vazio se não houver texto)."""
        itens: list[ItemChangelog] = [
            item
            for versao in ler_changelog(texto or "", prefixo=prefixo)
            for grupo in versao.grupos
            for item in grupo.itens
        ]
        linhas: dict[int, str] = {}
        antigas: dict[int, str] = {}
        for item in itens:
            for numero in item.cards:
                linhas.setdefault(numero, item.linha)
            for numero in item.cards_sem_prefixo:
                antigas.setdefault(numero, item.linha)
        return cls(
            textos=frozenset(_normalizar(item.texto) for item in itens),
            cards=frozenset(linhas),
            antigos=frozenset(antigas),
            desde=desde,
            linhas=linhas,
            linhas_antigas=antigas,
        )

    def _antigo(self, card: Card) -> bool:
        return self.desde is not None and card.criado_em < self.desde

    def citacao(self, card: Card) -> str | None:
        """A entrada que cita o card (`(#N)`, `(SK-N)` ou, num card antigo, `#N`)."""
        if card.numero in self.cards:
            return self.linhas.get(card.numero)
        if self._antigo(card) and card.numero in self.antigos:
            return self.linhas_antigas.get(card.numero)
        return None

    def tem_linha(self, card: Card) -> bool:
        """A linha guardada no card (a do `skyle_done`) está no arquivo."""
        if not card.changelog_linha:
            return False
        linha = _normalizar(card.changelog_linha)
        return bool(linha) and any(linha == t or linha in t for t in self.textos)

    def tem(self, card: Card) -> bool:
        """A entrada do card está aqui: cita `(#N)` (ou `(SK-N)`) ou repete a linha do
        `skyle_done`."""
        return self.citacao(card) is not None or self.tem_linha(card)




@dataclass(frozen=True)
class EntradasDoProjeto:
    """Como ler as entradas de um CHANGELOG deste projeto (prefixo e cards antigos)."""

    prefixo: str | None = None
    desde: datetime | None = None

    @classmethod
    def do(cls, projeto) -> EntradasDoProjeto:
        """Do projeto (ou da visão de um componente)."""
        prefixo = getattr(projeto, "prefixo_cards", None)
        return cls(prefixo, getattr(projeto, "prefixo_cards_desde", None) if prefixo else None)

    def de(self, texto: str | None) -> Entradas:
        """Entradas do texto."""
        return Entradas.de(texto, self.prefixo, self.desde)




def atualizar_linhas(cards: Iterable[Card], entradas: Entradas) -> list[Card]:
    """Cards cuja linha guardada não está mais no arquivo, mas com uma entrada que os cita:
    a linha guardada passa a ser essa entrada. Devolve os cards alterados."""
    alterados = []
    for card in cards:
        if not card.changelog_linha or entradas.tem_linha(card):
            continue
        citacao = entradas.citacao(card)
        if citacao and citacao != card.changelog_linha:
            card.changelog_linha = citacao
            alterados.append(card)
    return alterados
