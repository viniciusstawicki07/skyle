# SPDX-License-Identifier: AGPL-3.0-or-later
"""Estatísticas gerais agregadas, com filtros de workspace e período."""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime
from typing import Literal
from urllib.parse import quote

from fastapi import APIRouter, Query, Request
from sqlalchemy.orm import lazyload
from sqlmodel import Session, col, select

from skyle.api.dependencias import SessaoDep, nao_encontrado
from skyle.api.estatisticas import Periodo, Tokens, _utc
from skyle.api.esquemas_estatisticas_gerais import (
    CoberturaAnterior,
    EstadoBackup as EstadoBackupDTO,
    EstatisticasGerais,
    InsightSeveridade,
    IndicadoresPeriodo,
    ItemRankingProjeto,
    LinksDrilldown,
    LinkSessao,
    ResumoProjeto,
    ResumoWorkspace,
    RankingsProjetos,
    Saude,
    SeloChangelog,
    Variacao,
)
from skyle.api.estatisticas_gerais_benchmarks import _benchmarks, _entrega
from skyle.api.estatisticas_gerais_consulta import (
    _DadosPeriodo,
    _EscopoConsulta,
    _agregado,
    _cards_eficiencia,
    _commits_periodos,
    _cond_projetos,
    _eventos_periodos,
    _ids_cards,
    _ler_sessoes,
    _links,
    _partes_atual,
    _periodo_anterior,
    _resumos_uso,
    _tempo_cards,
    _tokens_cards,
    _validar_periodo,
)
from skyle.api.estatisticas_gerais_links import _cachear_links
from skyle.api.estatisticas_gerais_visual import resumo_visual
from skyle.backup.servico import ultimo, ultimo_ok
from skyle.custos import Resumo, TabelaPrecos
from skyle.models import (
    Card,
    Coluna,
    Insight,
    Projeto,
    TipoCard,
    Workspace,
    agora,
)
from skyle.regras import Atividade, atividade

router = APIRouter(tags=["estatísticas gerais"])
_VERSAO = re.compile(r"(?<![\w.])v?(\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?)(?![\w.])", re.I)


def _resumo_projeto(
    projeto: Projeto,
    dados: _DadosPeriodo,
    anteriores: _DadosPeriodo,
    *,
    cards: dict[int, Card],
    sessoes: list[dict],
    abertos: int,
) -> ResumoProjeto:
    ids = {projeto.id}
    metricas = _agregado(
        [projeto],
        dados,
        completados=dados,
        commits=dados.commits,
        cards=cards,
        sessoes=sessoes,
    )
    anterior = _agregado(
        [projeto],
        anteriores,
        completados=anteriores,
        commits=anteriores.commits,
        cards=cards,
        sessoes=[],
    )
    metricas.bugs_abertos_atual = abertos
    metricas.links = _links(
        [projeto],
        cards,
        sessoes,
        _ids_cards(dados, ids) | set(dados.completados.get(projeto.id, {})),
    )
    anterior.links = _links(
        [projeto], cards, [], set(anteriores.completados.get(projeto.id, {}))
    )
    completed_ids = list(dados.completados.get(projeto.id, {}))
    eficiencia = _cards_eficiencia(
        completed_ids,
        cards,
        _tokens_cards(dados, ids),
        _tempo_cards(dados, ids),
    )
    atividade_em = _utc(projeto.ultima_atividade_em) if projeto.ultima_atividade_em else None
    base_atividade = atividade_em or _utc(projeto.criado_em)
    return ResumoProjeto(
        id=projeto.id,
        slug=projeto.slug,
        nome=projeto.nome,
        workspace_id=projeto.workspace_id,
        workspace="",
        metricas=metricas,
        eficiencia=eficiencia,
        parado=atividade(base_atividade, agora()) == Atividade.PARADO,
        ultima_atividade_em=atividade_em,
        fonte_atividade=(
            "ultima_atividade_em" if atividade_em else "criado_em_sem_atividade_registrada"
        ),
        anterior=anterior,
    )


def _rank(
    projetos: list[ResumoProjeto], unidade: str, valor
) -> list[ItemRankingProjeto]:
    elegiveis = [item for item in projetos if valor(item) is not None]
    ordenados = sorted(
        elegiveis,
        key=lambda item: (valor(item) or 0, item.slug),
        reverse=True,
    )
    return [
        ItemRankingProjeto(
            projeto_id=item.id,
            slug=item.slug,
            nome=item.nome,
            posicao=indice,
            valor=float(valor(item) or 0),
            unidade=unidade,
        )
        for indice, item in enumerate(ordenados, 1)
    ]


