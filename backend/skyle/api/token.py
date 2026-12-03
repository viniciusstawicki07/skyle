# SPDX-License-Identifier: AGPL-3.0-or-later
"""Troca do token de acesso pela interface."""

from __future__ import annotations

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel

from skyle.api.dependencias import SessaoDep, registrar_acao
from skyle.seguranca import trocar_token

router = APIRouter(tags=["token"])


class TokenNovo(BaseModel):
    """Token novo, devolvido uma única vez; o Skyle não o mostra de novo."""

    token: str


@router.post("/token/rotacionar", response_model=TokenNovo)
def rotacionar_token(request: Request, response: Response, sessao: SessaoDep) -> TokenNovo:
    """Troca o token: o atual deixa de valer na hora para API, MCP e hooks.

    O evento registra só a troca, nunca o valor.
    """
    novo = trocar_token(sessao)
    registrar_acao(sessao, "token_trocado", "Token de acesso trocado")
    sessao.commit()
    request.app.state.token = novo
    response.headers["Cache-Control"] = "no-store"
    return TokenNovo(token=novo)
