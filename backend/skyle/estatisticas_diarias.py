# SPDX-License-Identifier: AGPL-3.0-or-later
"""Agregados diários rebuildáveis das fontes numéricas já persistidas."""

from __future__ import annotations

from collections import defaultdict
from datetime import UTC, date, datetime, time, timedelta

from sqlalchemy import func
from sqlmodel import Session, col, delete, select

from skyle.custos import TabelaPrecos
from skyle.models import UsoDiarioMensagem, UsoDiarioTempo, UsoMensagem, UsoTempo

AGENTES = ("claude", "codex")


def _inicio_do_dia(dia: date) -> datetime:
    return datetime.combine(dia, time.min, tzinfo=UTC)


def _reconstruir_mensagens(sessao: Session, desde: date | None) -> int:
    consulta_exclusao = delete(UsoDiarioMensagem)
    if desde is not None:
        consulta_exclusao = consulta_exclusao.where(UsoDiarioMensagem.dia >= desde)
    sessao.exec(consulta_exclusao)

    tabela = TabelaPrecos.carregar(sessao)
    faixa = tabela.expressao_faixa().label("faixa")
    dia = func.date(UsoMensagem.em).label("dia")
    projeto_id = func.coalesce(UsoMensagem.projeto_id, 0).label("projeto_id")
    card_id = func.coalesce(UsoMensagem.card_id, 0).label("card_id")
    modelo = func.coalesce(UsoMensagem.modelo, "").label("modelo")
    condicoes = [col(UsoMensagem.agente).in_(AGENTES)]
    if desde is not None:
        condicoes.append(UsoMensagem.em >= _inicio_do_dia(desde))
    consulta = (
        select(
            dia,
            projeto_id,
            card_id,
            UsoMensagem.agente,
            modelo,
            faixa,
            func.count().label("mensagens"),
            func.count(UsoMensagem.entrada).label("com_tokens"),
            *(
                func.coalesce(func.sum(getattr(UsoMensagem, nome)), 0).label(nome)
                for nome in ("entrada", "saida", "raciocinio", "cache_lido", "cache_criado")
            ),
        )
        .where(*condicoes)
        .group_by(
            dia,
            projeto_id,
            card_id,
            UsoMensagem.agente,
            modelo,
            faixa,
        )
    )
    agregados = []
    for linha in sessao.exec(consulta):
        agregados.append(
            UsoDiarioMensagem(
                dia=date.fromisoformat(linha.dia),
                projeto_id=int(linha.projeto_id or 0),
                card_id=int(linha.card_id or 0),
                agente=str(linha.agente),
                modelo=linha.modelo or "",
                faixa=int(linha.faixa or 0),
                mensagens=int(linha.mensagens),
                com_tokens=int(linha.com_tokens),
                entrada=int(linha.entrada or 0),
                saida=int(linha.saida or 0),
                raciocinio=int(linha.raciocinio or 0),
                cache_lido=int(linha.cache_lido or 0),
                cache_criado=int(linha.cache_criado or 0),
            )
        )
    sessao.add_all(agregados)
    return len(agregados)


def _reconstruir_tempo(sessao: Session, desde: date | None) -> int:
    consulta_exclusao = delete(UsoDiarioTempo)
    if desde is not None:
        consulta_exclusao = consulta_exclusao.where(UsoDiarioTempo.dia >= desde)
    sessao.exec(consulta_exclusao)

    consulta = select(
        UsoTempo.inicio_em,
        UsoTempo.fim_em,
        UsoTempo.projeto_id,
        UsoTempo.card_id,
        UsoTempo.agente,
        UsoTempo.modelo,
        UsoTempo.esforco,
        UsoTempo.parte,
        UsoTempo.motivo,
        UsoTempo.sessao_hash,
    )
    if desde is not None:
        consulta = consulta.where(UsoTempo.fim_em > _inicio_do_dia(desde))

    somas: dict[tuple, float] = defaultdict(float)
    corte = _inicio_do_dia(desde) if desde is not None else None
    for linha in sessao.exec(consulta):
        inicio = linha.inicio_em.astimezone(UTC)
        fim = linha.fim_em.astimezone(UTC)
        cursor = max(inicio, corte) if corte is not None else inicio
        if fim <= cursor:
            continue
        while cursor < fim:
            dia = cursor.date()
            amanha = _inicio_do_dia(dia + timedelta(days=1))
            fim_dia = min(fim, amanha)
            chave = (
                dia,
                int(linha.projeto_id or 0),
                int(linha.card_id or 0),
                str(linha.agente),
                linha.modelo or "",
                linha.esforco or "",
                str(linha.parte),
                linha.motivo or "",
                str(linha.sessao_hash),
            )
            somas[chave] += (fim_dia - cursor).total_seconds()
            cursor = fim_dia
    sessao.add_all(
        UsoDiarioTempo(
            dia=chave[0],
            projeto_id=chave[1],
            card_id=chave[2],
            agente=chave[3],
            modelo=chave[4],
            esforco=chave[5],
            parte=chave[6],
            motivo=chave[7],
            sessao_hash=chave[8],
            segundos=segundos,
        )
        for chave, segundos in somas.items()
    )
    return len(somas)


def reconstruir_diarios(
    sessao: Session,
    desde: date | None = None,
    *,
    tokens: bool = True,
    tempo: bool = True,
) -> tuple[int, int]:
    """Recria agregados sem confirmar a transação que os contém.

    Desde permite reconstruir a cauda tocada por coleta/religação; None faz
    rebuild completo, usado por migração, mudanças de faixa e vínculos removidos.
    """
    n_tokens = _reconstruir_mensagens(sessao, desde) if tokens else 0
    n_tempo = _reconstruir_tempo(sessao, desde) if tempo else 0
    sessao.flush()
    return n_tokens, n_tempo
