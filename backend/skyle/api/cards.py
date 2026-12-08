# SPDX-License-Identifier: AGPL-3.0-or-later
"""Rotas de cards do kanban.

Toda ação aqui é do usuário (`Ator.VOCE`), por isso a API pode mover um
card para "Concluído". A regra que impede agentes de concluir fica em
`skyle.servicos.exigir_ator_para_coluna`.

"""

from __future__ import annotations

from fastapi import APIRouter, Request, Response, status
from sqlmodel import Session, col, select

from skyle.api.anexos import finalizar_exclusao
from skyle.api.dependencias import (
    CardDep,
    ProjetoDep,
    SessaoDep,
    conflito,
    invalido,
    registrar_acao,
)
from skyle.api.esquemas import (
    CardCriar,
    CardEditar,
    CardLeitura,
    ConcluirEmTestes,
    ConclusaoEmLote,
    DesfazerRevisao,
    DesfeitosEmLote,
    ReabrirCard,
)
from skyle.api.leitura_cards import card_para_leitura, cards_para_leitura
from skyle.models import (
    Anexo,
    Ator,
    Bug,
    Card,
    Coluna,
    Componente,
    Marco,
    Projeto,
    TipoCard,
)
from skyle.servicos import (
    ErroDeRegra,
    concluir_em_testes,
    criar_card,
    desfazer_revisao,
    marco_atual_id,
    mover_card,
    reabrir_card,
    substituir_passos,
    validar_passos,
)

router = APIRouter(tags=["cards"])

_ORDEM_COLUNAS = {coluna: indice for indice, coluna in enumerate(Coluna)}


def exigir_marco_do_projeto(sessao: Session, projeto: Projeto, marco_id: int | None) -> None:
    """O marco precisa existir e ser do mesmo projeto do card."""
    if marco_id is None:
        return
    marco = sessao.get(Marco, marco_id)
    if marco is None or marco.projeto_id != projeto.id:
        raise invalido(f"marco {marco_id} não existe neste projeto")


def exigir_componente_do_projeto(
    sessao: Session, projeto: Projeto, componente_id: int | None
) -> None:
    """O componente precisa existir e ser do mesmo projeto do card."""
    if componente_id is None:
        return
    componente = sessao.get(Componente, componente_id)
    if componente is None or componente.projeto_id != projeto.id:
        raise invalido(f"componente {componente_id} não existe neste projeto")


def criar_card_do_usuario(
    sessao: Session,
    projeto: Projeto,
    dados: CardCriar,
) -> Card:
    """Cria o card como ação do usuário, traduzindo regras em erro 409/422."""
    marco_id = (
        dados.marco_id
        if "marco_id" in dados.model_fields_set
        else marco_atual_id(sessao, projeto)
    )
    exigir_marco_do_projeto(sessao, projeto, marco_id)
    exigir_componente_do_projeto(sessao, projeto, dados.componente_id)
    try:
        card = criar_card(
            sessao,
            projeto,
            dados.titulo,
            dados.tipo,
            Ator.VOCE,
            descricao=dados.descricao,
            marco_id=marco_id,
            coluna=dados.coluna,
        )
    except ErroDeRegra as erro:
        raise conflito(erro) from erro
    card.componente_id = dados.componente_id
    if dados.passos:
        substituir_passos(sessao, card, _passos_validos(dados.passos))
    return card


def _passos_validos(passos: list[str]) -> list[str]:
    try:
        return validar_passos(passos)
    except ErroDeRegra as erro:
        raise invalido(str(erro)) from erro


def _manter_concluidos(sessao: Session, card: Card, passos: list[str]) -> None:
    """Troca a checklist mantendo marcado o passo cujo texto não mudou."""
    feitos = {passo.texto for passo in card.passos if passo.concluido}
    substituir_passos(sessao, card, passos)
    for passo in card.passos:
        passo.concluido = passo.texto in feitos


@router.get("/projetos/{slug}/cards", response_model=list[CardLeitura])
def listar_cards(
    projeto: ProjetoDep,
    sessao: SessaoDep,
    coluna: Coluna | None = None,
    tipo: TipoCard | None = None,
):
    """Cards por coluna e posição."""
    consulta = select(Card).where(Card.projeto_id == projeto.id)
    if coluna is not None:
        consulta = consulta.where(Card.coluna == coluna)
    if tipo is not None:
        consulta = consulta.where(Card.tipo == tipo)
    cards = sessao.exec(consulta.order_by(col(Card.posicao), col(Card.numero))).all()
    ordenados = sorted(cards, key=lambda c: _ORDEM_COLUNAS[c.coluna])
    return cards_para_leitura(sessao, ordenados)


