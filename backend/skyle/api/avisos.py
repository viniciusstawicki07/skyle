# SPDX-License-Identifier: AGPL-3.0-or-later
"""Configurações › Notificações (fase 24, #134).

As preferências ficam no banco nos dois modos, mas só o desktop mostra avisos: ele
registra `app.state.notificador` ao subir o servidor. No Docker a tela explica que o
recurso é do aplicativo desktop.
"""

from __future__ import annotations

from fastapi import APIRouter, Request, status
from pydantic import BaseModel

from skyle import avisos
from skyle.api.dependencias import SessaoDep, conflito

router = APIRouter(prefix="/avisos", tags=["avisos"])


class EstadoAvisosApi(BaseModel):
    """Preferências, se este Skyle mostra avisos e a contagem da bandeja."""

    config: avisos.ConfigAvisos
    disponivel: bool
    sistema: str | None
    em_testes: int


def _notificador(request: Request):
    return getattr(request.app.state, "notificador", None)


def _estado(request: Request, sessao) -> EstadoAvisosApi:
    notificador = _notificador(request)
    return EstadoAvisosApi(
        config=avisos.ler_config(sessao),
        disponivel=notificador is not None,
        sistema=getattr(notificador, "sistema", None),
        em_testes=avisos.cards_em_testes(sessao),
    )


@router.get("", response_model=EstadoAvisosApi)
def ler(request: Request, sessao: SessaoDep) -> EstadoAvisosApi:
    """Preferências de avisos e se há avisos nativos neste modo."""
    return _estado(request, sessao)


@router.put("", response_model=EstadoAvisosApi)
def salvar(corpo: avisos.ConfigAvisos, request: Request, sessao: SessaoDep) -> EstadoAvisosApi:
    """Grava as preferências; valem na próxima passada (alguns segundos)."""
    avisos.salvar_config(sessao, corpo)
    sessao.commit()
    notificador = _notificador(request)
    if notificador is not None:
        notificador.preferencias_mudaram()
    return _estado(request, sessao)


@router.post("/teste", status_code=status.HTTP_202_ACCEPTED)
def testar(request: Request, sessao: SessaoDep) -> dict[str, bool]:
    """Mostra um aviso agora, com o card em testes mais antigo (ou um texto de exemplo)."""
    notificador = _notificador(request)
    if notificador is None:
        raise conflito("avisos nativos só existem no aplicativo desktop")
    if not avisos.ler_config(sessao).ligado:
        raise conflito("as notificações estão desligadas")
    notificador.testar(avisos.aviso_de_teste(sessao))
    return {"ok": True}