def _rankings(projetos: list[ResumoProjeto]) -> RankingsProjetos:
    campos = ("entrada", "saida", "raciocinio", "cache_lido", "cache_criado")
    return RankingsProjetos(
        por_tokens={
            tipo: _rank(
                projetos,
                "tokens",
                lambda item, campo=tipo: getattr(item.metricas.tokens, campo),
            )
            for tipo in campos
        },
        por_custo=_rank(
            projetos, "USD equivalente em API", lambda item: item.metricas.tokens.custo
        ),
        por_tempo_ativo=_rank(
            projetos, "segundos", lambda item: item.metricas.tempo_ativo_segundos
        ),
        por_cards_concluidos=_rank(projetos, "cards", lambda item: item.metricas.cards_concluidos),
        parados=[item.id for item in projetos if item.parado],
    )


def _variacao(atual: float | None, anterior: float | None, tem_base: bool) -> Variacao | None:
    if not tem_base or atual is None or anterior is None:
        return None
    return Variacao(
        valor_atual=atual,
        valor_anterior=anterior,
        percentual=round((atual - anterior) / anterior * 100, 2) if anterior else None,
    )


def _cobertura(
    anteriores: _DadosPeriodo,
) -> CoberturaAnterior:
    return CoberturaAnterior(
        uso_tokens=any(resumo.mensagens > 0 for resumo in anteriores.tokens_projeto.values()),
        tempo=any(
            partes.ativo > 0 or partes.pausa > 0
            for partes in anteriores.tempo_projeto.values()
        ),
        cards=any(bool(linhas) for linhas in anteriores.completados.values()),
        commits=any(bool(hashes) for hashes in anteriores.commits.values()),
        versoes=any(bool(versoes) for versoes in anteriores.versoes.values()),
    )


def _selos_changelog(request: Request, projetos: list[Projeto]) -> list[SeloChangelog]:
    """Converte os últimos resultados já armazenados pelo verificador."""
    verificador = request.app.state.verificador
    selos = []
    for projeto in projetos:
        resultado = verificador.ultimo(projeto.id)
        url = f"/projetos/{quote(projeto.slug, safe='')}/changelog"
        selos.append(
            SeloChangelog(
                projeto_id=projeto.id,
                projeto_slug=projeto.slug,
                projeto=projeto.nome,
                selo=resultado.selo if resultado else None,
                verificado_em=resultado.verificado_em if resultado else None,
                verificacao_disponivel=bool(resultado and resultado.disponivel),
                url=url,
            )
        )
    return selos


def _insights_abertos(
    sessao: Session,
    projetos: list[Projeto],
    cards: dict[int, Card],
    incluir_sem_projeto: bool,
) -> list[InsightSeveridade]:
    """Agrupa insights ativos por severidade e associa os alvos conhecidos."""
    filtros = [
        col(Insight.ativo).is_(True),
        *_cond_projetos(Insight.projeto_id, [p.id for p in projetos], incluir_sem_projeto),
    ]
    linhas = sessao.exec(
        select(
            Insight.severidade,
            Insight.projeto_id,
            Insight.card_id,
            Insight.sessao_hash,
            Insight.agente,
        ).where(*filtros)
    ).all()
    por_severidade: dict[str, list[tuple]] = defaultdict(list)
    for severidade, projeto_id, card_id, sessao_hash, agente in linhas:
        por_severidade[str(severidade)].append(
            (projeto_id, card_id, sessao_hash, agente)
        )
    return [
        InsightSeveridade(
            severidade=severidade,
            quantidade=len(registros),
            links=_links_insight(projetos, cards, registros),
        )
        for severidade, registros in sorted(por_severidade.items())
    ]


def _links_insight(
    projetos: list[Projeto], cards: dict[int, Card], registros: list[tuple]
) -> LinksDrilldown:
    """Monta links de projeto, card e sessão para um grupo de insights."""
    projetos_por_id = {projeto.id: projeto for projeto in projetos}
    project_rows = list(
        {
            projeto_id: projetos_por_id[projeto_id]
            for projeto_id, _card, _hash, _agente in registros
            if projeto_id in projetos_por_id
        }.values()
    )
    card_ids = {
        card_id for _project, card_id, _hash, _agente in registros
        if card_id is not None
    }
    links = _links(project_rows, cards, [], card_ids)
    links.sessoes = list(
        {
            hash_sessao: LinkSessao(
                hash=hash_sessao,
                agente=agente or "sistema",
                modelo=None,
                url=f"/sessoes/{hash_sessao}",
            )
            for _project, _card, hash_sessao, agente in registros
            if hash_sessao
        }.values()
    )
    return links


