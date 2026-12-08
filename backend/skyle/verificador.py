# SPDX-License-Identifier: AGPL-3.0-or-later
"""Cache e orquestração da verificação do CHANGELOG (o `Verificador`).

Guarda o último resultado de cada projeto e só refaz quando algo mudou. Num projeto
multirepo (fase 15), verifica cada componente e combina: o selo do projeto é o pior.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import Engine
from sqlmodel import Session, select

from skyle import componentes as comp
from skyle import git
from skyle.atividade import registrar_mudancas_observadas
from skyle.caminhos import RaizMontada
from skyle.commits import para_cada_projeto_com_pasta, pasta_do_projeto
from skyle.models import Card, Componente, ModoProjeto, Projeto
from skyle.provedores import (
    CACHE_SEGUNDOS,
    NOME,
    Cliente,
    ErroProvedor,
    identificar_repositorio,
    ler_token,
    url_gitlab,
)
from skyle.verificacao import (
    LOCKFILES,
    NOMES_CHANGELOG,
    VALIDADE_SEGUNDOS,
    EntradasDoProjeto,
    ResultadoVerificacao,
    _ler_changelog_da_pasta,
    sem_changelog,
    verificar_pasta,
    verificar_remoto,
)

# Ordem do pior selo entre componentes: cinza (sem CHANGELOG) só vence se todos forem cinza.
_ORDEM_SELO: dict[str, int] = {"cinza": 0, "verde": 1, "amarelo": 2, "vermelho": 3}


# Cache e orquestração


def _estado_do_arquivo(caminho: Path) -> tuple[int, int] | None:
    try:
        estado = caminho.stat()
    except OSError:
        return None
    return estado.st_mtime_ns, estado.st_size


def _assinatura_dos_cards(cards: list[Card]) -> tuple:
    return tuple(
        (
            c.id,
            c.coluna,
            c.changelog_linha,
            c.changelog_confirmado,
            c.changelog_dispensado,
            c.criado_em,
        )
        for c in sorted(cards, key=lambda c: c.id or 0)
    )


@dataclass
class _Guardado:
    chave: tuple
    resultado: ResultadoVerificacao
    arquivos: tuple[Path, ...]
    estados: tuple
    em: float


class Verificador:
    """Guarda o último resultado de cada projeto e só refaz quando algo mudou.

    Projeto com pasta: refaz quando mudam o CHANGELOG.md, os manifestos, o HEAD,
    as tags, os cards ou a escolha do manifesto (e a cada `VALIDADE_SEGUNDOS`).
    Projeto só com repositório: cache de 5 minutos, como a aba Commits.
    """

    def __init__(self, relogio: Callable[[], float] = time.monotonic) -> None:
        self._relogio = relogio
        self._trava = threading.Lock()
        # Cache por chave: o id do projeto (um componente) ou −id do componente (vários).
        self._guardados: dict[int, _Guardado] = {}
        # Último resultado do projeto (já combinado), para a home e a Visão geral.
        self._combinados: dict[int, ResultadoVerificacao] = {}

    def ultimo(self, projeto_id: int) -> ResultadoVerificacao | None:
        """Último resultado, sem verificar de novo (para a home)."""
        with self._trava:
            combinado = self._combinados.get(projeto_id)
            if combinado is not None:
                return combinado
            guardado = self._guardados.get(projeto_id)
            return guardado.resultado if guardado else None

    def esquecer(self, projeto_id: int | None = None) -> None:
        """Descarta o cache de um projeto (ou de todos)."""
        with self._trava:
            if projeto_id is None:
                self._guardados.clear()
                self._combinados.clear()
            else:
                self._guardados.pop(projeto_id, None)
                self._combinados.pop(projeto_id, None)
                # Componentes de projetos multirepo ficam em chaves negativas.
                for chave in [c for c in self._guardados if c < 0]:
                    self._guardados.pop(chave, None)

    def _valido(self, projeto_id: int, chave: tuple, prazo: float) -> ResultadoVerificacao | None:
        with self._trava:
            guardado = self._guardados.get(projeto_id)
        if guardado is None or guardado.chave != chave:
            return None
        if self._relogio() - guardado.em > prazo:
            return None
        if tuple(_estado_do_arquivo(p) for p in guardado.arquivos) != guardado.estados:
            return None
        return guardado.resultado

    def _guardar(
        self,
        projeto_id: int,
        chave: tuple,
        resultado: ResultadoVerificacao,
        arquivos: tuple[Path, ...] = (),
    ) -> None:
        estados = tuple(_estado_do_arquivo(p) for p in arquivos)
        with self._trava:
            self._guardados[projeto_id] = _Guardado(
                chave, resultado, arquivos, estados, self._relogio()
            )

    def verificar(
        self,
        sessao: Session,
        projeto: Projeto,
        raiz: RaizMontada | None,
    ) -> ResultadoVerificacao:
        """Resultado atual do projeto, do cache quando nada mudou. Grava confirmações.

        Com vários componentes, verifica cada um e devolve o pior selo, com a lista.
        """
        cards = list(sessao.exec(select(Card).where(Card.projeto_id == projeto.id)))
        componentes = comp.garantir(sessao, projeto)
        if projeto.modo == ModoProjeto.IDEIA:
            resultado = sem_changelog("projeto sem pasta nem repositório")
        elif len(componentes) == 1:
            resultado = self._verificar_componente(
                sessao, projeto, componentes[0], cards, raiz, chave=projeto.id
            )
            resultado.componente_id, resultado.componente = componentes[0].id, componentes[0].nome
            resultado.componentes = []
        else:
            donos = _donos_dos_cards(projeto, componentes, cards, raiz)
            resultados = [
                self._verificar_componente(
                    sessao, projeto, item, [c for c in cards if donos.get(c.id) == item.id],
                    raiz, chave=-item.id,
                )
                for item in componentes
            ]
            for item, lido in zip(componentes, resultados, strict=True):
                lido.componente_id, lido.componente = item.id, item.nome
            resultado = combinar(resultados)
        with self._trava:
            self._combinados[projeto.id] = resultado
        if resultado.disponivel or resultado.snapshot_atividade()[0]:
            registrar_mudancas_observadas(sessao, projeto, resultado)
        return resultado

    def _verificar_componente(  # pylint: disable=too-many-arguments
        self,
        sessao: Session,
        projeto: Projeto,
        componente: Componente,
        cards: list[Card],
        raiz: RaizMontada | None,
        *,
        chave: int,
    ) -> ResultadoVerificacao:
        visao = comp.visao(projeto, componente)
        if visao.modo == ModoProjeto.REPO:
            return self._verificar_remoto(sessao, visao, cards, chave)
        if visao.modo == ModoProjeto.IDEIA:
            return sem_changelog("componente sem pasta nem repositório")
        pasta = pasta_do_projeto(visao, raiz)
        if isinstance(pasta, str):
            resultado = sem_changelog(pasta)
            self._guardar(chave, ("sem-pasta", pasta), resultado)
            return resultado
        return self._verificar_local(sessao, visao, cards, pasta, chave)

    def _verificar_local(  # pylint: disable=too-many-arguments,too-many-positional-arguments
        self, sessao: Session, projeto, cards: list[Card], pasta: Path, chave_cache: int
    ) -> ResultadoVerificacao:
        def chave() -> tuple:
            return (
                "local",
                str(pasta),
                projeto.manifesto_versao,
                getattr(projeto, "manifestos_ignorados", "[]"),
                getattr(projeto, "prefixo_cards", None),
                getattr(projeto, "prefixo_cards_desde", None),
                git.branch_nomeado(pasta),
                git.hash_do_principal(pasta),
                git.hash_do_head(pasta),
                frozenset(git.tags(pasta)),
                _assinatura_dos_cards(cards),
            )

        atual = chave()
        if guardado := self._valido(chave_cache, atual, VALIDADE_SEGUNDOS):
            return guardado
        resultado, alterados = verificar_pasta(pasta, projeto, cards)
        if alterados:
            for card in alterados:
                sessao.add(card)
            sessao.commit()
            atual = chave()
        monitorados = tuple(pasta / nome for nome in NOMES_CHANGELOG) + tuple(
            pasta / m.arquivo for m in resultado.versoes.manifestos
        )
        # Um lockfile que aparece ou some muda quais manifestos são outros projetos.
        subpastas = {m.arquivo.rsplit("/", 1)[0] for m in resultado.versoes.manifestos
                     if "/" in m.arquivo}
        monitorados += tuple(pasta / sub / nome for sub in sorted(subpastas) for nome in LOCKFILES)
        self._guardar(chave_cache, atual, resultado, monitorados)
        return resultado

    def _verificar_remoto(
        self, sessao: Session, projeto, cards: list[Card], chave_cache: int
    ) -> ResultadoVerificacao:
        repositorio = identificar_repositorio(projeto.repo_url, url_gitlab(sessao))
        if isinstance(repositorio, str):
            return sem_changelog(repositorio)
        token = ler_token(sessao, repositorio.provedor)
        if token is None:
            return sem_changelog(
                f"salve um token do {NOME[repositorio.provedor]} em "
                "Configurações › Integrações git",
                repositorio.provedor,
            )
        chave = ("remoto", repositorio.caminho, projeto.manifesto_versao,
                 _assinatura_dos_cards(cards))
        if guardado := self._valido(chave_cache, chave, CACHE_SEGUNDOS):
            return guardado
        try:
            cliente = Cliente(repositorio.provedor, token, url_gitlab(sessao))
            resultado = verificar_remoto(cliente, repositorio, projeto, cards)
        except ErroProvedor as erro:
            return sem_changelog(str(erro), repositorio.provedor)
        if sessao.dirty:
            # Linhas guardadas atualizadas pela verificação.
            sessao.commit()
            chave = chave[:-1] + (_assinatura_dos_cards(cards),)
        self._guardar(chave_cache, chave, resultado)
        return resultado


def _texto_do_changelog(pasta: Path | str) -> str | None:
    if isinstance(pasta, str):
        return None
    lido = _ler_changelog_da_pasta(pasta)
    if lido is None:
        return None
    try:
        return lido[1].decode("utf-8-sig")
    except UnicodeDecodeError:
        return None


def componente_pela_entrada(
    projeto: Projeto, card: Card, raiz: RaizMontada | None
) -> Componente | None:
    """Componente cujo CHANGELOG (na pasta) traz a entrada do card; None se nenhum ou vários.

    Usado pelo `skyle_done` sem `componente` num projeto multirepo.
    """
    achados = [
        item
        for item in comp.listar_sem_sessao(projeto)
        if EntradasDoProjeto.do(projeto)
        .de(_texto_do_changelog(pasta_do_projeto(comp.visao(projeto, item), raiz)))
        .tem(card)
    ]
    return achados[0] if len(achados) == 1 else None


def _donos_dos_cards(
    projeto: Projeto, componentes: list[Componente], cards: list[Card], raiz: RaizMontada | None
) -> dict[int, int]:
    """Componente de cada card: o dele; sem componente, o que traz a entrada; ou o primeiro."""
    leitura = EntradasDoProjeto.do(projeto)
    entradas = {
        item.id: leitura.de(_texto_do_changelog(pasta_do_projeto(comp.visao(projeto, item), raiz)))
        for item in componentes
    }
    donos = {}
    for card in cards:
        if card.componente_id in entradas:
            donos[card.id] = card.componente_id
            continue
        donos[card.id] = next(
            (item.id for item in componentes if entradas[item.id].tem(card)), componentes[0].id
        )
    return donos


def combinar(resultados: list[ResultadoVerificacao]) -> ResultadoVerificacao:
    """Resultado do projeto multirepo: o pior selo entre os componentes, com a lista.

    O snapshot de atividade junta tags e versões com o nome do componente na frente
    (`backend v1.3.0`), para os eventos dizerem de qual repositório vieram.
    """
    pior = max(resultados, key=lambda r: _ORDEM_SELO[r.selo])
    combinado = pior.model_copy(
        update={
            "componentes": list(resultados),
            "disponivel": any(r.disponivel for r in resultados),
        }
    )
    tags: set[str] | None = set()
    versoes: set[str] | None = set()
    heads = []
    for resultado in resultados:
        disponiveis, detectadas, publicadas, head = resultado.snapshot_atividade()
        if disponiveis and tags is not None:
            tags |= {f"{resultado.componente} {tag}" for tag in detectadas}
        elif not disponiveis:
            tags = None
        if publicadas is not None and versoes is not None:
            versoes |= {f"{resultado.componente} {versao}" for versao in publicadas}
        elif publicadas is None:
            versoes = None
        heads.append(head or "")
    combinado.observar_atividade(
        tags, ",".join(heads), frozenset(versoes) if versoes is not None else None
    )
    return combinado


def verificar_todos(engine: Engine, raiz: RaizMontada | None, verificador: Verificador) -> int:
    """Verifica os projetos com pasta (a varredura de 60 s). Erro num não afeta os outros."""

    def verificar(sessao: Session, projeto: Projeto) -> int:
        verificador.verificar(sessao, projeto, raiz)
        return 1

    return para_cada_projeto_com_pasta(
        engine, verificar, "Falha ao verificar o CHANGELOG do projeto %s"
    )