@router.post(
    "/projetos/{slug}/cards", response_model=CardLeitura, status_code=status.HTTP_201_CREATED
)
def criar_card_rota(projeto: ProjetoDep, dados: CardCriar, sessao: SessaoDep):
    """Cria um card no fim da coluna (padrão: "A fazer")."""
    card = criar_card_do_usuario(sessao, projeto, dados)
    sessao.commit()
    sessao.refresh(card)
    return card_para_leitura(sessao, card)


@router.patch("/cards/{card_id}", response_model=CardLeitura)
def editar_card(card: CardDep, dados: CardEditar, sessao: SessaoDep):
    """Edita campos e/ou move o card (coluna e posição)."""
    projeto = sessao.get(Projeto, card.projeto_id)
    alteracoes = dados.alteracoes()
    coluna = alteracoes.pop("coluna", None)
    posicao = alteracoes.pop("posicao", None)
    passos = alteracoes.pop("passos", None)
    if passos is not None:
        _manter_concluidos(sessao, card, _passos_validos(passos))
        sessao.flush()
        if not alteracoes:
            registrar_acao(sessao, "card_editado", f"#{card.numero} editado", projeto, card)
    if "marco_id" in alteracoes:
        exigir_marco_do_projeto(sessao, projeto, alteracoes["marco_id"])
    if "componente_id" in alteracoes:
        exigir_componente_do_projeto(sessao, projeto, alteracoes["componente_id"])

    if alteracoes.get("changelog_dispensado") is False:
        alteracoes["changelog_dispensa_motivo"] = None
    elif "changelog_dispensa_motivo" in alteracoes:
        alteracoes["changelog_dispensa_motivo"] = alteracoes["changelog_dispensa_motivo"] or None
    for campo, valor in alteracoes.items():
        setattr(card, campo, valor)
    if card.tipo == TipoCard.BUG and sessao.get(Bug, card.id) is None:
        sessao.add(Bug(card_id=card.id))
    if alteracoes:
        registrar_acao(sessao, "card_editado", f"#{card.numero} editado", projeto, card)

    if coluna is not None or posicao is not None:
        destino = coluna or card.coluna
        mudou_coluna = destino != card.coluna
        posicao_antes = card.posicao
        try:
            mover_card(sessao, projeto, card, destino, Ator.VOCE, posicao=posicao)
        except ErroDeRegra as erro:
            raise conflito(erro) from erro
        if not mudou_coluna and not alteracoes and card.posicao != posicao_antes:
            registrar_acao(
                sessao, "card_reordenado", f"#{card.numero} reordenado", projeto, card
            )

    sessao.add(card)
    sessao.commit()
    sessao.refresh(card)
    return card_para_leitura(sessao, card)


@router.delete("/cards/{card_id}", status_code=status.HTTP_204_NO_CONTENT)
def excluir_card(card: CardDep, sessao: SessaoDep, request: Request) -> Response:
    """Exclui um card de qualquer autoria, com bug, passos e anexos.

    O histórico permanece e o número não é reaproveitado.
    """
    projeto = sessao.get(Projeto, card.projeto_id)
    arquivos = list(sessao.exec(select(Anexo.arquivo).where(Anexo.card_id == card.id)))
    numero, titulo = card.numero, card.titulo
    sessao.delete(card)
    registrar_acao(sessao, "card_excluido", f"#{numero} excluído: {titulo}", projeto)
    finalizar_exclusao(sessao, request, arquivos)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/cards/{card_id}/reabrir", response_model=CardLeitura)
def reabrir_card_rota(card: CardDep, dados: ReabrirCard, sessao: SessaoDep):
    """Reabre um card em testes (tela Revisar): volta para "A fazer" com os motivos."""
    projeto = sessao.get(Projeto, card.projeto_id)
    try:
        reabrir_card(sessao, projeto, card, dados.motivo, motivos=dados.motivos)
    except ErroDeRegra as erro:
        raise conflito(erro) from erro
    sessao.commit()
    sessao.refresh(card)
    return card_para_leitura(sessao, card)


@router.post("/projetos/{slug}/concluir-em-testes", response_model=ConclusaoEmLote)
def concluir_em_testes_rota(projeto: ProjetoDep, dados: ConcluirEmTestes, sessao: SessaoDep):
    """"Concluir os N" da tela Revisar: conclui os cards mostrados que seguem em testes."""
    cards = concluir_em_testes(sessao, projeto, dados.cards)
    sessao.commit()
    return ConclusaoEmLote(concluidos=[card.numero for card in cards])


@router.post("/projetos/{slug}/desfazer-revisao", response_model=DesfeitosEmLote)
def desfazer_revisao_rota(projeto: ProjetoDep, dados: DesfazerRevisao, sessao: SessaoDep):
    """Desfazer da tela Revisar: devolve para "Em testes" os cards concluídos ou reabertos."""
    cards = desfazer_revisao(sessao, projeto, dados.cards)
    sessao.commit()
    return DesfeitosEmLote(devolvidos=[card.numero for card in cards])
