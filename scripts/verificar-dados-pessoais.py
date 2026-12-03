# SPDX-License-Identifier: AGPL-3.0-or-later
"""Recusa termos privados no conteúdo atual; a lista real fica fora do git."""

# pylint: disable=invalid-name  # nome de comando de terminal, com hífens

import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys

RELATORIOS_HISTORICOS = frozenset(
    Path(__file__).with_name("relatorios-historicos.txt").read_text(encoding="utf-8").splitlines()
)
INTEGRACOES_LOCAIS_GERADAS = frozenset(
    Path(__file__).with_name("integracoes-locais-geradas.txt")
    .read_text(encoding="utf-8").splitlines()
)

# O nome do titular é público por decisão do responsável, mas só nos avisos de copyright
# e de marca. Ele é lido da linha de copyright do LICENSE, para não repetir aqui.
ARQUIVOS_DO_TITULAR = frozenset(
    {"LICENSE", "TRADEMARKS.md", "README.md", "README.pt-BR.md", "THIRD-PARTY-NOTICES.md"}
)


def titular(raiz: Path) -> str | None:
    """Nome da linha "Copyright (C) AAAA Nome" do LICENSE, se houver."""
    try:
        texto = (raiz / "LICENSE").read_text(encoding="utf-8")
    except OSError:
        return None
    achado = re.search(r"^Copyright \(C\) \d{4} (.+?)\s*$", texto, re.MULTILINE)
    return achado.group(1) if achado else None


def repositorio_oficial(raiz: Path) -> str | None:
    """Dono/nome do repositório público, lido de `REPOSITORIO_OFICIAL` no backend.

    O endereço do repositório oficial é público por definição: ele vale em qualquer arquivo.
    """
    try:
        texto = (raiz / "backend" / "skyle" / "atualizacao.py").read_text(encoding="utf-8")
    except OSError:
        return None
    achado = re.search(r'^REPOSITORIO_OFICIAL = "([^"]+)"', texto, re.MULTILINE)
    return achado.group(1) if achado else None


def verificar(raiz: Path, termos: list[str]) -> list[str]:
    """Examina arquivos versionados e novos não ignorados, sem seguir links."""
    nome_titular = titular(raiz)
    repositorio = repositorio_oficial(raiz)
    arquivos = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z"],
        cwd=raiz, check=True, capture_output=True,
    ).stdout.decode("utf-8").split("\0")
    achados = []
    for nome in sorted(set(arquivos)):
        # Evidências antigas e histórico ficam para a etapa de Publicação.
        if not nome or nome in RELATORIOS_HISTORICOS:
            continue
        if nome in INTEGRACOES_LOCAIS_GERADAS:
            print(f"Aviso: integração local gerada por ferramenta externa ignorada: {nome}")
            continue
        caminho = raiz / nome
        if any(termo.casefold() in nome.casefold() for termo in termos):
            achados.append(f"{nome}:0")
        if caminho.is_symlink():
            continue
        try:
            texto = caminho.read_text(encoding="utf-8")
        except (UnicodeError, OSError):
            continue
        for numero, linha in enumerate(texto.splitlines(), 1):
            if nome_titular and nome in ARQUIVOS_DO_TITULAR:
                linha = re.sub(re.escape(nome_titular), "", linha, flags=re.IGNORECASE)
            if repositorio:
                linha = re.sub(re.escape(repositorio), "", linha, flags=re.IGNORECASE)
            if any(termo.casefold() in linha.casefold() for termo in termos):
                achados.append(f"{nome}:{numero}")
    return achados


def main() -> int:
    """Lista ausente ou inválida também é falha; não há falso sucesso sem termos."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--termos", type=Path, default=Path(".skyle-termos-pessoais.local.json"))
    parser.add_argument(
        "--termos-env",
        help="variável de ambiente com a lista em JSON (no CI, um segredo do repositório)",
    )
    args = parser.parse_args()
    try:
        if args.termos_env:
            texto = os.environ.get(args.termos_env, "")
            if not texto.strip():
                # PRs de forks não recebem segredos: a verificação fica para o merge.
                print(f"{args.termos_env} vazia: verificação de dados pessoais pulada.")
                return 0
        else:
            texto = args.termos.read_text(encoding="utf-8")
        termos = json.loads(texto)
    except (OSError, ValueError):
        print("Configure a lista local de termos usando .skyle-termos-pessoais.example.json.")
        return 2
    if not isinstance(termos, list) or not termos or any(
        not isinstance(termo, str) or not termo.strip() for termo in termos
    ):
        print("A lista local deve conter termos de texto não vazios.")
        return 2
    achados = verificar(Path(__file__).resolve().parents[1], termos)
    if achados:
        print("Termo privado encontrado (conteúdo omitido):\n" + "\n".join(achados))
        return 1
    print("Verificação de dados pessoais: ok.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
