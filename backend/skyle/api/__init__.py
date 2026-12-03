# SPDX-License-Identifier: AGPL-3.0-or-later
"""API REST em /api. Todas as rotas exigem o token."""

from fastapi import APIRouter, Depends

from skyle.api import (
    agentes,
    anexos,
    atividade,
    atualizacao,
    avisos,
    backup,
    bugs,
    busca,
    cards,
    commits,
    componentes,
    desktop,
    estatisticas,
    estatisticas_gerais,
    estatisticas_gerais_csv,
    insights,
    integracoes,
    marcos,
    opcionais,
    pastas,
    presencas,
    projetos,
    sessoes,
    sobre,
    token,
    uso,
    varredura,
    verificacao,
    workspaces,
)
from skyle.seguranca import exigir_token

router = APIRouter(prefix="/api", dependencies=[Depends(exigir_token)])
_MODULOS = (
    opcionais,
    atividade,
    busca,
    workspaces,
    projetos,
    componentes,
    marcos,
    cards,
    bugs,
    anexos,
    pastas,
    presencas,
    agentes,
    token,
    sobre,
    commits,
    integracoes,
    verificacao,
    varredura,
    uso,
    estatisticas,
    estatisticas_gerais,
    estatisticas_gerais_csv,
    sessoes,
    insights,
    backup,
    desktop,
    atualizacao,
    avisos,
)
for _modulo in _MODULOS:
    router.include_router(_modulo.router)
