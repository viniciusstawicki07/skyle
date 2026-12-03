# SPDX-License-Identifier: AGPL-3.0-or-later
r"""Iniciar com o sistema, sem administrador: só configurações do próprio usuário.

- Windows: valor "Skyle" em HKCU\Software\Microsoft\Windows\CurrentVersion\Run;
- Linux: `~/.config/autostart/skyle.desktop` (padrão XDG);
- macOS: `~/Library/LaunchAgents/io.skyle.desktop.plist`.

O comando sempre leva `--minimizado`, para abrir direto na bandeja, e aponta para o
executável instalado (no Linux, o arquivo AppImage). Os detalhes de cada sistema ficam
em `plataforma`.
"""

from __future__ import annotations

import sys

from skyle.desktop import plataforma

NOME = plataforma.NOME
CHAVE_RUN = plataforma.CHAVE_RUN
ARGUMENTO_MINIMIZADO = plataforma.ARGUMENTO_MINIMIZADO
ROTULO_MAC = plataforma.ROTULO_MAC


def comando_atual() -> list[str]:
    """Como reabrir este mesmo Skyle: o executável instalado ou `python -m skyle.desktop`."""
    return plataforma.atual().comando_de_inicio()


def ativo(sistema: str = sys.platform) -> bool:
    """Se o Skyle está configurado para iniciar com o sistema."""
    return plataforma.para(sistema).inicio_ativo()


def definir(ligar: bool, comando: list[str] | None = None, sistema: str = sys.platform) -> None:
    """Liga ou desliga o início com o sistema."""
    plataforma.para(sistema).definir_inicio(ligar, comando)
