# SPDX-License-Identifier: AGPL-3.0-or-later
"""Rotas dos insights de uso (fase 14): lista, "entendi", ignorar tipo, limiares e resumo."""

from __future__ import annotations

import json
from datetime import datetime

from fastapi import APIRouter, Query, status
from pydantic import BaseModel
from sqlalchemy import func, true
from sqlmodel import Session, col, select

from skyle.api.dependencias import SessaoDep, invalido, nao_encontrado
from skyle.api.estatisticas import ler_periodo
from skyle.custos import resumir
from skyle.insights import (
    JANELA_DIAS,
    LIMIARES,
    NOME_AGENTE,
    carregar_limiares,
    ordenar,
    recalcular,
    salvar_limiares,
    tokens_curto,
    visivel,
)
from skyle.models import Card, Insight, InsightIgnorado, Projeto, UsoMensagem, UsoSessao

router = APIRouter(tags=["insights"])

NOME_TIPO = {
    "contexto_alto": "Contexto alto",
    "loop": "Possível loop",
    "card_caro": "Card caro",
    "queda_cache": "Queda de cache",
    "faixa_longa": "Faixa longa da OpenAI",
    "sem_card": "Uso sem card",
    "fora_dos_projetos": "Fora dos projetos",
    "sessao_longa": "Sessão muito longa",
    "card_lento": "Card lento",
    "raciocinio_dominante": "Raciocínio dominante",
    "espera_aprovacao": "Espera por aprovação",
    "ferramenta_lenta": "Ferramenta lenta",
    "comparacao": "Agente mais lento",
}


class InsightLeitura(BaseModel):  # pylint: disable=too-many-instance-attributes
    """Insight pronto para a interface."""

    id: int
    tipo: str
    severidade: str
    titulo: str
    valor: str
    explicacao: str
    acao: str
    link: dict
    projeto_id: int | None
    projeto_slug: str | None
    projeto_nome: str | None
    card_id: int | None
    card_numero: int | None
    sessao_hash: str | None
    agente: str | None
    detectado_em: datetime
    entendido: bool


class LimiarLeitura(BaseModel):
    """Limiar ajustável com o padrão documentado."""

    chave: str
    valor: float
    padrao: float
    unidade: str
    descricao: str


class LimiaresEditar(BaseModel):
    """Novos valores; um valor igual ao padrão volta a seguir o padrão."""

    valores: dict[str, float]


class IgnoradoLeitura(BaseModel):
    """Tipo ignorado num projeto (ou fora dos projetos)."""

    id: int
    tipo: str
    nome_tipo: str
    projeto_slug: str | None
    projeto_nome: str | None


class ResumoAnalise(BaseModel):
    """Texto compacto para colar numa conversa: só números agregados."""

    texto: str


def _leituras(sessao: Session, insights: list[Insight]) -> list[InsightLeitura]:
    projetos = {p.id: p for p in sessao.exec(select(Projeto))}
    ids = [i.card_id for i in insights if i.card_id is not None]
    numeros = dict(sessao.exec(select(Card.id, Card.numero).where(col(Card.id).in_(ids))).all())
    resultado = []
    for insight in insights:
        projeto = projetos.get(insight.projeto_id)
        resultado.append(
            InsightLeitura(
                id=insight.id,
                tipo=insight.tipo,
                severidade=insight.severidade,
                titulo=insight.titulo,
                valor=insight.valor,
                explicacao=insight.explicacao,
                acao=insight.acao,
                link=json.loads(insight.link or "{}"),
                projeto_id=insight.projeto_id,
                projeto_slug=projeto.slug if projeto else None,
                projeto_nome=projeto.nome if projeto else None,
                card_id=insight.card_id,
                card_numero=numeros.get(insight.card_id),
                sessao_hash=insight.sessao_hash,
                agente=insight.agente,
                detectado_em=insight.detectado_em,
                entendido=insight.entendido_medida is not None,
            )
        )
    return resultado


@router.get("/insights", response_model=list[InsightLeitura])
def listar_insights(  # pylint: disable=too-many-arguments,too-many-positional-arguments
    sessao: SessaoDep,
    workspace_id: int | None = None,
    projeto: str | None = None,
    card_id: int | None = None,
    limite: int = Query(default=50, ge=1, le=200),
    incluir_entendidos: bool = False,
):
    """Insights ativos, do mais grave ao mais leve.

    `workspace_id` traz os dos projetos do workspace e os de fora dos projetos.
    """
    consulta = select(Insight).where(col(Insight.ativo) == true())
    if projeto is not None:
        alvo = sessao.exec(select(Projeto).where(Projeto.slug == projeto)).first()
        if alvo is None:
            raise nao_encontrado(f"projeto {projeto} não existe")
        consulta = consulta.where(Insight.projeto_id == alvo.id)
    if workspace_id is not None:
        ids = sessao.exec(select(Projeto.id).where(Projeto.workspace_id == workspace_id)).all()
        consulta = consulta.where(
            col(Insight.projeto_id).in_(ids) | col(Insight.projeto_id).is_(None)
        )
    if card_id is not None:
        consulta = consulta.where(Insight.card_id == card_id)
    insights = [
        i for i in sessao.exec(consulta) if incluir_entendidos or visivel(i)
    ]
    return _leituras(sessao, ordenar(insights)[:limite])


