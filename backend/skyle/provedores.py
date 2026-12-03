# SPDX-License-Identifier: AGPL-3.0-or-later
"""GitHub e GitLab por token pessoal, para projetos só com repositório.

O token fica na tabela `config` e nunca sai inteiro: a API devolve só os 4
últimos caracteres, e nada aqui o escreve em log, evento ou mensagem de erro.
As respostas do provedor ficam 5 minutos em cache, por repositório e página.
"""

from __future__ import annotations

import base64
import binascii
import json
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Literal

from sqlmodel import Session

from skyle.git import CommitGit, normalizar_remoto
from skyle.models import Config

Provedor = Literal["github", "gitlab"]
PROVEDORES: tuple[Provedor, ...] = ("github", "gitlab")
GITLAB_PADRAO = "https://gitlab.com"
API_GITHUB = "https://api.github.com"
CACHE_SEGUNDOS = 300
_TEMPO_LIMITE = 10
NOME = {"github": "GitHub", "gitlab": "GitLab"}
_SEM_DATA = "1970-01-01T00:00:00Z"


class ErroProvedor(Exception):
    """Falha ao falar com o provedor; a mensagem (sem o token) vai para a tela."""


# Configuração guardada


def _chave(provedor: Provedor, campo: str) -> str:
    return f"integracao.{provedor}.{campo}"


def _ler(sessao: Session, chave: str) -> str | None:
    salvo = sessao.get(Config, chave)
    return salvo.valor if salvo and salvo.valor else None


def _gravar(sessao: Session, chave: str, valor: str | None) -> None:
    salvo = sessao.get(Config, chave)
    if valor is None:
        if salvo is not None:
            sessao.delete(salvo)
        return
    salvo = salvo or Config(chave=chave, valor="")
    salvo.valor = valor
    sessao.add(salvo)


def ler_token(sessao: Session, provedor: Provedor) -> str | None:
    """Token guardado (uso interno: nunca devolver pela API)."""
    return _ler(sessao, _chave(provedor, "token"))


def url_gitlab(sessao: Session) -> str:
    """Endereço da instância do GitLab (padrão gitlab.com)."""
    return _ler(sessao, _chave("gitlab", "url")) or GITLAB_PADRAO


def normalizar_url_instancia(url: str) -> str:
    """`gitlab.exemplo.com/` → `https://gitlab.exemplo.com`; erro se não for http(s)."""
    texto = url.strip().rstrip("/")
    if "://" not in texto:
        texto = f"https://{texto}"
    partes = urllib.parse.urlsplit(texto)
    if partes.scheme not in ("http", "https") or not partes.hostname:
        raise ValueError("endereço da instância inválido; use https://gitlab.exemplo.com")
    if partes.username or partes.password or partes.query or partes.fragment:
        raise ValueError("o endereço da instância não pode ter usuário, senha ou parâmetros")
    return f"{partes.scheme}://{partes.netloc}{partes.path.rstrip('/')}"


def salvar_token(sessao: Session, provedor: Provedor, token: str, url: str | None = None) -> None:
    """Guarda o token (e, no GitLab, o endereço da instância). Não faz commit."""
    _gravar(sessao, _chave(provedor, "token"), token.strip())
    if provedor == "gitlab":
        _gravar(sessao, _chave("gitlab", "url"), normalizar_url_instancia(url or GITLAB_PADRAO))


def remover_token(sessao: Session, provedor: Provedor) -> None:
    """Apaga o token (o endereço do GitLab fica). Não faz commit."""
    _gravar(sessao, _chave(provedor, "token"), None)


def final_do_token(token: str | None) -> str | None:
    """Só os 4 últimos caracteres, para a tela reconhecer o token sem expô-lo."""
    return token[-4:] if token else None


# Repositório do projeto


@dataclass(frozen=True)
class Repositorio:
    """Repositório remoto de um projeto: provedor e caminho (`dono/nome` ou grupos)."""

    provedor: Provedor
    caminho: str
    web: str


