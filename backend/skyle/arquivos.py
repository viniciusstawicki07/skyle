# SPDX-License-Identifier: AGPL-3.0-or-later
"""Arquivos que o Skyle grava na pasta do projeto.

O `AGENTS.md` e o `CLAUDE.md` podem ser editados por outras ferramentas. O
Skyle só mexe no trecho entre os seus marcadores e nunca sobrescreve o resto
do arquivo; rodar de novo substitui o bloco em vez de duplicar.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import StrEnum
from importlib import resources
from pathlib import Path

from skyle import git
from skyle.caminhos import CaminhoRecusado, esta_dentro

MARCA_INICIO = "<!-- skyle:start -->"
MARCA_FIM = "<!-- skyle:end -->"
IMPORT_AGENTS = "@AGENTS.md"
_BLOCO = re.compile(re.escape(MARCA_INICIO) + r".*?" + re.escape(MARCA_FIM), re.DOTALL)
_TITULO_SKYLE = re.compile(r"^## Skyle \(projeto: ([^)]+)\)", re.MULTILINE)
_LIMITE_DE_LEITURA = 1_000_000
MODELOS_PIPELINE = {
    "generico": "AGENTS-bloco.md",
    "stawix-pipeline": "AGENTS-stawix-pipeline.md",
}


class Arquivo(StrEnum):
    """Arquivos que o Skyle sabe criar ou completar."""

    SKYLE_TOML = ".skyle.toml"
    AGENTS = "AGENTS.md"
    CLAUDE = "CLAUDE.md"
    CHANGELOG = "CHANGELOG.md"


class Acao(StrEnum):
    """O que acontece com o arquivo ao gravar."""

    CRIAR = "criar"
    ATUALIZAR = "atualizar"
    NADA = "nada"


@dataclass(frozen=True)
class Plano:
    """Ação prevista para um arquivo e o conteúdo final dele."""

    arquivo: Arquivo
    acao: Acao
    motivo: str
    conteudo: str


def _modelo(nome: str) -> str:
    return resources.files("skyle.modelos").joinpath(nome).read_text(encoding="utf-8")


def bloco_agents(
    slug: str, componente: str | None = None, modelo_pipeline: str = "generico"
) -> str:
    """Modelo neutro por padrão; Stawix é uma escolha explícita do projeto."""
    if modelo_pipeline not in MODELOS_PIPELINE:
        raise ValueError("modelo de pipeline desconhecido")
    nome = MODELOS_PIPELINE[modelo_pipeline]
    bloco = _modelo(nome).replace("<slug-do-projeto>", slug).strip()
    if componente:
        bloco += (
            f"\n- Componente deste repositório: `{componente}`. Passe "
            f'`componente="{componente}"` no `skyle_start` e no `skyle_done`.'
        )
    return bloco


def conteudo_skyle_toml(slug: str, componente: str | None = None) -> str:
    """`.skyle.toml`: liga a pasta ao projeto (e ao componente, no multirepo) no Skyle."""
    texto = (
        "# Liga esta pasta a um projeto do Skyle. Gerado pelo Skyle; pode ir para o git.\n"
        f'projeto = "{slug}"\n'
    )
    return texto + (f'componente = "{componente}"\n' if componente else "")


def ler_texto(caminho: Path) -> str | None:
    """Conteúdo do arquivo mantendo as quebras de linha; None se não existir."""
    try:
        with caminho.open(encoding="utf-8", errors="replace", newline="") as arquivo:
            return arquivo.read(_LIMITE_DE_LEITURA)
    except (FileNotFoundError, IsADirectoryError, NotADirectoryError):
        return None


def aplicar_bloco(texto: str, conteudo: str) -> str:
    """Põe `conteudo` entre os marcadores do Skyle, sem tocar no resto.

    Com os marcadores presentes, troca só o que está entre eles; sem eles,
    acrescenta o bloco no fim. Mantém o fim de linha do arquivo (LF ou CRLF).
    """
    quebra = "\r\n" if "\r\n" in texto else "\n"
    bloco = quebra.join([MARCA_INICIO, *conteudo.splitlines(), MARCA_FIM])
    if _BLOCO.search(texto):
        return _BLOCO.sub(lambda _: bloco, texto, count=1)
    if not texto.strip():
        return bloco + quebra
    if texto.endswith(quebra * 2):
        separador = ""
    elif texto.endswith(quebra):
        separador = quebra
    else:
        separador = quebra * 2
    return texto + separador + bloco + quebra


def _fora_do_bloco(texto: str) -> str:
    return _BLOCO.sub("", texto)


def slug_no_agents(texto: str) -> str | None:
    """Slug do bloco `## Skyle (projeto: <slug>)`, se houver."""
    achado = _TITULO_SKYLE.search(texto)
    return achado[1].strip() if achado else None


def importa_agents(texto: str) -> bool:
    """Se o CLAUDE.md já tem a linha `@AGENTS.md`."""
    return any(linha.strip() == IMPORT_AGENTS for linha in texto.splitlines())


def _plano_bloco(arquivo: Arquivo, atual: str, conteudo: str, motivo_novo: str) -> Plano:
    """Plano de um arquivo existente que recebe (ou já tem) o bloco do Skyle."""
    novo = aplicar_bloco(atual, conteudo)
    if _BLOCO.search(atual) is None:
        return Plano(arquivo, Acao.ATUALIZAR, motivo_novo, novo)
    if novo == atual:
        return Plano(arquivo, Acao.NADA, "já está em dia", atual)
    return Plano(arquivo, Acao.ATUALIZAR, "bloco do Skyle atualizado", novo)


def _plano_skyle_toml(
    atual: str | None, slug: str, _nome: str, componente: str | None, _modelo_pipeline: str | None
) -> Plano:
    novo = conteudo_skyle_toml(slug, componente)
    if atual is None:
        return Plano(Arquivo.SKYLE_TOML, Acao.CRIAR, "liga a pasta a este projeto no Skyle", novo)
    if novo == atual:
        return Plano(Arquivo.SKYLE_TOML, Acao.NADA, "já está em dia", atual)
    return Plano(Arquivo.SKYLE_TOML, Acao.ATUALIZAR, "passa a apontar para este projeto", novo)


def _plano_agents(
    atual: str | None, slug: str, nome: str, componente: str | None, modelo_pipeline: str | None
) -> Plano:
    # Sem escolha explícita, preservar o modelo antigo e o conteúdo já instalado.
    if (modelo_pipeline is None and atual and "stawix-pipeline" in atual
            and slug_no_agents(atual) == slug):
        return Plano(Arquivo.AGENTS, Acao.NADA, "modelo Stawix existente preservado", atual)
    bloco = bloco_agents(slug, componente, modelo_pipeline or "generico")
    if atual is None:
        novo = f"# {nome}\n\n" + aplicar_bloco("", bloco)
        return Plano(
            Arquivo.AGENTS, Acao.CRIAR, "com a rotina de fim de tarefa (Claude e Codex)", novo
        )
    if slug_no_agents(_fora_do_bloco(atual)):
        return Plano(Arquivo.AGENTS, Acao.NADA, "já tem um bloco do Skyle escrito à mão", atual)
    return _plano_bloco(Arquivo.AGENTS, atual, bloco, "recebe o bloco do Skyle no fim")


def _plano_claude(
    atual: str | None, _slug: str, _nome: str, _componente: str | None, _modelo_pipeline: str | None
) -> Plano:
    if atual is None:
        novo = aplicar_bloco("", IMPORT_AGENTS)
        return Plano(Arquivo.CLAUDE, Acao.CRIAR, "uma linha importando o AGENTS.md", novo)
    if importa_agents(_fora_do_bloco(atual)):
        return Plano(Arquivo.CLAUDE, Acao.NADA, "já importa o AGENTS.md", atual)
    return _plano_bloco(Arquivo.CLAUDE, atual, IMPORT_AGENTS, "recebe a linha @AGENTS.md")


def _plano_changelog(
    atual: str | None, _slug: str, _nome: str, _componente: str | None, _modelo_pipeline: str | None
) -> Plano:
    if atual is not None:
        return Plano(Arquivo.CHANGELOG, Acao.NADA, "já existe; o Skyle não altera", atual)
    novo = _modelo("CHANGELOG.md")
    return Plano(Arquivo.CHANGELOG, Acao.CRIAR, "vazio, no formato Keep a Changelog", novo)


_PLANOS = {
    Arquivo.SKYLE_TOML: _plano_skyle_toml,
    Arquivo.AGENTS: _plano_agents,
    Arquivo.CLAUDE: _plano_claude,
    Arquivo.CHANGELOG: _plano_changelog,
}


def planejar(  # pylint: disable=too-many-positional-arguments
    pasta: Path, arquivo: Arquivo, slug: str, nome: str, componente: str | None = None,
    modelo_pipeline: str | None = None,
) -> Plano:
    """O que gravar em `arquivo`, sem gravar nada."""
    return _PLANOS[arquivo](ler_texto(pasta / arquivo), slug, nome, componente, modelo_pipeline)


def planejar_todos(
    pasta: Path, slug: str, nome: str, componente: str | None = None
) -> list[Plano]:
    """Plano de cada arquivo conhecido, na ordem de exibição."""
    return [planejar(pasta, arquivo, slug, nome, componente) for arquivo in Arquivo]


def gravar(  # pylint: disable=too-many-arguments,too-many-positional-arguments
    pasta: Path,
    arquivos: list[Arquivo],
    slug: str,
    nome: str,
    dentro_de: Path | None = None,
    componente: str | None = None,
    modelo_pipeline: str | None = None,
) -> list[Plano]:
    """Grava os arquivos escolhidos. Com `dentro_de`, recusa destinos fora dela
    (um arquivo que seja link para fora da pasta raiz, por exemplo)."""
    planos = [
        planejar(pasta, arquivo, slug, nome, componente, modelo_pipeline)
        for arquivo in dict.fromkeys(arquivos)
    ]
    for plano in planos:
        destino = pasta / plano.arquivo
        if dentro_de is not None and not esta_dentro(destino.resolve(), dentro_de):
            raise CaminhoRecusado(f"{plano.arquivo} aponta para fora da pasta raiz")
    for plano in planos:
        if plano.acao != Acao.NADA:
            with (pasta / plano.arquivo).open("w", encoding="utf-8", newline="") as saida:
                saida.write(plano.conteudo)
    return planos


def criar_pasta(pasta: Path, iniciar_git: bool) -> bool:
    """Cria a pasta (que não pode existir) e, se pedido, roda `git init`.

    Devolve se o git foi iniciado.
    """
    pasta.mkdir()
    return git.iniciar(pasta) if iniciar_git else False
