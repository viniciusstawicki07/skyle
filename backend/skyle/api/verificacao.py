# SPDX-License-Identifier: AGPL-3.0-or-later
"""Verificação do CHANGELOG de um projeto (painel "Verificações" da aba Changelog)."""

from __future__ import annotations

from fastapi import APIRouter, Request

from skyle.api.dependencias import ProjetoDep, SessaoDep
from skyle.verificacao import ResultadoVerificacao

router = APIRouter(tags=["verificacao"])


@router.get("/projetos/{slug}/verificacao", response_model=ResultadoVerificacao)
def verificacao_do_projeto(projeto: ProjetoDep, sessao: SessaoDep, request: Request):
    """As seis verificações e o selo; refaz só se o CHANGELOG, o manifesto, o HEAD,
    as tags ou os cards mudaram desde a última vez."""
    return request.app.state.verificador.verificar(
        sessao, projeto, request.app.state.ambiente.raiz
    )
