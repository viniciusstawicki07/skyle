# SPDX-License-Identifier: AGPL-3.0-or-later
"""O Microsoft Edge WebView2 Runtime está instalado? (só Windows)

A Microsoft documenta a detecção pela versão (`pv`) gravada na chave do cliente do
EdgeUpdate, por máquina ou por usuário. Versão vazia ou "0.0.0.0" = não instalado.
"""

from __future__ import annotations

import sys

CLIENTE = "{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"
_CHAVES = (
    ("HKEY_LOCAL_MACHINE", rf"SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\{CLIENTE}"),
    ("HKEY_LOCAL_MACHINE", rf"SOFTWARE\Microsoft\EdgeUpdate\Clients\{CLIENTE}"),
    ("HKEY_CURRENT_USER", rf"Software\Microsoft\EdgeUpdate\Clients\{CLIENTE}"),
)


def versao_instalada() -> str | None:
    """Versão do runtime, ou None se não estiver instalado (ou fora do Windows)."""
    if sys.platform != "win32":
        return None
    import winreg  # pylint: disable=import-outside-toplevel

    for raiz, caminho in _CHAVES:
        try:
            with winreg.OpenKey(getattr(winreg, raiz), caminho) as chave:
                valor, _ = winreg.QueryValueEx(chave, "pv")
        except OSError:
            continue
        if isinstance(valor, str) and valor.strip("0.") != "":
            return valor
    return None
