# SPDX-License-Identifier: AGPL-3.0-or-later
"""Insights do tempo das tarefas (fase 15): regras sobre os trechos de `uso_tempo`.

Mesmo motor e mesmas regras de severidade, limiar ajustável e "entendi" da fase 14. O
tempo ativo de um card soma tudo menos as pausas (acima de 30 min).
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime
from statistics import median

from sqlalchemy import func
from sqlmodel import col, select

from skyle.insights_base import NOME_AGENTE, Achado, Contexto, porcento
from skyle.models import Card, Coluna, UsoTempo
from skyle.sessoes import AGENTES
from skyle.tempo import FERRAMENTA, MODELO, Partes, partes_por


def minutos_texto(segundos: float) -> str:
    """"45 min", "2,5 h"."""
    if segundos < 3600:
        return f"{segundos / 60:.0f} min"
    return f"{segundos / 3600:.1f} h".replace(".", ",")


@dataclass
class _CardTempo:
    """Tempo total e por agente do card, mais o último trecho para saber se é recente."""

    card: Card
    partes: Partes
    por_agente: dict[str, Partes]
    ultimo: datetime | None


def _cards_com_tempo(ctx: Contexto) -> list[_CardTempo]:
    """Cards com algum trecho de tempo, com as partes somadas e o horário do último trecho."""
    if "cards_com_tempo" not in ctx.memoria:
        ctx.memoria["cards_com_tempo"] = _ler_cards_com_tempo(ctx)
    return ctx.memoria["cards_com_tempo"]


def _ler_cards_com_tempo(ctx: Contexto) -> list[_CardTempo]:
    por_card_agente = partes_por(
        ctx.sessao,
        [col(UsoTempo.card_id).is_not(None)],
        [UsoTempo.card_id, UsoTempo.agente],
    )
    if not por_card_agente:
        return []
    somas: dict[int, Partes] = defaultdict(Partes)
    partes_agente: dict[int, dict[str, Partes]] = defaultdict(dict)
    for (card_id, agente), partes in por_card_agente.items():
        somas[card_id].juntar(partes)
        partes_agente[card_id][agente] = partes
    ultimos = dict(
        ctx.sessao.exec(
            select(UsoTempo.card_id, func.max(UsoTempo.fim_em))
            .where(col(UsoTempo.card_id).in_(list(somas)))
            .group_by(UsoTempo.card_id)
        ).all()
    )
    cards = ctx.sessao.exec(select(Card).where(col(Card.id).in_(list(ultimos)))).all()
    resultado = []
    for card in cards:
        ultimo = ultimos.get(card.id)
        if ultimo is not None and ultimo.tzinfo is None:
            ultimo = ultimo.replace(tzinfo=ctx.agora.tzinfo)
        resultado.append(_CardTempo(card, somas[card.id], partes_agente[card.id], ultimo))
    return resultado


def _recente(ctx: Contexto, item: _CardTempo) -> bool:
    return item.ultimo is not None and item.ultimo >= ctx.desde


def _terminado(item: _CardTempo) -> bool:
    return item.card.coluna in (Coluna.TESTING, Coluna.DONE)


def _link_card(ctx: Contexto, card: Card) -> dict:
    return {"tipo": "card", "projeto": ctx.slugs.get(card.projeto_id), "card": card.id}


def regra_card_lento(ctx: Contexto) -> list[Achado]:
    """9. Tempo ativo do card acima de N× a mediana dos cards terminados do projeto."""
    multiplo = ctx.limiares["card_lento_multiplo"]
    por_projeto: dict[int, list[_CardTempo]] = defaultdict(list)
    for item in _cards_com_tempo(ctx):
        if item.partes.ativo > 0:
            por_projeto[item.card.projeto_id].append(item)
    achados = []
    for itens in por_projeto.values():
        terminados = [item.partes.ativo for item in itens if _terminado(item)]
        if len(terminados) < ctx.limiares["card_lento_min_cards"]:
            continue
        mediana = median(terminados)
        for item in itens:
            ativo = item.partes.ativo
            if not mediana or ativo <= mediana * multiplo or not _recente(ctx, item):
                continue
            vezes = ativo / mediana
            vezes_texto = f"{vezes:.1f}".replace(".", ",")
            card = item.card
            achados.append(
                Achado(
                    chave=f"card_lento:{card.id}",
                    tipo="card_lento",
                    titulo=f"Card #{card.numero} lento",
                    valor=f"{vezes_texto}× a mediana de tempo ativo",
                    medida=vezes,
                    severidade="alerta" if vezes > multiplo * 2 else "atencao",
                    explicacao=(
                        f"O card #{card.numero} ({card.titulo[:60]}) já somou "
                        f"{minutos_texto(ativo)} de tempo ativo, {vezes_texto}× a mediana de "
                        f"{minutos_texto(mediana)} dos {len(terminados)} cards terminados do "
                        "projeto (pausas de mais de 30 min não contam)."
                    ),
                    acao="Abra o card e veja onde o tempo foi gasto; divida cards grandes.",
                    link=_link_card(ctx, card),
                    projeto_id=card.projeto_id,
                    card_id=card.id,
                )
            )
    return achados


def _modelo_dominante(ctx: Contexto, card_id: int) -> tuple[str | None, str | None]:
    """Modelo e esforço com mais tempo pensando no card."""
    linha = ctx.sessao.exec(
        select(UsoTempo.modelo, UsoTempo.esforco, func.sum(UsoTempo.segundos))
        .where(UsoTempo.card_id == card_id, UsoTempo.parte == MODELO)
        .group_by(UsoTempo.modelo, UsoTempo.esforco)
        .order_by(func.sum(UsoTempo.segundos).desc())  # pylint: disable=not-callable
        .limit(1)
    ).first()
    return (linha[0], linha[1]) if linha else (None, None)


def _proporcao(  # pylint: disable=too-many-arguments,too-many-positional-arguments
    ctx: Contexto,
    tipo: str,
    limiar: str,
    parte: str,
    titulo: str,
    texto,
) -> list[Achado]:
    """Regra genérica: a `parte` passa de `limiar`% do tempo ativo de um card recente."""
    pct_limite = ctx.limiares[limiar]
    minimo = ctx.limiares["tempo_min_minutos"] * 60
    achados = []
    for item in _cards_com_tempo(ctx):
        ativo = item.partes.ativo
        if ativo < minimo or not _recente(ctx, item):
            continue
        pct = 100 * getattr(item.partes, parte) / ativo
        if pct <= pct_limite:
            continue
        card = item.card
        explicacao, acao = texto(card, item.partes, pct)
        achados.append(
            Achado(
                chave=f"{tipo}:{card.id}",
                tipo=tipo,
                severidade="atencao" if pct > min(95.0, pct_limite * 2) else "info",
                titulo=titulo.format(numero=card.numero),
                valor=f"{porcento(pct)} do tempo ativo",
                medida=pct,
                explicacao=explicacao,
                acao=acao,
                link=_link_card(ctx, card),
                projeto_id=card.projeto_id,
                card_id=card.id,
            )
        )
    return achados


def regra_raciocinio_dominante(ctx: Contexto) -> list[Achado]:
    """10. Mais de N% do tempo ativo do card com o modelo pensando, com modelo e esforço."""

    def texto(card: Card, partes: Partes, pct: float) -> tuple[str, str]:
        modelo, esforco = _modelo_dominante(ctx, card.id)
        qual = f" ({modelo or 'modelo desconhecido'}, esforço {esforco or 'não informado'})"
        return (
            f"No card #{card.numero}, o modelo passou {minutos_texto(partes.modelo)} pensando, "
            f"{porcento(pct)} das {minutos_texto(partes.ativo)} de tempo ativo{qual}.",
            "Para tarefas simples, experimente um esforço de raciocínio menor ou um modelo mais "
            "rápido; para as difíceis, divida o pedido em passos.",
        )

    return _proporcao(
        ctx, "raciocinio_dominante", "raciocinio_pct", "modelo",
        "Raciocínio dominante no card #{numero}", texto,
    )


def regra_espera_aprovacao(ctx: Contexto) -> list[Achado]:
    """11. Mais de N% do tempo ativo do card esperando uma aprovação sua."""

    def texto(card: Card, partes: Partes, pct: float) -> tuple[str, str]:
        return (
            f"No card #{card.numero}, o agente esperou {minutos_texto(partes.aprovacao)} por "
            f"aprovações suas, {porcento(pct)} do tempo ativo.",
            "Revise as aprovações automáticas: libere as ferramentas de leitura (ler, buscar, "
            "listar) para o agente não parar a cada passo.",
        )

    return _proporcao(
        ctx, "espera_aprovacao", "espera_aprovacao_pct", "aprovacao",
        "Espera por aprovação no card #{numero}", texto,
    )


def regra_ferramenta_lenta(ctx: Contexto) -> list[Achado]:  # pylint: disable=too-many-locals
    """12. Um executável (ou ferramenta) somou mais de N% do tempo ativo de um card."""
    pct_limite = ctx.limiares["ferramenta_lenta_pct"]
    minimo = ctx.limiares["tempo_min_minutos"] * 60
    candidatos = {
        item.card.id: item
        for item in _cards_com_tempo(ctx)
        if item.partes.ativo >= minimo and _recente(ctx, item)
    }
    if not candidatos:
        return []
    nome = func.coalesce(  # pylint: disable=assignment-from-no-return
        UsoTempo.executavel, UsoTempo.ferramenta
    )
    linhas = ctx.sessao.exec(
        select(UsoTempo.card_id, nome, func.sum(UsoTempo.segundos), func.count())
        .where(col(UsoTempo.card_id).in_(list(candidatos)), UsoTempo.parte == FERRAMENTA)
        .group_by(UsoTempo.card_id, nome)
    ).all()
    maiores: dict[int, tuple[float, str, int]] = {}
    for card_id, ferramenta, segundos, vezes in linhas:
        if ferramenta and (card_id not in maiores or segundos > maiores[card_id][0]):
            maiores[card_id] = (float(segundos or 0), ferramenta, vezes)
    achados = []
    for card_id, (segundos, ferramenta, vezes) in maiores.items():
        item = candidatos[card_id]
        pct = 100 * segundos / item.partes.ativo
        if pct <= pct_limite:
            continue
        card = item.card
        achados.append(
            Achado(
                chave=f"ferramenta_lenta:{card.id}",
                tipo="ferramenta_lenta",
                severidade="atencao" if pct > min(95.0, pct_limite * 2) else "info",
                titulo=f"{ferramenta} lento no card #{card.numero}",
                valor=f"{porcento(pct)} do tempo ativo",
                medida=pct,
                explicacao=(
                    f"No card #{card.numero}, {ferramenta} rodou {vezes} vezes e somou "
                    f"{minutos_texto(segundos)}, {porcento(pct)} das "
                    f"{minutos_texto(item.partes.ativo)} de tempo ativo."
                ),
                acao=_acao_ferramenta_lenta(ferramenta),
                link=_link_card(ctx, card),
                projeto_id=card.projeto_id,
                card_id=card.id,
            )
        )
    return achados


def _acao_ferramenta_lenta(ferramenta: str) -> str:
    """Sugestão conforme o que tomou o tempo: espera por subagentes ou pausas, ou um comando."""
    if ferramenta.startswith("agent.") or ferramenta in ("sleep", "clock.sleep"):
        return (
            "O agente ficou esperando subagentes ou pausas: confira se a espera era "
            "necessária e se dá para dividir o trabalho em passos menores."
        )
    return (
        "Rode só os testes do que mudou durante o trabalho e a suíte completa no fim; "
        "confira cache de build e dependências."
    )


def regra_comparacao(ctx: Contexto) -> list[Achado]:  # pylint: disable=too-many-locals
    """13. No mesmo tipo de card, um agente N× mais lento que o outro (medianas)."""
    multiplo = ctx.limiares["comparacao_multiplo"]
    minimo = ctx.limiares["comparacao_min_cards"]
    grupos: dict[tuple[int, str], dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
    recente: dict[tuple[int, str], bool] = defaultdict(bool)
    for item in _cards_com_tempo(ctx):
        card = item.card
        if not _terminado(item):
            continue
        chave = (card.projeto_id, str(card.tipo))
        for agente, partes in item.por_agente.items():
            if agente not in AGENTES or partes.ativo <= 0:
                continue
            grupos[chave][agente].append(partes.ativo)
            recente[chave] |= _recente(ctx, item)
    achados = []
    for (projeto_id, tipo), lados in grupos.items():
        if not recente[(projeto_id, tipo)] or any(len(lados[a]) < minimo for a in AGENTES):
            continue
        medianas = {agente: median(lados[agente]) for agente in AGENTES}
        lento = max(medianas, key=medianas.__getitem__)
        rapido = min(medianas, key=medianas.__getitem__)
        if not medianas[rapido] or medianas[lento] < medianas[rapido] * multiplo:
            continue
        vezes = medianas[lento] / medianas[rapido]
        vezes_texto = f"{vezes:.1f}".replace(".", ",")
        achados.append(
            Achado(
                chave=f"comparacao:{projeto_id}:{tipo}",
                tipo="comparacao",
                severidade="atencao" if vezes >= multiplo * 1.5 else "info",
                titulo=f"{NOME_AGENTE[lento]} mais lento em {tipo}",
                valor=f"{vezes_texto}× a mediana do {NOME_AGENTE[rapido]}",
                medida=vezes,
                explicacao=(
                    f"Nos cards do tipo {tipo}, a mediana de tempo ativo do {NOME_AGENTE[lento]} "
                    f"foi {minutos_texto(medianas[lento])} ({len(lados[lento])} cards), contra "
                    f"{minutos_texto(medianas[rapido])} do {NOME_AGENTE[rapido]} "
                    f"({len(lados[rapido])} cards)."
                ),
                acao=(
                    "Abra o benchmark na aba Estatísticas e veja se a diferença está no modelo, "
                    "nas ferramentas ou na espera."
                ),
                link=ctx.link_estatisticas(projeto_id),
                projeto_id=projeto_id,
                agente=lento,
            )
        )
    return achados
