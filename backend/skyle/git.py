# SPDX-License-Identifier: AGPL-3.0-or-later
"""Chamadas ao git: leitura de remoto, tags, branch e log, e `git init`. Nunca commit.

Sem rede: nada aqui faz `fetch`. O estado do remoto é o que o repositório
local já conhece.
"""

from __future__ import annotations

import re
import shutil
# Só o executável do git, com argumentos fixos e sem shell.
import subprocess  # nosec B404
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

_TEMPO_LIMITE = 10
# No Windows, um app sem console (o desktop) abriria uma janela de console a cada chamada
# do git. CREATE_NO_WINDOW só existe no Windows; nos outros sistemas vale 0 (nada muda).
_SEM_JANELA = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_SSH = re.compile(r"^(?:ssh://)?[\w.-]+@([^:/]+)(?::\d+)?[:/](.+?)(?:\.git)?/?$")
_HTTP = re.compile(r"^https?://(?:[^@/]+@)?([^/]+)/(.+?)(?:\.git)?/?$")
_HASH = re.compile(r"^[0-9a-f]{7,64}$")

# Separadores do `git log --format`: unidade (campo) e registro (commit).
_CAMPO = "\x1f"
_REGISTRO = "\x1e"
_FORMATO_LOG = _CAMPO.join(("%H", "%h", "%an", "%aI", "%P", "%D", "%B")) + _REGISTRO

# Pastas em que o git pode confiar mesmo com outro dono (ver `configurar_raiz`).
_raizes_seguras: tuple[Path, ...] = ()


def configurar_raiz(raiz: Path | None) -> None:
    """Define a pasta raiz montada, a única em que `safe.directory` é liberado.

    No container, as pastas montadas pertencem a outro usuário e o git recusa
    lê-las ("dubious ownership"). Em vez de `safe.directory=*`, o Skyle libera
    só a raiz (`/projetos/*`, git 2.46+) e a própria pasta lida, quando ela está
    dentro da raiz (para versões mais antigas do git).
    """
    global _raizes_seguras  # pylint: disable=global-statement
    _raizes_seguras = (raiz.resolve(),) if raiz is not None else ()


def _dentro_da_raiz(pasta: Path) -> bool:
    return any(pasta == raiz or raiz in pasta.parents for raiz in _raizes_seguras)


def _opcoes_seguranca(pasta: Path | None) -> list[str]:
    opcoes: list[str] = []
    for raiz in _raizes_seguras:
        opcoes += ["-c", f"safe.directory={raiz.as_posix()}/*"]
    if pasta is not None:
        real = pasta.resolve()
        if _dentro_da_raiz(real):
            opcoes += ["-c", f"safe.directory={real.as_posix()}"]
    return opcoes


