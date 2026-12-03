# SPDX-License-Identifier: AGPL-3.0-or-later
"""Skyle: painel visual e auto-hospedado de projetos."""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("skyle")
except PackageNotFoundError:  # rodando direto do código, sem instalar
    __version__ = "0.0.0"
