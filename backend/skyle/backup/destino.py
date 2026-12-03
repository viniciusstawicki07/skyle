# SPDX-License-Identifier: AGPL-3.0-or-later
"""Onde os pacotes ficam.

Hoje é uma pasta: no Docker, a pasta do host montada por SKYLE_PASTA_BACKUP (ou, sem ela,
`backups/` dentro da pasta de dados). A versão desktop da v2 só precisa entregar outro
`Destino`, por exemplo a pasta do usuário do sistema.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from skyle.backup.pacote import InfoPacote, ler_nome


class Destino(Protocol):
    """Pasta dos pacotes e como mostrá-la."""

    @property
    def pasta(self) -> Path:
        """Pasta onde os pacotes são gravados."""

    @property
    def exibido(self) -> str:
        """Caminho para mostrar na tela (no Docker, o do host)."""

    @property
    def mesmo_lugar_dos_dados(self) -> bool:
        """True quando o backup fica junto do banco (perder um perde o outro)."""


@dataclass(frozen=True)
class DestinoPasta:
    """Uma pasta local."""

    pasta: Path
    exibido: str
    mesmo_lugar_dos_dados: bool


def destino_padrao(data_dir: Path, pasta: Path | None, exibido: str | None) -> DestinoPasta:
    """Pasta configurada ou, sem ela, `backups/` dentro da pasta de dados."""
    if pasta is not None:
        return DestinoPasta(
            pasta=pasta, exibido=exibido or pasta.as_posix(), mesmo_lugar_dos_dados=False
        )
    padrao = data_dir / "backups"
    return DestinoPasta(pasta=padrao, exibido=padrao.as_posix(), mesmo_lugar_dos_dados=True)


def listar(destino: Destino) -> list[InfoPacote]:
    """Pacotes do Skyle na pasta, do mais novo ao mais antigo."""
    if not destino.pasta.is_dir():
        return []
    pacotes = [info for arquivo in destino.pasta.iterdir() if (info := ler_nome(arquivo))]
    return sorted(pacotes, key=lambda info: info.criado_em, reverse=True)