# Cada retorno é um motivo diferente, em uma linha, para a aba Commits.
def identificar_repositorio(  # pylint: disable=too-many-return-statements
    repo_url: str | None, instancia_gitlab: str
) -> Repositorio | str:
    """Provedor e caminho a partir da URL do repositório, ou o motivo de não reconhecer."""
    if not repo_url:
        return "o projeto não tem endereço de repositório"
    web = normalizar_remoto(repo_url)
    if web is None:
        return "endereço de repositório não reconhecido"
    partes = urllib.parse.urlsplit(web)
    caminho = partes.path.strip("/")
    host = (partes.hostname or "").lower()
    if host in ("github.com", "www.github.com"):
        segmentos = caminho.split("/")
        if len(segmentos) < 2:
            return "endereço do GitHub incompleto; use https://github.com/dono/repositorio"
        return Repositorio("github", "/".join(segmentos[:2]), web)
    instancia = urllib.parse.urlsplit(instancia_gitlab)
    if host == (instancia.hostname or "").lower():
        base = instancia.path.strip("/")
        if base and caminho.startswith(base + "/"):
            caminho = caminho[len(base) + 1:]
        if "/" not in caminho:
            return "endereço do GitLab incompleto; use https://gitlab.com/grupo/projeto"
        return Repositorio("gitlab", caminho, web)
    return "repositório fora do GitHub e do GitLab configurado"


# HTTP


@dataclass
class Resposta:
    """Resposta HTTP já decodificada."""

    status: int
    dados: Any
    cabecalhos: dict[str, str] = field(default_factory=dict)


def _requisitar(url: str, cabecalhos: dict[str, str]) -> Resposta:
    """GET com JSON. Os testes trocam esta função; nenhum teste fala com a internet."""
    if urllib.parse.urlsplit(url).scheme not in ("http", "https"):
        raise ErroProvedor("endereço inválido")
    pedido = urllib.request.Request(url, headers=cabecalhos, method="GET")
    try:
        # Esquema conferido acima: só http(s), para o provedor configurado.
        with urllib.request.urlopen(pedido, timeout=_TEMPO_LIMITE) as resposta:  # nosec B310
            corpo = resposta.read()
            return Resposta(
                resposta.status,
                json.loads(corpo or b"null"),
                {k.lower(): v for k, v in resposta.headers.items()},
            )
    except urllib.error.HTTPError as erro:
        return Resposta(erro.code, None, {k.lower(): v for k, v in (erro.headers or {}).items()})
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as erro:
        raise ErroProvedor("sem resposta do servidor") from erro


def _mensagem_de_status(provedor: Provedor, status: int) -> str:
    nome = NOME[provedor]
    if status == 401:
        return f"o {nome} recusou o token; confira em Configurações › Integrações git"
    if status == 403:
        return f"o {nome} negou o acesso (permissão do token ou limite de requisições)"
    if status == 404:
        return f"repositório não encontrado no {nome} ou sem acesso com este token"
    return f"o {nome} respondeu com erro {status}"


class Cliente:
    """Chamadas de leitura à API de um provedor, com o token no cabeçalho."""

    def __init__(self, provedor: Provedor, token: str, instancia_gitlab: str = GITLAB_PADRAO):
        self.provedor = provedor
        self._token = token
        self._base = API_GITHUB if provedor == "github" else f"{instancia_gitlab}/api/v4"

    def __repr__(self) -> str:  # nunca mostrar o token
        return f"Cliente({self.provedor})"

    def _cabecalhos(self) -> dict[str, str]:
        if self.provedor == "github":
            return {
                "Accept": "application/vnd.github+json",
                "Authorization": f"Bearer {self._token}",
                "X-GitHub-Api-Version": "2022-11-28",
                "User-Agent": "skyle",
            }
        return {"PRIVATE-TOKEN": self._token, "Accept": "application/json", "User-Agent": "skyle"}

    def obter(
        self,
        caminho: str,
        parametros: dict[str, str | int] | None = None,
        *,
        ausente_ok: bool = False,
    ) -> Resposta | None:
        """GET relativo à API; erro de uma linha se o status não for 2xx.

        Com `ausente_ok`, um 404 devolve None (arquivo que não existe).
        """
        url = f"{self._base}{caminho}"
        if parametros:
            url += "?" + urllib.parse.urlencode(parametros)
        resposta = _requisitar(url, self._cabecalhos())
        if ausente_ok and resposta.status == 404:
            return None
        if not 200 <= resposta.status < 300:
            raise ErroProvedor(_mensagem_de_status(self.provedor, resposta.status))
        return resposta

    def dados(self, caminho: str, parametros: dict[str, str | int] | None = None) -> Any:
        """Corpo JSON de um GET que precisa dar certo."""
        resposta = self.obter(caminho, parametros)
        return resposta.dados if resposta is not None else None

    def testar(self) -> str:
        """Confere o token e devolve "conectado como <usuário>"."""
        dados = self.dados("/user") or {}
        usuario = dados.get("login") or dados.get("username") or "usuário sem nome"
        return f"conectado como {usuario}"


