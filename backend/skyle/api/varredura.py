# SPDX-License-Identifier: AGPL-3.0-or-later
"""Varredura de git e CHANGELOG pedida pelo botão "Atualizar" da tela de projeto."""

from __future__ import annotations

import math
import threading
import time
from collections.abc import Callable

from fastapi import APIRouter, HTTPException, Request, status
from pydantic import BaseModel

from skyle.api.dependencias import ProjetoDep, SessaoDep
from skyle.commits import varrer_projeto
from skyle.models import ModoProjeto
from skyle.provedores import identificar_repositorio, url_gitlab
from skyle.verificacao import Selo

router = APIRouter(tags=["varredura"])

INTERVALO_MINIMO_SEGUNDOS = 10


class LimiteVarredura:
    """No máximo uma varredura a cada `INTERVALO_MINIMO_SEGUNDOS` por projeto."""

    def __init__(self, relogio: Callable[[], float] = time.monotonic) -> None:
        self._relogio = relogio
        self._trava = threading.Lock()
        self._ultimas: dict[int, float] = {}

    def reservar(self, projeto_id: int) -> float:
        """Reserva a vez do projeto; devolve 0 ou quantos segundos faltam para a próxima."""
        with self._trava:
            agora = self._relogio()
            anterior = self._ultimas.get(projeto_id)
            if anterior is not None and agora - anterior < INTERVALO_MINIMO_SEGUNDOS:
                return INTERVALO_MINIMO_SEGUNDOS - (agora - anterior)
            self._ultimas[projeto_id] = agora
            return 0


class VarreduraLeitura(BaseModel):
    """Resultado da varredura: ligações novas de commits e o selo do CHANGELOG."""

    ligacoes: int
    selo: Selo


@router.post("/projetos/{slug}/varredura", response_model=VarreduraLeitura)
def varrer_agora(projeto: ProjetoDep, sessao: SessaoDep, request: Request):
    """Lê o git e verifica o CHANGELOG do projeto na hora, sem esperar a volta de 60 s."""
    faltam = request.app.state.limite_varredura.reservar(projeto.id)
    if faltam > 0:
        segundos = math.ceil(faltam)
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            f"varredura feita há pouco; tente de novo em {segundos} s",
            headers={"Retry-After": str(segundos)},
        )
    raiz = request.app.state.ambiente.raiz
    ligacoes = varrer_projeto(sessao, projeto, raiz) if projeto.modo == ModoProjeto.PASTA else 0
    if projeto.modo == ModoProjeto.REPO:
        repo = identificar_repositorio(projeto.repo_url, url_gitlab(sessao))
        if not isinstance(repo, str):
            request.app.state.cache_provedores.esquecer_repositorio(repo.caminho)
    verificador = request.app.state.verificador
    verificador.esquecer(projeto.id)
    resultado = verificador.verificar(sessao, projeto, raiz)
    return VarreduraLeitura(ligacoes=ligacoes, selo=resultado.selo)
