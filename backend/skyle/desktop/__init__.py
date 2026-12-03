# SPDX-License-Identifier: AGPL-3.0-or-later
"""Versão desktop do Skyle: janela nativa, ícone na bandeja e o servidor no mesmo processo.

As dependências (pywebview, pystray, platformdirs, psutil) ficam no extra `desktop`;
o Docker não as instala. Os módulos que não abrem janela podem ser testados sem elas.
"""
