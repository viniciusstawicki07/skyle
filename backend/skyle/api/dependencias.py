# SPDX-License-Identifier: AGPL-3.0-or-later
"""Dependências comuns das rotas: sessão do banco e busca de registros."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from sqlmodel import Session, select

from skyle.models import Ator, Card, Projeto
from skyle.servicos import ErroDeRegra, registrar_evento


def obter_sessao(request: Request) -> Iterator[Session]:
    """Uma sessão por requisição."""
    with Session(request.app.state.engine) as sessao:
        yield sessao


SessaoDep = Annotated[Session, Depends(obter_sessao)]


def registrar_acao(
    sessao: Session,
    tipo: str,
    texto: str,
    projeto: Projeto | None = None,
    card: Card | None = None,
) -> None:
    """Evento de uma escrita pela API: o ator é sempre você."""
    registrar_evento(sessao, Ator.VOCE, tipo, texto, projeto=projeto, card=card)


def nao_encontrado(texto: str) -> HTTPException:
    """Erro 404 com mensagem em uma linha."""
    return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=texto)


def conflito(erro: ErroDeRegra | str) -> HTTPException:
    """Erro 409: a ação viola uma regra de negócio."""
    return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(erro))


def invalido(texto: str) -> HTTPException:
    """Erro 422 para referências inválidas no corpo da requisição."""
    return HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=texto)


def obter_projeto(slug: str, sessao: SessaoDep) -> Projeto:
    """Projeto pelo slug da URL."""
    projeto = sessao.exec(select(Projeto).where(Projeto.slug == slug)).first()
    if projeto is None:
        raise nao_encontrado(f"projeto {slug} não existe")
    return projeto


ProjetoDep = Annotated[Projeto, Depends(obter_projeto)]


def obter_card(card_id: int, sessao: SessaoDep) -> Card:
    """Card pelo id da URL."""
    card = sessao.get(Card, card_id)
    if card is None:
        raise nao_encontrado(f"card {card_id} não existe")
    return card


CardDep = Annotated[Card, Depends(obter_card)]
