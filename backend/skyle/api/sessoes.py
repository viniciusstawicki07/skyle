# SPDX-License-Identifier: AGPL-3.0-or-later
"""Página de sessão (fase 14): linha do tempo das chamadas, só números e nomes."""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Path
from pydantic import BaseModel
from sqlmodel import col, select

from skyle.api.dependencias import SessaoDep, nao_encontrado
from skyle.api.estatisticas import TempoPartes
from skyle.models import Card, Projeto, UsoFerramenta, UsoSessao, UsoTempo
from skyle.sessoes import linha_do_tempo
from skyle.tempo import partes_por

router = APIRouter(tags=["sessões"])


class CardDaSessao(BaseModel):
    """Card ligado a chamadas da sessão."""

    id: int
    numero: int
    titulo: str
    chamadas: int


class ChamadaLeitura(BaseModel):
    """Uma chamada ao modelo: tamanho do contexto e saída, sem conteúdo."""

    em: datetime
    contexto: int
    entrada: int
    cache_lido: int
    cache_criado: int
    saida: int
    modelo: str | None
    card_id: int | None
    compactacao: bool


class FerramentaLeitura(BaseModel):
    """Passo de ferramenta visto pelo hook: nome e nome-base do arquivo."""

    em: datetime
    ferramenta: str
    arquivo: str | None


class TrechoLeitura(BaseModel):
    """Trecho da linha do tempo: parte, motivo da espera e nomes, sem conteúdo."""

    inicio: datetime
    fim: datetime
    segundos: float
    parte: str
    motivo: str | None
    ferramenta: str | None
    executavel: str | None
    modelo: str | None
    esforco: str | None


class SessaoLeitura(BaseModel):  # pylint: disable=too-many-instance-attributes
    """Resumo e linha do tempo de uma sessão."""

    sessao_hash: str
    agente: str
    modelo: str | None
    projeto_slug: str | None
    projeto_nome: str | None
    inicio_em: datetime
    fim_em: datetime
    duracao_min: float
    minutos_ativos: int
    chamadas: int
    contexto_medio: int
    contexto_maximo: int
    saida_total: int
    compactacoes: int
    maior_trecho_sem_compactacao: int
    maior_sequencia_saida_baixa: int
    cards: list[CardDaSessao]
    linha: list[ChamadaLeitura]
    ferramentas: list[FerramentaLeitura]
    tempo: TempoPartes
    trechos: list[TrechoLeitura]


@router.get("/sessoes/{sessao_hash}", response_model=SessaoLeitura)
def ler_sessao(
    sessao: SessaoDep,
    sessao_hash: str = Path(pattern=r"^[0-9a-f]{64}$"),
):
    """Sessão pelo hash: resumo, chamadas em ordem, compactações, ferramentas e cards."""
    resumo = sessao.get(UsoSessao, sessao_hash)
    if resumo is None:
        raise nao_encontrado("sessão não encontrada")
    projeto = sessao.get(Projeto, resumo.projeto_id) if resumo.projeto_id else None
    linha = linha_do_tempo(sessao, sessao_hash)
    por_card: dict[int, int] = {}
    for chamada in linha:
        if chamada["card_id"] is not None:
            por_card[chamada["card_id"]] = por_card.get(chamada["card_id"], 0) + 1
    cards = sessao.exec(select(Card).where(col(Card.id).in_(list(por_card)))).all()
    ferramentas = sessao.exec(
        select(UsoFerramenta)
        .where(UsoFerramenta.sessao_hash == sessao_hash)
        .order_by(col(UsoFerramenta.em), col(UsoFerramenta.id))
    ).all()
    trechos = sessao.exec(
        select(UsoTempo)
        .where(UsoTempo.sessao_hash == sessao_hash)
        .order_by(col(UsoTempo.inicio_em), col(UsoTempo.id))
    ).all()
    return SessaoLeitura(
        sessao_hash=sessao_hash,
        agente=resumo.agente,
        modelo=resumo.modelo,
        projeto_slug=projeto.slug if projeto else None,
        projeto_nome=projeto.nome if projeto else None,
        inicio_em=resumo.inicio_em,
        fim_em=resumo.fim_em,
        duracao_min=round((resumo.fim_em - resumo.inicio_em).total_seconds() / 60, 1),
        minutos_ativos=resumo.minutos_ativos,
        chamadas=resumo.chamadas,
        contexto_medio=resumo.contexto_medio,
        contexto_maximo=resumo.contexto_maximo,
        saida_total=resumo.saida_total,
        compactacoes=resumo.compactacoes,
        maior_trecho_sem_compactacao=resumo.maior_trecho_sem_compactacao,
        maior_sequencia_saida_baixa=resumo.maior_sequencia_saida_baixa,
        cards=sorted(
            (
                CardDaSessao(
                    id=card.id, numero=card.numero, titulo=card.titulo, chamadas=por_card[card.id]
                )
                for card in cards
            ),
            key=lambda item: -item.chamadas,
        ),
        linha=[ChamadaLeitura(**chamada) for chamada in linha],
        ferramentas=[
            FerramentaLeitura(em=item.em, ferramenta=item.ferramenta, arquivo=item.arquivo)
            for item in ferramentas
        ],
        tempo=TempoPartes.de(partes_por(sessao, [UsoTempo.sessao_hash == sessao_hash], []).get(())),
        trechos=[
            TrechoLeitura(
                inicio=item.inicio_em,
                fim=item.fim_em,
                segundos=item.segundos,
                parte=item.parte,
                motivo=item.motivo,
                ferramenta=item.ferramenta,
                executavel=item.executavel,
                modelo=item.modelo,
                esforco=item.esforco,
            )
            for item in trechos
        ],
    )
