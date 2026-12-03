# SPDX-License-Identifier: AGPL-3.0-or-later
"""Séries do resumo visual, derivadas dos registros existentes, sem coleta nova."""

from datetime import date, timedelta
from statistics import median

from sqlalchemy import func, literal
from sqlmodel import Session, col, select

from skyle.api.estatisticas import Periodo, Tokens, _utc
from skyle.api.esquemas_estatisticas_gerais import DiaVisual, ResumoVisual
from skyle.api.estatisticas_gerais_benchmarks import _ritmo_semanal
from skyle.api.estatisticas_gerais_detalhada import ciclos_por_projeto, ferramentas_lentas
from skyle.api.estatisticas_gerais_consulta import (
    _DadosPeriodo, _cond_projetos, _consulta_bordas_tempo, _eventos_periodos,
    _meia_noite, _periodo_anterior, agente_sem_indice, filtro_agentes, maior_trecho,
    MINIMO_AMOSTRA,
)
from skyle.custos import Resumo, resumir
from skyle.models import Card, Projeto, UsoDiarioTempo, UsoMensagem, UsoTempo


def resumo_visual(
    sessao: Session, periodo: Periodo, projetos: list[Projeto], cards: dict[int, Card],
    *, dados: _DadosPeriodo, incluir_fora: bool,
) -> ResumoVisual:
    """Agrupa em SQL; recorta trechos de tempo em cada dia e preserva o escopo."""
    ids = [projeto.id for projeto in projetos]
    conclusoes = {cid: _utc(em) for pid in ids
                  for cid, em in dados.completados.get(pid, {}).items()}
    diario = _diario(sessao, periodo, ids, conclusoes, incluir_fora)
    referencia = periodo.ate - timedelta(microseconds=1)
    segunda = referencia.replace(hour=0, minute=0, second=0, microsecond=0)
    segunda -= timedelta(days=segunda.weekday() + 49)
    oito_semanas = Periodo(desde=segunda, ate=periodo.ate, dias=56)
    _, historico = _eventos_periodos(sessao, oito_semanas,
                                   _periodo_anterior(oito_semanas), ids, cards)
    datas = {cid: em for grupo in historico.completados.values() for cid, em in grupo.items()}
    filas = [(_utc(card.iniciado_em) - _utc(card.criado_em)).total_seconds()
             for card in cards.values() if card.iniciado_em is not None
             and periodo.desde <= _utc(card.iniciado_em) < periodo.ate
             and _utc(card.iniciado_em) >= _utc(card.criado_em)]
    return ResumoVisual(diario=diario,
                       ferramentas=ferramentas_lentas(sessao, periodo, projetos, incluir_fora),
                       ciclos=ciclos_por_projeto(periodo, projetos, cards, dados),
                       fila_mediana_segundos=float(median(filas))
                       if len(filas) >= MINIMO_AMOSTRA else None,
                       semanas=_ritmo_semanal(oito_semanas, projetos, cards, dados, datas))


PARTES_ATIVAS = ("modelo", "ferramenta", "usuario")


def _cond_projetos_diario(ids: list[int], incluir_fora: bool) -> list:
    """Escopo no agregado diário, em que "sem projeto" é gravado como 0."""
    if ids:
        return [] if incluir_fora else [col(UsoDiarioTempo.projeto_id).in_(ids)]
    return [UsoDiarioTempo.projeto_id == 0] if incluir_fora else [literal(False)]


def _tempo_diario(sessao, janelas, ids, incluir_fora):
    """Segundos ativos por janela: dias inteiros vêm do agregado diário e só os dias
    cortados (o começo e o fim do período) recortam os trechos crus (#143).

    Antes, os 30 dias recortavam a tabela de trechos inteira, uma vez por dia, e essa
    consulta sozinha levava cerca de 1 s com o histórico de alguns meses.
    """
    dia_da_janela: dict[str, int] = {}
    cortadas = []
    for inicio, fim, indice in janelas:
        dia = _utc(inicio).date()
        if _utc(inicio) == _meia_noite(dia) and _utc(fim) - _utc(inicio) == timedelta(days=1):
            dia_da_janela[dia.isoformat()] = indice
        else:
            cortadas.append((inicio, fim, indice))
    tempos: dict[int, float] = {}
    if dia_da_janela:
        diarios = sessao.exec(
            select(UsoDiarioTempo.dia, func.sum(UsoDiarioTempo.segundos))
            .where(
                col(UsoDiarioTempo.dia).in_([date.fromisoformat(d) for d in dia_da_janela]),
                col(UsoDiarioTempo.agente).in_(("claude", "codex")),
                col(UsoDiarioTempo.parte).in_(PARTES_ATIVAS),
                *_cond_projetos_diario(ids, incluir_fora),
            )
            .group_by(UsoDiarioTempo.dia)
        ).all()
        for dia, segundos in diarios:
            chave = dia.isoformat() if hasattr(dia, "isoformat") else str(dia)
            tempos[dia_da_janela[chave]] = float(segundos or 0)
    if cortadas:
        tempos.update(_tempo_cru(sessao, cortadas, ids, incluir_fora))
    return tempos


def _tempo_cru(sessao, janelas, ids, incluir_fora):
    consulta = _consulta_bordas_tempo(janelas, maior_trecho(sessao)).where(
        *_cond_projetos(UsoTempo.projeto_id, ids, incluir_fora),
        agente_sem_indice(UsoTempo.agente).in_(("claude", "codex")),
    )
    consulta = consulta.group_by(*list(consulta.selected_columns)[:8]).subquery()
    return dict(sessao.exec(select(consulta.c.semana, func.sum(consulta.c.segundos)).where(
        consulta.c.parte.in_(PARTES_ATIVAS),
    ).group_by(consulta.c.semana)).all())


def _diario(sessao, periodo, ids, conclusoes, incluir_fora):
    tokens = resumir(sessao, [
        UsoMensagem.em >= periodo.desde, UsoMensagem.em < periodo.ate,
        filtro_agentes(UsoMensagem.agente, ids, incluir_fora),
        *_cond_projetos(UsoMensagem.projeto_id, ids, incluir_fora),
    ], [func.date(UsoMensagem.em)])
    janelas = []
    inicio = periodo.desde
    while inicio < periodo.ate:
        fim = min(inicio.replace(hour=0, minute=0, second=0, microsecond=0)
                  + timedelta(days=1), periodo.ate)
        janelas.append((inicio, fim, len(janelas)))
        inicio = fim
    tempos = _tempo_diario(sessao, janelas, ids, incluir_fora)
    return [DiaVisual(
        dia=inicio.date().isoformat(), tokens=Tokens.de(tokens.get(
            (inicio.date().isoformat(),), Resumo())),
        tempo_ativo_segundos=round(tempos.get(indice, 0), 1),
        cards_concluidos=sum(inicio <= em < fim for em in conclusoes.values()),
    ) for inicio, fim, indice in janelas]
