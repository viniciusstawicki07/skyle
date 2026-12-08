# SPDX-License-Identifier: AGPL-3.0-or-later
"""Leitura do CHANGELOG.md (Keep a Changelog) para a linha do tempo.

As entradas citam os cards como `(#24)`, ou `(SK-24)` num projeto com prefixo; o número
vira um link para o card.
As verificações (formato, versões, atraso...) ficam em `skyle.verificacao`.

Fase 16: o título `[Não lançado]` (e sinônimos) e as categorias em português são
lidos como o padrão em inglês (`[Unreleased]`, Added, Changed...).
"""

from __future__ import annotations

import re
import unicodedata
from typing import Literal

from pydantic import BaseModel, Field

from skyle import referencias

Idioma = Literal["en", "pt"]

_VERSAO = re.compile(
    r"^##\s+(?:\[(?P<entre>[^\]]+)\]|(?P<nome>\S+))"
    r"(?:\s*[-–—]\s*(?P<data>\d{4}-\d{2}-\d{2}))?"
)
_GRUPO = re.compile(r"^###\s+(?P<nome>.+?)\s*$")
_ITEM = re.compile(r"^(?P<recuo>\s*)[-*+]\s+(?P<texto>.*)$")
_REFERENCIA_DE_LINK = re.compile(r"^\[[^\]]+\]:\s")


def _chave(texto: str) -> str:
    """Minúsculas, sem acentos e com espaços simples: `Não  Lançado` → `nao lancado`."""
    sem_acento = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return " ".join(sem_acento.split()).casefold()


ABERTAS: dict[str, Idioma] = {
    "unreleased": "en",
    "nao lancado": "pt",
    "nao publicado": "pt",
    "nao lancada": "pt",
}
CATEGORIAS = ("Added", "Changed", "Deprecated", "Removed", "Fixed", "Security")
SINONIMOS_CATEGORIA: dict[str, str] = {
    "adicionado": "Added",
    "alterado": "Changed",
    "modificado": "Changed",
    "obsoleto": "Deprecated",
    "descontinuado": "Deprecated",
    "removido": "Removed",
    "corrigido": "Fixed",
    "seguranca": "Security",
}


def secao_aberta(nome: str) -> Idioma | None:
    """Idioma do título da seção aberta (`Unreleased`, `Não lançado`...); None se for versão."""
    return ABERTAS.get(_chave(nome))


def categoria(nome: str) -> tuple[str, Idioma | None]:
    """Nome padrão da categoria e o idioma em que ela foi escrita (None se fora do padrão)."""
    chave = _chave(nome)
    for padrao in CATEGORIAS:
        if chave == padrao.casefold():
            return padrao, "en"
    if chave in SINONIMOS_CATEGORIA:
        return SINONIMOS_CATEGORIA[chave], "pt"
    return nome, None


class ItemChangelog(BaseModel):
    """Uma entrada; `cards` são os números citados como (#N), ou (SK-N) com prefixo.

    Só para a verificação (fora da API): `cards_sem_prefixo` são os `#N` citados num projeto
    com prefixo (cards antigos ou issues) e `linha` é a entrada como está no arquivo.
    """

    texto: str
    cards: list[int]
    cards_sem_prefixo: list[int] = Field(default_factory=list, exclude=True)
    linha: str = Field(default="", exclude=True)


class GrupoChangelog(BaseModel):
    """Categoria da versão (Added, Changed, Fixed...)."""

    nome: str
    itens: list[ItemChangelog]


class VersaoChangelog(BaseModel):
    """Seção `## [X.Y.Z] - data` (ou `[Unreleased]`, com `versao` nula)."""

    nome: str
    versao: str | None
    data: str | None
    tag: bool
    grupos: list[GrupoChangelog]


def _item(texto: str, prefixo: str | None) -> ItemChangelog:
    # `(#24)`, `(#24, #25)`, `(#12 #13 #14)` ou, com prefixo, `(SK-24)` (veja `referencias`).
    cards = [
        numero
        for grupo in referencias.lista_entre_parenteses(prefixo).findall(texto)
        for numero in referencias.numeros(grupo, prefixo)
    ]
    antigos: list[int] = []
    if referencias.normalizar(prefixo):
        antigos = [
            numero
            for grupo in referencias.lista_entre_parenteses(prefixo).findall(texto)
            for numero in referencias.numeros(grupo, None)
        ]
    return ItemChangelog(
        texto=referencias.lista_no_fim(prefixo).sub("", texto).strip(),
        cards=list(dict.fromkeys(cards)),
        cards_sem_prefixo=list(dict.fromkeys(antigos)),
        linha=f"- {texto.strip()}",
    )


def ler_changelog(
    texto: str, tags: set[str] | None = None, prefixo: str | None = None
) -> list[VersaoChangelog]:
    """Versões do arquivo, na ordem em que aparecem (a mais nova primeiro).

    `prefixo` é o prefixo dos cards do projeto: com ele, as entradas citam `(SK-24)`.
    """
    tags = tags or set()
    versoes: list[VersaoChangelog] = []
    grupo: GrupoChangelog | None = None
    linhas_do_item: list[str] | None = None

    def fechar_item() -> None:
        nonlocal linhas_do_item
        if linhas_do_item is not None and grupo is not None:
            grupo.itens.append(_item(" ".join(linhas_do_item), prefixo))
        linhas_do_item = None

    for linha in texto.splitlines():
        conteudo = linha.strip()
        if conteudo.startswith("<!--") or _REFERENCIA_DE_LINK.match(conteudo):
            continue
        if versao := _VERSAO.match(linha):
            fechar_item()
            nome = (versao["entre"] or versao["nome"]).strip()
            numero = None if secao_aberta(nome) else nome.removeprefix("v")
            versoes.append(
                VersaoChangelog(
                    nome="Unreleased" if numero is None else numero,
                    versao=numero,
                    data=versao["data"],
                    tag=numero is not None and bool({numero, f"v{numero}"} & tags),
                    grupos=[],
                )
            )
            grupo = None
            continue
        if not versoes:
            continue
        if titulo := _GRUPO.match(linha):
            fechar_item()
            grupo = GrupoChangelog(nome=categoria(titulo["nome"])[0], itens=[])
            versoes[-1].grupos.append(grupo)
            continue
        item = _ITEM.match(linha)
        if item and len(item["recuo"]) < 2:
            fechar_item()
            if grupo is None:
                grupo = GrupoChangelog(nome="", itens=[])
                versoes[-1].grupos.append(grupo)
            linhas_do_item = [item["texto"].strip()]
        elif conteudo and linhas_do_item is not None:
            # Continuação da entrada (linha quebrada ou subitem recuado).
            linhas_do_item.append(item["texto"].strip() if item else conteudo)
        elif not conteudo:
            fechar_item()
    fechar_item()
    return versoes
