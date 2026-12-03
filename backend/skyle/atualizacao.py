# SPDX-License-Identifier: AGPL-3.0-or-later
"""Aviso de atualização pelas releases do GitHub.

Uma consulta por dia à API pública (sem token), com cache e `If-None-Match`: uma resposta
304 não gasta o limite de requisições. Se o limite acabar, a próxima tentativa espera o
horário que o GitHub informa. Repositório privado, inexistente ou fora do ar não é erro:
a situação fica "indisponível".

Nada é baixado aqui sem o clique em "Atualizar" (veja `atualizacao_aplicar`). Os downloads
aceitam só HTTPS em `github.com`, `objects.githubusercontent.com` e
`release-assets.githubusercontent.com`, e um redirecionamento
para qualquer outro endereço interrompe o download.
"""

from __future__ import annotations

import hashlib
import ipaddress
import json
import logging
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path

from pydantic import BaseModel
from sqlmodel import Session

from skyle import __version__
from skyle.models import Config

logger = logging.getLogger("skyle")

# Repositório oficial (dono/nome), de onde vêm as versões novas e o link do código-fonte.
# Quem fizer um fork troca este valor; dá para apontar outro repositório também em
# Configurações › Atualizações.
REPOSITORIO_OFICIAL = "viniciusstawicki07/skyle"
API_GITHUB = "https://api.github.com"
HOSTS_DOWNLOAD = ("github.com", "objects.githubusercontent.com", "release-assets.githubusercontent.com")
INTERVALO = timedelta(days=1)
ESPERA_INDISPONIVEL = timedelta(hours=6)
TEMPO_LIMITE = 15
TAMANHO_MAXIMO_RESUMO = 4000
TAMANHO_MAXIMO_INSTALADOR = 600 * 1024 * 1024
NOME_SOMAS = "SHA256SUMS"
# Variável só para testes: aponta a API e os downloads para um servidor local.
VARIAVEL_TESTE = "SKYLE_ATUALIZACAO_TESTE"

CHAVE_ATIVA = "atualizacao.ativa"
CHAVE_PRERELEASE = "atualizacao.prerelease"
CHAVE_REPOSITORIO = "atualizacao.repositorio"
CHAVE_CACHE = "atualizacao.cache"

_REPOSITORIO = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})/[A-Za-z0-9._-]{1,100}$")
_VERSAO = re.compile(
    r"^v?(\d+)\.(\d+)\.(\d+)(?:-([0-9A-Za-z.-]+))?(?:\+[0-9A-Za-z.-]+)?$"
)

DESLIGADA = "desligada"
INDISPONIVEL = "indisponivel"
PENDENTE = "pendente"
ATUALIZADO = "atualizado"
DISPONIVEL = "disponivel"


class ErroAtualizacao(Exception):
    """Falha ao baixar ou conferir; mensagem curta, mostrada ao usuário."""


# ---------- Versões ----------


def _chave_versao(texto: str) -> tuple | None:
    achado = _VERSAO.match(texto.strip())
    if achado is None:
        return None
    nucleo = tuple(int(parte) for parte in achado.groups()[:3])
    pre = achado.group(4)
    if pre is None:
        # Sem pré-release vem depois de qualquer pré-release da mesma versão (SemVer).
        return (*nucleo, 1, ())
    partes = tuple(
        (0, int(parte), "") if parte.isdigit() else (1, 0, parte) for parte in pre.split(".")
    )
    return (*nucleo, 0, partes)


def mais_nova(candidata: str, atual: str) -> bool:
    """Se `candidata` é uma versão SemVer maior que `atual`."""
    chave_nova, chave_atual = _chave_versao(candidata), _chave_versao(atual)
    if chave_nova is None or chave_atual is None:
        return False
    return chave_nova > chave_atual


# ---------- Fonte (GitHub ou servidor de teste) ----------


