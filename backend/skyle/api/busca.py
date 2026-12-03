# SPDX-License-Identifier: AGPL-3.0-or-later
"""Endpoint autenticado de busca global."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Query
from pydantic import BaseModel

from skyle.api.dependencias import SessaoDep
from skyle.busca import buscar as executar_busca

router = APIRouter(tags=["busca"])


class ItemBusca(BaseModel):
    """Projeto, card ou bug encontrado pelo índice."""

    tipo: Literal["projeto", "card", "bug"]
    id: int
    titulo: str
    descricao: str
    projeto_slug: str
    projeto_nome: str
    numero: int | None
    url: str


class BuscaLeitura(BaseModel):
    """Resposta da busca e texto informado pelo usuário."""

    itens: list[ItemBusca]
    consulta: str


@router.get("/busca", response_model=BuscaLeitura)
def buscar(
    sessao: SessaoDep,
    q: str = Query(default="", max_length=200),
    limite: int = Query(default=20, ge=1, le=50),
) -> BuscaLeitura:
    """Busca projetos, cards e bugs pelo título, descrição ou número local."""
    return BuscaLeitura.model_validate(executar_busca(sessao, q, limite))
