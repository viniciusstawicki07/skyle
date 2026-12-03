# SPDX-License-Identifier: AGPL-3.0-or-later
"""Confere o cabeçalho SPDX nos arquivos de código; --corrigir acrescenta onde falta."""

import argparse
from pathlib import Path
import subprocess
import sys

LICENCA = "AGPL-3.0-or-later"
MARCA = f"SPDX-License-Identifier: {LICENCA}"
PASTAS = ("backend/", "frontend/", "scripts/")
COMENTARIO = {
    ".py": "# {}",
    ".sh": "# {}",
    ".ts": "// {}",
    ".tsx": "// {}",
    ".mjs": "// {}",
    ".js": "// {}",
    ".css": "/* {} */",
}
# Linhas que precisam continuar em primeiro lugar.
PRIMEIRAS = ("#!", "# -*-")


def arquivos(raiz: Path) -> list[str]:
    """Arquivos de código versionados ou novos não ignorados, nas pastas do projeto."""
    saida = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z", *PASTAS],
        cwd=raiz, check=True, capture_output=True,
    ).stdout.decode("utf-8").split("\0")
    lista = raiz / "scripts" / "integracoes-locais-geradas.txt"
    geradas = set(lista.read_text(encoding="utf-8").splitlines())
    return sorted(
        nome for nome in set(saida)
        if nome and Path(nome).suffix in COMENTARIO and nome not in geradas
        and (raiz / nome).is_file()
    )


def tem_marca(texto: str) -> bool:
    """A marca vale nas cinco primeiras linhas."""
    return any(MARCA in linha for linha in texto.splitlines()[:5])


def com_marca(nome: str, texto: str) -> str:
    """Põe a linha SPDX no topo, depois do shebang, se houver."""
    linha = COMENTARIO[Path(nome).suffix].format(MARCA)
    nova = "\r\n" if "\r\n" in texto else "\n"
    linhas = texto.splitlines(keepends=True)
    inicio = 0
    while inicio < len(linhas) and linhas[inicio].startswith(PRIMEIRAS):
        inicio += 1
    linhas.insert(inicio, linha + nova)
    return "".join(linhas)


def main() -> int:
    """Sai com 1 quando algum arquivo não tem o cabeçalho (e não foi corrigido)."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--corrigir", action="store_true")
    args = parser.parse_args()
    raiz = Path(__file__).resolve().parent.parent
    faltando = []
    for nome in arquivos(raiz):
        caminho = raiz / nome
        texto = caminho.read_bytes().decode("utf-8")
        if tem_marca(texto):
            continue
        if args.corrigir:
            caminho.write_bytes(com_marca(nome, texto).encode("utf-8"))
        else:
            faltando.append(nome)
    for nome in faltando:
        print(f"Sem cabeçalho SPDX: {nome}")
    if faltando:
        print(f"Rode: python scripts/verificar_spdx.py --corrigir ({len(faltando)} arquivos)")
        return 1
    print("Cabeçalho SPDX em todos os arquivos de código.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
