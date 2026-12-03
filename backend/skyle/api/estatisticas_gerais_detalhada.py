# SPDX-License-Identifier: AGPL-3.0-or-later
"""Agregações complementares da análise detalhada das estatísticas."""

from sqlalchemy import case, func
from sqlmodel import Session, select

from skyle.api.estatisticas import _utc
from skyle.api.esquemas_estatisticas_gerais import CicloProjeto, FerramentaVisual
from skyle.api.estatisticas_gerais_benchmarks import _entrega, _mediana_duracao
from skyle.api.estatisticas_gerais_consulta import (
    _cond_projetos, _links, agente_sem_indice, maior_trecho,
)
from skyle.models import UsoTempo


def ferramentas_lentas(sessao: Session, periodo, projetos, incluir_fora):
    """Soma em SQL somente a interseção com o período e expõe só o executável."""
    inicio = case((UsoTempo.inicio_em > periodo.desde, UsoTempo.inicio_em),
                  else_=periodo.desde)
    fim = case((UsoTempo.fim_em < periodo.ate, UsoTempo.fim_em), else_=periodo.ate)
    segundos = func.sum((func.julianday(fim) - func.julianday(inicio)) * 86_400).label("segundos")
    linhas = sessao.exec(select(UsoTempo.executavel, segundos).where(
        UsoTempo.inicio_em >= periodo.desde - maior_trecho(sessao),
        UsoTempo.inicio_em < periodo.ate, UsoTempo.fim_em > periodo.desde,
        UsoTempo.parte == "ferramenta", UsoTempo.executavel.is_not(None),
        agente_sem_indice(UsoTempo.agente).in_(("claude", "codex")),
        *_cond_projetos(UsoTempo.projeto_id, [p.id for p in projetos], incluir_fora),
    ).group_by(UsoTempo.executavel).order_by(segundos.desc()).limit(10))
    return [FerramentaVisual(nome=nome, segundos=round(valor, 1))
            for nome, valor in linhas if nome]


def ciclos_por_projeto(periodo, projetos, cards, dados):
    """Reutiliza o mesmo contrato de amostra do ciclo agregado, por projeto."""
    resultado = []
    for projeto in projetos:
        entrega = _entrega(periodo, [projeto], cards, dados, dados)
        amostras = [card for card in cards.values() if card.projeto_id == projeto.id
                    and card.iniciado_em is not None
                    and periodo.desde <= _utc(card.iniciado_em) < periodo.ate
                    and _utc(card.iniciado_em) >= _utc(card.criado_em)]
        fila = _mediana_duracao(
            [(_utc(c.iniciado_em) - _utc(c.criado_em)).total_seconds() for c in amostras],
            "criacao_ate_inicio; iniciados_no_periodo",
            _links([projeto], cards, dados.sessoes, {c.id for c in amostras}),
        )
        resultado.append(CicloProjeto(projeto_id=projeto.id, fila=fila,
                                      ciclo=entrega.cycle_time, espera=entrega.espera_em_testes,
                                      total=entrega.lead_time))
    return resultado
