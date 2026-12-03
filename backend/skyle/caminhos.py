# SPDX-License-Identifier: AGPL-3.0-or-later
"""Pasta raiz montada: conversão host ↔ container e navegação restrita a ela.

O navegador não entrega o caminho real de uma pasta, então a instalação monta
uma pasta do host (por exemplo `C:/Projetos`) no container (`/projetos`). O
Skyle guarda os dois caminhos de cada projeto: o do container para ler e
gravar, o do host para abrir no editor.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path, PurePath, PurePosixPath, PureWindowsPath

_UNIDADE_WINDOWS = re.compile(r"^[A-Za-z]:")
# Pastas que não aparecem na navegação: ocultas e dependências.
_PASTAS_IGNORADAS = {"node_modules", "__pycache__"}
MAXIMO_DE_PASTAS = 500


class CaminhoRecusado(ValueError):
    """Caminho fora da pasta raiz, com "..", absoluto ou inválido."""


def _partes_relativas(alvo: PurePath, base: PurePath) -> tuple[str, ...] | None:
    """Partes de `alvo` depois de `base`; None se não estiver dentro dela.

    No Windows a comparação ignora maiúsculas (C:\\Projetos = c:\\projetos).
    """
    normal = str.casefold if isinstance(base, PureWindowsPath) else str
    if len(alvo.parts) < len(base.parts):
        return None
    inicio = alvo.parts[: len(base.parts)]
    if [normal(p) for p in inicio] != [normal(p) for p in base.parts]:
        return None
    return alvo.parts[len(base.parts) :]


def _caminho_do_host(texto: str) -> PurePath:
    """Caminho do host no estilo certo: Windows (C:\\...) ou POSIX."""
    if _UNIDADE_WINDOWS.match(texto) or "\\" in texto:
        return PureWindowsPath(texto)
    return PurePosixPath(texto)


def esta_dentro(caminho: Path, base: Path) -> bool:
    """Se `caminho` (já resolvido) fica dentro de `base` (já resolvida)."""
    return _partes_relativas(caminho, base) is not None


@dataclass(frozen=True)
class PastaListada:
    """Uma subpasta na navegação."""

    nome: str
    caminho: str
    git: bool


@dataclass(frozen=True)
class RaizMontada:
    """Raiz dos projetos no container e o caminho correspondente no host."""

    container: Path
    host: str | None = None

    @property
    def base(self) -> Path:
        """Raiz no container, com links resolvidos."""
        return self.container.resolve()

    def disponivel(self) -> bool:
        """Se a pasta raiz existe (está montada)."""
        return self.container.is_dir()

    def somente_leitura(self) -> bool:
        """Se a raiz foi montada sem permissão de escrita."""
        return not os.access(self.container, os.W_OK)

    # Conversão host ↔ container

    def para_container(self, pasta_host: str | None) -> str | None:
        """`C:\\Projetos\\app` → `/projetos/app`; None se estiver fora da raiz."""
        if not pasta_host or not self.host:
            return None
        partes = _partes_relativas(_caminho_do_host(pasta_host), _caminho_do_host(self.host))
        if partes is None:
            return None
        return str(self.container.joinpath(*partes))

    def para_host(self, pasta_container: str | None) -> str | None:
        """`/projetos/app` → `C:\\Projetos\\app`; None se estiver fora da raiz."""
        if not pasta_container or not self.host:
            return None
        partes = _partes_relativas(Path(pasta_container), self.container)
        if partes is None:
            return None
        return str(_caminho_do_host(self.host).joinpath(*partes))

    # Navegação segura

    def resolver(self, relativo: str) -> Path:
        """Caminho relativo à raiz ("" é a própria raiz) → caminho real dentro dela.

        Recusa caminhos absolutos, "..", e links simbólicos ou junctions que
        levem para fora da raiz.
        """
        texto = (relativo or "").replace("\\", "/").strip()
        if texto.startswith("/") or _UNIDADE_WINDOWS.match(texto):
            raise CaminhoRecusado("use um caminho relativo à pasta raiz")
        partes = [parte for parte in texto.split("/") if parte not in ("", ".")]
        if ".." in partes:
            raise CaminhoRecusado("'..' não é permitido")
        if any("\0" in parte or ":" in parte for parte in partes):
            raise CaminhoRecusado("nome de pasta inválido")
        return self._dentro(self.container.joinpath(*partes))

    def resolver_absoluto(self, caminho: str) -> Path:
        """Caminho do container já gravado (ex.: `pasta_container`) → real e dentro da raiz."""
        return self._dentro(Path(caminho))

    def _dentro(self, caminho: Path) -> Path:
        real = caminho.resolve()  # segue links simbólicos e junctions
        if not esta_dentro(real, self.base):
            raise CaminhoRecusado("caminho fora da pasta raiz")
        return real

    def relativo(self, real: Path) -> str:
        """Caminho real → relativo à raiz, com barras normais ("" para a raiz)."""
        partes = _partes_relativas(real, self.base)
        if partes is None:
            raise CaminhoRecusado("caminho fora da pasta raiz")
        return "/".join(partes)

    def listar(self, pasta: Path) -> list[PastaListada]:
        """Subpastas visíveis de uma pasta já resolvida, sem as que saem da raiz."""
        base = self.base
        encontradas: list[PastaListada] = []
        for item in sorted(pasta.iterdir(), key=lambda p: p.name.casefold()):
            if item.name.startswith(".") or item.name in _PASTAS_IGNORADAS:
                continue
            try:
                if not item.is_dir():
                    continue
                real = item.resolve()
            except OSError:
                continue
            if not esta_dentro(real, base):
                continue
            encontradas.append(
                PastaListada(
                    nome=item.name,
                    caminho=self.relativo(real),
                    git=(real / ".git").exists(),
                )
            )
            if len(encontradas) >= MAXIMO_DE_PASTAS:
                break
        return encontradas


def completar_pastas(projeto, raiz: RaizMontada | None) -> bool:
    """Preenche o caminho que falta (host ou container) a partir do outro.

    `projeto` é qualquer objeto com `pasta_host` e `pasta_container`.
    Devolve se mudou algo.
    """
    if raiz is None:
        return False
    if projeto.pasta_host and not projeto.pasta_container:
        projeto.pasta_container = raiz.para_container(projeto.pasta_host)
        return projeto.pasta_container is not None
    if projeto.pasta_container and not projeto.pasta_host:
        projeto.pasta_host = raiz.para_host(projeto.pasta_container)
        return projeto.pasta_host is not None
    return False


def alinhar_pastas(projeto, raiz: RaizMontada | None, desktop: bool) -> bool:
    """Acerta as pastas de um banco vindo do outro modo (Docker ↔ desktop).

    No desktop não há container: a pasta lida é a própria pasta do sistema
    (`pasta_host`). No Docker, um caminho do desktop em `pasta_container` (fora da raiz
    montada) volta a ser calculado a partir de `pasta_host`. Devolve se mudou algo.
    """
    if desktop:
        if projeto.pasta_host and projeto.pasta_container != projeto.pasta_host:
            projeto.pasta_container = projeto.pasta_host
            return True
        return False
    mudou = False
    if raiz is not None and projeto.pasta_host and projeto.pasta_container:
        fora_da_raiz = raiz.para_host(projeto.pasta_container) is None
        convertido = raiz.para_container(projeto.pasta_host)
        if fora_da_raiz and convertido is not None:
            projeto.pasta_container = convertido
            mudou = True
    return completar_pastas(projeto, raiz) or mudou