def _ler_registro_backup(registro, ok_forcado: bool | None = None):
    if registro is None:
        return None, ok_forcado, None
    try:
        em = datetime.fromisoformat(registro.em.replace("Z", "+00:00"))
    except (TypeError, ValueError):
        em = None
    return em, registro.ok if ok_forcado is None else ok_forcado, registro.nome


def _estado_backup(sessao: Session) -> EstadoBackupDTO:
    tentativa, certo = ultimo(sessao), ultimo_ok(sessao)
    tentativa_em, tentativa_ok, tentativa_nome = _ler_registro_backup(tentativa)
    sucesso_em, _sucesso_ok, sucesso_nome = _ler_registro_backup(certo, True)
    return EstadoBackupDTO(
        ultimo_em=tentativa_em,
        ultimo_ok=tentativa_ok,
        ultimo_nome=tentativa_nome,
        ultimo_sucesso_em=sucesso_em,
        ultimo_sucesso_nome=sucesso_nome,
    )


def _saude(
    sessao: Session,
    request: Request,
    projetos: list[Projeto],
    cards: dict[int, Card],
    fora: Tokens | None,
    *,
    incluir_sem_projeto: bool,
) -> Saude:
    """Usa estado atual já consultado ou cacheado; não verifica arquivos nem git."""
    return Saude(
        changelog=_selos_changelog(request, projetos),
        insights_abertos=_insights_abertos(
            sessao, projetos, cards, incluir_sem_projeto
        ),
        backup=_estado_backup(sessao),
        uso_fora_dos_projetos=fora,
        motivo_uso_fora_nulo=(
            None
            if incluir_sem_projeto
            else "uso_sem_projeto_nao_pode_ser_atribuido_a_workspace"
        ),
    )


@dataclass
class _Instalacao:
    """Workspace(s), projetos e cards carregados para um pedido."""

    rotulo: Literal["workspace", "skyle"]
    workspace: Workspace | None
    workspaces: list[Workspace]
    projetos: list[Projeto]
    cards: dict[int, Card]


@dataclass
class _TotaisGerais:
    """Resultados compartilhados pelos cards de totais, projetos e workspaces."""

    projetos: list[ResumoProjeto]
    atual: IndicadoresPeriodo
    anterior: IndicadoresPeriodo
    fora: Tokens | None
    workspaces: list[ResumoWorkspace]


def _carregar_instalacao(sessao: Session, workspace_id: int | None) -> _Instalacao:
    if workspace_id is not None:
        workspace = sessao.get(Workspace, workspace_id)
        if workspace is None:
            raise nao_encontrado(f"workspace {workspace_id} não existe")
        workspaces = [workspace]
        projetos = list(
            sessao.exec(
                select(Projeto)
                .where(Projeto.workspace_id == workspace_id)
                .order_by(col(Projeto.nome))
            )
        )
        rotulo: Literal["workspace", "skyle"] = "workspace"
    else:
        workspace = None
        workspaces = list(
            sessao.exec(select(Workspace).order_by(col(Workspace.ordem), col(Workspace.id)))
        )
        projetos = list(sessao.exec(select(Projeto).order_by(col(Projeto.nome))))
        rotulo = "skyle"
    ids = [projeto.id for projeto in projetos]
    cards = (
        {
            card.id: card
            for card in sessao.exec(
                select(Card)
                .options(lazyload(Card.passos))
                .where(col(Card.projeto_id).in_(ids))
            )
        }
        if ids
        else {}
    )
    return _Instalacao(rotulo, workspace, workspaces, projetos, cards)


def _carregar_periodos(
    sessao: Session,
    periodo: Periodo,
    instalacao: _Instalacao,
) -> tuple[_DadosPeriodo, _DadosPeriodo]:
    anterior = _periodo_anterior(periodo)
    tabela = TabelaPrecos.carregar(sessao)
    escopo_consulta = _EscopoConsulta(
        periodo=periodo,
        anterior=anterior,
        ids=[projeto.id for projeto in instalacao.projetos],
        incluir_sem_projeto=instalacao.rotulo == "skyle",
    )
    return _carregar_atual(sessao, escopo_consulta, tabela, instalacao.cards)


def _bugs_abertos(cards: dict[int, Card]) -> dict[int, int]:
    open_bugs: dict[int, int] = defaultdict(int)
    for card in cards.values():
        if card.tipo == TipoCard.BUG and card.coluna != Coluna.DONE:
            open_bugs[card.projeto_id] += 1
    return open_bugs


