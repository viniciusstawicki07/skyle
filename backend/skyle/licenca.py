# SPDX-License-Identifier: AGPL-3.0-or-later
"""Licença do Skyle e onde fica o código-fonte desta versão.

A AGPL pede que quem usa o programa, inclusive pela rede, tenha acesso ao código-fonte
correspondente; a tela Configurações › Sobre mostra a licença e o link.
"""

from __future__ import annotations

LICENCA = "AGPL-3.0-or-later"
# Servidos pelo próprio Skyle, sem token, ao lado do README.
ARQUIVOS_PUBLICOS = ("LICENSE", "TRADEMARKS.md", "THIRD-PARTY-NOTICES.md")


def url_codigo_fonte(repositorio: str, versao: str) -> str | None:
    """Código desta versão no GitHub (a tag vX.Y.Z), ou None sem repositório.

    Usa só o repositório oficial (`atualizacao.REPOSITORIO_OFICIAL`): quem fizer um fork
    troca esse valor, e o link passa a apontar para o código do fork.
    """
    repositorio = repositorio.strip().strip("/")
    if not repositorio:
        return None
    versao = versao.strip()
    if not versao or versao.startswith("0.0.0") or "dev" in versao:
        return f"https://github.com/{repositorio}"
    return f"https://github.com/{repositorio}/tree/v{versao}"