def _insight(sessao: Session, insight_id: int) -> Insight:
    insight = sessao.get(Insight, insight_id)
    if insight is None:
        raise nao_encontrado(f"insight {insight_id} não existe")
    return insight


@router.post("/insights/{insight_id}/entendi", status_code=status.HTTP_204_NO_CONTENT)
def marcar_entendido(insight_id: int, sessao: SessaoDep):
    """Esconde o insight até a condição piorar."""
    insight = _insight(sessao, insight_id)
    insight.entendido_medida = insight.medida
    insight.entendido_severidade = insight.severidade
    sessao.add(insight)
    sessao.commit()


@router.post("/insights/{insight_id}/ignorar", status_code=status.HTTP_204_NO_CONTENT)
def ignorar_tipo(insight_id: int, sessao: SessaoDep):
    """Ignora este tipo de insight no projeto do insight (ou fora dos projetos)."""
    insight = _insight(sessao, insight_id)
    existente = sessao.exec(
        select(InsightIgnorado).where(
            InsightIgnorado.tipo == insight.tipo,
            col(InsightIgnorado.projeto_id).is_(None)
            if insight.projeto_id is None
            else InsightIgnorado.projeto_id == insight.projeto_id,
        )
    ).first()
    if existente is None:
        sessao.add(InsightIgnorado(projeto_id=insight.projeto_id, tipo=insight.tipo))
    for outro in sessao.exec(
        select(Insight).where(
            Insight.tipo == insight.tipo,
            col(Insight.projeto_id).is_(None)
            if insight.projeto_id is None
            else Insight.projeto_id == insight.projeto_id,
        )
    ):
        outro.ativo = False
        sessao.add(outro)
    sessao.commit()


@router.get("/insights/ignorados", response_model=list[IgnoradoLeitura])
def listar_ignorados(sessao: SessaoDep):
    """Tipos ignorados, para desfazer nas Configurações."""
    projetos = {p.id: p for p in sessao.exec(select(Projeto))}
    return [
        IgnoradoLeitura(
            id=item.id,
            tipo=item.tipo,
            nome_tipo=NOME_TIPO.get(item.tipo, item.tipo),
            projeto_slug=projetos[item.projeto_id].slug if item.projeto_id in projetos else None,
            projeto_nome=projetos[item.projeto_id].nome if item.projeto_id in projetos else None,
        )
        for item in sessao.exec(select(InsightIgnorado).order_by(col(InsightIgnorado.id)))
    ]


@router.delete("/insights/ignorados/{ignorado_id}", status_code=status.HTTP_204_NO_CONTENT)
def voltar_a_mostrar(ignorado_id: int, sessao: SessaoDep):
    """Desfaz o "ignorar este tipo" e recalcula."""
    item = sessao.get(InsightIgnorado, ignorado_id)
    if item is None:
        raise nao_encontrado(f"tipo ignorado {ignorado_id} não existe")
    sessao.delete(item)
    sessao.commit()
    recalcular(sessao)


def _limiares(sessao: Session) -> list[LimiarLeitura]:
    valores = carregar_limiares(sessao)
    return [
        LimiarLeitura(
            chave=chave,
            valor=valores[chave],
            padrao=limiar.padrao,
            unidade=limiar.unidade,
            descricao=limiar.descricao,
        )
        for chave, limiar in LIMIARES.items()
    ]


@router.get("/insights/limiares", response_model=list[LimiarLeitura])
def ler_limiares(sessao: SessaoDep):
    """Limiares em uso, com o padrão documentado de cada um."""
    return _limiares(sessao)


@router.put("/insights/limiares", response_model=list[LimiarLeitura])
def editar_limiares(dados: LimiaresEditar, sessao: SessaoDep):
    """Ajusta limiares e recalcula os insights na hora (inclusive as sessões)."""
    desconhecidos = set(dados.valores) - set(LIMIARES)
    if desconhecidos:
        raise invalido(f"limiar desconhecido: {', '.join(sorted(desconhecidos))}")
    if any(valor <= 0 for valor in dados.valores.values()):
        raise invalido("os limiares precisam ser maiores que zero")
    atuais = carregar_limiares(sessao)
    salvar_limiares(sessao, atuais | dados.valores)
    recalcular(sessao, tudo=True)
    return _limiares(sessao)