# Leitura dos commits


@dataclass(frozen=True)
class PaginaRemota:
    """Uma página de commits do provedor, já no formato do git local."""

    branch: str | None
    ultima_tag: str | None
    commits: list[CommitGit]
    urls: dict[str, str]
    tem_mais: bool


def _exigir(resposta: Resposta | None) -> Resposta:
    if resposta is None:  # só acontece com ausente_ok, que aqui não se usa
        raise ErroProvedor("resposta vazia do provedor")
    return resposta


def _data(texto: str) -> datetime:
    return datetime.fromisoformat(texto.replace("Z", "+00:00"))


def _projeto_gitlab(caminho: str) -> str:
    return urllib.parse.quote(caminho, safe="")


def ler_pagina(cliente: Cliente, repo: Repositorio, pagina: int, por_pagina: int) -> PaginaRemota:
    """Branch padrão, última tag e uma página de commits do repositório."""
    if repo.provedor == "github":
        base = f"/repos/{repo.caminho}"
        info = cliente.dados(base) or {}
        resposta = _exigir(
            cliente.obter(f"{base}/commits", {"per_page": por_pagina, "page": pagina})
        )
        etiquetas = cliente.dados(f"{base}/tags", {"per_page": 100}) or []
        tags_por_hash: dict[str, list[str]] = {}
        for etiqueta in etiquetas:
            tags_por_hash.setdefault(etiqueta["commit"]["sha"], []).append(etiqueta["name"])
        commits = [
            CommitGit(
                hash=item["sha"],
                hash_curto=item["sha"][:7],
                autor=(item["commit"].get("author") or {}).get("name") or "",
                em=_data((item["commit"].get("author") or {}).get("date") or _SEM_DATA),
                pais=tuple(pai["sha"] for pai in item.get("parents") or []),
                tags=tuple(tags_por_hash.get(item["sha"], ())),
                mensagem=(item["commit"].get("message") or "").strip(),
            )
            for item in resposta.dados or []
        ]
        urls = {item["sha"]: item.get("html_url") for item in resposta.dados or []}
        tem_mais = 'rel="next"' in resposta.cabecalhos.get("link", "")
        ultima = next((c.tags[0] for c in commits if c.tags), None)
        ultima = ultima or (etiquetas[0]["name"] if etiquetas else None)
        return PaginaRemota(info.get("default_branch"), ultima, commits, urls, tem_mais)

    base = f"/projects/{_projeto_gitlab(repo.caminho)}"
    info = cliente.dados(base) or {}
    resposta = _exigir(
        cliente.obter(f"{base}/repository/commits", {"per_page": por_pagina, "page": pagina})
    )
    etiquetas = cliente.dados(
        f"{base}/repository/tags", {"order_by": "updated", "per_page": 100}
    ) or []
    tags_por_hash = {}
    for etiqueta in etiquetas:
        tags_por_hash.setdefault(etiqueta["commit"]["id"], []).append(etiqueta["name"])
    commits = [
        CommitGit(
            hash=item["id"],
            hash_curto=item.get("short_id") or item["id"][:8],
            autor=item.get("author_name") or "",
            em=_data(item.get("authored_date") or item.get("created_at") or _SEM_DATA),
            pais=tuple(item.get("parent_ids") or ()),
            tags=tuple(tags_por_hash.get(item["id"], ())),
            mensagem=(item.get("message") or item.get("title") or "").strip(),
        )
        for item in resposta.dados or []
    ]
    urls = {item["id"]: item.get("web_url") for item in resposta.dados or []}
    tem_mais = bool(resposta.cabecalhos.get("x-next-page"))
    ultima = etiquetas[0]["name"] if etiquetas else None
    return PaginaRemota(info.get("default_branch"), ultima, commits, urls, tem_mais)


