# SPDX-License-Identifier: AGPL-3.0-or-later
"""Aviso de atualização: situação, preferências, "verificar agora" e o botão "Atualizar".

A situação vem do cache (sem rede). "Atualizar" só existe no desktop: no Docker, a tela
mostra os comandos para atualizar a imagem.
"""

from __future__ import annotations

import asyncio

from fastapi import APIRouter, Request, status
from pydantic import BaseModel

from skyle import atualizacao
from skyle.api.dependencias import SessaoDep, conflito, invalido, nao_encontrado
from skyle.atualizacao_aplicar import Aplicador, Progresso

router = APIRouter(prefix="/atualizacao", tags=["atualizacao"])


class EstadoAtualizacao(atualizacao.Situacao):
    """Situação mais o progresso de uma atualização em andamento."""

    progresso: Progresso


class PreferenciasAtualizacao(BaseModel):
    """O que se escolhe em Configurações › Atualizações."""

    ativa: bool = True
    prerelease: bool = False
    repositorio: str = ""


def _aplicador(request: Request) -> Aplicador | None:
    return getattr(request.app.state, "aplicador", None)


def _estado(request: Request, sessao) -> EstadoAtualizacao:
    ambiente = request.app.state.ambiente
    padrao = getattr(request.app.state, "padrao_instalador", None)
    situacao = atualizacao.situacao(sessao, ambiente.modo, padrao)
    if _aplicador(request) is None:
        situacao.pode_atualizar = False
    aplicador = _aplicador(request)
    progresso = aplicador.progresso if aplicador is not None else Progresso()
    return EstadoAtualizacao(**situacao.model_dump(), progresso=progresso)


@router.get("", response_model=EstadoAtualizacao)
def estado(request: Request, sessao: SessaoDep) -> EstadoAtualizacao:
    """Situação da última verificação e de uma atualização em andamento."""
    return _estado(request, sessao)


@router.put("/config", response_model=EstadoAtualizacao)
def configurar(
    corpo: PreferenciasAtualizacao, request: Request, sessao: SessaoDep
) -> EstadoAtualizacao:
    """Liga/desliga a verificação, escolhe o canal e o repositório."""
    try:
        repositorio = atualizacao.validar_repositorio(corpo.repositorio)
    except ValueError as erro:
        raise invalido(str(erro)) from erro
    atualizacao.salvar_config(
        sessao,
        atualizacao.ConfigAtualizacao(
            ativa=corpo.ativa, prerelease=corpo.prerelease, repositorio=repositorio
        ),
    )
    return _estado(request, sessao)


@router.post("/verificar", response_model=EstadoAtualizacao)
async def verificar(request: Request, sessao: SessaoDep) -> EstadoAtualizacao:
    """Consulta agora (respeitando o limite do GitHub)."""
    await asyncio.to_thread(atualizacao.verificar_no_banco, request.app.state.engine, True)
    sessao.expire_all()
    return _estado(request, sessao)


@router.post("/aplicar", status_code=status.HTTP_202_ACCEPTED, response_model=EstadoAtualizacao)
def aplicar(request: Request, sessao: SessaoDep) -> EstadoAtualizacao:
    """Baixa, confere, faz backup e instala; só no desktop e só com o clique do usuário."""
    ambiente = request.app.state.ambiente
    aplicador = _aplicador(request)
    if not ambiente.desktop or aplicador is None:
        raise nao_encontrado("no Docker, atualize a imagem com os comandos mostrados no aviso")
    situacao = _estado(request, sessao)
    if not situacao.pode_atualizar:
        raise conflito("não há atualização com instalador para este sistema")
    cache = atualizacao.ler_cache(sessao)
    if not aplicador.iniciar(cache.release or {}, request.app.state.padrao_instalador):
        raise conflito("já há uma atualização em andamento")
    return _estado(request, sessao)