def _git(*argumentos: str, pasta: Path | None = None) -> str | None:
    """Roda o git (na `pasta`, se informada) e devolve a saída sem espaços nas pontas.

    None se falhar, se passar do tempo limite ou se o git não existir.
    """
    executavel = shutil.which("git")
    if executavel is None:
        return None
    comando = [executavel, *_opcoes_seguranca(pasta)]
    if pasta is not None:
        comando += ["-C", str(pasta)]
    try:
        resultado = subprocess.run(  # nosec B603
            [*comando, *argumentos],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=_TEMPO_LIMITE,
            check=False,
            stdin=subprocess.DEVNULL,
            creationflags=_SEM_JANELA,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    return resultado.stdout.strip() if resultado.returncode == 0 else None


def normalizar_remoto(url: str) -> str | None:
    """URL do remoto em https, sem usuário nem token; None se não for web.

    `git@github.com:stawix/skyle.git` → `https://github.com/stawix/skyle`.
    """
    texto = url.strip()
    for padrao in (_HTTP, _SSH):
        achado = padrao.match(texto)
        if achado:
            return f"https://{achado[1]}/{achado[2]}"
    return None


def remoto(pasta: Path) -> str | None:
    """Remoto `origin` (ou o primeiro que houver), normalizado."""
    nomes = (_git("remote", pasta=pasta) or "").split()
    if not nomes:
        return None
    escolhido = "origin" if "origin" in nomes else nomes[0]
    url = _git("remote", "get-url", escolhido, pasta=pasta)
    return normalizar_remoto(url) if url else None


def ultima_tag(pasta: Path) -> str | None:
    """Tag mais recente alcançável a partir do HEAD."""
    return _git("describe", "--tags", "--abbrev=0", pasta=pasta) or None


def tags(pasta: Path) -> set[str]:
    """Todas as tags do repositório."""
    return tags_observadas(pasta) or set()


def tags_observadas(pasta: Path) -> set[str] | None:
    """Todas as tags, ou `None` se o git não conseguiu consultar o repositório."""
    resultado = _git("tag", "--list", pasta=pasta)
    return set(resultado.split()) if resultado is not None else None


def iniciar(pasta: Path) -> bool:
    """`git init` com a branch main. Não faz commit."""
    return _git("init", "-q", "--initial-branch=main", str(pasta)) is not None


def eh_repositorio(pasta: Path) -> bool:
    """Se a pasta está dentro de um repositório git que o Skyle consegue ler."""
    return _git("rev-parse", "--is-inside-work-tree", pasta=pasta) == "true"


def branch_atual(pasta: Path) -> str | None:
    """Nome da branch atual (vale também sem commits); hash curto se o HEAD estiver solto."""
    nome = _git("symbolic-ref", "--quiet", "--short", "HEAD", pasta=pasta)
    if nome:
        return nome
    return _git("rev-parse", "--short", "HEAD", pasta=pasta)


def branch_nomeado(pasta: Path) -> str | None:
    """Nome da branch atual; None com o HEAD solto."""
    return _git("symbolic-ref", "--quiet", "--short", "HEAD", pasta=pasta) or None


# Referências do branch principal, na ordem de preferência: a do remoto vem primeiro porque o
# merge de um pull request chega a ela antes de chegar à branch local.
_PRINCIPAIS = ("origin/main", "origin/master", "main", "master")


def branch_principal(pasta: Path) -> str | None:
    """Referência do branch principal (`origin/main`, `main`...), sem fetch; None sem uma."""
    padrao = _git("symbolic-ref", "--quiet", "--short", "refs/remotes/origin/HEAD", pasta=pasta)
    candidatos = (padrao, *_PRINCIPAIS) if padrao else _PRINCIPAIS
    for referencia in candidatos:
        if _git("rev-parse", "--verify", "--quiet", f"{referencia}^{{commit}}", pasta=pasta):
            return referencia
    return None


def hash_do_principal(pasta: Path) -> str | None:
    """Referência e hash do branch principal (para saber quando ele mudou)."""
    referencia = branch_principal(pasta)
    if referencia is None:
        return None
    return f"{referencia} {_git('rev-parse', '--verify', '--quiet', referencia, pasta=pasta)}"


def hash_do_head(pasta: Path) -> str | None:
    """Hash completo do HEAD; None num repositório sem commits."""
    return _git("rev-parse", "--verify", "--quiet", "HEAD^{commit}", pasta=pasta)


def commit_existe(pasta: Path, hash_: str) -> bool:
    """Se o commit ainda existe (pode ter sumido num rebase seguido de limpeza)."""
    if not _HASH.match(hash_):
        return False
    return _git("cat-file", "-e", f"{hash_}^{{commit}}", pasta=pasta) is not None


@dataclass(frozen=True)
class Divergencia:
    """Quanto a branch local está à frente e atrás da referência local do remoto."""

    referencia: str
    a_frente: int
    atras: int


def divergencia(pasta: Path) -> Divergencia | None:
    """À frente/atrás do upstream, pelo que o repositório já conhece (sem fetch)."""
    referencia = _git(
        "rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{upstream}", pasta=pasta
    )
    if not referencia:
        return None
    contagem = _git("rev-list", "--left-right", "--count", "@{upstream}...HEAD", pasta=pasta)
    if not contagem:
        return None
    atras, a_frente = (int(numero) for numero in contagem.split())
    return Divergencia(referencia=referencia, a_frente=a_frente, atras=atras)


@dataclass(frozen=True)
class CommitGit:
    """Um commit lido do `git log`."""

    hash: str
    hash_curto: str
    autor: str
    em: datetime
    pais: tuple[str, ...]
    tags: tuple[str, ...]
    mensagem: str

    @property
    def titulo(self) -> str:
        """Primeira linha da mensagem."""
        return self.mensagem.split("\n", 1)[0].strip()

    @property
    def merge(self) -> bool:
        """Commit de merge (mais de um pai)."""
        return len(self.pais) > 1


def _tags_das_referencias(texto: str) -> tuple[str, ...]:
    """`HEAD -> main, tag: v0.3.0, origin/main` → `("v0.3.0",)`."""
    return tuple(
        parte.strip()[len("tag: "):]
        for parte in texto.split(",")
        if parte.strip().startswith("tag: ")
    )


def _ler_log(saida: str) -> list[CommitGit]:
    commits = []
    for registro in saida.split(_REGISTRO):
        campos = registro.strip("\n").split(_CAMPO)
        if len(campos) != 7:
            continue
        hash_, curto, autor, data, pais, referencias, mensagem = campos
        try:
            em = datetime.fromisoformat(data)
        except ValueError:
            continue
        commits.append(
            CommitGit(
                hash=hash_,
                hash_curto=curto,
                autor=autor,
                em=em,
                pais=tuple(pais.split()),
                tags=_tags_das_referencias(referencias),
                mensagem=mensagem.strip(),
            )
        )
    return commits


def log(
    pasta: Path,
    *,
    desde: str | None = None,
    pular: int = 0,
    limite: int | None = None,
) -> list[CommitGit]:
    """Commits alcançáveis pelo HEAD, do mais novo ao mais antigo.

    `desde` limita aos commits que ainda não eram alcançáveis por aquele hash
    (varredura incremental). Repositório sem commits devolve lista vazia.
    """
    if hash_do_head(pasta) is None:
        return []
    argumentos = ["log", f"--format={_FORMATO_LOG}", "--decorate=short"]
    if pular:
        argumentos.append(f"--skip={pular}")
    if limite is not None:
        argumentos.append(f"--max-count={limite}")
    argumentos.append(f"{desde}..HEAD" if desde else "HEAD")
    saida = _git(*argumentos, pasta=pasta)
    return _ler_log(saida) if saida else []


def ultimo_commit_do_arquivo(pasta: Path, caminho: str) -> str | None:
    """Hash do commit mais recente (alcançável pelo HEAD) que alterou o arquivo."""
    if hash_do_head(pasta) is None:
        return None
    return _git("log", "-1", "--format=%H", "HEAD", "--", caminho, pasta=pasta) or None


def arquivo_no_head(pasta: Path, caminho: str) -> str | None:
    """Conteúdo do arquivo como está no HEAD; None se não estiver commitado."""
    if hash_do_head(pasta) is None or caminho.startswith("-"):
        return None
    return _git("show", f"HEAD:{caminho}", pasta=pasta)


def arquivo_na_ref(pasta: Path, referencia: str, caminho: str) -> str | None:
    """Conteúdo do arquivo numa referência (`origin/main`); None se não existir."""
    if caminho.startswith("-") or referencia.startswith("-"):
        return None
    return _git("show", f"{referencia}:{caminho}", pasta=pasta)


@dataclass(frozen=True)
class CommitComArquivos:
    """Commit com os arquivos que ele alterou (para a verificação de atraso)."""

    hash: str
    hash_curto: str
    em: datetime
    pais: tuple[str, ...]
    titulo: str
    arquivos: tuple[str, ...]

    @property
    def merge(self) -> bool:
        """Commit de merge (mais de um pai)."""
        return len(self.pais) > 1


def commits_com_arquivos(
    pasta: Path, *, desde: str | None = None, limite: int = 500
) -> list[CommitComArquivos]:
    """Commits do HEAD (depois de `desde`, se informado), com os arquivos de cada um."""
    if hash_do_head(pasta) is None:
        return []
    formato = _REGISTRO + _CAMPO.join(("%H", "%h", "%aI", "%P", "%s")) + _CAMPO
    saida = _git(
        "log",
        f"--format={formato}",
        "--name-only",
        f"--max-count={limite}",
        f"{desde}..HEAD" if desde else "HEAD",
        pasta=pasta,
    )
    commits = []
    for registro in (saida or "").split(_REGISTRO):
        campos = registro.split(_CAMPO)
        if len(campos) != 6:
            continue
        hash_, curto, data, pais, titulo, arquivos = campos
        try:
            em = datetime.fromisoformat(data)
        except ValueError:
            continue
        commits.append(
            CommitComArquivos(
                hash=hash_,
                hash_curto=curto,
                em=em,
                pais=tuple(pais.split()),
                titulo=titulo.strip(),
                arquivos=tuple(linha.strip() for linha in arquivos.splitlines() if linha.strip()),
            )
        )
    return commits