def ler_tags(cliente: Cliente, repo: Repositorio) -> list[str]:
    """Nomes das tags do repositório (até 100)."""
    if repo.provedor == "github":
        etiquetas = cliente.dados(f"/repos/{repo.caminho}/tags", {"per_page": 100})
    else:
        etiquetas = cliente.dados(
            f"/projects/{_projeto_gitlab(repo.caminho)}/repository/tags", {"per_page": 100}
        )
    if not isinstance(etiquetas, list):
        raise ErroProvedor("resposta inválida ao consultar tags")
    if any(not isinstance(etiqueta, dict) for etiqueta in etiquetas):
        raise ErroProvedor("resposta inválida ao consultar tags")
    nomes = [etiqueta.get("name") for etiqueta in etiquetas]
    if any(not isinstance(nome, str) or not nome for nome in nomes):
        raise ErroProvedor("resposta inválida ao consultar tags")
    return nomes


def ler_arquivo(cliente: Cliente, repo: Repositorio, caminho: str) -> str | None:
    """Conteúdo de um arquivo na branch padrão; None se não existir."""
    seguro = urllib.parse.quote(caminho.strip("/"), safe="/")
    if repo.provedor == "github":
        resposta = cliente.obter(f"/repos/{repo.caminho}/contents/{seguro}", ausente_ok=True)
    else:
        base = f"/projects/{_projeto_gitlab(repo.caminho)}"
        branch = (cliente.dados(base) or {}).get("default_branch") or "HEAD"
        resposta = cliente.obter(
            f"{base}/repository/files/{urllib.parse.quote(caminho.strip('/'), safe='')}",
            {"ref": branch},
            ausente_ok=True,
        )
    if resposta is None or not isinstance(resposta.dados, dict):
        return None
    conteudo = resposta.dados.get("content")
    if not isinstance(conteudo, str) or resposta.dados.get("encoding") != "base64":
        return None
    try:
        return base64.b64decode(conteudo).decode("utf-8")
    except (binascii.Error, UnicodeDecodeError) as erro:
        raise ErroProvedor(f"não foi possível ler {caminho} no {NOME[repo.provedor]}") from erro


class CacheProvedores:
    """Páginas lidas do provedor, por 5 minutos."""

    def __init__(self, relogio: Callable[[], float] = time.monotonic) -> None:
        self._relogio = relogio
        self._trava = threading.Lock()
        self._itens: dict[tuple, tuple[float, PaginaRemota]] = {}

    def obter(self, chave: tuple) -> PaginaRemota | None:
        """Página guardada, se ainda estiver no prazo."""
        with self._trava:
            item = self._itens.get(chave)
            if item is None or item[0] <= self._relogio():
                self._itens.pop(chave, None)
                return None
            return item[1]

    def guardar(self, chave: tuple, pagina: PaginaRemota) -> None:
        """Guarda por `CACHE_SEGUNDOS`."""
        with self._trava:
            self._itens[chave] = (self._relogio() + CACHE_SEGUNDOS, pagina)

    def limpar(self) -> None:
        """Esquece tudo (token trocado ou removido)."""
        with self._trava:
            self._itens.clear()

    def esquecer_repositorio(self, caminho: str) -> None:
        """Esquece as páginas de um repositório (botão "Atualizar" da tela de projeto)."""
        with self._trava:
            for chave in [chave for chave in self._itens if chave[1] == caminho]:
                del self._itens[chave]
