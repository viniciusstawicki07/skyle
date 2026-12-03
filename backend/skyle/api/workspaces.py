# SPDX-License-Identifier: AGPL-3.0-or-later
"""Rotas de workspaces."""

from __future__ import annotations

from datetime import timedelta

from fastapi import APIRouter, Query, Response, status
from sqlalchemy import func
from sqlmodel import col, select

from skyle.api.dependencias import SessaoDep, conflito, nao_encontrado, registrar_acao
from skyle.api.esquemas import (
    AguardandoLeitura,
    AnexoLeitura,
    CommitResumo,
    EventoDoWorkspace,
    VersaoRecente,
    EventoLeitura,
    WorkspaceCriar,
    WorkspaceEditar,
    WorkspaceLeitura,
)
from skyle.api.leitura_cards import cards_para_leitura
from skyle.models import (
    Anexo,
    Card,
    Coluna,
    CommitCard,
    Evento,
    Marco,
    Projeto,
    Workspace,
    agora,
)
from skyle.verificacao import chave_semver, sem_prefixo

router = APIRouter(prefix="/workspaces", tags=["workspaces"])


def _obter(sessao: SessaoDep, workspace_id: int) -> Workspace:
    workspace = sessao.get(Workspace, workspace_id)
    if workspace is None:
        raise nao_encontrado(f"workspace {workspace_id} não existe")
    return workspace


@router.get("", response_model=list[WorkspaceLeitura])
def listar_workspaces(sessao: SessaoDep):
    """Workspaces na ordem das abas."""
    return sessao.exec(select(Workspace).order_by(col(Workspace.ordem), col(Workspace.id))).all()


@router.post("", response_model=WorkspaceLeitura, status_code=status.HTTP_201_CREATED)
def criar_workspace(dados: WorkspaceCriar, sessao: SessaoDep):
    """Cria um workspace; sem ordem, entra no fim."""
    ordem = dados.ordem
    if ordem is None:
        ultima = sessao.exec(select(func.max(Workspace.ordem))).one()
        ordem = 0 if ultima is None else ultima + 1
    workspace = Workspace(nome=dados.nome, cor=dados.cor, ordem=ordem)
    sessao.add(workspace)
    registrar_acao(sessao, "workspace_criado", f"Workspace {dados.nome} criado")
    sessao.commit()
    sessao.refresh(workspace)
    return workspace


@router.patch("/{workspace_id}", response_model=WorkspaceLeitura)
def editar_workspace(workspace_id: int, dados: WorkspaceEditar, sessao: SessaoDep):
    """Renomeia, troca a cor ou a ordem."""
    workspace = _obter(sessao, workspace_id)
    for campo, valor in dados.alteracoes().items():
        setattr(workspace, campo, valor)
    sessao.add(workspace)
    registrar_acao(sessao, "workspace_editado", f"Workspace {workspace.nome} editado")
    sessao.commit()
    sessao.refresh(workspace)
    return workspace


@router.delete("/{workspace_id}", status_code=status.HTTP_204_NO_CONTENT)
def excluir_workspace(workspace_id: int, sessao: SessaoDep) -> Response:
    """Exclui um workspace vazio."""
    workspace = _obter(sessao, workspace_id)
    tem_projetos = sessao.exec(
        select(Projeto.id).where(Projeto.workspace_id == workspace_id).limit(1)
    ).first()
    if tem_projetos is not None:
        raise conflito("workspace tem projetos; mova ou exclua os projetos antes")
    sessao.delete(workspace)
    registrar_acao(sessao, "workspace_excluido", f"Workspace {workspace.nome} excluído")
    sessao.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{workspace_id}/eventos", response_model=list[EventoDoWorkspace])
def listar_eventos_do_workspace(
    workspace_id: int,
    sessao: SessaoDep,
    limite: int = Query(default=20, ge=1, le=200),
    desde: int | None = Query(default=None, ge=0),
):
    """Lista atividade recente ou eventos posteriores ao cursor em ordem crescente."""
    _obter(sessao, workspace_id)
    consulta = (
        select(Evento, Projeto)
        .join(Projeto, col(Projeto.id) == col(Evento.projeto_id))
        .where(Projeto.workspace_id == workspace_id)
    )
    if desde is None:
        consulta = consulta.order_by(col(Evento.em).desc(), col(Evento.id).desc())
    else:
        consulta = consulta.where(Evento.id > desde).order_by(col(Evento.id))
    linhas = sessao.exec(consulta.limit(limite)).all()
    return [
        EventoDoWorkspace(
            **EventoLeitura.model_validate(evento).model_dump(),
            projeto_slug=projeto.slug,
            projeto_nome=projeto.nome,
        )
        for evento, projeto in linhas
    ]