@dataclass(frozen=True)
class Fonte:
    """De onde vêm as releases e de onde é permitido baixar."""

    api: str = API_GITHUB
    hosts: tuple[str, ...] = HOSTS_DOWNLOAD
    esquema: str = "https"

    @classmethod
    def padrao(cls) -> Fonte:
        """GitHub; com SKYLE_ATUALIZACAO_TESTE, um servidor local (só 127.0.0.1)."""
        teste = os.environ.get(VARIAVEL_TESTE, "").strip()
        if not teste:
            return cls()
        endereco = urllib.parse.urlsplit(teste)
        try:
            local = ipaddress.ip_address(endereco.hostname or "").is_loopback
        except ValueError:
            local = False
        if endereco.scheme != "http" or not local:
            logger.warning("%s ignorada: só aceita http://127.0.0.1", VARIAVEL_TESTE)
            return cls()
        return cls(api=teste.rstrip("/"), hosts=(endereco.hostname or "",), esquema="http")

    def permitido(self, url: str) -> bool:
        """URL de download aceita: esquema e host da lista, sem usuário nem senha."""
        partes = urllib.parse.urlsplit(url)
        return (
            partes.scheme == self.esquema
            and (partes.hostname or "") in self.hosts
            and partes.username is None
            and partes.password is None
        )


class _SoHostsPermitidos(urllib.request.HTTPRedirectHandler):
    """Segue um redirecionamento só se o destino também for permitido."""

    def __init__(self, fonte: Fonte) -> None:
        super().__init__()
        self.fonte = fonte

    # Assinatura do urllib.  # pylint: disable-next=too-many-positional-arguments,too-many-arguments
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        destino = urllib.parse.urljoin(req.full_url, newurl)
        if not self.fonte.permitido(destino):
            raise ErroAtualizacao(
                f"download recusado: redirecionado para {urllib.parse.urlsplit(destino).hostname}"
            )
        return super().redirect_request(req, fp, code, msg, headers, destino)


