# SPDX-License-Identifier: AGPL-3.0-or-later
"""Verificação do CHANGELOG, feita pelo servidor sem gastar tokens dos agentes.

Seis verificações, cada uma com estado ok, aviso, erro ou indisponível, uma
frase curta e os itens envolvidos (commits e cards):

1. Formato: Keep a Changelog (título, [Unreleased], seções `## [X.Y.Z] - data`
   em ordem decrescente, categorias válidas). Título e categorias em português
   (`[Não lançado]`, Adicionado, Corrigido...) valem como o padrão; misturar os dois
   idiomas no mesmo arquivo é aviso.
2. Versão: última versão publicada no CHANGELOG × manifesto × última tag. Manifestos de
   subpastas que são outros projetos (com lockfile próprio) ou ignorados nas configurações
   ficam fora da comparação.
3. Tags: tag sem seção (erro) e seção publicada sem tag (aviso). Seções mais antigas que a
   primeira tag são histórico e não geram aviso.
4. Atraso: commits em código depois do último commit que alterou o CHANGELOG.
5. Cards: card em "Em testes" ou "Concluído" sem entrada no arquivo.
6. Pendente de commit: a linha do `skyle_done` está na pasta, mas não no HEAD. Num branch
   que não é o principal, a linha commitada que ainda não chegou ao principal aparece à
   parte, sem aviso.

O Skyle só lê: nada aqui altera o CHANGELOG de nenhum projeto. As únicas escritas são no
banco do Skyle: `changelog_confirmado` quando a linha chega ao HEAD, e a linha guardada no
card quando ela mudou no arquivo, mas a entrada continua citando o card.

Multirepo (fase 15): cada componente tem a própria verificação, e o selo do projeto é o
pior entre eles. Um card com componente é verificado só no dele; um card sem componente,
no componente cujo CHANGELOG traz a entrada dele (ou no primeiro, se nenhum traz).
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass, field
import json
from datetime import date, datetime
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field, PrivateAttr

from skyle import git
from skyle.changelog import (
    CATEGORIAS,
    Idioma,
    categoria,
    ler_changelog,
    secao_aberta,
)
from skyle.deteccao import manifestos, versao_no_texto
from skyle.entradas_changelog import Entradas, EntradasDoProjeto, atualizar_linhas
from skyle.git import CommitComArquivos
from skyle.models import Card, Coluna, Projeto, agora
from skyle.provedores import NOME, Cliente, Repositorio, ler_arquivo, ler_tags

Estado = Literal["ok", "aviso", "erro", "indisponivel"]
Selo = Literal["verde", "amarelo", "vermelho", "cinza"]
Chave = Literal["formato", "versao", "tags", "atraso", "cards", "pendente"]
Fonte = Literal["local", "github", "gitlab"]

NOMES_CHANGELOG = ("CHANGELOG.md", "changelog.md", "Changelog.md")
TITULOS: dict[Chave, str] = {
    "formato": "Formato",
    "versao": "Versão",
    "tags": "Tags",
    "atraso": "Atraso",
    "cards": "Cards",
    "pendente": "Pendente de commit",
}
SEM_PASTA = "indisponível sem pasta local"
# Quantos itens cada verificação lista (o total vai na frase).
LIMITE_ITENS = 20
# Commits lidos na verificação de atraso.
LIMITE_COMMITS = 500
# Mesmo sem mudança nos arquivos, refaz a verificação de tempos em tempos.
VALIDADE_SEGUNDOS = 600

_GRAVIDADE: dict[Estado, int] = {"indisponivel": 0, "ok": 0, "aviso": 1, "erro": 2}


class ItemVerificado(BaseModel):
    """Um item envolvido: card (`card`) ou commit (`hash`) ficam clicáveis."""

    texto: str
    card: int | None = None
    hash: str | None = None
    # Itens informativos que a interface mostra recolhidos: "historico" (seções antes da
    # primeira tag) e "branch" (linha commitada num branch que ainda não está no principal).
    grupo: Literal["historico", "branch"] | None = None


class Verificacao(BaseModel):
    """Resultado de uma das seis verificações."""

    chave: Chave
    titulo: str
    estado: Estado
    mensagem: str
    itens: list[ItemVerificado] = Field(default_factory=list)


class ManifestoLido(BaseModel):
    """Manifesto encontrado com a versão dele."""

    arquivo: str
    versao: str
    # Fora da comparação: subpasta com lockfile próprio ou "Manifestos ignorados".
    ignorado: bool = False


class VersoesLidas(BaseModel):
    """As três versões comparadas e os manifestos encontrados."""

    changelog: str | None = None
    manifesto: str | None = None
    manifesto_arquivo: str | None = None
    tag: str | None = None
    manifestos: list[ManifestoLido] = Field(default_factory=list)
    manifesto_sugerido: str | None = None


class ResultadoVerificacao(BaseModel):
    """Selo do projeto e as seis verificações; sem CHANGELOG, `motivo` explica."""

    selo: Selo
    disponivel: bool
    motivo: str | None = None
    fonte: Fonte | None = None
    arquivo: str | None = None
    versoes: VersoesLidas = Field(default_factory=VersoesLidas)
    verificacoes: list[Verificacao] = Field(default_factory=list)
    verificado_em: datetime = Field(default_factory=agora)
    componente_id: int | None = None
    componente: str | None = None
    # Multirepo: o resultado de cada componente (o de cima é o pior; o primeiro, se empatar).
    componentes: list[ResultadoVerificacao] = Field(default_factory=list)
    _tags_disponiveis: bool = PrivateAttr(default=False)
    _tags_detectadas: frozenset[str] = PrivateAttr(default_factory=frozenset)
    _versoes_publicadas: frozenset[str] | None = PrivateAttr(default=None)
    _head_detectado: str | None = PrivateAttr(default=None)

    def observar_atividade(
        self, tags: set[str] | None, head: str | None, versoes: frozenset[str] | None
    ) -> None:
        """Atualiza apenas os dados de snapshot observáveis nesta verificação."""
        if tags is not None:
            self._tags_disponiveis = True
            self._tags_detectadas = frozenset(tags)
            self._head_detectado = head
        if versoes is not None:
            self._versoes_publicadas = versoes

    def snapshot_atividade(self) -> tuple[bool, frozenset[str], frozenset[str] | None, str | None]:
        """Devolve observações internas sem incluí-las na resposta da API."""
        return (
            self._tags_disponiveis,
            self._tags_detectadas,
            self._versoes_publicadas,
            self._head_detectado,
        )


def _verificacao(
    chave: Chave, estado: Estado, mensagem: str, itens: Iterable[ItemVerificado] = ()
) -> Verificacao:
    return Verificacao(
        chave=chave,
        titulo=TITULOS[chave],
        estado=estado,
        mensagem=mensagem,
        itens=list(itens)[:LIMITE_ITENS],
    )


def indisponivel(chave: Chave, motivo: str) -> Verificacao:
    """Verificação que não pôde rodar, com o motivo."""
    return _verificacao(chave, "indisponivel", motivo)


def _plural(quantidade: int, singular: str, plural: str) -> str:
    return f"{quantidade} {singular if quantidade == 1 else plural}"


# SemVer


_SEMVER = re.compile(
    r"^v?(\d+)\.(\d+)\.(\d+)(?:-([0-9A-Za-z.-]+))?(?:\+[0-9A-Za-z.-]+)?$"
)


def chave_semver(texto: str | None) -> tuple | None:
    """Chave de ordenação SemVer (`v` opcional); None se não for SemVer."""
    achado = _SEMVER.match((texto or "").strip())
    if achado is None:
        return None
    maior, menor, correcao, pre = achado.groups()
    if pre is None:
        previa: tuple = (1,)
    else:
        previa = (0, *((0, int(p), "") if p.isdigit() else (1, 0, p) for p in pre.split(".")))
    return int(maior), int(menor), int(correcao), previa


def sem_prefixo(versao: str) -> str:
    """`v1.2.0` → `1.2.0`."""
    return versao.strip().removeprefix("v")


def ultima_tag_semver(tags: Iterable[str]) -> str | None:
    """A maior tag SemVer (com ou sem `v`); tags fora do padrão ficam de fora."""
    validas = [(chave, tag) for tag in tags if (chave := chave_semver(tag)) is not None]
    return max(validas)[1] if validas else None


# 1. Formato


_TITULO = re.compile(r"^#\s+\S")
_SECAO = re.compile(r"^##\s+(?P<resto>.*?)\s*$")
_SECAO_PADRAO = re.compile(r"^\[(?P<nome>[^\]]+)\](?:\s+-\s+(?P<data>\S+))?$")
_ENTRE_COLCHETES = re.compile(r"^\[(?P<nome>[^\]]+)\]")
_SEM_DATA = re.compile(r"\s*[-–—]\s*\S+$")
_SECAO_SOLTA = re.compile(r"^\[?(?P<nome>[^\]\s]+)\]?(?:\s*[-–—]\s*(?P<data>\S+))?$")
_CATEGORIA = re.compile(r"^###\s+(?P<nome>.+?)\s*$")
_ITEM = re.compile(r"^\s*[-*+]\s+\S")
_LINK = re.compile(r"^\[[^\]]+\]:\s")


@dataclass
class SecaoLida:  # pylint: disable=too-many-instance-attributes
    """Uma seção `##` do arquivo, com o que a verificação de formato precisa."""

    nome: str
    versao: str | None
    data: str | None
    titulo: str
    padrao: bool
    itens: int = 0
    itens_soltos: int = 0
    # (nome escrito, nome padrão ou None se fora do padrão, quantidade de itens)
    categorias: list[tuple[str, str | None, int]] = field(default_factory=list)
    idiomas: set[Idioma] = field(default_factory=set)

    @property
    def unreleased(self) -> bool:
        """Seção `[Unreleased]`."""
        return self.versao is None


def _secao(linha: str, resto: str) -> SecaoLida:
    """Seção a partir do cabeçalho `## ...`; `[Não lançado]` e sinônimos contam como abertas."""
    padrao = _SECAO_PADRAO.match(resto)
    achado = padrao or _SECAO_SOLTA.match(resto)
    nome = achado["nome"] if achado else resto
    entre = _ENTRE_COLCHETES.match(resto)
    idioma = (
        secao_aberta(nome)
        or (entre and secao_aberta(entre["nome"]))
        or secao_aberta(_SEM_DATA.sub("", resto).strip("[] "))
    )
    aberta = idioma is not None
    return SecaoLida(
        nome="Unreleased" if aberta else sem_prefixo(nome),
        versao=None if aberta else sem_prefixo(nome),
        data=achado["data"] if achado else None,
        titulo=linha.strip(),
        padrao=bool(padrao) and (aberta or bool(padrao["data"])),
        idiomas={idioma} if idioma else set(),
    )


def _contar(atual: SecaoLida, linha: str) -> None:
    """Categoria (`###`) ou entrada da seção atual."""
    if titulo_categoria := _CATEGORIA.match(linha):
        escrito = titulo_categoria["nome"]
        padrao, idioma = categoria(escrito)
        atual.categorias.append((escrito, padrao if idioma else None, 0))
        if idioma:
            atual.idiomas.add(idioma)
    elif _ITEM.match(linha) and not linha.startswith(("  ", "	")):
        atual.itens += 1
        if atual.categorias:
            escrito, padrao, quantidade = atual.categorias[-1]
            atual.categorias[-1] = (escrito, padrao, quantidade + 1)
        else:
            atual.itens_soltos += 1


def ler_secoes(texto: str) -> tuple[bool, list[SecaoLida]]:
    """Título presente e as seções do arquivo, na ordem em que aparecem."""
    titulo = False
    secoes: list[SecaoLida] = []
    em_comentario = False
    for linha in texto.splitlines():
        conteudo = linha.strip()
        if em_comentario or conteudo.startswith("<!--"):
            em_comentario = "-->" not in conteudo
            continue
        if _LINK.match(conteudo):
            continue
        if not secoes and _TITULO.match(linha):
            titulo = True
        elif secao := _SECAO.match(linha):
            secoes.append(_secao(linha, secao["resto"]))
        elif secoes:
            _contar(secoes[-1], linha)
    return titulo, secoes


def _data_valida(texto: str) -> bool:
    try:
        date.fromisoformat(texto)
    except ValueError:
        return False
    return re.fullmatch(r"\d{4}-\d{2}-\d{2}", texto) is not None


def _problemas_das_secoes(secoes: list[SecaoLida]) -> tuple[list[str], list[str]]:
    """Erros e avisos de cada seção (cabeçalho, data, categorias, vazias)."""
    erros: list[str] = []
    avisos: list[str] = []
    for secao in secoes:
        rotulo = "[Unreleased]" if secao.unreleased else f"[{secao.nome}]"
        if secao.unreleased and not secao.padrao:
            avisos.append(f"{rotulo}: cabeçalho fora do padrão \"## [Unreleased]\"")
        if not secao.unreleased:
            if chave_semver(secao.versao) is None:
                erros.append(f"{rotulo}: versão fora do SemVer")
            if secao.data is None:
                avisos.append(f"{rotulo}: seção sem data")
            elif not _data_valida(secao.data):
                erros.append(f"{rotulo}: data inválida ({secao.data}); use AAAA-MM-DD")
            elif not secao.padrao:
                avisos.append(f"{rotulo}: cabeçalho fora do padrão \"## [X.Y.Z] - AAAA-MM-DD\"")
            if secao.itens == 0:
                avisos.append(f"{rotulo}: seção vazia")
        for escrito, padrao, quantidade in secao.categorias:
            if padrao not in CATEGORIAS:
                avisos.append(f"{rotulo}: categoria fora do padrão \"{escrito}\"")
            elif quantidade == 0:
                avisos.append(f"{rotulo}: categoria {escrito} vazia")
        if secao.itens_soltos:
            avisos.append(
                f"{rotulo}: {_plural(secao.itens_soltos, 'entrada', 'entradas')} fora de categoria"
            )
    return erros, avisos


def _problemas_de_ordem(publicadas: list[SecaoLida]) -> list[str]:
    erros: list[str] = []
    vistas: set[str] = set()
    anterior: SecaoLida | None = None
    for secao in publicadas:
        if secao.versao in vistas:
            erros.append(f"[{secao.nome}]: seção repetida")
        vistas.add(secao.versao or "")
        chave, chave_anterior = chave_semver(secao.versao), (
            chave_semver(anterior.versao) if anterior else None
        )
        if chave and chave_anterior and chave >= chave_anterior and secao.versao != anterior.versao:
            erros.append(
                f"[{secao.nome}] aparece depois de [{anterior.nome}]: "
                "as versões precisam estar em ordem decrescente"
            )
        anterior = secao
    return erros


def verificar_formato(texto: str) -> tuple[Verificacao, list[SecaoLida]]:
    """Formato Keep a Changelog. Sem [Unreleased] é erro; categoria e seção vazia, aviso."""
    titulo, secoes = ler_secoes(texto)
    erros: list[str] = []
    avisos: list[str] = []
    abertas = [s for s in secoes if s.unreleased]
    if not abertas:
        erros.append("falta a seção ## [Unreleased] (ou ## [Não lançado])")
    elif secoes[0] is not abertas[0]:
        avisos.append("[Unreleased] precisa ser a primeira seção")
    if not titulo:
        avisos.append("falta o título (# Changelog)")
    if {"en", "pt"} <= set().union(*(s.idiomas for s in secoes)):
        avisos.append("mistura de português e inglês nos títulos: use um idioma só")
    problemas_erro, problemas_aviso = _problemas_das_secoes(secoes)
    erros += problemas_erro + _problemas_de_ordem([s for s in secoes if not s.unreleased])
    avisos += problemas_aviso
    itens = [ItemVerificado(texto=t) for t in erros + avisos]
    if erros:
        mensagem = f"Fora do Keep a Changelog: {erros[0]}"
        if len(erros) + len(avisos) > 1:
            mensagem += f" (e mais {len(erros) + len(avisos) - 1})"
        return _verificacao("formato", "erro", mensagem, itens), secoes
    if avisos:
        return (
            _verificacao(
                "formato",
                "aviso",
                f"Keep a Changelog com {_plural(len(avisos), 'ressalva', 'ressalvas')}",
                itens,
            ),
            secoes,
        )
    return _verificacao("formato", "ok", "Formato Keep a Changelog válido"), secoes


def formato_ilegivel(motivo: str) -> Verificacao:
    """Arquivo que não pôde ser lido como texto UTF-8."""
    return _verificacao("formato", "erro", f"CHANGELOG ilegível: {motivo}")


# 2. Versão


# Cada retorno é um caso diferente da comparação, com a sua frase.
def verificar_versao(  # pylint: disable=too-many-return-statements
    versoes: VersoesLidas, *, manifesto_ausente: str | None = None
) -> Verificacao:
    """CHANGELOG × manifesto × última tag. Divergência é erro; tag atrás é aviso."""
    if manifesto_ausente:
        return _verificacao(
            "versao",
            "erro",
            f"O manifesto escolhido ({manifesto_ausente}) não foi encontrado ou não tem versão",
        )
    changelog, manifesto = versoes.changelog, versoes.manifesto
    tag = sem_prefixo(versoes.tag) if versoes.tag else None
    rotulo_manifesto = versoes.manifesto_arquivo or "manifesto"
    itens = [
        ItemVerificado(texto=f"{rotulo} {valor}")
        for rotulo, valor in (
            ("CHANGELOG", changelog),
            (rotulo_manifesto, manifesto),
            ("tag", versoes.tag),
        )
        if valor
    ]
    presentes = [v for v in (changelog, manifesto, tag) if v]
    divergentes = {
        m.arquivo: m.versao
        for m in versoes.manifestos
        if manifesto and not m.ignorado and m.versao != manifesto
    }
    if changelog and manifesto and changelog != manifesto:
        return _verificacao(
            "versao",
            "erro",
            f"CHANGELOG ({changelog}) e {rotulo_manifesto} ({manifesto}) não conferem",
            itens,
        )
    referencia = changelog or manifesto
    if tag and referencia and tag != referencia:
        chave_tag, chave_ref = chave_semver(tag), chave_semver(referencia)
        if chave_tag and chave_ref and chave_tag < chave_ref:
            return _verificacao(
                "versao",
                "aviso",
                f"A última tag ({versoes.tag}) está atrás da versão {referencia}: "
                "falta rodar o git tag",
                itens,
            )
        return _verificacao(
            "versao", "erro", f"A última tag ({versoes.tag}) não confere com {referencia}", itens
        )
    if divergentes:
        extras = [ItemVerificado(texto=f"{a} {v}") for a, v in divergentes.items()]
        return _verificacao(
            "versao",
            "aviso",
            f"Os manifestos têm versões diferentes; o escolhido é {rotulo_manifesto}",
            itens + extras,
        )
    if len(presentes) < 2:
        if not presentes:
            return _verificacao("versao", "ok", "Nenhuma versão publicada ainda")
        return _verificacao("versao", "ok", "Só há uma versão para conferir", itens)
    nomes = ["CHANGELOG" if changelog else None, rotulo_manifesto if manifesto else None,
             "tag" if tag else None]
    return _verificacao(
        "versao",
        "ok",
        f"{', '.join(n for n in nomes if n)} conferem ({referencia})",
        itens,
    )


# 3. Tags


def verificar_tags(secoes: list[SecaoLida], tags: Iterable[str]) -> Verificacao:
    """Tag sem seção é erro; seção publicada sem tag é aviso.

    Seções mais antigas que a primeira tag existente são histórico (de antes de o projeto
    usar tags, ou de um repositório publicado com histórico novo): não geram aviso e vão
    para o fim da lista, no grupo "historico".
    """
    publicadas = {s.versao for s in secoes if s.versao}
    semver = {sem_prefixo(t): t for t in tags if chave_semver(t) is not None}
    sem_secao = sorted(
        (t for v, t in semver.items() if v not in publicadas), key=chave_semver, reverse=True
    )
    primeira = min((chave_semver(v) for v in semver), default=None)
    sem_tag: list[str] = []
    historico: list[str] = []
    for versao in sorted(
        (v for v in publicadas if v not in semver and chave_semver(v)),
        key=chave_semver,
        reverse=True,
    ):
        antiga = primeira is not None and chave_semver(versao) < primeira
        (historico if antiga else sem_tag).append(versao)
    itens = [ItemVerificado(texto=f"tag {t} sem seção no CHANGELOG") for t in sem_secao]
    itens += [ItemVerificado(texto=f"[{v}] sem tag") for v in sem_tag]
    itens += [
        ItemVerificado(texto=f"[{v}] histórico, antes da primeira tag", grupo="historico")
        for v in historico
    ]
    if sem_secao:
        mensagem = f"{_plural(len(sem_secao), 'tag', 'tags')} sem seção no CHANGELOG"
        if sem_tag:
            mensagem += f" e {_plural(len(sem_tag), 'seção', 'seções')} sem tag"
        return _verificacao("tags", "erro", mensagem, itens)
    if sem_tag:
        return _verificacao(
            "tags",
            "aviso",
            f"{_plural(len(sem_tag), 'seção publicada', 'seções publicadas')} sem tag: "
            "falta rodar o git tag",
            itens,
        )
    if not semver:
        return _verificacao("tags", "ok", "Nenhuma tag de versão no repositório")
    mensagem = "Toda tag tem uma seção correspondente"
    if historico:
        mensagem += (
            f"; {_plural(len(historico), 'seção', 'seções')} de histórico antes da primeira tag"
        )
    return _verificacao("tags", "ok", mensagem, itens)


# 4. Atraso


_RELEASE = re.compile(r"^chore\(release\)", re.IGNORECASE)
_PASTAS_DE_TESTE = {"test", "tests", "__tests__", "spec", "specs", "testes"}
_ARQUIVO_DE_TESTE = re.compile(
    r"(^test_.*\.py$|_test\.\w+$|\.(test|spec)\.\w+$|^conftest\.py$)", re.IGNORECASE
)


def arquivo_ignorado(caminho: str) -> bool:
    """Docs, testes e Markdown não pedem entrada no CHANGELOG."""
    partes = caminho.replace("\\", "/").split("/")
    nome = partes[-1]
    if nome.lower().endswith(".md"):
        return True
    if any(parte.lower() in _PASTAS_DE_TESTE or parte.lower() == "docs" for parte in partes[:-1]):
        return True
    return _ARQUIVO_DE_TESTE.search(nome) is not None


def mexe_em_codigo(commit: CommitComArquivos) -> bool:
    """Commit que conta para o atraso: não é merge nem release e toca código."""
    if commit.merge or _RELEASE.match(commit.titulo):
        return False
    return any(not arquivo_ignorado(arquivo) for arquivo in commit.arquivos)


def verificar_atraso(commits: list[CommitComArquivos], *, changelog_commitado: bool) -> Verificacao:
    """Commits em código depois do último commit que alterou o CHANGELOG."""
    em_codigo = [c for c in commits if mexe_em_codigo(c)]
    if not em_codigo:
        return _verificacao("atraso", "ok", "Nenhum commit em código sem CHANGELOG")
    quantidade = _plural(len(em_codigo), "commit em código", "commits em código")
    mensagem = (
        f"{quantidade} depois da última alteração do CHANGELOG"
        if changelog_commitado
        else f"{quantidade} e o CHANGELOG ainda não foi commitado"
    )
    itens = [
        ItemVerificado(texto=f"{c.hash_curto} {c.titulo}", hash=c.hash) for c in em_codigo
    ]
    return _verificacao("atraso", "aviso", mensagem, itens)


# 5. Cards e 6. Pendente de commit


def cards_verificados(cards: Iterable[Card], projeto: Projeto) -> list[Card]:
    """Cards criados depois do cadastro do projeto e sem "não precisa de entrada"."""
    return [
        c
        for c in cards
        if not c.changelog_dispensado and c.criado_em >= projeto.criado_em
    ]


def verificar_cards(cards: Iterable[Card], entradas: Entradas) -> Verificacao:
    """Card em "Em testes" ou "Concluído" sem entrada (ou com linha que não está no arquivo)."""
    faltando = []
    for card in sorted(cards, key=lambda c: c.numero):
        if card.coluna not in (Coluna.TESTING, Coluna.DONE) or entradas.tem(card):
            continue
        onde = "em testes" if card.coluna == Coluna.TESTING else "concluído"
        motivo = (
            "a linha informada não está no arquivo"
            if card.changelog_linha
            else "sem entrada no CHANGELOG"
        )
        faltando.append(
            ItemVerificado(texto=f"#{card.numero} {onde}: {motivo}", card=card.numero)
        )
    if not faltando:
        return _verificacao("cards", "ok", "Todo card em testes ou concluído tem entrada")
    return _verificacao(
        "cards",
        "aviso",
        f"{_plural(len(faltando), 'card', 'cards')} em testes ou concluído sem entrada",
        faltando,
    )


@dataclass(frozen=True)
class Principal:
    """O branch principal (`main`) quando a pasta está em outro branch."""

    branch: str
    nome: str
    entradas: Entradas


def verificar_pendentes(
    cards: Iterable[Card], pasta: Entradas, head: Entradas, principal: Principal | None = None
) -> tuple[Verificacao, list[Card]]:
    """Linhas do `skyle_done` na pasta e não no HEAD; devolve também os cards a confirmar.

    Com `principal` (a pasta está num branch que não é o principal), a linha que já está no
    HEAD do branch só é confirmada quando chega ao principal; até lá, aparece no grupo
    "branch", sem aviso.
    """
    pendentes: list[ItemVerificado] = []
    no_branch: list[ItemVerificado] = []
    confirmar: list[Card] = []
    for card in sorted(cards, key=lambda c: c.numero):
        if not card.changelog_linha or card.changelog_confirmado:
            continue
        if head.tem(card):
            if principal is None or principal.entradas.tem(card):
                confirmar.append(card)
            else:
                no_branch.append(
                    ItemVerificado(
                        texto=(
                            f"#{card.numero}: no branch {principal.branch}, "
                            f"ainda não está no {principal.nome}"
                        ),
                        card=card.numero,
                        grupo="branch",
                    )
                )
        elif pasta.tem(card):
            pendentes.append(
                ItemVerificado(texto=f"#{card.numero}: {card.changelog_linha}", card=card.numero)
            )
    if pendentes:
        return (
            _verificacao(
                "pendente",
                "aviso",
                f"{_plural(len(pendentes), 'linha aguardando', 'linhas aguardando')} seu commit",
                pendentes + no_branch,
            ),
            confirmar,
        )
    if no_branch and principal is not None:
        return (
            _verificacao(
                "pendente",
                "ok",
                f"{_plural(len(no_branch), 'linha commitada', 'linhas commitadas')} no branch "
                f"{principal.branch}, ainda fora do {principal.nome}",
                no_branch,
            ),
            confirmar,
        )
    return _verificacao("pendente", "ok", "Nenhuma linha aguardando commit"), confirmar


# Selo


def selo(verificacoes: list[Verificacao]) -> Selo:
    """Vermelho com erro (versão, formato ou tag); amarelo com aviso; verde se tudo ok."""
    pior = max((_GRAVIDADE[v.estado] for v in verificacoes), default=0)
    return ("verde", "amarelo", "vermelho")[pior]


def sem_changelog(motivo: str, fonte: Fonte | None = None) -> ResultadoVerificacao:
    """Selo cinza: não há CHANGELOG para verificar."""
    return ResultadoVerificacao(selo="cinza", disponivel=False, motivo=motivo, fonte=fonte)


# Projeto com pasta


def _ler_changelog_da_pasta(pasta: Path) -> tuple[str, bytes] | None:
    for nome in NOMES_CHANGELOG:
        caminho = pasta / nome
        if caminho.is_file():
            return nome, caminho.read_bytes()
    return None


# Lockfiles: uma subpasta com um deles é um projeto à parte (o vídeo, a documentação...).
LOCKFILES = (
    "package-lock.json",
    "npm-shrinkwrap.json",
    "yarn.lock",
    "pnpm-lock.yaml",
    "bun.lock",
    "bun.lockb",
    "poetry.lock",
    "uv.lock",
    "Pipfile.lock",
    "pdm.lock",
    "Cargo.lock",
    "pubspec.lock",
    "composer.lock",
    "Gemfile.lock",
    "packages.lock.json",
)


def manifestos_ignorados(projeto) -> set[str]:
    """Caminhos de "Manifestos ignorados" do projeto (JSON); vazio se não houver."""
    try:
        lidos = json.loads(getattr(projeto, "manifestos_ignorados", None) or "[]")
    except ValueError:
        return set()
    if not isinstance(lidos, list):
        return set()
    return {c.strip().replace("\\", "/").strip("/") for c in lidos if isinstance(c, str)}


def subprojeto(pasta: Path, arquivo: str) -> bool:
    """Manifesto numa subpasta com lockfile próprio: é outro projeto."""
    if "/" not in arquivo:
        return False
    subpasta = pasta / arquivo.rsplit("/", 1)[0]
    return any((subpasta / nome).is_file() for nome in LOCKFILES)


def _versoes_da_pasta(
    pasta: Path, projeto: Projeto, secoes: list[SecaoLida], tags: set[str]
) -> tuple[VersoesLidas, str | None]:
    encontrados = manifestos(pasta)
    ignorados = manifestos_ignorados(projeto)
    lidos = [
        ManifestoLido(
            arquivo=arquivo,
            versao=versao,
            ignorado=arquivo != projeto.manifesto_versao
            and (arquivo in ignorados or subprojeto(pasta, arquivo)),
        )
        for arquivo, versao in encontrados.items()
    ]
    sugerido = next((m.arquivo for m in lidos if not m.ignorado), None)
    escolhido = projeto.manifesto_versao or sugerido
    ausente = None
    if projeto.manifesto_versao and projeto.manifesto_versao not in encontrados:
        ausente = projeto.manifesto_versao
    versoes = VersoesLidas(
        changelog=next((s.versao for s in secoes if s.versao), None),
        manifesto=encontrados.get(escolhido) if escolhido else None,
        manifesto_arquivo=escolhido,
        tag=ultima_tag_semver(tags),
        manifestos=lidos,
        manifesto_sugerido=sugerido,
    )
    return versoes, ausente


def principal_da_pasta(pasta: Path, nome: str, entradas: EntradasDoProjeto) -> Principal | None:
    """O branch principal quando a pasta está em outro branch (fluxo com branches e PRs)."""
    atual = git.branch_nomeado(pasta)
    referencia = git.branch_principal(pasta)
    if not atual or not referencia:
        return None
    nome_principal = referencia.rsplit("/", 1)[-1] if referencia.startswith("origin/") else (
        referencia
    )
    if atual == nome_principal:
        return None
    return Principal(
        branch=atual,
        nome=nome_principal,
        entradas=entradas.de(git.arquivo_na_ref(pasta, referencia, nome)),
    )


def _verificacoes_do_git(
    pasta: Path,
    nome: str,
    *,
    secoes: list[SecaoLida],
    tags: set[str],
    cards: list[Card],
    entradas: Entradas,
    leitura: EntradasDoProjeto,
) -> tuple[list[Verificacao], list[Card]]:
    """Tags, atraso, cards e pendente de commit, para uma pasta com repositório."""
    ultimo = git.ultimo_commit_do_arquivo(pasta, nome)
    commits = git.commits_com_arquivos(pasta, desde=ultimo, limite=LIMITE_COMMITS)
    pendente, confirmar = verificar_pendentes(
        cards,
        entradas,
        leitura.de(git.arquivo_no_head(pasta, nome)),
        principal_da_pasta(pasta, nome, leitura),
    )
    return [
        verificar_tags(secoes, tags),
        verificar_atraso(commits, changelog_commitado=ultimo is not None),
        verificar_cards(cards, entradas),
        pendente,
    ], confirmar


def verificar_pasta(  # pylint: disable=too-many-locals
    pasta: Path, projeto: Projeto, cards: list[Card]
) -> tuple[ResultadoVerificacao, list[Card]]:
    """As seis verificações de um projeto com pasta; devolve também os cards alterados
    (linha confirmada no HEAD ou linha guardada atualizada), para gravar."""
    tem_git = git.eh_repositorio(pasta)
    tags_observadas = git.tags_observadas(pasta) if tem_git else None
    tags = tags_observadas or set()
    head = git.hash_do_head(pasta) if tem_git else None
    lido = _ler_changelog_da_pasta(pasta)
    if lido is None:
        resultado = sem_changelog("a pasta não tem CHANGELOG.md", "local")
        resultado.observar_atividade(tags_observadas, head, None)
        return resultado, []
    nome, conteudo = lido
    verificaveis = cards_verificados(cards, projeto)
    try:
        texto = conteudo.decode("utf-8-sig")
    except UnicodeDecodeError:
        motivo = "o arquivo não está em UTF-8"
        verificacoes = [formato_ilegivel(motivo)] + [
            indisponivel(chave, "CHANGELOG ilegível")
            for chave in ("versao", "tags", "atraso", "cards", "pendente")
        ]
        resultado = ResultadoVerificacao(
            selo="vermelho", disponivel=True, fonte="local", arquivo=nome,
            verificacoes=verificacoes,
        )
        resultado.observar_atividade(tags_observadas, head, None)
        return resultado, []
    formato, secoes = verificar_formato(texto)
    versoes, ausente = _versoes_da_pasta(pasta, projeto, secoes, tags)
    verificacoes = [formato, verificar_versao(versoes, manifesto_ausente=ausente)]
    confirmar: list[Card] = []
    leitura = EntradasDoProjeto.do(projeto)
    entradas = leitura.de(texto)
    alterados = atualizar_linhas(verificaveis, entradas)
    if tem_git:
        do_git, confirmar = _verificacoes_do_git(
            pasta, nome, secoes=secoes, tags=tags, cards=verificaveis, entradas=entradas,
            leitura=leitura,
        )
        for card in confirmar:
            card.changelog_confirmado = True
        if tags_observadas is None:
            do_git[0] = indisponivel("tags", "não foi possível consultar as tags do repositório")
        verificacoes += do_git
    else:
        sem_git = "a pasta não é um repositório git"
        verificacoes += [
            indisponivel("tags", sem_git),
            indisponivel("atraso", sem_git),
            verificar_cards(verificaveis, entradas),
            indisponivel("pendente", sem_git),
        ]
    resultado = ResultadoVerificacao(
        selo=selo(verificacoes),
        disponivel=True,
        fonte="local",
        arquivo=nome,
        versoes=versoes,
        verificacoes=verificacoes,
    )
    versoes_publicadas = None
    if formato.estado != "erro":
        versoes_publicadas = frozenset(
            versao.versao for versao in ler_changelog(texto, tags) if versao.versao is not None
        )
    resultado.observar_atividade(tags_observadas, head, versoes_publicadas)
    return resultado, list({id(c): c for c in alterados + confirmar}.values())


# Projeto só com repositório


def verificar_remoto(  # pylint: disable=too-many-locals
    cliente: Cliente, repositorio: Repositorio, projeto: Projeto, cards: list[Card]
) -> ResultadoVerificacao:
    """Formato, versão × tag, tags e cards pela API; atraso e pendente ficam indisponíveis."""
    fonte: Fonte = repositorio.provedor
    texto = nome = None
    for candidato in NOMES_CHANGELOG:
        texto = ler_arquivo(cliente, repositorio, candidato)
        if texto is not None:
            nome = candidato
            break
    tags = set(ler_tags(cliente, repositorio))
    if texto is None:
        resultado = sem_changelog(f"o repositório no {NOME[fonte]} não tem CHANGELOG.md", fonte)
        resultado.observar_atividade(tags, None, None)
        return resultado
    formato, secoes = verificar_formato(texto)
    verificaveis = cards_verificados(cards, projeto)
    entradas = EntradasDoProjeto.do(projeto).de(texto)
    # Os cards são do banco: a linha atualizada é gravada por quem chamou.
    atualizar_linhas(verificaveis, entradas)
    versoes = VersoesLidas(
        changelog=next((s.versao for s in secoes if s.versao), None),
        tag=ultima_tag_semver(tags),
    )
    ausente = None
    if projeto.manifesto_versao:
        conteudo = ler_arquivo(cliente, repositorio, projeto.manifesto_versao)
        versao = versao_no_texto(projeto.manifesto_versao, conteudo) if conteudo else None
        versoes.manifesto_arquivo = projeto.manifesto_versao
        versoes.manifesto = versao
        if versao is None:
            ausente = projeto.manifesto_versao
        else:
            versoes.manifestos = [ManifestoLido(arquivo=projeto.manifesto_versao, versao=versao)]
    verificacoes = [
        formato,
        verificar_versao(versoes, manifesto_ausente=ausente),
        verificar_tags(secoes, tags),
        indisponivel("atraso", SEM_PASTA),
        verificar_cards(verificaveis, entradas),
        indisponivel("pendente", SEM_PASTA),
    ]
    resultado = ResultadoVerificacao(
        selo=selo(verificacoes),
        disponivel=True,
        fonte=fonte,
        arquivo=nome,
        versoes=versoes,
        verificacoes=verificacoes,
    )
    versoes_publicadas = None
    if formato.estado != "erro":
        versoes_publicadas = frozenset(
            versao.versao for versao in ler_changelog(texto, tags) if versao.versao is not None
        )
    resultado.observar_atividade(tags, None, versoes_publicadas)
    return resultado
