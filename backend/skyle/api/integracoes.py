# SPDX-License-Identifier: AGPL-3.0-or-later
"""Tokens do GitHub e do GitLab (seção "Integrações git" das configurações).

O token entra por aqui e nunca volta inteiro: a leitura mostra só os 4
últimos caracteres. Os eventos registram a ação, nunca o valor.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, HTTPException, Request, Response, status
from pydantic import BaseModel, ConfigDict, StringConstraints
from sqlmodel import Session

from skyle.api.dependencias import SessaoDep, invalido, registrar_acao
from skyle.provedores import (
    NOME,
    Cliente,
    ErroProvedor,
    Provedor,
    final_do_token,
    ler_token,
    remover_token,
    salvar_token,
    url_gitlab,
)
from skyle.erros import LIMITE_TEXTO

router = APIRouter(prefix="/integracoes", tags=["integracoes"])

Token = Annotated[str, StringConstraints(strip_whitespace=True, min_length=8, max_length=512)]


class IntegracaoLeitura(BaseModel):
    """Situação de um provedor: só os 4 últimos caracteres do token."""

    configurado: bool
    final: str | None
    url: str | None = None


class IntegracoesLeitura(BaseModel):
    """GitHub e GitLab."""

    github: IntegracaoLeitura
    gitlab: IntegracaoLeitura


class TokenSalvar(BaseModel):
    """Token novo; no GitLab, também o endereço da instância."""

    model_config = ConfigDict(extra="forbid", str_max_length=LIMITE_TEXTO)
    token: Token
    url: str | None = None


class TesteConexao(BaseModel):
    """Resultado do "Testar conexão", em uma linha."""

    ok: bool
    mensagem: str


def _leitura(sessao: Session) -> IntegracoesLeitura:
    return IntegracoesLeitura(
        github=IntegracaoLeitura(
            configurado=ler_token(sessao, "github") is not None,
            final=final_do_token(ler_token(sessao, "github")),
        ),
        gitlab=IntegracaoLeitura(
            configurado=ler_token(sessao, "gitlab") is not None,
            final=final_do_token(ler_token(sessao, "gitlab")),
            url=url_gitlab(sessao),
        ),
    )


def _sem_cache(response: Response) -> None:
    response.headers["Cache-Control"] = "no-store"


@router.get("", response_model=IntegracoesLeitura)
def listar(sessao: SessaoDep, response: Response):
    """Quais provedores têm token, sem expor o token."""
    _sem_cache(response)
    return _leitura(sessao)


@router.put("/{provedor}", response_model=IntegracoesLeitura)
def salvar(
    provedor: Provedor, dados: TokenSalvar, sessao: SessaoDep, request: Request, response: Response
):
    """Guarda (ou troca) o token do provedor."""
    if provedor == "github" and dados.url is not None:
        raise invalido("o GitHub não usa endereço de instância")
    try:
        salvar_token(sessao, provedor, dados.token, dados.url if provedor == "gitlab" else None)
    except ValueError as erro:
        raise invalido(str(erro)) from erro
    registrar_acao(sessao, "integracao_salva", f"Token do {NOME[provedor]} salvo")
    sessao.commit()
    request.app.state.cache_provedores.limpar()
    request.app.state.verificador.esquecer()
    _sem_cache(response)
    return _leitura(sessao)


@router.delete("/{provedor}", response_model=IntegracoesLeitura)
def remover(provedor: Provedor, sessao: SessaoDep, request: Request, response: Response):
    """Apaga o token do provedor."""
    remover_token(sessao, provedor)
    registrar_acao(sessao, "integracao_removida", f"Token do {NOME[provedor]} removido")
    sessao.commit()
    request.app.state.cache_provedores.limpar()
    request.app.state.verificador.esquecer()
    _sem_cache(response)
    return _leitura(sessao)


@router.post("/{provedor}/testar", response_model=TesteConexao)
def testar(provedor: Provedor, sessao: SessaoDep) -> TesteConexao:
    """Confere o token guardado com uma chamada de leitura ao provedor."""
    token = ler_token(sessao, provedor)
    if token is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=f"nenhum token do {NOME[provedor]} salvo"
        )
    cliente = Cliente(provedor, token, url_gitlab(sessao))
    try:
        return TesteConexao(ok=True, mensagem=cliente.testar())
    except ErroProvedor as erro:
        return TesteConexao(ok=False, mensagem=str(erro))
