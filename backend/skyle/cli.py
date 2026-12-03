# SPDX-License-Identifier: AGPL-3.0-or-later
"""CLI `skyle`: `skyle init` cadastra a pasta atual no Skyle; `skyle backup` e
`skyle restaurar` cuidam do backup local (veja docs/guia/backup.md).

Faz a mesma detecção da interface, pergunta workspace e slug, cadastra pela
API (token em SKYLE_TOKEN) e grava os mesmos arquivos. Nenhum commit é feito.

Multirepo (fase 15): rodado numa pasta que não é repositório mas contém repositórios,
sugere cadastrá-los como componentes do projeto e grava o `.skyle.toml` e o bloco do
AGENTS.md em cada um (mesmo slug de projeto e o nome do componente).
"""

from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from pathlib import Path, PureWindowsPath

import click
import typer

from skyle import arquivos
from skyle.backup.cli import backup as comando_backup
from skyle.backup.cli import restaurar as comando_restaurar
from skyle.deteccao import Deteccao, RepositorioDetectado, detectar

SERVIDOR_PADRAO = "http://127.0.0.1:8420"
_SLUG = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")

app = typer.Typer(
    help="Skyle pelo terminal.",
    no_args_is_help=True,
    add_completion=False,
    pretty_exceptions_enable=False,
)


class ErroDaApi(Exception):
    """Resposta de erro do servidor, com a mensagem de uma linha."""

    def __init__(self, status: int, mensagem: str) -> None:
        super().__init__(mensagem)
        self.status = status