def _metricas_projetos(
    instalacao: _Instalacao,
    dados: _DadosPeriodo,
    anteriores: _DadosPeriodo,
    open_bugs: dict[int, int],
) -> list[ResumoProjeto]:
    workspaces_por_id = {item.id: item for item in instalacao.workspaces}
    metricas_projeto = []
    for projeto in instalacao.projetos:
        row = _resumo_projeto(
            projeto,
            dados,
            anteriores,
            cards=instalacao.cards,
            sessoes=dados.sessoes,
            abertos=open_bugs.get(projeto.id, 0),
        )
        row.workspace = workspaces_por_id[projeto.workspace_id].nome
        metricas_projeto.append(row)
    return metricas_projeto


def _totais_instalacao(
    instalacao: _Instalacao,
    dados: _DadosPeriodo,
    anteriores: _DadosPeriodo,
    open_bugs: dict[int, int],
) -> tuple[IndicadoresPeriodo, IndicadoresPeriodo, Tokens | None]:
    incluir_sem_projeto = instalacao.rotulo == "skyle"
    atual = _agregado(
        instalacao.projetos,
        dados,
        completados=dados,
        commits=dados.commits,
        cards=instalacao.cards,
        sessoes=dados.sessoes,
        include_outside=incluir_sem_projeto,
        open_bug_count=sum(open_bugs.values()),
    )
    passado = _agregado(
        instalacao.projetos,
        anteriores,
        completados=anteriores,
        commits=anteriores.commits,
        cards=instalacao.cards,
        sessoes=[],
        include_outside=incluir_sem_projeto,
    )
    fora = Tokens.de(dados.tokens_projeto.get(None, Resumo())) if incluir_sem_projeto else None
    return atual, passado, fora


def _totais_workspaces(
    instalacao: _Instalacao,
    dados: _DadosPeriodo,
    anteriores: _DadosPeriodo,
    open_bugs: dict[int, int],
) -> list[ResumoWorkspace]:
    workspaces_rows = []
    if instalacao.rotulo == "skyle":
        for ws in instalacao.workspaces:
            linhas = [
                projeto
                for projeto in instalacao.projetos
                if projeto.workspace_id == ws.id
            ]
            linha_ids = {projeto.id for projeto in linhas}
            bugs_workspace = sum(open_bugs.get(projeto_id, 0) for projeto_id in linha_ids)
            atual_ws = _agregado(
                linhas,
                dados,
                completados=dados,
                commits=dados.commits,
                cards=instalacao.cards,
                sessoes=dados.sessoes,
                open_bug_count=bugs_workspace,
            )
            passado_ws = _agregado(
                linhas,
                anteriores,
                completados=anteriores,
                commits=anteriores.commits,
                cards=instalacao.cards,
                sessoes=[],
            )
            workspaces_rows.append(
                ResumoWorkspace(
                    id=ws.id,
                    nome=ws.nome,
                    metricas=atual_ws,
                    anterior=passado_ws,
                )
            )
    return workspaces_rows


def _totais_gerais(
    instalacao: _Instalacao, dados: _DadosPeriodo, anteriores: _DadosPeriodo
) -> _TotaisGerais:
    """Calcula as métricas que dependem do estado atual da instalação."""
    open_bugs = _bugs_abertos(instalacao.cards)
    metricas_projeto = _metricas_projetos(
        instalacao, dados, anteriores, open_bugs
    )
    atual, passado, fora = _totais_instalacao(
        instalacao, dados, anteriores, open_bugs
    )
    workspaces_rows = _totais_workspaces(
        instalacao, dados, anteriores, open_bugs
    )
    return _TotaisGerais(
        projetos=metricas_projeto,
        atual=atual,
        anterior=passado,
        fora=fora,
        workspaces=workspaces_rows,
    )


