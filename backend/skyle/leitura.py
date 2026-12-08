# SPDX-License-Identifier: AGPL-3.0-or-later
"""Ajudas comuns à leitura dos registros dos agentes (tokens e tempo).

Só lidam com identificadores e metadados: nenhum texto da conversa passa por aqui.
"""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime
from typing import Any

CLAUDE = "claude"
CODEX = "codex"
ANTIGRAVITY = "antigravity"
AI_MEMORY = "ai-memory"


def hash_curto(texto: str) -> str:
    """sha256 em hexadecimal: guarda a identidade sem guardar o id."""
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()


def instante(texto: Any) -> datetime | None:
    """Data e hora ISO 8601 de um registro, sempre com fuso; None se ilegível."""
    if not isinstance(texto, str):
        return None
    try:
        valor = datetime.fromisoformat(texto.replace("Z", "+00:00"))
    except ValueError:
        return None
    return valor if valor.tzinfo else valor.replace(tzinfo=UTC)


def texto_curto(valor: Any, limite: int) -> str | None:
    """Metadado de texto (modelo, pasta, nome de ferramenta) cortado no limite."""
    return valor[:limite] if isinstance(valor, str) and valor else None


def normalizar(caminho: str) -> str:
    """Caminho comparável entre host (Windows) e container: barras normais, minúsculas."""
    return caminho.replace("\\", "/").rstrip("/").lower()
