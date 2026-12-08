# SPDX-License-Identifier: AGPL-3.0-or-later
"""Recepção dos hooks e leitura da presença efêmera."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Literal

from fastapi import APIRouter, Request, Response, status
from pydantic import BaseModel
from sqlmodel import Session, col, func, select

from skyle.api.dependencias import SessaoDep, nao_encontrado
from skyle.models import Ator, Card, Coluna, Evento, Projeto, Workspace, agora
from skyle.presenca import (
    SinalHook,
    arquivo_do_hook,
    evento_do_hook,
    ferramenta_do_hook,
    identidade_da_sessao,
    registrar_ferramenta,
)

router = APIRouter(tags=["presença"])

# Sem hooks, o sinal do card vem das chamadas MCP do agente (skyle_start, skyle_passo):
# o card conta como "trabalhando" até este tempo depois da última chamada.
JANELA_MCP = timedelta(minutes=15)
EVENTOS_MCP = ("skyle_start", "skyle_passo")


class PresencaLeitura(BaseModel):
    """Evento mínimo para apresentar a atividade recente de um agente."""

    projeto_id: int
    projeto_slug: str
    agente: Literal["claude", "codex", "antigravity"]
    card_id: int | None
    evento: str
    ferramenta: str | None
    arquivo: str | None
    em: datetime
    ativa: bool


@router.post("/presenca/{agente}", status_code=status.HTTP_204_NO_CONTENT)
def receber_presenca(
    agente: Literal["claude", "codex", "antigravity"],
    payload: dict[str, object],
    request: Request,
    sessao: SessaoDep,
) -> Response:
    """Recebe o JSON do hook sem registrar prompt, comando, saída ou cwd."""
    ator = Ator(agente)
    request.app.state.sinais.registrar(ator, "hooks")
    sessao_hash = identidade_da_sessao(payload, ator)
    if sessao_hash is not None:
        ferramenta = ferramenta_do_hook(payload)
        sinal = SinalHook(
            agente=ator,
            sessao_hash=sessao_hash,
            cwd=payload.get("cwd") if isinstance(payload.get("cwd"), str) else None,
            evento=evento_do_hook(payload),
            ferramenta=ferramenta,
            arquivo=arquivo_do_hook(payload, ferramenta),
        )
        request.app.state.presencas.registrar(sessao, sinal)
        registrar_ferramenta(sessao, ator, payload, sinal)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/workspaces/{workspace_id}/presencas", response_model=list[PresencaLeitura]
)
def listar_presencas(
    workspace_id: int, request: Request, sessao: SessaoDep
) -> list[dict[str, object]]:
    """Lista presença atual e registros parados recentes sem criar eventos."""
    if sessao.get(Workspace, workspace_id) is None:
        raise nao_encontrado(f"workspace {workspace_id} não existe")
    presencas = request.app.state.presencas.listar(sessao, workspace_id)
    return presencas + presencas_mcp(sessao, workspace_id, presencas)


def presencas_mcp(
    sessao: Session, workspace_id: int, dos_hooks: list[dict[str, object]]
) -> list[dict[str, object]]:
    """Sinal dos cards em andamento de agente sem presença de hook, pela última chamada MCP.

    Quem não configurou os hooks (opcionais) só manda sinal pelo MCP; sem isto, o card
    aparecia sempre "parado, sem sinal recente" mesmo com o agente trabalhando nele.
    """
    com_hook = {(str(item["agente"]), item["card_id"]) for item in dos_hooks}
    cards = sessao.exec(
        select(Card, Projeto.slug)
        .join(Projeto, col(Projeto.id) == Card.projeto_id)
        .where(
            Projeto.workspace_id == workspace_id,
            Card.coluna == Coluna.DOING,
            col(Card.agente_atual).in_((Ator.CLAUDE, Ator.CODEX, Ator.ANTIGRAVITY)),
        )
    ).all()
    pendentes = [
        (card, slug) for card, slug in cards if (str(card.agente_atual), card.id) not in com_hook
    ]
    if not pendentes:
        return []
    ultimos = {
        (card_id, str(ator)): (tipo, em)
        for card_id, ator, tipo, em in sessao.exec(
            select(Evento.card_id, Evento.ator, Evento.tipo, func.max(Evento.em))
            .where(
                col(Evento.card_id).in_([card.id for card, _ in pendentes]),
                col(Evento.tipo).in_(EVENTOS_MCP),
            )
            .group_by(Evento.card_id, Evento.ator)
        )
    }
    instante = agora()
    resultado = []
    for card, slug in pendentes:
        ultimo = ultimos.get((card.id, str(card.agente_atual)))
        if ultimo is None:
            continue
        tipo, em = ultimo
        resultado.append(
            {
                "projeto_id": card.projeto_id,
                "projeto_slug": slug,
                "agente": card.agente_atual,
                "card_id": card.id,
                "evento": "MCP",
                "ferramenta": tipo,
                "arquivo": None,
                "em": em,
                "ativa": instante - em <= JANELA_MCP,
            }
        )
    return resultado
