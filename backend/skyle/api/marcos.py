# SPDX-License-Identifier: AGPL-3.0-or-later
"""Rotas de marcos (versão-alvo)."""

from __future__ import annotations

import json

from collections.abc import Iterable

from fastapi import APIRouter, status
from sqlalchemy import update
from sqlmodel import col, select

from skyle.api.dependencias import (
    ProjetoDep,
    SessaoDep,
    conflito,
    invalido,
    nao_encontrado,
    registrar_acao,
)
from skyle.api.esquemas import MarcoCriar, MarcoEditar, MarcoLeitura
from skyle.sugestao_marco import ultima_tag_do_projeto
from skyle.models import Card, Coluna, Componente, Marco, Projeto, agora
from skyle.regras import progresso
from skyle.servicos import ErroDeRegra, garantir_marco_atual

router = APIRouter(tags=["marcos"])


def _versoes_json(sessao, projeto_id: int, versoes: dict[int, str]) -> str:
    """Versões por componente, só de componentes do projeto e sem valores vazios."""
    validas = {}
    for componente_id, versao in versoes.items():
        componente = sessao.get(Componente, componente_id)
        if componente is None or componente.projeto_id != projeto_id:
            raise invalido(f"componente {componente_id} não existe neste projeto")
        if versao:
            validas[str(componente_id)] = versao
    return json.dumps(validas)


def marco_leitura(marco: Marco, cards: Iterable[Card]) -> MarcoLeitura:
    """Marco com a contagem dos cards ligados a ele."""
    do_marco = [c for c in cards if c.marco_id == marco.id]
    concluidos = sum(1 for c in do_marco if c.coluna == Coluna.DONE)
    return MarcoLeitura.model_validate(marco).model_copy(
        update={
            "cards_total": len(do_marco),
            "cards_concluidos": concluidos,
            "cards_em_testes": sum(1 for c in do_marco if c.coluna == Coluna.TESTING),
            "progresso": progresso(concluidos, len(do_marco)),
        }
    )


@router.get("/projetos/{slug}/marcos", response_model=list[MarcoLeitura])
def listar_marcos(projeto: ProjetoDep, sessao: SessaoDep):
    """Marcos na ordem, com progresso."""
    marcos = sessao.exec(
        select(Marco).where(Marco.projeto_id == projeto.id)
        .order_by(col(Marco.ordem), col(Marco.id))
    ).all()
    cards = sessao.exec(select(Card).where(Card.projeto_id == projeto.id)).all()
    return [marco_leitura(marco, cards) for marco in marcos]


@router.post(
    "/projetos/{slug}/marcos", response_model=MarcoLeitura, status_code=status.HTTP_201_CREATED
)
def criar_marco(projeto: ProjetoDep, dados: MarcoCriar, sessao: SessaoDep):
    """Cria um marco; sem ordem, entra no topo da lista e os demais descem uma posição."""
    # Resolve o legado antes de inserir no topo, para que um marco novo não
    # passe a ser o atual apenas por receber ordem zero.
    garantir_marco_atual(sessao, projeto)
    ordem = dados.ordem
    if ordem is None:
        ordem = 0
        sessao.execute(
            update(Marco)
            .where(col(Marco.projeto_id) == projeto.id)
            .values(ordem=col(Marco.ordem) + 1)
        )
    marco = Marco(
        projeto_id=projeto.id, nome=dados.nome, versao_alvo=dados.versao_alvo, ordem=ordem,
        versoes_componentes=_versoes_json(sessao, projeto.id, dados.versoes_componentes or {}),
    )
    sessao.add(marco)
    sessao.flush()
    try:
        garantir_marco_atual(sessao, projeto)
    except ErroDeRegra as erro:
        raise conflito(erro) from erro
    registrar_acao(sessao, "marco_criado", f"Marco {marco.nome} criado", projeto)
    sessao.commit()
    sessao.refresh(marco)
    return marco_leitura(marco, [])


@router.patch("/marcos/{marco_id}", response_model=MarcoLeitura)
def editar_marco(marco_id: int, dados: MarcoEditar, sessao: SessaoDep):
    """Edita, seleciona ou conclui um marco (`atual: true`, `concluido: true`)."""
    marco = sessao.get(Marco, marco_id)
    if marco is None:
        raise nao_encontrado(f"marco {marco_id} não existe")
    projeto = sessao.get(Projeto, marco.projeto_id)
    alteracoes = dados.alteracoes()
    concluido = alteracoes.pop("concluido", None)
    atual = alteracoes.pop("atual", None)
    vai_concluir = concluido is True
    if atual is True and vai_concluir:
        raise conflito("um marco concluído não pode ser definido como atual")
    if atual is False and marco.atual and not vai_concluir:
        raise conflito("selecione outro marco aberto para substituir o atual")
    if "versoes_componentes" in alteracoes:
        versoes = alteracoes.pop("versoes_componentes") or {}
        marco.versoes_componentes = _versoes_json(sessao, marco.projeto_id, versoes)
    for campo, valor in alteracoes.items():
        setattr(marco, campo, valor)
    texto = f"Marco {marco.nome} editado"
    if concluido is not None and concluido != (marco.concluido_em is not None):
        marco.concluido_em = agora() if concluido else None
        texto = f"Marco {marco.nome} {'concluído' if concluido else 'reaberto'}"
    if marco.concluido_em is not None:
        marco.atual = False
    sessao.add(marco)
    sessao.flush()
    try:
        if atual is True:
            garantir_marco_atual(sessao, projeto, marco.id)
            texto = f"Marco {marco.nome} definido como atual"
        else:
            garantir_marco_atual(sessao, projeto)
    except ErroDeRegra as erro:
        raise conflito(erro) from erro
    registrar_acao(sessao, "marco_editado", texto, projeto)
    sessao.commit()
    sessao.refresh(marco)
    cards = sessao.exec(select(Card).where(Card.marco_id == marco.id)).all()
    return marco_leitura(marco, cards)


@router.post("/marcos/{marco_id}/dispensar-sugestao", status_code=status.HTTP_204_NO_CONTENT)
def dispensar_sugestao(marco_id: int, sessao: SessaoDep) -> None:
    """"Agora não" na sugestão de fechar o marco: vale até aparecer outra tag."""
    marco = sessao.get(Marco, marco_id)
    if marco is None:
        raise nao_encontrado(f"marco {marco_id} não existe")
    projeto = sessao.get(Projeto, marco.projeto_id)
    marco.sugestao_dispensada = ultima_tag_do_projeto(sessao, projeto) or ""
    sessao.add(marco)
    sessao.commit()
