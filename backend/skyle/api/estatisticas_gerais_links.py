# SPDX-License-Identifier: AGPL-3.0-or-later
"""Criação e cache de links para drilldown das estatísticas gerais."""

from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from urllib.parse import quote

from skyle.api.esquemas_estatisticas_gerais import (
    LinkCard,
    LinkProjeto,
    LinkSessao,
    LinksDrilldown,
)
from skyle.models import Card, Projeto


@dataclass
class _CacheLinks:
    incluir_links: bool = True
    projetos: dict[tuple[int, str, str], LinkProjeto] = field(default_factory=dict)
    cards: dict[tuple[int, int, str, str], LinkCard] = field(default_factory=dict)
    sessoes: dict[tuple[str, str, str | None], LinkSessao] = field(default_factory=dict)


_CACHE_LINKS: ContextVar[_CacheLinks | None] = ContextVar(
    "estatisticas_gerais_cache_links", default=None
)


@contextmanager
def _cachear_links(incluir_links: bool = True):
    """Compartilha DTOs e controla a criação de destinos durante uma resposta."""
    token = _CACHE_LINKS.set(_CacheLinks(incluir_links=incluir_links))
    try:
        yield
    finally:
        _CACHE_LINKS.reset(token)


def _refs_projeto(projeto: Projeto) -> LinkProjeto:
    cache = _CACHE_LINKS.get()
    chave = (projeto.id, projeto.slug, projeto.nome)
    if cache is not None and chave in cache.projetos:
        return cache.projetos[chave]
    base = f"/projetos/{quote(projeto.slug, safe='')}"
    resultado = LinkProjeto(
        id=projeto.id,
        slug=projeto.slug,
        nome=projeto.nome,
        projeto=base,
        aba_estatisticas=f"{base}/estatisticas",
    )
    if cache is not None:
        cache.projetos[chave] = resultado
    return resultado


def _links_cards(
    projetos: list[Projeto], cards: dict[int, Card], permitidos: set[int]
) -> list[LinkCard]:
    projetos_por_id = {item.id: item for item in projetos}
    cache = _CACHE_LINKS.get()
    refs_cards = []
    for card_id in permitidos:
        card = cards.get(card_id)
        projeto = projetos_por_id.get(card.projeto_id) if card else None
        if card is None or projeto is None:
            continue
        chave = (card.id, card.numero, card.titulo, projeto.slug)
        link = cache.cards.get(chave) if cache is not None else None
        if link is None:
            link = LinkCard(
                id=card.id,
                numero=card.numero,
                titulo=card.titulo,
                url=(
                    f"/projetos/{quote(projeto.slug, safe='')}"
                    f"/kanban?card_id={card.id}"
                ),
            )
            if cache is not None:
                cache.cards[chave] = link
        refs_cards.append(link)
    refs_cards.sort(key=lambda item: (cards[item.id].projeto_id, item.numero))
    return refs_cards


def _links_sessoes(
    projetos: list[Projeto], sessoes: list[dict], incluir_sem_projeto: bool
) -> list[LinkSessao]:
    scope_ids = {projeto.id for projeto in projetos}
    cache = _CACHE_LINKS.get()
    refs_sessoes = []
    for item in sessoes:
        if not (
            item["projeto_id"] in scope_ids
            or (incluir_sem_projeto and item["projeto_id"] is None)
        ):
            continue
        chave_sessao = (item["hash"], item["agente"], item["modelo"])
        link = cache.sessoes.get(chave_sessao) if cache is not None else None
        if link is None:
            link = LinkSessao(
                hash=item["hash"],
                agente=item["agente"],
                modelo=item["modelo"],
                url=f"/sessoes/{item['hash']}",
            )
            if cache is not None:
                cache.sessoes[chave_sessao] = link
        refs_sessoes.append(link)
    return refs_sessoes


def _links(
    projetos: list[Projeto],
    cards: dict[int, Card],
    sessoes: list[dict],
    card_ids: set[int] | None = None,
    incluir_sem_projeto: bool = False,
) -> LinksDrilldown:
    cache = _CACHE_LINKS.get()
    if cache is not None and not cache.incluir_links:
        return LinksDrilldown()
    refs_cards = _links_cards(
        projetos, cards, card_ids if card_ids is not None else set(cards)
    )
    refs_sessoes = _links_sessoes(projetos, sessoes, incluir_sem_projeto)
    refs = [_refs_projeto(projeto) for projeto in projetos]
    if len(refs) == 1:
        unico = refs[0]
        return LinksDrilldown(
            projeto_id=unico.id,
            projeto_slug=unico.slug,
            projeto=unico.projeto,
            aba_estatisticas=unico.aba_estatisticas,
            projetos=refs,
            cards=refs_cards,
            sessoes=refs_sessoes,
        )
    return LinksDrilldown(projetos=refs, cards=refs_cards, sessoes=refs_sessoes)