@router.get("/{workspace_id}/aguardando", response_model=list[AguardandoLeitura])
def listar_aguardando(workspace_id: int, sessao: SessaoDep):
    """Cards em "Em testes" de todos os projetos do workspace, os mais antigos primeiro."""
    _obter(sessao, workspace_id)
    linhas = sessao.exec(
        select(Card, Projeto)
        .join(Projeto, col(Projeto.id) == col(Card.projeto_id))
        .where(Projeto.workspace_id == workspace_id, Card.coluna == Coluna.TESTING)
        .order_by(col(Card.em_testes_em), col(Card.id))
    ).all()
    cards = cards_para_leitura(sessao, [card for card, _ in linhas])
    leituras = {leitura.id: leitura for leitura in cards}
    ids = [card.id for card, _ in linhas]
    commits = _commits_por_card(sessao, ids)
    anexos = _anexos_por_card(sessao, ids)
    marcos = _nomes_dos_marcos(sessao, {card.marco_id for card, _ in linhas} - {None})
    return [
        AguardandoLeitura(
            card=leituras[card.id],
            projeto_slug=projeto.slug,
            projeto_nome=projeto.nome,
            projeto_tipo=projeto.tipo,
            marco_nome=marcos.get(card.marco_id),
            commit=next(iter(commits.get(card.id, [])), None),
            commits=commits.get(card.id, []),
            anexos=anexos.get(card.id, []),
        )
        for card, projeto in linhas
    ]


def _commits_por_card(sessao: SessaoDep, ids: list[int]) -> dict[int, list[CommitResumo]]:
    """Commits ligados a cada card, do mais novo para o mais antigo, numa consulta só."""
    if not ids:
        return {}
    ligados = sessao.exec(
        select(CommitCard)
        .where(col(CommitCard.card_id).in_(ids))
        .order_by(col(CommitCard.em).desc(), col(CommitCard.id).desc())
    ).all()
    por_card: dict[int, list[CommitResumo]] = {}
    for commit in ligados:
        lista = por_card.setdefault(commit.card_id, [])
        if all(item.hash_curto != commit.hash_curto for item in lista):
            lista.append(CommitResumo(hash_curto=commit.hash_curto, titulo=commit.titulo))
    return por_card


def _anexos_por_card(sessao: SessaoDep, ids: list[int]) -> dict[int, list[AnexoLeitura]]:
    """Imagens coladas em cada card, na ordem em que foram coladas."""
    if not ids:
        return {}
    por_card: dict[int, list[AnexoLeitura]] = {}
    for anexo in sessao.exec(
        select(Anexo).where(col(Anexo.card_id).in_(ids)).order_by(col(Anexo.id))
    ).all():
        por_card.setdefault(anexo.card_id, []).append(AnexoLeitura.model_validate(anexo))
    return por_card


def _nomes_dos_marcos(sessao: SessaoDep, ids: set[int | None]) -> dict[int, str]:
    if not ids:
        return {}
    return {
        marco.id: marco.nome
        for marco in sessao.exec(select(Marco).where(col(Marco.id).in_(ids))).all()
    }


_TIPOS_VERSAO = ("tag_criada", "versao_publicada")


@router.get("/{workspace_id}/versoes-recentes", response_model=list[VersaoRecente])
def listar_versoes_recentes(
    workspace_id: int, sessao: SessaoDep, dias: int = Query(default=7, ge=1, le=366)
):
    """Versões publicadas no período (tag nova ou seção nova do CHANGELOG), sem repetir.

    A mesma versão que aparece como tag e como seção conta uma vez por projeto.
    """
    _obter(sessao, workspace_id)
    linhas = sessao.exec(
        select(Evento, Projeto)
        .join(Projeto, col(Projeto.id) == col(Evento.projeto_id))
        .where(
            Projeto.workspace_id == workspace_id,
            col(Evento.tipo).in_(_TIPOS_VERSAO),
            col(Evento.em) >= agora() - timedelta(days=dias),
        )
        .order_by(col(Evento.em), col(Evento.id))
    ).all()
    vistas: dict[tuple[int, str], VersaoRecente] = {}
    for evento, projeto in linhas:
        versao = _versao_do_evento(evento.texto)
        if versao is None or chave_semver(versao) is None:
            continue
        chave = (projeto.id, versao)
        if chave not in vistas:
            vistas[chave] = VersaoRecente(
                projeto_slug=projeto.slug, projeto_nome=projeto.nome, versao=versao, em=evento.em
            )
    return list(vistas.values())


def _versao_do_evento(texto: str) -> str | None:
    """`Tag v1.3.0 criada` ou `Versão backend 1.3.0 publicada no CHANGELOG` → `1.3.0`."""
    partes = texto.split()
    if len(partes) < 3:
        return None
    if partes[0] == "Tag" and partes[-1] == "criada":
        return sem_prefixo(partes[-2])
    if partes[0] == "Versão" and "publicada" in partes:
        return sem_prefixo(partes[partes.index("publicada") - 1])
    return None
