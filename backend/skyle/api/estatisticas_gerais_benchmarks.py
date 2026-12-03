# SPDX-License-Identifier: AGPL-3.0-or-later
"""Builders dos benchmarks de uso e das métricas de entrega (#89)."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta
from functools import cached_property
from statistics import median

from sqlalchemy import func
from sqlmodel import Session, select

from skyle.api.estatisticas import Periodo, TempoPartes, Tokens, _utc
from skyle.api.esquemas_estatisticas_gerais import (
    BenchmarkAgente,
    BenchmarkEsforco,
    BenchmarkModelo,
    Benchmarks,
    Entrega,
    LinksDrilldown,
    MedianaDuracao,
    RitmoSemanal,
    SemanaBenchmark,
)
from skyle.api.estatisticas_gerais_consulta import (
    MINIMO_AMOSTRA,
    _DadosPeriodo,
    _cards_eficiencia,
    _cond_projetos,
    _links,
    maior_trecho,
    _somar_partes,
    _somar_resumos,
    _taxa_cache,
)
from skyle.custos import Resumo
from skyle.models import Ator, Card, Coluna, Projeto, TipoCard, UsoTempo, agora
from skyle.participantes import participantes_por_card
from skyle.tempo import Partes


def _tempo_para_escopo(
    dados: _DadosPeriodo,
    project_ids: set[int],
    agente: str | None = None,
    incluir_sem_projeto: bool = False,
) -> Partes:
    return _somar_partes(
        partes
        for (project_id, quem), partes in dados.tempo_agente.items()
        if (project_id in project_ids or (incluir_sem_projeto and project_id is None))
        and (agente is None or quem == agente)
    )


def _resumo_agente(
    dados: _DadosPeriodo,
    ids: set[int],
    agente: str,
    *,
    incluir_sem_projeto: bool,
    tipo: str | None = None,
    cards: dict[int, Card] | None = None,
) -> Resumo:
    resultado = Resumo()
    for (projeto_id, card_id, quem), resumo in dados.tokens_card_agente.items():
        if quem != agente or not (projeto_id in ids or incluir_sem_projeto and projeto_id is None):
            continue
        if tipo is not None and (
            card_id not in (cards or {}) or str(cards[card_id].tipo) != tipo
        ):
            continue
        resultado.somar(resumo)
    return resultado


def _contexto_medio(resumo: Resumo) -> float | None:
    chamadas = resumo.mensagens - resumo.chamadas_sem_tokens
    if chamadas <= 0:
        return None
    return (
        resumo.entrada + resumo.cache_lido + resumo.cache_criado
    ) / chamadas


@dataclass(frozen=True)
class _ContextoBenchmarks:
    """Dados já carregados para montar cada dimensão de benchmark."""

    sessao: Session
    dados: _DadosPeriodo
    periodo: Periodo
    projetos: list[Projeto]
    cards: dict[int, Card]
    completados: _DadosPeriodo
    incluir_sem_projeto: bool

    @cached_property
    def ids(self) -> set[int]:
        """Ids dos projetos que pertencem ao benchmark."""
        return {projeto.id for projeto in self.projetos}

    def no_escopo(self, projeto_id: int | None) -> bool:
        """Indica se o projeto pertence ao escopo selecionado."""
        return projeto_id in self.ids or (
            self.incluir_sem_projeto and projeto_id is None
        )


def _amostras_cards(
    contexto: _ContextoBenchmarks,
    card_ids: set[int],
    agente: str,
) -> tuple[dict[int, Resumo], dict[int, Partes]]:
    tokens: dict[int, Resumo] = {}
    tempo: dict[int, Partes] = {}
    for (_, card_id, quem), subtotal in contexto.dados.tokens_card_agente.items():
        if quem == agente and card_id in card_ids:
            tokens.setdefault(card_id, Resumo()).somar(subtotal)
    for (_, card_id, quem), subtotal in contexto.dados.tempo_card_agente.items():
        if quem == agente and card_id in card_ids:
            tempo.setdefault(card_id, Partes()).juntar(subtotal)
    return tokens, tempo


def _ids_cards_agente(
    contexto: _ContextoBenchmarks, agente: str, tipo: str | None = None
) -> set[int]:
    resultado = set()
    for (projeto_id, card_id, quem) in contexto.dados.tokens_card_agente:
        if (
            quem == agente
            and card_id is not None
            and contexto.no_escopo(projeto_id)
            and (tipo is None or _card_tipo(contexto, card_id) == tipo)
        ):
            resultado.add(card_id)
    for (projeto_id, card_id, quem) in contexto.dados.tempo_card_agente:
        if (
            quem == agente
            and card_id is not None
            and contexto.no_escopo(projeto_id)
            and (tipo is None or _card_tipo(contexto, card_id) == tipo)
        ):
            resultado.add(card_id)
    return resultado


def _card_tipo(contexto: _ContextoBenchmarks, card_id: int) -> str | None:
    card = contexto.cards.get(card_id)
    return str(card.tipo) if card else None


def _sessoes(
    contexto: _ContextoBenchmarks,
    *,
    agente: str | None = None,
    modelo: str | None = None,
    filtrar_modelo: bool = False,
    card_ids: set[int] | None = None,
) -> list[dict]:
    """Seleciona sessões pelo escopo e pelas dimensões explicitamente pedidas."""
    return [
        item
        for item in contexto.dados.sessoes
        if contexto.no_escopo(item["projeto_id"])
        and (agente is None or item["agente"] == agente)
        and (not filtrar_modelo or (item["modelo"] or None) == modelo)
        and (card_ids is None or item["card_id"] in card_ids)
    ]


def _cards_concluidos_por_agente(
    concluidos: list[int],
    participantes: dict[int, list[Ator]],
    agente: str,
) -> list[int]:
    """Filtra os cards concluídos por quem participou deles."""
    return [
        card_id
        for card_id in concluidos
        if Ator(agente) in participantes.get(card_id, [])
    ]


def _benchmark_agente(
    contexto: _ContextoBenchmarks,
    agente: str,
    concluidos: list[int],
    participantes: dict[int, list[Ator]],
) -> BenchmarkAgente:
    resumo = _resumo_agente(
        contexto.dados,
        contexto.ids,
        agente,
        incluir_sem_projeto=contexto.incluir_sem_projeto,
    )
    completos_agente = _cards_concluidos_por_agente(
        concluidos, participantes, agente
    )
    tokens, tempos = _amostras_cards(contexto, set(completos_agente), agente)
    sessoes = _sessoes(contexto, agente=agente)
    card_ids = _ids_cards_agente(contexto, agente) | set(completos_agente)
    tokens_dto = Tokens.de(resumo)
    contexto_medio = _contexto_medio(resumo)
    return BenchmarkAgente(
        agente=agente,
        tokens=tokens_dto,
        tempo=TempoPartes.de(
            _tempo_para_escopo(
                contexto.dados,
                contexto.ids,
                agente,
                contexto.incluir_sem_projeto,
            )
        ),
        taxa_cache=_taxa_cache(tokens_dto),
        contexto_medio_tokens=(round(contexto_medio, 1) if contexto_medio is not None else None),
        chamadas=resumo.mensagens,
        sessoes=len(sessoes),
        cards_concluidos=len(completos_agente),
        medianas=_cards_eficiencia(completos_agente, contexto.cards, tokens, tempos),
        links=_links(
            contexto.projetos,
            contexto.cards,
            sessoes,
            card_ids,
            contexto.incluir_sem_projeto,
        ),
    )


def _benchmark_tipo(
    contexto: _ContextoBenchmarks,
    agente: str,
    tipo: str,
    concluidos_agente: list[int],
) -> BenchmarkAgente:
    resumo = _resumo_agente(
        contexto.dados,
        contexto.ids,
        agente,
        incluir_sem_projeto=contexto.incluir_sem_projeto,
        tipo=tipo,
        cards=contexto.cards,
    )
    completados = [
        card_id
        for card_id in concluidos_agente
        if _card_tipo(contexto, card_id) == tipo
    ]
    tokens, tempos = _amostras_cards(contexto, set(completados), agente)
    card_ids = _ids_cards_agente(contexto, agente, tipo) | set(completados)
    sessoes = _sessoes(contexto, agente=agente, card_ids=card_ids)
    tempo = _somar_partes(
        subtotal
        for (projeto_id, card_id, quem), subtotal in contexto.dados.tempo_card_agente.items()
        if quem == agente
        and contexto.no_escopo(projeto_id)
        and _card_tipo(contexto, card_id) == tipo
    )
    tokens_dto = Tokens.de(resumo)
    contexto_medio = _contexto_medio(resumo)
    return BenchmarkAgente(
        agente=agente,
        tipo_card=tipo,
        tokens=tokens_dto,
        tempo=TempoPartes.de(tempo),
        taxa_cache=_taxa_cache(tokens_dto),
        contexto_medio_tokens=(round(contexto_medio, 1) if contexto_medio is not None else None),
        chamadas=resumo.mensagens,
        sessoes=len(sessoes),
        cards_concluidos=len(completados),
        medianas=_cards_eficiencia(completados, contexto.cards, tokens, tempos),
        links=_links(
            contexto.projetos,
            contexto.cards,
            sessoes,
            card_ids,
            contexto.incluir_sem_projeto,
        ),
    )


def _benchmarks_agente_e_tipo(
    contexto: _ContextoBenchmarks,
    concluidos: list[int],
    participantes: dict[int, list[Ator]],
) -> tuple[list[BenchmarkAgente], list[BenchmarkAgente]]:
    agentes = []
    tipos = []
    for agente in ("claude", "codex"):
        concluidos_agente = _cards_concluidos_por_agente(
            concluidos, participantes, agente
        )
        agentes.append(
            _benchmark_agente(contexto, agente, concluidos, participantes)
        )
        tipos.extend(
            _benchmark_tipo(contexto, agente, tipo, concluidos_agente)
            for tipo in (TipoCard.FEATURE.value, TipoCard.BUG.value, TipoCard.TAREFA.value)
        )
    return agentes, tipos


def _benchmarks_modelo(contexto: _ContextoBenchmarks) -> list[BenchmarkModelo]:
    chaves = {
        (agente, modelo)
        for (projeto_id, agente, modelo) in contexto.dados.tokens_modelo
        if contexto.no_escopo(projeto_id)
    } | {
        (agente, modelo)
        for (projeto_id, agente, modelo, _esforco) in contexto.dados.tempo_modelo_esforco
        if contexto.no_escopo(projeto_id)
    }
    resultado = []
    for agente, modelo in sorted(chaves, key=lambda item: (item[0], item[1] or "")):
        tokens = _somar_resumos(
            valor
            for (projeto_id, quem, nome), valor in contexto.dados.tokens_modelo.items()
            if quem == agente and nome == modelo and contexto.no_escopo(projeto_id)
        )
        tempo = _somar_partes(
            valor
            for (projeto_id, quem, nome, _esforco), valor
            in contexto.dados.tempo_modelo_esforco.items()
            if quem == agente and nome == modelo and contexto.no_escopo(projeto_id)
        )
        sessoes = _sessoes(
            contexto, agente=agente, modelo=modelo, filtrar_modelo=True
        )
        cards = {
            card_id
            for (projeto_id, card_id, quem, nome) in contexto.dados.tokens_card_modelo
            if quem == agente and nome == modelo and contexto.no_escopo(projeto_id)
        } | {
            card_id
            for (projeto_id, card_id, quem, nome, _esforco)
            in contexto.dados.tempo_card_esforco
            if quem == agente and nome == modelo and contexto.no_escopo(projeto_id)
        }
        resultado.append(
            BenchmarkModelo(
                agente=agente,
                modelo=modelo,
                tokens=Tokens.de(tokens),
                tempo=TempoPartes.de(tempo),
                sessoes=len({sessao["hash"] for sessao in sessoes}),
                medianas=_medianas_modelo(contexto, agente, modelo, cards),
                links=_links(
                    contexto.projetos,
                    contexto.cards,
                    sessoes,
                    cards,
                    contexto.incluir_sem_projeto,
                ),
            )
        )
    return resultado


def _medianas_modelo(
    contexto: _ContextoBenchmarks, agente: str, modelo: str | None, card_ids: set[int]
):
    concluidos = {card_id for grupo in contexto.completados.completados.values()
                  for card_id in grupo} & card_ids
    tokens, tempos = {}, {}
    for (pid, cid, quem, nome), subtotal in contexto.dados.tokens_card_modelo.items():
        if contexto.no_escopo(pid) and quem == agente and nome == modelo and cid in concluidos:
            tokens.setdefault(cid, Resumo()).somar(subtotal)
    for (pid, cid, quem, nome, _), subtotal in contexto.dados.tempo_card_esforco.items():
        if contexto.no_escopo(pid) and quem == agente and nome == modelo and cid in concluidos:
            tempos.setdefault(cid, Partes()).juntar(subtotal)
    return _cards_eficiencia(sorted(concluidos), contexto.cards, tokens, tempos)


def _contagens_trechos(contexto: _ContextoBenchmarks) -> dict:
    """Conta trechos e hashes reais de uso de tempo por agente, modelo e esforço."""
    condicoes = [
        # Limite de baixo: o trecho mais longo (#166); sem ele, lia o histórico inteiro.
        UsoTempo.inicio_em >= contexto.periodo.desde - maior_trecho(contexto.sessao),
        UsoTempo.inicio_em < contexto.periodo.ate,
        UsoTempo.fim_em > contexto.periodo.desde,
        *_cond_projetos(
            UsoTempo.projeto_id,
            list(contexto.ids),
            contexto.incluir_sem_projeto,
        ),
    ]
    linhas = contexto.sessao.exec(
        select(
            UsoTempo.agente,
            UsoTempo.modelo,
            UsoTempo.esforco,
            func.count().label("trechos"),
            func.group_concat(func.distinct(UsoTempo.sessao_hash)).label("hashes"),
        )
        .where(*condicoes)
        .group_by(
            UsoTempo.agente,
            UsoTempo.modelo,
            UsoTempo.esforco,
        )
    )
    contagens = defaultdict(lambda: [0, set()])
    for agente, modelo, esforco, trechos, hashes in linhas:
        chave = (agente, modelo or None, esforco or None)
        contagens[chave][0] += int(trechos)
        if hashes:
            contagens[chave][1].update(
                hash_sessao for hash_sessao in hashes.split(",") if hash_sessao
            )
    return {
        chave: (valores[0], len(valores[1]), valores[1])
        for chave, valores in contagens.items()
    }


def _benchmarks_esforco(
    contexto: _ContextoBenchmarks, contagens: dict
) -> list[BenchmarkEsforco]:
    chaves = {
        (agente, modelo, esforco)
        for (projeto_id, agente, modelo, esforco)
        in contexto.dados.tempo_modelo_esforco
        if contexto.no_escopo(projeto_id)
    }
    resultado = []
    for agente, modelo, esforco in sorted(
        chaves, key=lambda item: (item[0], item[1] or "", item[2] or "")
    ):
        tempo = _somar_partes(
            valor
            for (projeto_id, quem, nome, nivel), valor
            in contexto.dados.tempo_modelo_esforco.items()
            if quem == agente
            and nome == modelo
            and nivel == esforco
            and contexto.no_escopo(projeto_id)
        )
        trechos, sessoes_count, hashes = contagens.get(
            (agente, modelo, esforco), (0, 0, set())
        )
        cards = {
            card_id
            for (projeto_id, card_id, quem, nome, nivel)
            in contexto.dados.tempo_card_esforco
            if quem == agente
            and nome == modelo
            and nivel == esforco
            and contexto.no_escopo(projeto_id)
        }
        sessoes = [
            sessao
            for sessao in _sessoes(
                contexto,
                agente=agente,
            )
            if sessao["hash"] in hashes
        ]
        resultado.append(
            BenchmarkEsforco(
                agente=agente,
                modelo=modelo,
                esforco=esforco,
                tempo=TempoPartes.de(tempo),
                trechos=trechos,
                sessoes=sessoes_count,
                links=_links(
                    contexto.projetos,
                    contexto.cards,
                    sessoes,
                    cards,
                    contexto.incluir_sem_projeto,
                ),
            )
        )
    return resultado


def _cards_concluidos_por_semana(contexto: _ContextoBenchmarks) -> dict[int, set[int]]:
    resultado: dict[int, set[int]] = defaultdict(set)
    for projeto_id in contexto.ids:
        for card_id, instante in contexto.completados.completados.get(projeto_id, {}).items():
            indice = max(
                0,
                int((_utc(instante) - contexto.periodo.desde).total_seconds() // (7 * 86_400)),
            )
            resultado[indice].add(card_id)
    return resultado


def _benchmark_semana(
    contexto: _ContextoBenchmarks,
    indice: int,
    inicio: datetime,
    fim: datetime,
    concluidos: set[int],
) -> SemanaBenchmark:
    tokens_agentes = {
        agente: Tokens.de(
            _somar_resumos(
                resumo
                for (projeto_id, semana, quem), resumo
                in contexto.dados.tokens_semana.items()
                if quem == agente and semana == indice and contexto.no_escopo(projeto_id)
            )
        )
        for agente in ("claude", "codex")
    }
    tokens = Tokens.de(
        _somar_resumos(
            resumo
            for (projeto_id, semana, _agente), resumo in contexto.dados.tokens_semana.items()
            if semana == indice and contexto.no_escopo(projeto_id)
        )
    )
    tempo = _somar_partes(
        partes
        for (projeto_id, semana), partes in contexto.dados.tempo_semana.items()
        if semana == indice and contexto.no_escopo(projeto_id)
    )
    sessoes = [
        item
        for item in _sessoes(contexto)
        if item["inicio"] < fim and item["fim"] >= inicio
    ]
    cards = set(concluidos) | {
        card_id
        for (projeto_id, semana, _agente, card_id)
        in contexto.dados.tokens_card_semana
        if semana == indice and card_id is not None and contexto.no_escopo(projeto_id)
    } | {item["card_id"] for item in sessoes if item["card_id"] is not None}
    return SemanaBenchmark(
        inicio=inicio,
        fim=fim,
        tokens=tokens,
        por_agente=tokens_agentes,
        tempo=TempoPartes.de(tempo),
        cards_concluidos=len(concluidos),
        links=_links(
            contexto.projetos,
            contexto.cards,
            sessoes,
            cards,
            contexto.incluir_sem_projeto,
        ),
    )


def _benchmarks_semanal(
    contexto: _ContextoBenchmarks,
) -> list[SemanaBenchmark]:
    duracao = int((contexto.periodo.ate - contexto.periodo.desde).total_seconds())
    quantidade = max(1, (duracao + 7 * 86_400 - 1) // (7 * 86_400))
    concluidos = _cards_concluidos_por_semana(contexto)
    return [
        _benchmark_semana(
            contexto,
            indice,
            inicio := contexto.periodo.desde + timedelta(days=7 * indice),
            min(inicio + timedelta(days=7), contexto.periodo.ate),
            concluidos.get(indice, set()),
        )
        for indice in range(quantidade)
    ]


def _benchmarks(
    *,
    sessao: Session,
    dados: _DadosPeriodo,
    periodo: Periodo,
    projetos: list[Projeto],
    cards: dict[int, Card],
    completados: _DadosPeriodo,
    incluir_sem_projeto: bool,
) -> Benchmarks:
    """Monta as dimensões dos benchmarks a partir dos dados agregados."""
    contexto = _ContextoBenchmarks(
        sessao=sessao,
        dados=dados,
        periodo=periodo,
        projetos=projetos,
        cards=cards,
        completados=completados,
        incluir_sem_projeto=incluir_sem_projeto,
    )
    ids_concluidos = [
        card_id
        for project_id in contexto.ids
        for card_id in completados.completados.get(project_id, {})
    ]
    cards_concluidos = [cards[card_id] for card_id in ids_concluidos if card_id in cards]
    participantes = participantes_por_card(sessao, cards_concluidos)
    agentes, tipos = _benchmarks_agente_e_tipo(contexto, ids_concluidos, participantes)
    return Benchmarks(
        minimo_amostra=MINIMO_AMOSTRA,
        agentes=agentes,
        por_tipo_card=tipos,
        por_modelo=_benchmarks_modelo(contexto),
        por_esforco=_benchmarks_esforco(contexto, _contagens_trechos(contexto)),
        semanal=_benchmarks_semanal(contexto),
    )


def _mediana_duracao(valores: list[float], base: str, links: LinksDrilldown) -> MedianaDuracao:
    amostra = len(valores)
    return MedianaDuracao(
        n=amostra,
        minimo_amostra=MINIMO_AMOSTRA,
        aviso_amostra=amostra < MINIMO_AMOSTRA,
        mediana_segundos=float(median(valores)) if amostra >= MINIMO_AMOSTRA else None,
        base=base,
        links=links,
    )


def _datas_conclusao(
    projetos: list[Projeto], completados: _DadosPeriodo
) -> dict[int, datetime]:
    return {
        card_id: instante
        for projeto in projetos
        for card_id, instante in completados.completados.get(projeto.id, {}).items()
    }


def _amostra_lead(
    periodo: Periodo,
    cards: dict[int, Card],
    datas_conclusao: dict[int, datetime],
) -> tuple[list[float], set[int]]:
    valores, card_ids = [], set()
    for card_id, concluido_em in datas_conclusao.items():
        card = cards.get(card_id)
        if card is None or not period_contains(periodo, concluido_em):
            continue
        duracao = (_utc(concluido_em) - _utc(card.criado_em)).total_seconds()
        if duracao >= 0:
            valores.append(duracao)
            card_ids.add(card_id)
    return valores, card_ids


def _amostra_cycle(
    periodo: Periodo,
    project_ids: set[int],
    cards: dict[int, Card],
) -> tuple[list[float], set[int]]:
    valores, card_ids = [], set()
    for card in cards.values():
        if (
            card.projeto_id not in project_ids
            or card.iniciado_em is None
            or card.em_testes_em is None
            or not period_contains(periodo, card.em_testes_em)
        ):
            continue
        duracao = (_utc(card.em_testes_em) - _utc(card.iniciado_em)).total_seconds()
        if duracao >= 0:
            valores.append(duracao)
            card_ids.add(card.id)
    return valores, card_ids


def _amostra_espera(
    periodo: Periodo,
    project_ids: set[int],
    cards: dict[int, Card],
) -> tuple[list[float], set[int]]:
    valores, card_ids = [], set()
    atual = agora()
    for card in cards.values():
        if (
            card.projeto_id not in project_ids
            or card.em_testes_em is None
            or card.coluna not in (Coluna.TESTING, Coluna.DONE)
        ):
            continue
        inicio = max(_utc(card.em_testes_em), periodo.desde)
        fim = _utc(card.concluido_em) if card.coluna == Coluna.DONE and card.concluido_em else atual
        fim = min(fim, periodo.ate)
        if inicio < fim:
            valores.append((fim - inicio).total_seconds())
            card_ids.add(card.id)
    return valores, card_ids


def _cards_por_semana(
    periodo: Periodo, datas_conclusao: dict[int, datetime]
) -> dict[int, set[int]]:
    resultado: dict[int, set[int]] = defaultdict(set)
    for card_id, instante in datas_conclusao.items():
        indice = max(0, int((_utc(instante) - periodo.desde).total_seconds() // (7 * 86_400)))
        resultado[indice].add(card_id)
    return resultado


def _ritmo_semanal(
    periodo: Periodo,
    projetos: list[Projeto],
    cards: dict[int, Card],
    dados: _DadosPeriodo,
    datas_conclusao: dict[int, datetime],
) -> list[RitmoSemanal]:
    quantidade = max(
        1,
        (int((periodo.ate - periodo.desde).total_seconds()) + 7 * 86_400 - 1)
        // (7 * 86_400),
    )
    por_semana = _cards_por_semana(periodo, datas_conclusao)
    resultado = []
    for indice in range(quantidade):
        inicio = periodo.desde + timedelta(days=7 * indice)
        fim = min(inicio + timedelta(days=7), periodo.ate)
        card_ids = por_semana.get(indice, set())
        sessoes = [
            item
            for item in dados.sessoes
            if item["card_id"] in card_ids
        ]
        resultado.append(
            RitmoSemanal(
                inicio=inicio,
                fim=fim,
                cards_concluidos=len(card_ids),
                links=_links(projetos, cards, sessoes, card_ids),
            )
        )
    return resultado


def _entrega(
    periodo: Periodo,
    projetos: list[Projeto],
    cards: dict[int, Card],
    completados: _DadosPeriodo,
    dados: _DadosPeriodo,
) -> Entrega:
    project_ids = {projeto.id for projeto in projetos}
    datas_conclusao = _datas_conclusao(projetos, completados)
    lead, lead_ids = _amostra_lead(periodo, cards, datas_conclusao)
    cycle, cycle_ids = _amostra_cycle(periodo, project_ids, cards)
    espera, espera_ids = _amostra_espera(periodo, project_ids, cards)
    return Entrega(
        concluidos_por_semana=_ritmo_semanal(
            periodo, projetos, cards, dados, datas_conclusao
        ),
        lead_time=_mediana_duracao(
            lead,
            "criacao_ate_conclusao_observada_no_periodo",
            _links(projetos, cards, dados.sessoes, lead_ids),
        ),
        cycle_time=_mediana_duracao(
            cycle,
            "card.iniciado_em_ate_em_testes_em_atual; em_testes_no_periodo",
            _links(projetos, cards, dados.sessoes, cycle_ids),
        ),
        espera_em_testes=_mediana_duracao(
            espera,
            "trechos_em_testes_atual_recortados_ao_periodo",
            _links(projetos, cards, dados.sessoes, espera_ids),
        ),
    )


def period_contains(periodo: Periodo, instante: datetime) -> bool:
    """True quando o instante UTC está no intervalo semiaberto."""
    instante = _utc(instante)
    return periodo.desde <= instante < periodo.ate