def requisitar(
    servidor: str, token: str, metodo: str, caminho: str, corpo: dict | None = None
) -> object:
    """Chama a API do Skyle e devolve o JSON da resposta."""
    if not servidor.startswith(("http://", "https://")):
        raise ErroDaApi(0, f"endereço inválido: {servidor}")
    dados = json.dumps(corpo).encode() if corpo is not None else None
    pedido = urllib.request.Request(  # endereço validado acima (só http/https)
        servidor.rstrip("/") + caminho,
        data=dados,
        method=metodo,
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(pedido, timeout=10) as resposta:  # nosec B310
            return json.loads(resposta.read() or b"null")
    except urllib.error.HTTPError as erro:
        try:
            detalhe = json.loads(erro.read()).get("detail")
        except ValueError:
            detalhe = None
        mensagem = detalhe if isinstance(detalhe, str) else f"erro {erro.code}"
        raise ErroDaApi(erro.code, mensagem) from erro
    except urllib.error.URLError as erro:
        raise ErroDaApi(0, f"Skyle fora do ar em {servidor} ({erro.reason})") from erro


def _sair(mensagem: str) -> None:
    typer.secho(f"erro: {mensagem}", fg=typer.colors.RED, err=True)
    raise typer.Exit(1)


def _linhas_da_deteccao(deteccao: Deteccao) -> list[tuple[bool, str, str]]:
    """(ok, rótulo, valor) de cada item detectado, como no modal da interface."""
    if deteccao.remoto:
        repositorio = deteccao.remoto
    else:
        repositorio = "git sem remoto" if deteccao.git else "sem git"
    versao = " · ".join(
        filter(
            None,
            [
                deteccao.versao and f"{deteccao.versao} ({deteccao.manifesto})",
                deteccao.tag and f"tag {deteccao.tag}",
            ],
        )
    )
    if deteccao.changelog:
        changelog = "Keep a Changelog" if deteccao.changelog_keep else "encontrado"
    else:
        changelog = "não existe"
    return [
        (deteccao.remoto is not None, "Repositório", repositorio),
        (
            deteccao.stack is not None,
            "Stack",
            f"{deteccao.stack or 'não identificada'} → ilha {deteccao.tipo}",
        ),
        (bool(versao), "Versão", versao or "não encontrada"),
        (deteccao.changelog, "CHANGELOG", changelog),
        (deteccao.agents, "AGENTS.md", "encontrado" if deteccao.agents else "não existe"),
    ]


def _mostrar_deteccao(pasta: Path, deteccao: Deteccao) -> None:
    typer.echo(f"Pasta {pasta}")
    for ok, rotulo, valor in _linhas_da_deteccao(deteccao):
        cor = typer.colors.GREEN if ok else typer.colors.YELLOW
        marca = typer.style("✓" if ok else "!", fg=cor)
        typer.echo(f"  {marca} {rotulo:<12} {valor}")


def _escolher_componentes(deteccao: Deteccao, sim: bool) -> list[RepositorioDetectado]:
    """Repositórios que viram componentes (todos com --sim; senão, pergunta)."""
    if not deteccao.repositorios:
        return []
    quantos = len(deteccao.repositorios)
    typer.echo(f"Detectei {quantos} repositório{'s' if quantos > 1 else ''}:")
    for repositorio in deteccao.repositorios:
        versao = repositorio.versao and f"{repositorio.versao} ({repositorio.manifesto})"
        rotulo = f"{repositorio.caminho} → {repositorio.nome_sugerido}"
        typer.echo(f"  - {rotulo} · {versao or 'sem versão'}")
    if not sim and not typer.confirm("Cadastrar como componentes deste projeto?", True):
        return []
    if sim:
        return list(deteccao.repositorios)
    return [
        r for r in deteccao.repositorios if typer.confirm(f"Incluir {r.caminho}?", True)
    ]


def _planos_dos_componentes(
    pasta: Path, componentes: list[RepositorioDetectado], slug: str, nome: str, sim: bool
) -> list[tuple[Path, str, list[arquivos.Arquivo]]]:
    """(pasta, componente, arquivos) a gravar em cada repositório componente."""
    gravar = []
    for componente in componentes:
        destino = pasta / componente.caminho
        escolhidos = [
            p.arquivo
            for p in arquivos.planejar_todos(destino, slug, nome, componente.nome_sugerido)
            if p.acao != arquivos.Acao.NADA
            and p.arquivo != arquivos.Arquivo.CHANGELOG
            and (
                sim
                or typer.confirm(
                    f"{componente.caminho}: {p.acao} {p.arquivo} ({p.motivo})?", True
                )
            )
        ]
        gravar.append((destino, componente.nome_sugerido, escolhidos))
    return gravar


def _escolher_workspace(workspaces: list[dict], escolha: str | None, sim: bool) -> dict:
    if not workspaces:
        _sair("nenhum workspace no Skyle; crie um na interface primeiro")
    if escolha:
        for workspace in workspaces:
            mesmo_nome = escolha.casefold() == workspace["nome"].casefold()
            if escolha == str(workspace["id"]) or mesmo_nome:
                return workspace
        _sair(f"workspace {escolha} não existe")
    if len(workspaces) == 1 or sim:
        return workspaces[0]
    for indice, workspace in enumerate(workspaces, start=1):
        typer.echo(f"  {indice}. {workspace['nome']}")
    numero = typer.prompt("Workspace", default=1, type=click.IntRange(1, len(workspaces)))
    return workspaces[numero - 1]


def _mesma_pasta(salva: str | None, atual: str) -> bool:
    """Compara caminhos do host; no Windows, sem diferenciar maiúsculas."""
    if salva is None:
        return False
    if os.name == "nt":
        return PureWindowsPath(salva) == PureWindowsPath(atual)
    return Path(salva) == Path(atual)


def _cadastrar(servidor: str, token: str, corpo: dict) -> bool:
    """Cria o projeto; devolve False se ele já existia nesta mesma pasta."""
    try:
        requisitar(servidor, token, "POST", "/api/projetos", corpo)
        return True
    except ErroDaApi as erro:
        if erro.status != 409:
            raise
        existente = requisitar(servidor, token, "GET", f"/api/projetos/{corpo['slug']}")
        if isinstance(existente, dict) and _mesma_pasta(
            existente.get("pasta_host"), corpo["pasta_host"]
        ):
            return False
        raise


@app.callback()
def principal() -> None:
    """Painel visual e auto-hospedado de projetos."""


@app.command()
def init(  # pylint: disable=too-many-locals,too-many-branches
    workspace: str | None = typer.Option(None, help="Nome ou id do workspace."),
    slug: str | None = typer.Option(None, help="Slug do projeto (usado no AGENTS.md)."),
    nome: str | None = typer.Option(None, help="Nome exibido no painel."),
    servidor: str = typer.Option(SERVIDOR_PADRAO, envvar="SKYLE_URL", help="Endereço do Skyle."),
    sim: bool = typer.Option(False, "--sim", "-y", help="Aceita as sugestões sem perguntar."),
) -> None:
    """Cadastra a pasta atual no Skyle e grava .skyle.toml, AGENTS.md e CLAUDE.md."""
    token = os.environ.get("SKYLE_TOKEN", "").strip()
    if not token:
        _sair("defina a variável SKYLE_TOKEN com o token do Skyle")
    pasta = Path.cwd().resolve()
    deteccao = detectar(pasta)
    _mostrar_deteccao(pasta, deteccao)

    try:
        workspaces = requisitar(servidor, token, "GET", "/api/workspaces")
        escolhido = _escolher_workspace(
            workspaces if isinstance(workspaces, list) else [], workspace, sim
        )
        if not slug:
            slug = deteccao.slug_sugerido
            if not sim:
                slug = typer.prompt("Slug", default=slug)
        if not _SLUG.match(slug):
            _sair(f"slug inválido: {slug} (use letras minúsculas, números e hífens)")
        if not nome:
            nome = deteccao.nome_sugerido
            if not sim:
                nome = typer.prompt("Nome", default=nome)
        componentes = _escolher_componentes(deteccao, sim)
        if componentes:
            # A pasta de cima não é repositório: os arquivos vão em cada componente.
            escolhidos = []
            por_componente = _planos_dos_componentes(pasta, componentes, slug, nome, sim)
        else:
            planos = arquivos.planejar_todos(pasta, slug, nome)
            escolhidos = [
                p.arquivo
                for p in planos
                if p.acao != arquivos.Acao.NADA
                and (sim or typer.confirm(f"{p.acao.capitalize()} {p.arquivo} ({p.motivo})?", True))
            ]
            por_componente = []
        corpo = {
            "workspace_id": escolhido["id"],
            "slug": slug,
            "nome": nome,
            "tipo": deteccao.tipo,
            "modo": "pasta",
            "pasta_host": str(pasta),
            "repo_url": deteccao.remoto,
            "versao": deteccao.versao,
        }
        if componentes:
            corpo["componentes"] = [
                {
                    "nome": c.nome_sugerido,
                    "tipo": c.tipo,
                    "pasta_host": str(pasta / c.caminho),
                    "repo_url": c.remoto,
                    "manifesto_versao": c.manifesto,
                    "versao": c.versao,
                }
                for c in componentes
            ]
        novo = _cadastrar(servidor, token, corpo)
    except ErroDaApi as erro:
        _sair(str(erro))

    gravados = arquivos.gravar(pasta, escolhidos, slug, nome)
    for destino, componente, lista in por_componente:
        for plano in arquivos.gravar(destino, lista, slug, nome, componente=componente):
            if plano.acao != arquivos.Acao.NADA:
                typer.echo(f"  {plano.acao}: {destino.name}/{plano.arquivo}")
    situacao = "cadastrado" if novo else "já estava cadastrado nesta pasta"
    typer.echo(f"ok {slug} · {situacao} em {escolhido['nome']}")
    for plano in gravados:
        typer.echo(f"  {plano.acao}: {plano.arquivo}")
    alterados = [str(p.arquivo) for p in gravados if p.acao != arquivos.Acao.NADA]
    if alterados:
        typer.echo("Nenhum commit foi feito. Para commitar:")
        typer.echo(f"  git add {' '.join(alterados)}")
        typer.echo('  git commit -m "chore: liga o projeto ao Skyle"')


app.command("backup")(comando_backup)
app.command("restaurar")(comando_restaurar)
