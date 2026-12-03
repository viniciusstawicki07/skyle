# SPDX-License-Identifier: AGPL-3.0-or-later
"""Rotas de bugs: card do tipo bug com severidade, passos, esperado e obtido."""

from __future__ import annotations

from fastapi import APIRouter, status
from sqlmodel import Session, col, select

from skyle.api.cards import criar_card_do_usuario
from skyle.api.dependencias import ProjetoDep, SessaoDep, nao_encontrado, registrar_acao
from skyle.api.leitura_cards import card_para_leitura, cards_para_leitura
from skyle.api.esquemas import (
    AnexoLeitura,
    BugCriar,
    BugEditar,
    BugLeitura,
    CardCriar,
    CardLeitura,
)
from skyle.models import Anexo, Bug, Card, Coluna, Projeto, TipoCard
from skyle.servicos import PESO_SEVERIDADE

router = APIRouter(tags=["bugs"])


def _leitura(
    sessao: Session, card: Card, bug: Bug, card_leitura: CardLeitura | None = None
) -> BugLeitura:
    anexos = sessao.exec(
        select(Anexo).where(Anexo.card_id == card.id).order_by(col(Anexo.id))
    ).all()
    return BugLeitura(
        card=card_leitura or card_para_leitura(sessao, card),
        severidade=bug.severidade,
        passos=bug.passos,
        esperado=bug.esperado,
        obtido=bug.obtido,
        causa=bug.causa,
        anexos=[AnexoLeitura.model_validate(a) for a in anexos],
    )


@router.get("/projetos/{slug}/bugs", response_model=list[BugLeitura])
def listar_bugs(projeto: ProjetoDep, sessao: SessaoDep, abertos: bool = False):
    """Bugs abertos primeiro, por severidade e número."""
    consulta = (
        select(Card, Bug)
        .join(Bug, col(Bug.card_id) == col(Card.id))
        .where(Card.projeto_id == projeto.id, Card.tipo == TipoCard.BUG)
    )
    if abertos:
        consulta = consulta.where(Card.coluna != Coluna.DONE)
    pares = sorted(
        sessao.exec(consulta).all(),
        key=lambda par: (
            par[0].coluna == Coluna.DONE,
            PESO_SEVERIDADE[par[1].severidade],
            par[0].numero,
        ),
    )
    cards = cards_para_leitura(sessao, [card for card, _ in pares])
    leituras = {leitura.id: leitura for leitura in cards}
    return [_leitura(sessao, card, bug, leituras[card.id]) for card, bug in pares]


@router.post(
    "/projetos/{slug}/bugs", response_model=BugLeitura, status_code=status.HTTP_201_CREATED
)
def criar_bug(projeto: ProjetoDep, dados: BugCriar, sessao: SessaoDep):
    """Cria o card do bug em "A fazer" com os detalhes."""
    card = criar_card_do_usuario(
        sessao,
        projeto,
        CardCriar(
            titulo=dados.titulo,
            tipo=TipoCard.BUG,
            descricao=dados.descricao,
            **(
                {"marco_id": dados.marco_id}
                if "marco_id" in dados.model_fields_set
                else {}
            ),
        ),
    )
    bug = sessao.get(Bug, card.id)
    bug.severidade = dados.severidade
    bug.passos = dados.passos
    bug.esperado = dados.esperado
    bug.obtido = dados.obtido
    sessao.commit()
    sessao.refresh(card)
    return _leitura(sessao, card, bug)


@router.patch("/bugs/{card_id}", response_model=BugLeitura)
def editar_bug(card_id: int, dados: BugEditar, sessao: SessaoDep):
    """Edita os detalhes do bug. Para mover, use PATCH /api/cards/{id}."""
    card = sessao.get(Card, card_id)
    bug = sessao.get(Bug, card_id)
    if card is None or bug is None or card.tipo != TipoCard.BUG:
        raise nao_encontrado(f"bug {card_id} não existe")
    alteracoes = dados.alteracoes()
    if "titulo" in alteracoes:
        card.titulo = alteracoes.pop("titulo")
        sessao.add(card)
    for campo, valor in alteracoes.items():
        setattr(bug, campo, valor)
    sessao.add(bug)
    projeto = sessao.get(Projeto, card.projeto_id)
    registrar_acao(sessao, "bug_editado", f"#{card.numero} editado", projeto, card)
    sessao.commit()
    sessao.refresh(card)
    return _leitura(sessao, card, bug)