def _linha_agente(agente: str, resumo, sessoes: list[UsoSessao]) -> str:
    entrada = resumo.entrada + resumo.cache_lido + resumo.cache_criado
    acerto = f"{100 * resumo.cache_lido / entrada:.0f}%" if entrada else "-"
    medio = round(entrada / resumo.mensagens) if resumo.mensagens else 0
    custo = f"US$ {resumo.custo:.2f}" if resumo.custo is not None else "sem preço"
    compactacoes = sum(s.compactacoes for s in sessoes)
    return (
        f"- {NOME_AGENTE.get(agente, agente)}: {resumo.mensagens} chamadas em {len(sessoes)} "
        f"sessões; entrada nova {resumo.entrada}, saída {resumo.saida}, cache lido "
        f"{resumo.cache_lido}, cache criado {resumo.cache_criado}; acerto de cache {acerto}; "
        f"contexto médio por chamada {medio}; compactações {compactacoes}; custo equivalente "
        f"em API {custo}"
    )


@router.get("/insights/resumo", response_model=ResumoAnalise)
def resumo_para_analise(  # pylint: disable=too-many-locals
    sessao: SessaoDep,
    projeto: str | None = None,
    dias: int = Query(default=JANELA_DIAS, ge=1, le=366),
    desde: datetime | None = None,
    ate: datetime | None = None,
):
    """Resumo compacto do período para colar numa conversa. Só números agregados.

    O período é o da aba Estatísticas: os últimos `dias` ou `desde`/`ate`.
    """
    periodo = ler_periodo(desde, ate, None if desde or ate else dias)
    condicoes = [UsoMensagem.em >= periodo.desde, UsoMensagem.em < periodo.ate]
    alvo = None
    if projeto is not None:
        alvo = sessao.exec(select(Projeto).where(Projeto.slug == projeto)).first()
        if alvo is None:
            raise nao_encontrado(f"projeto {projeto} não existe")
        condicoes.append(UsoMensagem.projeto_id == alvo.id)
    por_agente = resumir(sessao, [*condicoes, col(UsoMensagem.agente).in_(NOME_AGENTE)],
                         [UsoMensagem.agente])
    consulta_sessoes = select(UsoSessao).where(
        UsoSessao.fim_em >= periodo.desde, UsoSessao.inicio_em < periodo.ate
    )
    if alvo is not None:
        consulta_sessoes = consulta_sessoes.where(UsoSessao.projeto_id == alvo.id)
    sessoes = sessao.exec(consulta_sessoes).all()
    sem_card = sessao.exec(
        select(func.count()).where(*condicoes, col(UsoMensagem.card_id).is_(None),
                                   col(UsoMensagem.agente).in_(NOME_AGENTE))
    ).one()
    linhas = [
        f"Uso de tokens {'do projeto ' + alvo.nome if alvo else 'de todos os projetos'} "
        f"de {periodo.desde:%d/%m/%Y %H:%M} a {periodo.ate:%d/%m/%Y %H:%M} UTC "
        f"({periodo.dias:g} dias; Skyle; só números agregados, contexto = entrada nova + "
        "cache lido + cache criado).",
        *(
            _linha_agente(agente, resumo, [s for s in sessoes if s.agente == agente])
            for (agente,), resumo in sorted(por_agente.items())
        ),
        f"- Chamadas sem card: {sem_card}",
    ]
    maiores = sorted(sessoes, key=lambda s: s.contexto_medio, reverse=True)[:5]
    if maiores:
        linhas.append("- Sessões com maior contexto médio:")
        linhas.extend(
            f"  - {s.sessao_hash[:8]} ({NOME_AGENTE.get(s.agente, s.agente)}): {s.chamadas} "
            f"chamadas, contexto médio {tokens_curto(s.contexto_medio)}, máximo "
            f"{tokens_curto(s.contexto_maximo)}, {s.compactacoes} compactações, "
            f"{(s.fim_em - s.inicio_em).total_seconds() / 3600:.1f} h"
            for s in maiores
        )
    ativos = ordenar(
        [
            i
            for i in sessao.exec(select(Insight).where(col(Insight.ativo) == true()))
            if alvo is None or i.projeto_id == alvo.id
        ]
    )
    if ativos:
        linhas.append("- Insights ativos:")
        linhas.extend(f"  - [{i.severidade}] {i.titulo}: {i.valor}" for i in ativos[:10])
    return ResumoAnalise(texto="\n".join(linhas))