def _cabecalhos() -> dict[str, str]:
    return {
        "User-Agent": f"Skyle/{__version__}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }


# ---------- Configuração e cache ----------


@dataclass(frozen=True)
class ConfigAtualizacao:
    """Preferências em Configurações › Atualizações."""

    ativa: bool = True
    prerelease: bool = False
    repositorio: str = ""

    @property
    def repositorio_efetivo(self) -> str:
        """O escolhido ou, sem escolha, o oficial."""
        return self.repositorio or REPOSITORIO_OFICIAL


@dataclass
class Cache:  # pylint: disable=too-many-instance-attributes
    """Resultado da última consulta, guardado na tabela config."""

    consulta: str = ""
    etag: str | None = None
    verificado_em: str | None = None
    proxima_em: str | None = None
    estado: str = PENDENTE
    release: dict | None = None
    motivo: str | None = None
    extras: dict = field(default_factory=dict)


def validar_repositorio(texto: str) -> str:
    """`dono/nome`, ou vazio para voltar ao oficial."""
    texto = texto.strip().removeprefix("https://github.com/").strip("/")
    if texto and not _REPOSITORIO.match(texto):
        raise ValueError("use o formato dono/repositório")
    return texto


def _ler(sessao: Session, chave: str) -> str | None:
    registro = sessao.get(Config, chave)
    return registro.valor if registro else None


def _gravar(sessao: Session, chave: str, valor: str) -> None:
    registro = sessao.get(Config, chave)
    if registro is None:
        sessao.add(Config(chave=chave, valor=valor))
    else:
        registro.valor = valor
        sessao.add(registro)


def ler_config(sessao: Session) -> ConfigAtualizacao:
    """Preferências salvas (padrão: ligada, só versões estáveis, repositório oficial)."""
    return ConfigAtualizacao(
        ativa=_ler(sessao, CHAVE_ATIVA) != "0",
        prerelease=_ler(sessao, CHAVE_PRERELEASE) == "1",
        repositorio=_ler(sessao, CHAVE_REPOSITORIO) or "",
    )


def salvar_config(sessao: Session, config: ConfigAtualizacao) -> None:
    """Grava as preferências; trocar o repositório ou o canal invalida o cache."""
    anterior = ler_config(sessao)
    _gravar(sessao, CHAVE_ATIVA, "1" if config.ativa else "0")
    _gravar(sessao, CHAVE_PRERELEASE, "1" if config.prerelease else "0")
    _gravar(sessao, CHAVE_REPOSITORIO, validar_repositorio(config.repositorio))
    if (anterior.repositorio, anterior.prerelease) != (config.repositorio, config.prerelease):
        _gravar(sessao, CHAVE_CACHE, json.dumps(asdict(Cache())))
    sessao.commit()


def ler_cache(sessao: Session) -> Cache:
    """Última consulta; cache ilegível = nunca verificou."""
    texto = _ler(sessao, CHAVE_CACHE)
    try:
        dados = json.loads(texto) if texto else {}
        return Cache(**dados) if isinstance(dados, dict) else Cache()
    except (TypeError, ValueError):
        return Cache()


def gravar_cache(sessao: Session, cache: Cache) -> None:
    """Guarda o resultado da consulta."""
    _gravar(sessao, CHAVE_CACHE, json.dumps(asdict(cache), ensure_ascii=False))
    sessao.commit()


# ---------- Consulta ----------


def _instante(texto: str | None) -> datetime | None:
    if not texto:
        return None
    try:
        return datetime.fromisoformat(texto)
    except ValueError:
        return None


def _resumo(corpo: str | None) -> str:
    texto = (corpo or "").strip()
    if len(texto) > TAMANHO_MAXIMO_RESUMO:
        texto = texto[:TAMANHO_MAXIMO_RESUMO].rstrip() + "\n…"
    return texto


def _release(dados: dict) -> dict:
    """Só o que o Skyle usa de uma release da API."""
    arquivos = {}
    for asset in dados.get("assets") or []:
        if isinstance(asset, dict) and asset.get("name") and asset.get("browser_download_url"):
            arquivos[str(asset["name"])] = str(asset["browser_download_url"])
    return {
        "tag": str(dados.get("tag_name") or ""),
        "versao": str(dados.get("tag_name") or "").removeprefix("v"),
        "nome": str(dados.get("name") or dados.get("tag_name") or ""),
        "url": str(dados.get("html_url") or ""),
        "resumo": _resumo(dados.get("body")),
        "publicada_em": dados.get("published_at"),
        "prerelease": bool(dados.get("prerelease")),
        "arquivos": arquivos,
    }


def _escolher(resposta: object, prerelease: bool) -> dict | None:
    """Da lista de releases, a de maior versão do canal escolhido."""
    candidatas = resposta if isinstance(resposta, list) else [resposta]
    validas = []
    for dados in candidatas:
        if not isinstance(dados, dict) or dados.get("draft"):
            continue
        if dados.get("prerelease") and not prerelease:
            continue
        release = _release(dados)
        chave = _chave_versao(release["versao"])
        if chave is not None:
            validas.append((chave, release))
    return max(validas, key=lambda par: par[0])[1] if validas else None


def _espera_do_limite(cabecalhos, agora: datetime) -> datetime:
    """Quando tentar de novo depois de 403/429, pelo que o GitHub informou."""
    depois = cabecalhos.get("Retry-After") if cabecalhos else None
    if depois and depois.isdigit():
        return agora + timedelta(seconds=int(depois))
    reinicio = cabecalhos.get("X-RateLimit-Reset") if cabecalhos else None
    if reinicio and reinicio.isdigit():
        return datetime.fromtimestamp(int(reinicio), UTC)
    return agora + timedelta(hours=1)


def consultar(  # pylint: disable=too-many-locals
    config: ConfigAtualizacao,
    cache: Cache,
    agora: datetime | None = None,
    fonte: Fonte | None = None,
    abrir=None,
) -> Cache:
    """Consulta a release mais recente e devolve o cache novo (nunca levanta)."""
    agora = agora or datetime.now(UTC)
    fonte = fonte or Fonte.padrao()
    repositorio = config.repositorio_efetivo
    if not repositorio:
        return Cache(estado=INDISPONIVEL, motivo="sem_repositorio", verificado_em=agora.isoformat())
    caminho = "releases?per_page=20" if config.prerelease else "releases/latest"
    url = f"{fonte.api}/repos/{repositorio}/{caminho}"
    pedido = urllib.request.Request(url, headers=_cabecalhos())
    mesma = cache.consulta == url
    if mesma and cache.etag:
        pedido.add_header("If-None-Match", cache.etag)
    abridor = abrir or urllib.request.build_opener(_SoHostsPermitidos(fonte)).open
    novo = Cache(consulta=url, verificado_em=agora.isoformat())
    try:
        with abridor(pedido, timeout=TEMPO_LIMITE) as resposta:  # nosec B310
            corpo = json.loads(resposta.read(2_000_000))
            novo.etag = resposta.headers.get("ETag")
    except urllib.error.HTTPError as erro:
        if erro.code == 304 and mesma:
            cache.verificado_em = agora.isoformat()
            cache.proxima_em = (agora + INTERVALO).isoformat()
            return cache
        if erro.code in (403, 429) and (
            erro.headers.get("X-RateLimit-Remaining") == "0" or erro.headers.get("Retry-After")
        ):
            anterior = cache if mesma else novo
            anterior.proxima_em = _espera_do_limite(erro.headers, agora).isoformat()
            anterior.motivo = "limite"
            if anterior.estado == PENDENTE:
                anterior.estado = INDISPONIVEL
            return anterior
        novo.estado, novo.motivo = INDISPONIVEL, f"http_{erro.code}"
        novo.proxima_em = (agora + ESPERA_INDISPONIVEL).isoformat()
        return novo
    except (urllib.error.URLError, OSError, ValueError, ErroAtualizacao) as erro:
        logger.info("Verificação de atualização indisponível: %s", type(erro).__name__)
        proxima = (agora + ESPERA_INDISPONIVEL).isoformat()
        if mesma and cache.release is not None:
            # Rede fora do ar não apaga uma versão nova já conhecida; tenta de novo depois.
            cache.motivo, cache.proxima_em = "rede", proxima
            return cache
        novo.estado, novo.motivo, novo.proxima_em = INDISPONIVEL, "rede", proxima
        return novo
    release = _escolher(corpo, config.prerelease)
    novo.release = release
    novo.proxima_em = (agora + INTERVALO).isoformat()
    if release is None:
        novo.estado = ATUALIZADO
    else:
        novo.estado = DISPONIVEL if mais_nova(release["versao"], __version__) else ATUALIZADO
    return novo


def devida(config: ConfigAtualizacao, cache: Cache, agora: datetime) -> bool:
    """Se a verificação diária deve rodar agora."""
    if not config.ativa:
        return False
    proxima = _instante(cache.proxima_em)
    return proxima is None or agora >= proxima


def verificar_no_banco(engine, forcar: bool = False, fonte: Fonte | None = None) -> Cache:
    """Lê as preferências, consulta se for a hora (ou se `forcar`) e grava o cache."""
    agora = datetime.now(UTC)
    with Session(engine) as sessao:
        config = ler_config(sessao)
        cache = ler_cache(sessao)
    if not config.ativa or not (forcar or devida(config, cache, agora)):
        return cache
    if forcar:
        limite = _instante(cache.proxima_em) if cache.motivo == "limite" else None
        if limite is not None and agora < limite:
            return cache  # respeita o limite do GitHub mesmo no "verificar agora"
    novo = consultar(config, cache, agora, fonte)
    with Session(engine) as sessao:
        gravar_cache(sessao, novo)
    return novo


# ---------- Situação para a interface ----------


COMANDOS_DOCKER = (
    "git pull",
    "docker compose up -d --build",
)


class Situacao(BaseModel):
    """O que a interface mostra no aviso, na bandeja e em Configurações."""

    estado: str
    ativa: bool
    prerelease: bool
    repositorio: str
    repositorio_oficial: str
    versao_atual: str
    versao_nova: str | None
    nome: str | None
    resumo: str | None
    url_release: str | None
    publicada_em: str | None
    verificado_em: str | None
    proxima_em: str | None
    motivo: str | None
    modo: str
    pode_atualizar: bool
    comandos_docker: list[str]


def situacao(sessao: Session, modo: str, padrao_instalador: str | None) -> Situacao:
    """Situação atual a partir do cache (sem rede)."""
    config = ler_config(sessao)
    cache = ler_cache(sessao)
    release = cache.release or {}
    estado = cache.estado if config.ativa else DESLIGADA
    if estado == DISPONIVEL and not mais_nova(release.get("versao", ""), __version__):
        estado = ATUALIZADO  # já está na versão anunciada (o cache é de antes de atualizar)
    tem_instalador = bool(
        padrao_instalador
        and any(nome.endswith(padrao_instalador) for nome in release.get("arquivos", {}))
        and NOME_SOMAS in release.get("arquivos", {})
    )
    return Situacao(
        estado=estado,
        ativa=config.ativa,
        prerelease=config.prerelease,
        repositorio=config.repositorio,
        repositorio_oficial=REPOSITORIO_OFICIAL,
        versao_atual=__version__,
        versao_nova=release.get("versao") or None,
        nome=release.get("nome") or None,
        resumo=release.get("resumo") or None,
        url_release=release.get("url") or None,
        publicada_em=release.get("publicada_em"),
        verificado_em=cache.verificado_em,
        proxima_em=cache.proxima_em,
        motivo=cache.motivo,
        modo=modo,
        pode_atualizar=estado == DISPONIVEL and tem_instalador,
        comandos_docker=list(COMANDOS_DOCKER) if modo != "desktop" else [],
    )


# ---------- Download conferido ----------


def ler_somas(texto: str) -> dict[str, str]:
    """`SHA256SUMS` no formato do sha256sum: `<hash>  <arquivo>` (ou `*arquivo`)."""
    somas = {}
    for linha in texto.splitlines():
        partes = linha.strip().split(maxsplit=1)
        if len(partes) != 2 or not re.fullmatch(r"[0-9a-fA-F]{64}", partes[0]):
            continue
        somas[partes[1].lstrip("*").strip()] = partes[0].lower()
    return somas


def baixar(
    url: str, destino: Path, fonte: Fonte | None = None, limite: int = TAMANHO_MAXIMO_INSTALADOR
) -> str:
    """Baixa `url` para `destino` (só hosts permitidos) e devolve o SHA-256 em hexadecimal."""
    fonte = fonte or Fonte.padrao()
    if not fonte.permitido(url):
        raise ErroAtualizacao("download recusado: endereço fora do GitHub")
    abridor = urllib.request.build_opener(_SoHostsPermitidos(fonte))
    pedido = urllib.request.Request(url, headers={"User-Agent": f"Skyle/{__version__}"})
    soma = hashlib.sha256()
    total = 0
    destino.parent.mkdir(parents=True, exist_ok=True)
    try:
        resposta_http = abridor.open(pedido, timeout=TEMPO_LIMITE)  # nosec B310
        with resposta_http as resposta, destino.open("wb") as saida:
            if not fonte.permitido(resposta.geturl()):
                raise ErroAtualizacao("download recusado: endereço final fora do GitHub")
            while bloco := resposta.read(1024 * 1024):
                total += len(bloco)
                if total > limite:
                    raise ErroAtualizacao("arquivo maior que o esperado")
                soma.update(bloco)
                saida.write(bloco)
    except (urllib.error.URLError, OSError, ErroAtualizacao) as erro:
        destino.unlink(missing_ok=True)
        if isinstance(erro, ErroAtualizacao):
            raise
        raise ErroAtualizacao(f"falha de rede no download ({type(erro).__name__})") from erro
    return soma.hexdigest()


def baixar_conferido(release: dict, padrao: str, pasta: Path, fonte: Fonte | None = None) -> Path:
    """Baixa o instalador da plataforma e confere com o SHA256SUMS da mesma release.

    Se a soma não conferir, apaga o arquivo e levanta `ErroAtualizacao`.
    """
    arquivos: dict[str, str] = release.get("arquivos") or {}
    nomes = [nome for nome in arquivos if nome.endswith(padrao)]
    if not nomes or NOME_SOMAS not in arquivos:
        raise ErroAtualizacao("a release não tem instalador para este sistema")
    nome = nomes[0]
    if Path(nome).name != nome:
        raise ErroAtualizacao("nome de arquivo inválido na release")
    somas_arquivo = pasta / NOME_SOMAS
    baixar(arquivos[NOME_SOMAS], somas_arquivo, fonte, limite=1024 * 1024)
    try:
        somas = ler_somas(somas_arquivo.read_text(encoding="utf-8", errors="replace"))
    finally:
        somas_arquivo.unlink(missing_ok=True)
    esperado = somas.get(nome)
    if esperado is None:
        raise ErroAtualizacao(f"{nome} não aparece no SHA256SUMS")
    destino = pasta / nome
    obtido = baixar(arquivos[nome], destino, fonte)
    if obtido != esperado:
        destino.unlink(missing_ok=True)
        raise ErroAtualizacao("o SHA-256 do instalador não confere; o arquivo foi apagado")
    return destino
