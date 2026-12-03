# SPDX-License-Identifier: AGPL-3.0-or-later
"""Notas da release a partir do CHANGELOG: a seção da versão ou, sem ela, [Unreleased].

Uso: python scripts/notas_da_release.py 1.3.0 > notas.md

Usado pelo workflow `desktop.yml`. Uma tag de teste (por exemplo, 1.3.0-teste.1) usa a
seção da versão sem o sufixo, se existir, e cai em [Unreleased] se não.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

CHANGELOG = Path(__file__).resolve().parents[1] / "CHANGELOG.md"
_CABECALHO = re.compile(r"^## \[([^\]]+)\]")


def secoes(texto: str) -> dict[str, str]:
    """Corpo de cada seção `## [nome]`, sem o cabeçalho."""
    resultado: dict[str, list[str]] = {}
    atual = None
    for linha in texto.splitlines():
        achado = _CABECALHO.match(linha)
        if achado:
            atual = achado.group(1)
            resultado[atual] = []
        elif atual is not None:
            if linha.startswith("[") and "]: " in linha:
                continue  # links de comparação do fim do arquivo
            resultado[atual].append(linha)
    return {nome: "\n".join(linhas).strip() for nome, linhas in resultado.items()}


def notas(versao: str, texto: str) -> str:
    """Seção da versão (exata ou sem o sufixo de pré-release) ou [Unreleased]."""
    versao = versao.removeprefix("v")
    todas = secoes(texto)
    for nome in (versao, versao.split("-", 1)[0], "Unreleased"):
        if todas.get(nome):
            return todas[nome] + "\n"
    return "Sem notas no CHANGELOG.\n"


def main() -> int:
    """Imprime as notas da versão pedida."""
    if len(sys.argv) != 2:
        print(__doc__.splitlines()[2], file=sys.stderr)
        return 2
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stdout.write(notas(sys.argv[1], CHANGELOG.read_text(encoding="utf-8")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
