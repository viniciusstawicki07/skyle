# SPDX-License-Identifier: AGPL-3.0-or-later
"""Último sinal de cada agente, por MCP e por hooks.

O horário mais recente fica em memória; o banco recebe no máximo uma gravação
por minuto por agente (na tabela `config`), o bastante para a bolinha de
conexão sobreviver a um reinício. Nenhum sinal vira evento do histórico.
"""

from __future__ import annotations

import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Literal

from sqlalchemy import Engine
from sqlmodel import Session

from skyle.models import Ator, Config, agora

Canal = Literal["mcp", "hooks"]
CANAIS: tuple[Canal, ...] = ("mcp", "hooks")
AGENTES_COM_SINAL: tuple[Ator, ...] = (Ator.CLAUDE, Ator.CODEX, Ator.ANTIGRAVITY)
INTERVALO_GRAVACAO = timedelta(minutes=1)


def chave_do_sinal(agente: Ator, canal: Canal) -> str:
    """Chave na tabela config, por exemplo `sinal.claude.mcp`."""
    return f"sinal.{agente.value}.{canal}"


def _ler_data(valor: str | None) -> datetime | None:
    if not valor:
        return None
    try:
        return datetime.fromisoformat(valor)
    except ValueError:
        return None


@dataclass
class _SinaisDoAgente:
    """Horários conhecidos de um agente e da última gravação no banco."""

    em: dict[str, datetime | None] = field(default_factory=dict)
    gravado_em: datetime | None = None


class SinaisAgentes:
    """Guarda o último sinal de MCP e de hooks de Claude Code, Codex e Antigravity."""

    def __init__(self, engine: Engine, relogio: Callable[[], datetime] = agora) -> None:
        self.engine = engine
        self.relogio = relogio
        self._trava = threading.Lock()
        self._agentes: dict[Ator, _SinaisDoAgente] | None = None

    def _carregar(self) -> dict[Ator, _SinaisDoAgente]:
        if self._agentes is None:
            agentes = {}
            with Session(self.engine) as sessao:
                for agente in AGENTES_COM_SINAL:
                    estado = _SinaisDoAgente()
                    for canal in CANAIS:
                        salvo = sessao.get(Config, chave_do_sinal(agente, canal))
                        estado.em[canal] = _ler_data(salvo.valor if salvo else None)
                    agentes[agente] = estado
            self._agentes = agentes
        return self._agentes

    def registrar(self, agente: Ator, canal: Canal) -> None:
        """Anota o sinal; grava no banco se passou um minuto ou é o primeiro do canal."""
        if agente not in AGENTES_COM_SINAL:
            return
        instante = self.relogio()
        with self._trava:
            estado = self._carregar()[agente]
            primeiro = estado.em.get(canal) is None
            estado.em[canal] = instante
            vencido = (
                estado.gravado_em is None or instante - estado.gravado_em >= INTERVALO_GRAVACAO
            )
            if not (primeiro or vencido):
                return
            with Session(self.engine) as sessao:
                for nome, valor in estado.em.items():
                    if valor is None:
                        continue
                    chave = chave_do_sinal(agente, nome)
                    linha = sessao.get(Config, chave) or Config(chave=chave, valor="")
                    linha.valor = valor.isoformat()
                    sessao.add(linha)
                sessao.commit()
            estado.gravado_em = instante

    def status(self) -> dict[str, dict[str, datetime | None]]:
        """Último sinal por agente e canal; None quando nunca houve."""
        with self._trava:
            agentes = self._carregar()
            return {
                agente.value: {canal: agentes[agente].em.get(canal) for canal in CANAIS}
                for agente in AGENTES_COM_SINAL
            }
