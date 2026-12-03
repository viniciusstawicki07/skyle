# SPDX-License-Identifier: AGPL-3.0-or-later
"""Ligação de commits aos cards (`#24` na mensagem) e varredura do git local.

A regra é a mesma para o git local e para o GitHub/GitLab: cada `#N` da
mensagem que corresponde a um card do projeto vira uma ligação (uma por card e
hash) e um evento do ator "sistema". Commits de merge não ligam: a mensagem
deles costuma citar o número do pull request, não o do card.

Rede de segurança: numa varredura incremental (commit novo, visto depois que o
Skyle já acompanhava o projeto), um card citado em "A fazer" ou "Em andamento"
vai para "Em testes". Nunca para "Concluído".
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Iterable
from pathlib import Path

from sqlalchemy import Engine
from sqlmodel import Session, col, select

from skyle import componentes as comp
from skyle import git, referencias
from skyle.caminhos import CaminhoRecusado, RaizMontada
from skyle.git import CommitGit
from skyle.models import (
    Ator,
    Card,
    Coluna,
    CommitCard,
    Componente,
    Evento,
    LeituraGit,
    ModoProjeto,
    Projeto,
    agora,
)
from skyle.servicos import mover_card

logger = logging.getLogger("skyle")

# Teto da primeira leitura de um repositório (o histórico inteiro pode ser grande).
LIMITE_PRIMEIRA_VARREDURA = 5000


def cards_citados(mensagem: str, prefixo: str | None = None) -> list[int]:
    """Números citados na mensagem, sem repetir, na ordem em que aparecem.

    `#24` no projeto sem prefixo; `SK-24` no projeto com prefixo `SK` (veja `referencias`).
    """
    vistos: dict[int, None] = {}
    for achado in referencias.citacao(prefixo).finditer(mensagem):
        vistos.setdefault(int(achado["n"]), None)
    return list(vistos)


def pasta_do_projeto(projeto, raiz: RaizMontada | None) -> Path | str:
    """Pasta real do projeto (ou de um componente) dentro da raiz montada, ou o motivo de
    não haver uma. Aceita o `Projeto` ou a `VisaoComponente`."""
    if projeto.modo != ModoProjeto.PASTA:
        return "projeto sem pasta local"
    if raiz is None or not raiz.disponivel():
        return "pasta raiz não montada no container"
    container = projeto.pasta_container or raiz.para_container(projeto.pasta_host)
    if not container:
        return "a pasta do projeto não está dentro da pasta raiz montada"
    try:
        pasta = raiz.resolver_absoluto(container)
    except CaminhoRecusado:
        return "a pasta do projeto não está dentro da pasta raiz montada"
    return pasta if pasta.is_dir() else f"a pasta {projeto.pasta_host or container} não existe"


def _cards_por_numero(sessao: Session, projeto: Projeto, numeros: set[int]) -> dict[int, Card]:
    if not numeros:
        return {}
    cards = sessao.exec(
        select(Card).where(Card.projeto_id == projeto.id, col(Card.numero).in_(numeros))
    )
    return {card.numero: card for card in cards}


def _ja_ligados(sessao: Session, projeto: Projeto, hashes: set[str]) -> set[tuple[int, str]]:
    if not hashes:
        return set()
    linhas = sessao.exec(
        select(CommitCard.card_id, CommitCard.hash).where(
            CommitCard.projeto_id == projeto.id, col(CommitCard.hash).in_(hashes)
        )
    )
    return set(map(tuple, linhas))


def ligar_commits(
    sessao: Session,
    projeto: Projeto,
    commits: Iterable[CommitGit],
    *,
    rede_de_seguranca: bool,
    componente_id: int | None = None,
) -> int:
    """Liga cada commit aos cards que ele cita e devolve quantas ligações novas surgiram.

    Não faz commit no banco: quem chama decide quando gravar.
    """
    citacoes = [
        (commit, cards_citados(commit.mensagem, projeto.prefixo_cards))
        for commit in commits
        if not commit.merge
    ]
    citacoes = [(commit, numeros) for commit, numeros in citacoes if numeros]
    cards = _cards_por_numero(sessao, projeto, {n for _, numeros in citacoes for n in numeros})
    existentes = _ja_ligados(sessao, projeto, {commit.hash for commit, _ in citacoes})
    novas = 0
    # Do mais antigo ao mais novo, para os eventos saírem na ordem dos commits.
    for commit, numeros in reversed(citacoes):
        for numero in numeros:
            card = cards.get(numero)
            if card is None or (card.id, commit.hash) in existentes:
                continue
            existentes.add((card.id, commit.hash))
            _registrar_ligacao(sessao, projeto, card, commit, componente_id)
            novas += 1
            if (
                rede_de_seguranca
                and card.coluna in (Coluna.TODO, Coluna.DOING)
                # O git guarda segundos inteiros; o card, microssegundos.
                and commit.em >= card.criado_em.replace(microsecond=0)
            ):
                mover_card(sessao, projeto, card, Coluna.TESTING, Ator.SISTEMA)
    return novas


def _registrar_ligacao(
    sessao: Session, projeto: Projeto, card: Card, commit: CommitGit, componente_id: int | None
) -> None:
    titulo = commit.titulo[:200]
    sessao.add(
        CommitCard(
            projeto_id=projeto.id,
            card_id=card.id,
            componente_id=componente_id,
            hash=commit.hash,
            hash_curto=commit.hash_curto[:16],
            titulo=titulo,
            autor=commit.autor[:120],
            em=commit.em,
        )
    )
    # O evento leva a data do commit; a última atividade só avança, nunca volta.
    sessao.add(
        Evento(
            projeto_id=projeto.id,
            card_id=card.id,
            ator=Ator.SISTEMA,
            tipo="commit_ligado",
            texto=f"#{card.numero} citado no commit {commit.hash_curto}: {titulo}",
            em=commit.em,
        )
    )
    if projeto.ultima_atividade_em is None or commit.em > projeto.ultima_atividade_em:
        projeto.ultima_atividade_em = commit.em
        sessao.add(projeto)


def varrer_pasta(sessao: Session, projeto: Projeto, componente: Componente, pasta: Path) -> int:
    """Lê os commits novos do HEAD do componente desde o último hash visto e liga aos cards.

    `#N` de qualquer componente liga ao card N do projeto. Devolve quantas ligações novas
    surgiram. Grava no banco.
    """
    head = git.hash_do_head(pasta)
    leitura = sessao.get(LeituraGit, componente.id)
    anterior = leitura.ultimo_hash if leitura else None
    if head is None or head == anterior:
        return 0
    incremental = anterior is not None and git.commit_existe(pasta, anterior)
    commits = git.log(
        pasta,
        desde=anterior if incremental else None,
        limite=None if incremental else LIMITE_PRIMEIRA_VARREDURA,
    )
    # Rede de segurança só para commits novos: a primeira leitura é histórico.
    novas = ligar_commits(
        sessao, projeto, commits, rede_de_seguranca=anterior is not None,
        componente_id=componente.id,
    )
    leitura = leitura or LeituraGit(componente_id=componente.id, ultimo_hash=head)
    leitura.ultimo_hash = head
    leitura.lido_em = agora()
    sessao.add(leitura)
    sessao.commit()
    return novas


def varrer_projeto(sessao: Session, projeto: Projeto, raiz: RaizMontada | None) -> int:
    """Varre cada componente com pasta e repositório; soma as ligações novas."""
    total = 0
    for componente in comp.garantir(sessao, projeto):
        pasta = pasta_do_projeto(comp.visao(projeto, componente), raiz)
        if isinstance(pasta, str) or not git.eh_repositorio(pasta):
            continue
        total += varrer_pasta(sessao, projeto, componente, pasta)
    return total


def para_cada_projeto_com_pasta(
    engine: Engine, acao: Callable[[Session, Projeto], int], falha: str
) -> int:
    """Roda `acao` em cada projeto com pasta, numa sessão própria; soma os retornos.

    Erro num projeto vai para o log (`falha` com o id) e não afeta os outros.
    """
    total = 0
    with Session(engine) as sessao:
        ids = sessao.exec(select(Projeto.id).where(Projeto.modo == ModoProjeto.PASTA)).all()
    for projeto_id in ids:
        try:
            with Session(engine) as sessao:
                projeto = sessao.get(Projeto, projeto_id)
                if projeto is not None:
                    total += acao(sessao, projeto)
        except Exception:  # pylint: disable=broad-exception-caught
            logger.warning(falha, projeto_id, exc_info=True)
    return total


def varrer_todos(engine: Engine, raiz: RaizMontada | None) -> int:
    """Varre todos os projetos com pasta. Erro numa pasta não afeta as outras."""
    return para_cada_projeto_com_pasta(
        engine,
        lambda sessao, projeto: varrer_projeto(sessao, projeto, raiz),
        "Falha ao ler o git do projeto %s",
    )
