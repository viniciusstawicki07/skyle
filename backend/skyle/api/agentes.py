# SPDX-License-Identifier: AGPL-3.0-or-later
"""Status de conexão dos agentes: último sinal de MCP e de hooks."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlmodel import select

from skyle.api.dependencias import SessaoDep, conflito, invalido
from skyle.deteccao import slugificar
from skyle.models import Config
from skyle.erros import LIMITE_TEXTO

router = APIRouter(tags=["agentes"])
AGENTES_PRONTOS = ("claude", "codex", "antigravity")


class AgenteCadastro(BaseModel):
    """Nome livre; a identificação MCP é derivada e estável."""

    model_config = ConfigDict(extra="forbid", str_max_length=LIMITE_TEXTO)
    nome: str = Field(min_length=1, max_length=80)


class AgenteLeitura(BaseModel):
    """Capacidades disponíveis, sem prometer coleta para agentes sem suporte."""

    id: str
    nome: str
    presenca: bool = False
    uso: bool = False


@router.get("/agentes", response_model=list[AgenteLeitura])
def listar(sessao: SessaoDep):
    """Claude Code, Codex e Antigravity prontos; os demais falam pelo MCP.

    O Antigravity manda presença pelos hooks, mas não tem fonte de uso: o formato do
    transcrito não é documentado e não traz o modelo nem a pasta de trabalho.
    """
    outros = sessao.exec(select(Config).where(Config.chave.like("agente.%")))
    return [
        AgenteLeitura(id="claude", nome="Claude Code", presenca=True, uso=True),
        AgenteLeitura(id="codex", nome="Codex", presenca=True, uso=True),
        AgenteLeitura(id="antigravity", nome="Antigravity", presenca=True, uso=False),
        *[AgenteLeitura(id=item.chave[7:], nome=item.valor) for item in outros],
    ]


@router.post("/agentes", response_model=AgenteLeitura, status_code=201)
def cadastrar(dados: AgenteCadastro, sessao: SessaoDep):
    """Cadastro persiste em config, sem mudar a autoria histórica."""
    nome = dados.nome.strip()
    chave = slugificar(nome)[:57].rstrip("-")
    if not nome or not chave[0].isalpha() or chave in ("voce", "sistema"):
        raise invalido("nome de agente inválido ou reservado")
    if chave in AGENTES_PRONTOS or sessao.get(Config, f"agente.{chave}"):
        raise conflito("agente já cadastrado")
    sessao.add(Config(chave=f"agente.{chave}", valor=nome))
    sessao.commit()
    return AgenteLeitura(id=chave, nome=nome)


class StatusAgente(BaseModel):
    """Último sinal de um agente em cada canal; None quando nunca houve."""

    agente: Literal["claude", "codex", "antigravity"]
    mcp_em: datetime | None
    hooks_em: datetime | None


class StatusAgentes(BaseModel):
    """Horário do servidor, para a interface calcular "há 3 min" sem depender do relógio local."""

    agora: datetime
    agentes: list[StatusAgente]


@router.get("/agentes/status", response_model=StatusAgentes)
def status_dos_agentes(request: Request) -> StatusAgentes:
    """Lê os horários em memória; não toca no banco depois da primeira leitura."""
    sinais = request.app.state.sinais
    return StatusAgentes(
        agora=sinais.relogio(),
        agentes=[
            StatusAgente(agente=agente, mcp_em=canais["mcp"], hooks_em=canais["hooks"])
            for agente, canais in sinais.status().items()
        ],
    )
