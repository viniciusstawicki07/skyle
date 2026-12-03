# SPDX-License-Identifier: AGPL-3.0-or-later
"""Aba Commits do projeto e commits ligados a cada card.

Num projeto multirepo (fase 15), a lista junta os repositórios dos componentes por data,
com o componente de cada commit, e `?componente=` filtra um só.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Query, Request
from pydantic import BaseModel, Field
from sqlmodel import Session, col, select

from skyle import componentes as comp
from skyle import git
from skyle.api.dependencias import CardDep, ProjetoDep, SessaoDep, nao_encontrado
from skyle.commits import cards_citados, ligar_commits, pasta_do_projeto, varrer_pasta
from skyle.deteccao import versao_do_manifesto
from skyle.git import CommitGit
from skyle.models import Card, CommitCard, Componente, LeituraGit, ModoProjeto, Projeto, agora
from skyle.provedores import (
    NOME,
    CacheProvedores,
    Cliente,
    ErroProvedor,
    PaginaRemota,
    identificar_repositorio,
    ler_pagina,
    ler_token,
    url_gitlab,
)

router = APIRouter(tags=["commits"])

Fonte = Literal["local", "github", "gitlab"]


class CommitLeitura(BaseModel):
    """Um commit na lista da aba Commits."""

    hash: str
    hash_curto: str
    titulo: str
    autor: str
    em: datetime
    tags: list[str] = Field(default_factory=list)
    cards: list[int] = Field(default_factory=list)
    merge: bool = False
    url: str | None = None
    componente_id: int | None = None
    componente: str | None = None


class DivergenciaLeitura(BaseModel):
    """À frente e atrás da referência local do remoto."""

    referencia: str
    a_frente: int
    atras: int


class ComponenteCommits(BaseModel):
    """Situação do repositório de um componente na aba Commits."""

    componente_id: int
    nome: str
    disponivel: bool
    motivo: str | None = None
    fonte: Fonte | None = None
    branch: str | None = None
    ultima_tag: str | None = None
    versao_manifesto: str | None = None
    manifesto: str | None = None
    divergencia: DivergenciaLeitura | None = None


class CommitsLeitura(BaseModel):
    """Dados da aba Commits; `disponivel=False` traz o motivo em uma linha.

    Os campos de cima são do primeiro componente (ou do filtrado); `componentes` traz a
    situação de cada repositório do projeto.
    """

    disponivel: bool
    motivo: str | None = None
    fonte: Fonte | None = None
    branch: str | None = None
    ultima_tag: str | None = None
    versao_manifesto: str | None = None
    manifesto: str | None = None
    divergencia: DivergenciaLeitura | None = None
    commits: list[CommitLeitura] = Field(default_factory=list)
    pagina: int = 1
    tem_mais: bool = False
    componentes: list[ComponenteCommits] = Field(default_factory=list)


class CommitDoCard(BaseModel):
    """Commit ligado a um card pela citação `#N`."""

    model_config = {"from_attributes": True}

    hash: str
    hash_curto: str
    titulo: str
    autor: str
    em: datetime
    componente_id: int | None = None


def numeros_dos_cards(sessao: Session, projeto: Projeto) -> set[int]:
    """Números dos cards do projeto, para mostrar só as citações que existem."""
    return set(sessao.exec(select(Card.numero).where(Card.projeto_id == projeto.id)).all())


def _leitura_de(
    commit: CommitGit, existentes: set[int], url: str | None = None, prefixo: str | None = None
) -> CommitLeitura:
    return CommitLeitura(
        hash=commit.hash,
        hash_curto=commit.hash_curto,
        titulo=commit.titulo,
        autor=commit.autor,
        em=commit.em,
        tags=list(commit.tags),
        cards=[]
        if commit.merge
        else [n for n in cards_citados(commit.mensagem, prefixo) if n in existentes],
        merge=commit.merge,
        url=url,
    )


def _commits_locais(  # pylint: disable=too-many-arguments,too-many-positional-arguments
    sessao: Session,
    projeto: Projeto,
    componente: Componente,
    pasta: Path,
    pagina: int,
    por_pagina: int,
) -> CommitsLeitura:
    if not git.eh_repositorio(pasta):
        return CommitsLeitura(
            disponivel=False, fonte="local", motivo="a pasta não é um repositório git"
        )
    if pagina == 1:
        # Abrir a aba também varre, sem esperar o ciclo de 60 s.
        varrer_pasta(sessao, projeto, componente, pasta)
    existentes = numeros_dos_cards(sessao, projeto)
    lidos = git.log(pasta, pular=(pagina - 1) * por_pagina, limite=por_pagina + 1)
    versao, manifesto = versao_do_manifesto(pasta)
    divergencia = git.divergencia(pasta)
    return CommitsLeitura(
        disponivel=True,
        fonte="local",
        branch=git.branch_atual(pasta),
        ultima_tag=git.ultima_tag(pasta),
        versao_manifesto=versao,
        manifesto=manifesto,
        divergencia=DivergenciaLeitura(**vars(divergencia)) if divergencia else None,
        commits=[
            _leitura_de(commit, existentes, prefixo=projeto.prefixo_cards)
            for commit in lidos[:por_pagina]
        ],
        pagina=pagina,
        tem_mais=len(lidos) > por_pagina,
    )


def _ligar_remotos(
    sessao: Session, projeto: Projeto, componente: Componente, pagina: PaginaRemota
) -> None:
    """Mesma ligação `#N` do git local; a rede de segurança vale a partir da 2ª leitura."""
    if not pagina.commits:
        return
    leitura = sessao.get(LeituraGit, componente.id)
    ligar_commits(
        sessao, projeto, pagina.commits, rede_de_seguranca=leitura is not None,
        componente_id=componente.id,
    )
    leitura = leitura or LeituraGit(
        componente_id=componente.id, ultimo_hash=pagina.commits[0].hash
    )
    leitura.ultimo_hash = pagina.commits[0].hash
    leitura.lido_em = agora()
    sessao.add(leitura)
    sessao.commit()


def _commits_remotos(  # pylint: disable=too-many-arguments,too-many-positional-arguments
    sessao: Session,
    projeto: Projeto,
    componente: Componente,
    cache: CacheProvedores,
    pagina: int,
    por_pagina: int,
) -> CommitsLeitura:
    repo = identificar_repositorio(componente.repo_url, url_gitlab(sessao))
    if isinstance(repo, str):
        return CommitsLeitura(disponivel=False, motivo=repo)
    token = ler_token(sessao, repo.provedor)
    if token is None:
        return CommitsLeitura(
            disponivel=False,
            fonte=repo.provedor,
            motivo=f"salve um token do {NOME[repo.provedor]} em Configurações › Integrações git",
        )
    chave = (repo.provedor, repo.caminho, pagina, por_pagina)
    lida = cache.obter(chave)
    if lida is None:
        try:
            cliente = Cliente(repo.provedor, token, url_gitlab(sessao))
            lida = ler_pagina(cliente, repo, pagina, por_pagina)
        except ErroProvedor as erro:
            return CommitsLeitura(disponivel=False, fonte=repo.provedor, motivo=str(erro))
        cache.guardar(chave, lida)
        if pagina == 1:
            _ligar_remotos(sessao, projeto, componente, lida)
    existentes = numeros_dos_cards(sessao, projeto)
    return CommitsLeitura(
        disponivel=True,
        fonte=repo.provedor,
        branch=lida.branch,
        ultima_tag=lida.ultima_tag,
        commits=[
            _leitura_de(c, existentes, lida.urls.get(c.hash), projeto.prefixo_cards)
            for c in lida.commits
        ],
        pagina=pagina,
        tem_mais=lida.tem_mais,
    )


def _commits_do_componente(  # pylint: disable=too-many-arguments,too-many-positional-arguments
    sessao: Session,
    projeto: Projeto,
    componente: Componente,
    request: Request,
    pagina: int,
    por_pagina: int,
) -> CommitsLeitura:
    """Commits de um componente, do git local ou do GitHub/GitLab, com a etiqueta dele."""
    visao = comp.visao(projeto, componente)
    if visao.modo == ModoProjeto.REPO:
        cache = request.app.state.cache_provedores
        lido = _commits_remotos(sessao, projeto, componente, cache, pagina, por_pagina)
    else:
        pasta = pasta_do_projeto(visao, request.app.state.ambiente.raiz)
        if isinstance(pasta, str):
            lido = CommitsLeitura(disponivel=False, motivo=pasta)
        else:
            lido = _commits_locais(sessao, projeto, componente, pasta, pagina, por_pagina)
    for commit in lido.commits:
        commit.componente_id, commit.componente = componente.id, componente.nome
    lido.componentes = [
        ComponenteCommits(
            componente_id=componente.id,
            nome=componente.nome,
            **lido.model_dump(
                include={
                    "disponivel", "motivo", "fonte", "branch", "ultima_tag",
                    "versao_manifesto", "manifesto", "divergencia",
                }
            ),
        )
    ]
    return lido


def _mesclar(lidos: list[CommitsLeitura], pagina: int, por_pagina: int) -> CommitsLeitura:
    """Junta os repositórios por data; cada um foi lido até o fim da página pedida."""
    base = next((lido for lido in lidos if lido.disponivel), lidos[0])
    todos = sorted(
        (commit for lido in lidos for commit in lido.commits),
        key=lambda commit: commit.em,
        reverse=True,
    )
    inicio = (pagina - 1) * por_pagina
    return base.model_copy(
        update={
            "disponivel": any(lido.disponivel for lido in lidos),
            "commits": todos[inicio : inicio + por_pagina],
            "pagina": pagina,
            "tem_mais": len(todos) > inicio + por_pagina or any(l.tem_mais for l in lidos),
            "componentes": [item for lido in lidos for item in lido.componentes],
        }
    )


@router.get("/projetos/{slug}/commits", response_model=CommitsLeitura)
def commits_do_projeto(  # pylint: disable=too-many-arguments,too-many-positional-arguments
    projeto: ProjetoDep,
    sessao: SessaoDep,
    request: Request,
    pagina: int = Query(default=1, ge=1, le=1000),
    por_pagina: int = Query(default=30, ge=1, le=100),
    componente: int | None = Query(default=None, description="só o repositório deste componente"),
):
    """Commits recentes de cada componente: do git local ou do GitHub/GitLab, por data."""
    componentes = comp.garantir(sessao, projeto)
    if componente is not None:
        componentes = [c for c in componentes if c.id == componente]
        if not componentes:
            raise nao_encontrado(f"componente {componente} não existe neste projeto")
    if len(componentes) == 1:
        return _commits_do_componente(
            sessao, projeto, componentes[0], request, pagina, por_pagina
        )
    # Cada repositório é lido do começo até o fim da página pedida, e a lista é cortada
    # depois de ordenar por data (o remoto lê a mesma página, aproximado).
    lidos = []
    for item in componentes:
        if comp.modo_do(item, projeto) == ModoProjeto.REPO:
            lidos.append(_commits_do_componente(sessao, projeto, item, request, pagina, por_pagina))
        else:
            lido = _commits_do_componente(
                sessao, projeto, item, request, 1, min(pagina * por_pagina, 5000)
            )
            lidos.append(lido)
    return _mesclar(lidos, pagina, por_pagina)


@router.get("/cards/{card_id}/commits", response_model=list[CommitDoCard])
def commits_do_card(card: CardDep, sessao: SessaoDep):
    """Commits que citam o card, do mais novo ao mais antigo."""
    return sessao.exec(
        select(CommitCard)
        .where(CommitCard.card_id == card.id)
        .order_by(col(CommitCard.em).desc(), col(CommitCard.id).desc())
    ).all()