def _variacoes(
    atual: IndicadoresPeriodo,
    anterior: IndicadoresPeriodo,
    cobertura: CoberturaAnterior,
) -> dict[str, Variacao | None]:
    atual_tokens, anterior_tokens = atual.tokens, anterior.tokens
    variacao_itens = {
        "entrada": (atual_tokens.entrada, anterior_tokens.entrada, cobertura.uso_tokens),
        "saida": (atual_tokens.saida, anterior_tokens.saida, cobertura.uso_tokens),
        "raciocinio": (
            atual_tokens.raciocinio,
            anterior_tokens.raciocinio,
            cobertura.uso_tokens,
        ),
        "cache_lido": (
            atual_tokens.cache_lido,
            anterior_tokens.cache_lido,
            cobertura.uso_tokens,
        ),
        "cache_criado": (
            atual_tokens.cache_criado,
            anterior_tokens.cache_criado,
            cobertura.uso_tokens,
        ),
        "custo": (atual_tokens.custo, anterior_tokens.custo, cobertura.uso_tokens),
        "tempo_ativo_segundos": (
            atual.tempo_ativo_segundos,
            anterior.tempo_ativo_segundos,
            cobertura.tempo,
        ),
        "cards_concluidos": (
            atual.cards_concluidos,
            anterior.cards_concluidos,
            cobertura.cards,
        ),
        "bugs_corrigidos": (
            atual.bugs_corrigidos,
            anterior.bugs_corrigidos,
            cobertura.cards,
        ),
        "versoes_fechadas": (
            atual.versoes_fechadas,
            anterior.versoes_fechadas,
            cobertura.versoes,
        ),
        "commits_ligados": (
            atual.commits_ligados,
            anterior.commits_ligados,
            cobertura.commits,
        ),
    }
    variacoes = {
        nome: _variacao(now, before, coverage)
        for nome, (now, before, coverage) in variacao_itens.items()
    }
    return variacoes


def _construir(
    sessao: Session,
    request: Request,
    periodo: Periodo,
    workspace_id: int | None,
) -> EstatisticasGerais:
    instalacao = _carregar_instalacao(sessao, workspace_id)
    dados, anteriores = _carregar_periodos(sessao, periodo, instalacao)
    totais = _totais_gerais(instalacao, dados, anteriores)
    cobertura = _cobertura(anteriores)
    variacoes = _variacoes(totais.atual, totais.anterior, cobertura)
    benchmarks = _benchmarks(
        sessao=sessao,
        dados=dados,
        periodo=periodo,
        projetos=instalacao.projetos,
        cards=instalacao.cards,
        completados=dados,
        incluir_sem_projeto=instalacao.rotulo == "skyle",
    )
    entrega = _entrega(
        periodo, instalacao.projetos, instalacao.cards, dados, dados
    )
    saude = _saude(
        sessao,
        request,
        instalacao.projetos,
        instalacao.cards,
        totais.fora,
        incluir_sem_projeto=instalacao.rotulo == "skyle",
    )
    return EstatisticasGerais(
        escopo=instalacao.rotulo,
        workspace_id=workspace_id,
        workspace_nome=instalacao.workspace.nome if instalacao.workspace else None,
        periodo=periodo,
        periodo_anterior=_periodo_anterior(periodo),
        cobertura_anterior=cobertura,
        totais=totais.atual,
        totais_anterior=totais.anterior,
        variacoes=variacoes,
        projetos=totais.projetos,
        rankings=_rankings(totais.projetos),
        workspaces=totais.workspaces,
        benchmarks=benchmarks,
        entrega=entrega,
        saude=saude,
        visual=resumo_visual(sessao, periodo, instalacao.projetos, instalacao.cards,
                            dados=dados, incluir_fora=instalacao.rotulo == "skyle"),
    )


@router.get("/estatisticas-gerais", response_model=EstatisticasGerais)
def estatisticas_gerais(
    sessao: SessaoDep,
    request: Request,
    *,
    workspace_id: int | None = Query(default=None, ge=1),
    desde: datetime | None = Query(default=None),
    ate: datetime | None = Query(default=None),
    dias: int | None = Query(default=None, ge=1),
    todo: bool = Query(default=False),
) -> EstatisticasGerais:
    """Dados agregados do workspace escolhido ou de toda a instalação."""
    with _cachear_links():
        return _construir(
            sessao, request, _validar_periodo(desde, ate, dias, todo, sessao), workspace_id
        )


def _carregar_atual(
    sessao: Session,
    escopo: _EscopoConsulta,
    tabela: TabelaPrecos,
    cards: dict[int, Card],
) -> tuple[_DadosPeriodo, _DadosPeriodo]:
    dados, passado = _resumos_uso(sessao, escopo, tabela)
    _partes_atual(sessao, dados, passado, escopo)
    _ler_sessoes(
        sessao,
        dados,
        escopo.periodo,
        escopo.ids,
        escopo.incluir_sem_projeto,
    )
    completados_ant, completados = _eventos_periodos(
        sessao, escopo.periodo, escopo.anterior, escopo.ids, cards
    )
    commits_ant, commits, cards_commits = _commits_periodos(
        sessao, escopo.periodo, escopo.anterior, escopo.ids
    )
    completados.commits = commits
    completados.cards_commit = cards_commits
    dados.completados = completados.completados
    dados.versoes = completados.versoes
    dados.commits = commits
    dados.cards_commit = cards_commits
    passado.completados = completados_ant.completados
    passado.versoes = completados_ant.versoes
    passado.commits = commits_ant
    return dados, passado
