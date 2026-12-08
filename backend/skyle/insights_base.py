# SPDX-License-Identifier: AGPL-3.0-or-later
"""Peças comuns do motor de insights (fases 14 e 15): achados, contexto e formatação."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta

from sqlmodel import Session

JANELA_DIAS = 7
NOME_AGENTE = {"claude": "Claude Code", "codex": "Codex", "antigravity": "Antigravity"}


# ---------- Formatação ----------


def tokens_curto(valor: float) -> str:
    """212 mil, 1,4 mi."""
    if valor >= 1_000_000:
        return f"{valor / 1_000_000:.1f} mi".replace(".", ",")
    if valor >= 1_000:
        return f"{valor / 1_000:.0f} mil"
    return f"{valor:.0f}"


def porcento(valor: float) -> str:
    """34%."""
    return f"{valor:.0f}%"


def dolares(valor: float) -> str:
    """US$ 12,40."""
    return f"US$ {valor:,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")


# ---------- Achados ----------


@dataclass
class Achado:  # pylint: disable=too-many-instance-attributes
    """Um insight calculado nesta rodada, antes de gravar."""

    chave: str
    tipo: str
    severidade: str
    titulo: str
    valor: str
    medida: float
    explicacao: str
    acao: str
    link: dict = field(default_factory=dict)
    projeto_id: int | None = None
    card_id: int | None = None
    sessao_hash: str | None = None
    agente: str | None = None


@dataclass
class Contexto:
    """O que as regras compartilham numa rodada."""

    sessao: Session
    limiares: dict[str, float]
    agora: datetime
    slugs: dict[int, str]
    # Consultas que várias regras repetem na mesma rodada.
    memoria: dict = field(default_factory=dict)

    @property
    def desde(self) -> datetime:
        """Início da janela."""
        return self.agora - timedelta(days=JANELA_DIAS)

    def link_estatisticas(self, projeto_id: int | None) -> dict:
        """Aba Estatísticas do projeto na janela (ou a visão geral, fora dos projetos)."""
        if projeto_id is None or projeto_id not in self.slugs:
            return {"tipo": "uso_projetos", "dias": JANELA_DIAS}
        return {"tipo": "estatisticas", "projeto": self.slugs[projeto_id], "dias": JANELA_DIAS}
