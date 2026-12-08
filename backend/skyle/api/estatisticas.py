# SPDX-License-Identifier: AGPL-3.0-or-later
"""Estatísticas de uso (fase 12): aba Estatísticas do projeto, tokens do card e visão geral.

Tokens sempre separados por tipo (entrada nova, saída, raciocínio, cache lido e cache
criado); nunca um "total" misturado. O raciocínio já está dentro da saída. O custo é o
custo equivalente em API (tabela de preços oficial): em plano de assinatura não é o valor
pago, e modelos sem preço ficam fora dele (`tokens_sem_preco` diz quanto ficou de fora).
O ai-memory 2.6.0 só registra a chamada de consolidação: aparece separado, sem tokens.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from statistics import median

from fastapi import APIRouter, Query
from pydantic import BaseModel, Field
from sqlalchemy import Integer, cast, func, literal
from sqlmodel import Session, col, select

from skyle.api.dependencias import ProjetoDep, SessaoDep, invalido, nao_encontrado
from skyle import componentes as comp
from skyle.custos import Resumo, TabelaPrecos, resumir
from skyle.models import (
    Ator,
    Card,
    Evento,
    Projeto,
    TipoCard,
    UsoMensagem,
    UsoTempo,
    Workspace,
    agora,
)
from skyle.participantes import participantes_por_card
from skyle.tempo import FERRAMENTA, Partes, partes_por

router = APIRouter(tags=["estatísticas"])

AGENTES = ("claude", "codex", "antigravity")
# Claude e Codex sempre aparecem na comparação; os demais, só com cards no período.
AGENTES_FIXOS = ("claude", "codex")
AI_MEMORY = "ai-memory"
# Até 14 dias, a série é por dia; acima disso, por semana (a partir do início do período).
DIAS_SERIE_DIARIA = 14
# Benchmark: com menos cards concluídos que isso por agente, a interface avisa.
MINIMO_BENCHMARK = 5
LIMITE_CARDS_CAROS = 5
MAXIMO_DIAS = 366


class Tokens(BaseModel):
    """Tokens por tipo e custo equivalente em API de um grupo de mensagens."""

    mensagens: int = 0
    entrada: int = 0
    saida: int = 0
    raciocinio: int = 0
    cache_lido: int = 0
    cache_criado: int = 0
    custo: float | None = None
    tokens_sem_preco: int = 0
    modelos_sem_preco: list[str] = []

    @classmethod
    def de(cls, resumo: Resumo | None) -> Tokens:
        """Converte o resumo das somas (vazio quando não houve uso)."""
        if resumo is None:
            return cls()
        return cls(
            mensagens=resumo.mensagens,
            entrada=resumo.entrada,
            saida=resumo.saida,
            raciocinio=resumo.raciocinio,
            cache_lido=resumo.cache_lido,
            cache_criado=resumo.cache_criado,
            custo=resumo.custo,
            tokens_sem_preco=resumo.tokens_sem_preco,
            modelos_sem_preco=sorted(resumo.modelos_sem_preco),
        )


class Periodo(BaseModel):
    """Intervalo [desde, ate) em UTC."""

    desde: datetime
    ate: datetime
    dias: float


class PontoSerie(Tokens):
    """Tokens de um dia ou de uma semana do período."""

    inicio: datetime
    fim: datetime


class CardCaro(BaseModel):
    """Card com mais custo (ou mais tokens, sem preço) no período."""

    id: int
    numero: int
    titulo: str
    tipo: str
    coluna: str
    agentes: list[str]
    tokens: Tokens


class ModeloUso(BaseModel):
    """Uso de um modelo por um agente no período."""

    agente: str
    modelo: str | None
    tokens: Tokens


class UsoAiMemory(BaseModel):
    """Consolidações do ai-memory: só a contagem (a 2.6.0 não registra tokens)."""

    chamadas: int
    chamadas_anterior: int | None
    modelos: list[str]
    tokens_disponiveis: bool = False


class LadoBenchmark(BaseModel):  # pylint: disable=too-many-instance-attributes
    """Medianas por card concluído de um agente; None quando não há cards."""

    agente: str
    n: int
    mediana_entrada: float | None = None
    mediana_saida: float | None = None
    mediana_cache_lido: float | None = None
    mediana_cache_criado: float | None = None
    mediana_custo: float | None = None
    n_custo: int = 0
    mediana_horas: float | None = None
    n_bugs: int = 0
    bug_mediana_entrada: float | None = None
    bug_mediana_saida: float | None = None
    bug_mediana_cache_lido: float | None = None
    bug_mediana_cache_criado: float | None = None
    taxa_reabertura: float | None = None
    mediana_minutos_ativos: float | None = None
    fracao_modelo: float | None = None
    fracao_ferramenta: float | None = None
    fracao_usuario: float | None = None


class TempoPartes(BaseModel):
    """Segundos das quatro partes do tempo, com a espera pelo usuário por motivo."""

    modelo: float = Field(0, description="segundos com o modelo pensando")
    ferramenta: float = Field(0, description="segundos com ferramentas rodando")
    usuario: float = Field(0, description="segundos esperando você (soma dos motivos)")
    pausa: float = Field(0, description="segundos em pausas acima de 30 min")
    aprovacao: float = Field(0, description="espera por uma aprovação sua")
    pergunta: float = Field(0, description="espera pela resposta a uma pergunta do agente")
    resposta: float = Field(0, description="espera pelo próximo pedido, depois do turno")
    ativo: float = Field(0, description="tudo menos as pausas")

    @classmethod
    def de(cls, partes: Partes | None) -> TempoPartes:
        """Converte as somas (vazio quando não houve trecho)."""
        if partes is None:
            return cls()
        return cls(
            modelo=round(partes.modelo, 1),
            ferramenta=round(partes.ferramenta, 1),
            usuario=round(partes.usuario, 1),
            pausa=round(partes.pausa, 1),
            aprovacao=round(partes.aprovacao, 1),
            pergunta=round(partes.pergunta, 1),
            resposta=round(partes.resposta, 1),
            ativo=round(partes.ativo, 1),
        )


class FerramentaTempo(BaseModel):
    """Ferramenta (e executável, para comandos de terminal) e o tempo que somou."""

    ferramenta: str | None
    executavel: str | None
    segundos: float
    vezes: int


class ModeloTempo(BaseModel):
    """Tempo por modelo e esforço de raciocínio de um agente."""

    agente: str
    modelo: str | None
    esforco: str | None
    partes: TempoPartes


class TempoComponente(BaseModel):
    """Tempo num componente (multirepo), pela pasta de trabalho dos trechos."""

    componente_id: int | None
    nome: str
    partes: TempoPartes


class TempoDoCard(BaseModel):
    """Tempo de um card: relógio (iniciado → em testes), ativo e as quatro partes."""

    relogio: float | None
    partes: TempoPartes
    por_agente: dict[str, TempoPartes]
    ferramentas: list[FerramentaTempo]
    por_componente: list[TempoComponente] = []


class TempoAgente(BaseModel):
    """Medianas de tempo dos cards de um agente no período."""

    agente: str
    n: int
    mediana_ativo: float | None
    partes: TempoPartes
    por_minuto: dict[str, float] | None


class TempoProjeto(BaseModel):
    """Tempo das tarefas no período: partes, medianas por card, modelos e ferramentas."""

    partes: TempoPartes
    n_cards: int
    mediana_ativo_card: float | None
    agentes: list[TempoAgente]
    por_minuto: dict[str, float] | None
    modelos: list[ModeloTempo]
    ferramentas: list[FerramentaTempo]
    por_componente: list[TempoComponente] = []


class Benchmark(BaseModel):
    """Claude × Codex (e Antigravity, quando trabalhou) nos cards concluídos no período."""

    minimo: int = MINIMO_BENCHMARK
    lados: list[LadoBenchmark]


class EstatisticasProjeto(BaseModel):  # pylint: disable=too-many-instance-attributes
    """Tudo o que a aba Estatísticas mostra para um período."""

    periodo: Periodo
    anterior: Periodo | None
    resumo: Tokens
    resumo_anterior: Tokens | None
    taxa_cache: float | None
    taxa_cache_anterior: float | None
    granularidade: str
    serie: list[PontoSerie]
    cards_caros: list[CardCaro]
    modelos: list[ModeloUso]
    sem_card: Tokens
    ai_memory: UsoAiMemory
    benchmark: Benchmark
    tempo: TempoProjeto


class UsoDoCard(BaseModel):
    """Tokens de um card (todo o histórico), no total e por agente, e o tempo dele."""

    total: Tokens
    por_agente: dict[str, Tokens]
    tempo: TempoDoCard


class UsoProjetoGeral(BaseModel):
    """Linha da visão geral: um projeto (ou "fora dos projetos", com `slug` None)."""

    slug: str | None
    nome: str
    workspace: str | None
    tokens: Tokens
    ai_memory_chamadas: int


class VisaoGeralUso(BaseModel):
    """Tokens e custo equivalente por projeto no período, com o que está fora deles."""

    periodo: Periodo
    projetos: list[UsoProjetoGeral]
    total: Tokens


class SemanaProjeto(BaseModel):
    """Tokens dos últimos 7 dias de um projeto (chip da ilha na home)."""

    slug: str
    tokens: Tokens


class SemanaWorkspace(BaseModel):
    """Tokens dos últimos 7 dias dos projetos de um workspace (topo da home)."""

    total: Tokens
    projetos: list[SemanaProjeto]


# ---------- Período ----------


def _utc(instante: datetime) -> datetime:
    return instante.astimezone(UTC) if instante.tzinfo else instante.replace(tzinfo=UTC)


def inicio_dos_dados(sessao: Session, projeto_id: int | None = None) -> datetime | None:
    """Primeiro registro (uso, card ou evento), para o período "Desde o início"."""
    uso = select(func.min(UsoMensagem.em))
    cards = select(func.min(Card.criado_em))
    eventos = select(func.min(Evento.em))
    if projeto_id is not None:
        uso = uso.where(UsoMensagem.projeto_id == projeto_id)
        cards = cards.where(Card.projeto_id == projeto_id)
        eventos = eventos.where(Evento.projeto_id == projeto_id)
    instantes = [sessao.exec(consulta).one() for consulta in (uso, cards, eventos)]
    validos = [_utc(instante) for instante in instantes if instante is not None]
    return min(validos) if validos else None


def periodo_todo(sessao: Session, projeto_id: int | None = None) -> Periodo:
    """Do primeiro dia com dados até agora (sem o limite de dias dos outros períodos)."""
    fim = agora()
    primeiro = inicio_dos_dados(sessao, projeto_id)
    if primeiro is None or fim - primeiro < timedelta(days=1):
        inicio = fim - timedelta(days=1)
    else:
        inicio = primeiro.replace(hour=0, minute=0, second=0, microsecond=0)
    duracao = fim - inicio
    return Periodo(desde=inicio, ate=fim, dias=round(duracao.total_seconds() / 86_400, 3))


def ler_periodo(desde: datetime | None, ate: datetime | None, dias: int | None) -> Periodo:
    """Período pedido: `desde`/`ate` (personalizado) ou os últimos `dias` (padrão 7)."""
    if desde is not None or ate is not None:
        if desde is None or ate is None:
            raise invalido("informe desde e ate juntos")
        inicio, fim = _utc(desde), _utc(ate)
    else:
        fim = agora()
        inicio = fim - timedelta(days=dias or 7)
    duracao = fim - inicio
    if duracao <= timedelta(0):
        raise invalido("o fim do período precisa ser depois do início")
    if duracao > timedelta(days=MAXIMO_DIAS):
        raise invalido(f"o período vai até {MAXIMO_DIAS} dias")
    return Periodo(desde=inicio, ate=fim, dias=round(duracao.total_seconds() / 86_400, 3))


def _no_periodo(periodo: Periodo) -> list:
    return [UsoMensagem.em >= periodo.desde, UsoMensagem.em < periodo.ate]


def _taxa_cache(tokens: Tokens) -> float | None:
    """Fração da entrada que veio do cache lido."""
    entrada = tokens.entrada + tokens.cache_lido + tokens.cache_criado
    return tokens.cache_lido / entrada if entrada else None


def periodo_anterior(sessao: Session, periodo: Periodo, condicoes: list) -> Periodo | None:
    """Período anterior de mesmo tamanho; None sem histórico que o cubra por inteiro."""
    duracao = periodo.ate - periodo.desde
    anterior = Periodo(desde=periodo.desde - duracao, ate=periodo.desde, dias=periodo.dias)
    primeiro = sessao.exec(select(func.min(UsoMensagem.em)).where(*condicoes)).one()
    if primeiro is None or _utc(primeiro) > anterior.desde:
        return None
    return anterior


# ---------- Partes da aba ----------


def _serie(
    sessao: Session, condicoes: list, periodo: Periodo, tabela: TabelaPrecos
) -> tuple[str, list[PontoSerie]]:
    diaria = periodo.dias <= DIAS_SERIE_DIARIA
    passo = timedelta(days=1 if diaria else 7)
    inicio_sql = literal(periodo.desde.astimezone(UTC).replace(tzinfo=None).isoformat(" "))
    indice = cast(
        (func.julianday(UsoMensagem.em) - func.julianday(inicio_sql)) / passo.days, Integer
    ).label("indice")
    resumos = resumir(sessao, [*condicoes, *_no_periodo(periodo)], [indice], tabela)
    pontos = []
    inicio = periodo.desde
    numero = 0
    while inicio < periodo.ate:
        fim = min(inicio + passo, periodo.ate)
        tokens = Tokens.de(resumos.get((numero,)))
        pontos.append(PontoSerie(inicio=inicio, fim=fim, **tokens.model_dump()))
        inicio, numero = fim, numero + 1
    return ("dia" if diaria else "semana"), pontos


def _cards_caros(
    sessao: Session, condicoes: list, periodo: Periodo, tabela: TabelaPrecos
) -> list[CardCaro]:
    por_card = resumir(
        sessao,
        [*condicoes, *_no_periodo(periodo), col(UsoMensagem.card_id).is_not(None)],
        [UsoMensagem.card_id, UsoMensagem.agente],
        tabela,
    )
    somas: dict[int, Resumo] = {}
    agentes: dict[int, set[str]] = {}
    for (card_id, agente), resumo in por_card.items():
        somas.setdefault(card_id, Resumo()).somar(resumo)
        agentes.setdefault(card_id, set()).add(agente)
    ordem = sorted(
        somas.items(), key=lambda item: (item[1].custo or 0, item[1].tokens_cobrados), reverse=True
    )[:LIMITE_CARDS_CAROS]
    cards = {
        card.id: card
        for card in sessao.exec(select(Card).where(col(Card.id).in_([i for i, _ in ordem])))
    }
    return [
        CardCaro(
            id=card_id,
            numero=cards[card_id].numero,
            titulo=cards[card_id].titulo,
            tipo=str(cards[card_id].tipo),
            coluna=str(cards[card_id].coluna),
            agentes=sorted(agentes[card_id]),
            tokens=Tokens.de(resumo),
        )
        for card_id, resumo in ordem
        if card_id in cards
    ]


def _mediana(valores: list[float]) -> float | None:
    return float(median(valores)) if valores else None


def _lado_benchmark(
    agente: str,
    cards: list[Card],
    participantes: dict[int, list[Ator]],
    uso: dict[tuple, Resumo],
    tempos: dict[tuple[int, str], Partes],
) -> LadoBenchmark:
    deles = [card for card in cards if agente in participantes.get(card.id, [])]
    resumos = [uso.get((card.id, agente)) or Resumo() for card in deles]
    lado = LadoBenchmark(agente=agente, n=len(deles))
    if not deles:
        return lado
    for tipo in ("entrada", "saida", "cache_lido", "cache_criado"):
        setattr(lado, f"mediana_{tipo}", _mediana([getattr(r, tipo) for r in resumos]))
        bugs = [r for card, r in zip(deles, resumos, strict=True) if card.tipo == TipoCard.BUG]
        setattr(lado, f"bug_mediana_{tipo}", _mediana([getattr(r, tipo) for r in bugs]))
    lado.n_bugs = sum(1 for card in deles if card.tipo == TipoCard.BUG)
    com_preco = [r.custo for r in resumos if r.custo is not None and not r.tokens_sem_preco]
    lado.mediana_custo = _mediana(com_preco)
    lado.n_custo = len(com_preco)
    horas = [
        ((card.em_testes_em or card.concluido_em) - card.iniciado_em).total_seconds() / 3600
        for card in deles
        if len(participantes.get(card.id, [])) == 1
        and card.iniciado_em
        and (card.em_testes_em or card.concluido_em)
    ]
    lado.mediana_horas = _mediana([h for h in horas if h >= 0])
    lado.taxa_reabertura = sum(1 for card in deles if card.reaberto_vezes) / len(deles)
    com_tempo = [
        tempos[(card.id, agente)]
        for card in deles
        if (card.id, agente) in tempos and tempos[(card.id, agente)].ativo
    ]
    if com_tempo:
        lado.mediana_minutos_ativos = _mediana([partes.ativo / 60 for partes in com_tempo])
        soma = Partes()
        for partes in com_tempo:
            soma.juntar(partes)
        lado.fracao_modelo = soma.modelo / soma.ativo
        lado.fracao_ferramenta = soma.ferramenta / soma.ativo
        lado.fracao_usuario = soma.usuario / soma.ativo
    return lado


def _benchmark(
    sessao: Session, projeto: Projeto, periodo: Periodo, tabela: TabelaPrecos
) -> Benchmark:
    """Cards concluídos no período; cada card conta para todos que trabalharam nele."""
    cards = list(
        sessao.exec(
            select(Card).where(
                Card.projeto_id == projeto.id,
                col(Card.concluido_em).is_not(None),
                Card.concluido_em >= periodo.desde,
                Card.concluido_em < periodo.ate,
            )
        )
    )
    participantes = participantes_por_card(sessao, cards)
    uso = (
        resumir(
            sessao,
            [col(UsoMensagem.card_id).in_([card.id for card in cards])],
            [UsoMensagem.card_id, UsoMensagem.agente],
            tabela,
        )
        if cards
        else {}
    )
    tempos = tempo_por_card_agente(sessao, cards)
    lados = [_lado_benchmark(agente, cards, participantes, uso, tempos) for agente in AGENTES]
    return Benchmark(lados=[lado for lado in lados if lado.agente in AGENTES_FIXOS or lado.n])


def _ai_memory(
    sessao: Session, projeto_id: int, periodo: Periodo, anterior: Periodo | None
) -> UsoAiMemory:
    def contar(intervalo: Periodo) -> int:
        return sessao.exec(
            select(func.count()).where(
                UsoMensagem.projeto_id == projeto_id,
                UsoMensagem.agente == AI_MEMORY,
                *_no_periodo(intervalo),
            )
        ).one()

    modelos = sessao.exec(
        select(UsoMensagem.modelo)
        .where(
            UsoMensagem.projeto_id == projeto_id,
            UsoMensagem.agente == AI_MEMORY,
            *_no_periodo(periodo),
        )
        .distinct()
    ).all()
    return UsoAiMemory(
        chamadas=contar(periodo),
        chamadas_anterior=contar(anterior) if anterior else None,
        modelos=sorted(modelo for modelo in modelos if modelo),
    )


# ---------- Tempo das tarefas (fase 15) ----------

LIMITE_FERRAMENTAS = 8
TIPOS_POR_MINUTO = ("entrada", "saida", "cache_lido", "cache_criado")


def ferramentas_mais_lentas(
    sessao: Session, condicoes: list, limite: int = LIMITE_FERRAMENTAS
) -> list[FerramentaTempo]:
    """Ferramentas (e executáveis) que mais somaram tempo, da maior para a menor."""
    soma = func.sum(UsoTempo.segundos)  # pylint: disable=not-callable,assignment-from-no-return
    linhas = sessao.exec(
        select(UsoTempo.ferramenta, UsoTempo.executavel, soma, func.count())
        .where(*condicoes, UsoTempo.parte == FERRAMENTA)
        .group_by(UsoTempo.ferramenta, UsoTempo.executavel)
        .order_by(soma.desc())
        .limit(limite)
    )
    return [
        FerramentaTempo(ferramenta=nome, executavel=exe, segundos=round(total or 0, 1), vezes=vezes)
        for nome, exe, total, vezes in linhas
    ]


def tempo_por_componente(
    sessao: Session, projeto_id: int, condicoes: list
) -> list[TempoComponente]:
    """Partes do tempo por componente; vazio num projeto de um componente só."""
    componentes = {item.id: item.nome for item in comp.listar(sessao, projeto_id)}
    if len(componentes) < 2:
        return []
    somas = partes_por(sessao, condicoes, [UsoTempo.componente_id])
    return [
        TempoComponente(
            componente_id=componente_id,
            nome=componentes.get(componente_id, "sem componente"),
            partes=TempoPartes.de(partes),
        )
        for (componente_id,), partes in sorted(somas.items(), key=lambda item: -item[1].ativo)
        if partes.ativo > 0
    ]


def relogio(card: Card) -> float | None:
    """Tempo de relógio do card: de iniciado a em testes (ou até agora, se ainda aberto)."""
    if card.iniciado_em is None:
        return None
    fim = card.em_testes_em or card.concluido_em or agora()
    return max(0.0, round((fim - card.iniciado_em).total_seconds(), 1))


def tempo_do_card(sessao: Session, card: Card) -> TempoDoCard:
    """Relógio, partes no total e por agente e as ferramentas que mais tomaram tempo."""
    por_agente = partes_por(sessao, [UsoTempo.card_id == card.id], [UsoTempo.agente])
    total = Partes()
    for partes in por_agente.values():
        total.juntar(partes)
    return TempoDoCard(
        relogio=relogio(card),
        partes=TempoPartes.de(total),
        por_agente={agente: TempoPartes.de(p) for (agente,), p in sorted(por_agente.items())},
        ferramentas=ferramentas_mais_lentas(sessao, [UsoTempo.card_id == card.id], 5),
        por_componente=tempo_por_componente(
            sessao, card.projeto_id, [UsoTempo.card_id == card.id]
        ),
    )


def por_minuto(resumo: Resumo | None, segundos_ativos: float) -> dict[str, float] | None:
    """Tokens de cada tipo por minuto ativo (nunca um total misturado)."""
    if resumo is None or segundos_ativos < 60:
        return None
    minutos = segundos_ativos / 60
    return {tipo: round(getattr(resumo, tipo) / minutos, 1) for tipo in TIPOS_POR_MINUTO}


def tempo_por_card(sessao: Session, cards: list[Card]) -> dict[int, Partes]:
    """Partes do tempo de cada card (todo o histórico do card)."""
    if not cards:
        return {}
    somas = partes_por(
        sessao, [col(UsoTempo.card_id).in_([card.id for card in cards])], [UsoTempo.card_id]
    )
    return {card_id: partes for (card_id,), partes in somas.items()}


def tempo_por_card_agente(
    sessao: Session, cards: list[Card]
) -> dict[tuple[int, str], Partes]:
    """Partes de tempo por card e agente, sem repartir o total do card."""
    if not cards:
        return {}
    somas = partes_por(
        sessao,
        [col(UsoTempo.card_id).in_([card.id for card in cards])],
        [UsoTempo.card_id, UsoTempo.agente],
    )
    return {(card_id, agente): partes for (card_id, agente), partes in somas.items()}


def cards_ate_testes(sessao: Session, projeto_id: int, periodo: Periodo) -> list[Card]:
    """Cards que chegaram a Em testes no período."""
    return list(
        sessao.exec(
            select(Card).where(
                Card.projeto_id == projeto_id,
                col(Card.em_testes_em).is_not(None),
                Card.em_testes_em >= periodo.desde,
                Card.em_testes_em < periodo.ate,
            )
        )
    )


def _tempo_agente(
    agente: str,
    cards: list[Card],
    participantes: dict[int, list[Ator]],
    tempos: dict[tuple[int, str], Partes],
    uso: dict[tuple, Resumo],
) -> TempoAgente:
    deles = [
        card
        for card in cards
        if agente in participantes.get(card.id, [])
        and (card.id, agente) in tempos
        and tempos[(card.id, agente)].ativo > 0
    ]
    partes, tokens = Partes(), Resumo()
    for card in deles:
        partes.juntar(tempos[(card.id, agente)])
        tokens.somar(uso.get((card.id, agente)) or Resumo())
    return TempoAgente(
        agente=agente,
        n=len(deles),
        mediana_ativo=_mediana([tempos[(card.id, agente)].ativo for card in deles]),
        partes=TempoPartes.de(partes),
        por_minuto=por_minuto(tokens, partes.ativo) if deles else None,
    )


def _tempo_projeto(
    sessao: Session, projeto: Projeto, periodo: Periodo, tabela: TabelaPrecos
) -> TempoProjeto:
    """Tempo das tarefas na aba Estatísticas: partes do período e medianas por card."""
    condicoes = [
        UsoTempo.projeto_id == projeto.id,
        UsoTempo.inicio_em >= periodo.desde,
        UsoTempo.inicio_em < periodo.ate,
    ]
    total = partes_por(sessao, condicoes, []).get((), Partes())
    cards = cards_ate_testes(sessao, projeto.id, periodo)
    tempos = tempo_por_card(sessao, cards)
    tempos_agente = tempo_por_card_agente(sessao, cards)
    participantes = participantes_por_card(sessao, cards)
    com_tempo = [card for card in cards if card.id in tempos and tempos[card.id].ativo > 0]
    uso = (
        resumir(
            sessao,
            [col(UsoMensagem.card_id).in_([card.id for card in com_tempo])],
            [UsoMensagem.card_id, UsoMensagem.agente],
            tabela,
        )
        if com_tempo
        else {}
    )
    tokens_periodo = resumir(
        sessao,
        [
            UsoMensagem.projeto_id == projeto.id,
            col(UsoMensagem.agente).in_(AGENTES),
            *_no_periodo(periodo),
        ],
        (),
        tabela,
    ).get(())
    modelos = partes_por(sessao, condicoes, [UsoTempo.agente, UsoTempo.modelo, UsoTempo.esforco])
    return TempoProjeto(
        partes=TempoPartes.de(total),
        n_cards=len(com_tempo),
        mediana_ativo_card=_mediana([tempos[card.id].ativo for card in com_tempo]),
        agentes=[
            _tempo_agente(agente, com_tempo, participantes, tempos_agente, uso)
            for agente in AGENTES
        ],
        por_minuto=por_minuto(tokens_periodo, total.ativo),
        modelos=sorted(
            (
                ModeloTempo(agente=agente, modelo=modelo, esforco=esforco, partes=TempoPartes.de(p))
                for (agente, modelo, esforco), p in modelos.items()
                if p.ativo > 0
            ),
            key=lambda item: item.partes.ativo,
            reverse=True,
        ),
        ferramentas=ferramentas_mais_lentas(sessao, condicoes),
        por_componente=tempo_por_componente(sessao, projeto.id, condicoes),
    )


QUERY_DESDE = Query(default=None, description="início do período personalizado (ISO 8601)")
QUERY_ATE = Query(default=None, description="fim do período personalizado (exclusivo)")
QUERY_DIAS = Query(default=None, ge=1, le=MAXIMO_DIAS, description="últimos N dias (padrão 7)")
QUERY_TODO = Query(default=False, description="desde o início: do primeiro registro até agora")


@router.get("/projetos/{slug}/estatisticas", response_model=EstatisticasProjeto)
def estatisticas_do_projeto(  # pylint: disable=too-many-arguments,too-many-positional-arguments,too-many-locals
    projeto: ProjetoDep,
    sessao: SessaoDep,
    desde: datetime | None = QUERY_DESDE,
    ate: datetime | None = QUERY_ATE,
    dias: int | None = QUERY_DIAS,
    todo: bool = QUERY_TODO,
):
    """Aba Estatísticas: tokens por tipo, custo, série, cards caros, modelos e benchmark."""
    periodo = periodo_todo(sessao, projeto.id) if todo else ler_periodo(desde, ate, dias)
    tabela = TabelaPrecos.carregar(sessao)
    dos_agentes = [UsoMensagem.projeto_id == projeto.id, col(UsoMensagem.agente).in_(AGENTES)]
    anterior = periodo_anterior(sessao, periodo, dos_agentes)
    resumo = Tokens.de(resumir(sessao, [*dos_agentes, *_no_periodo(periodo)], (), tabela).get(()))
    resumo_anterior = (
        Tokens.de(resumir(sessao, [*dos_agentes, *_no_periodo(anterior)], (), tabela).get(()))
        if anterior
        else None
    )
    granularidade, serie = _serie(sessao, dos_agentes, periodo, tabela)
    modelos = resumir(
        sessao,
        [*dos_agentes, *_no_periodo(periodo)],
        [UsoMensagem.agente, UsoMensagem.modelo],
        tabela,
    )
    sem_card = resumir(
        sessao,
        [*dos_agentes, *_no_periodo(periodo), col(UsoMensagem.card_id).is_(None)],
        (),
        tabela,
    ).get(())
    return EstatisticasProjeto(
        periodo=periodo,
        anterior=anterior,
        resumo=resumo,
        resumo_anterior=resumo_anterior,
        taxa_cache=_taxa_cache(resumo),
        taxa_cache_anterior=_taxa_cache(resumo_anterior) if resumo_anterior else None,
        granularidade=granularidade,
        serie=serie,
        cards_caros=_cards_caros(sessao, dos_agentes, periodo, tabela),
        modelos=sorted(
            (
                ModeloUso(agente=agente, modelo=modelo, tokens=Tokens.de(r))
                for (agente, modelo), r in modelos.items()
            ),
            key=lambda item: item.tokens.custo or 0,
            reverse=True,
        ),
        sem_card=Tokens.de(sem_card),
        ai_memory=_ai_memory(sessao, projeto.id, periodo, anterior),
        benchmark=_benchmark(sessao, projeto, periodo, tabela),
        tempo=_tempo_projeto(sessao, projeto, periodo, tabela),
    )


@router.get("/cards/{card_id}/uso", response_model=UsoDoCard)
def uso_do_card(card_id: int, sessao: SessaoDep):
    """Tokens do card por tipo e por agente, com o custo equivalente (todo o histórico)."""
    card = sessao.get(Card, card_id)
    if card is None:
        raise nao_encontrado(f"card {card_id} não existe")
    por_agente = resumir(sessao, [UsoMensagem.card_id == card_id], [UsoMensagem.agente])
    total = Resumo()
    for resumo in por_agente.values():
        total.somar(resumo)
    return UsoDoCard(
        total=Tokens.de(total),
        por_agente={agente: Tokens.de(resumo) for (agente,), resumo in sorted(por_agente.items())},
        tempo=tempo_do_card(sessao, card),
    )


@router.get("/uso/projetos", response_model=VisaoGeralUso)
def uso_por_projeto(  # pylint: disable=too-many-locals
    sessao: SessaoDep,
    desde: datetime | None = QUERY_DESDE,
    ate: datetime | None = QUERY_ATE,
    dias: int | None = QUERY_DIAS,
    todo: bool = QUERY_TODO,
):
    """Visão geral: tokens e custo de cada projeto no período, e o que ficou fora deles."""
    periodo = periodo_todo(sessao) if todo else ler_periodo(desde, ate, dias)
    tabela = TabelaPrecos.carregar(sessao)
    resumos = resumir(
        sessao,
        [col(UsoMensagem.agente).in_(AGENTES), *_no_periodo(periodo)],
        [UsoMensagem.projeto_id],
        tabela,
    )
    chamadas = dict(
        sessao.exec(
            select(UsoMensagem.projeto_id, func.count())
            .where(UsoMensagem.agente == AI_MEMORY, *_no_periodo(periodo))
            .group_by(UsoMensagem.projeto_id)
        ).all()
    )
    workspaces = {w.id: w.nome for w in sessao.exec(select(Workspace))}
    projetos = {p.id: p for p in sessao.exec(select(Projeto))}
    linhas = []
    total = Resumo()
    for projeto_id in set(projetos) | {chave[0] for chave in resumos} | set(chamadas):
        resumo = resumos.get((projeto_id,))
        if resumo is None and not chamadas.get(projeto_id):
            continue
        if resumo:
            total.somar(resumo)
        projeto = projetos.get(projeto_id)
        linhas.append(
            UsoProjetoGeral(
                slug=projeto.slug if projeto else None,
                nome=projeto.nome if projeto else "fora dos projetos",
                workspace=workspaces.get(projeto.workspace_id) if projeto else None,
                tokens=Tokens.de(resumo),
                ai_memory_chamadas=chamadas.get(projeto_id, 0),
            )
        )
    linhas.sort(key=lambda linha: (linha.tokens.custo or 0, _cobrados(linha.tokens)), reverse=True)
    return VisaoGeralUso(periodo=periodo, projetos=linhas, total=Tokens.de(total))


def _cobrados(tokens: Tokens) -> int:
    return tokens.entrada + tokens.saida + tokens.cache_lido + tokens.cache_criado


@router.get("/workspaces/{workspace_id}/uso-semana", response_model=SemanaWorkspace)
def uso_da_semana(workspace_id: int, sessao: SessaoDep):
    """Tokens dos últimos 7 dias por projeto do workspace e o total dele (home)."""
    if sessao.get(Workspace, workspace_id) is None:
        raise nao_encontrado(f"workspace {workspace_id} não existe")
    do_workspace = select(Projeto).where(Projeto.workspace_id == workspace_id)
    projetos = {projeto.id: projeto.slug for projeto in sessao.exec(do_workspace)}
    periodo = ler_periodo(None, None, 7)
    resumos = (
        resumir(
            sessao,
            [
                col(UsoMensagem.projeto_id).in_(list(projetos)),
                col(UsoMensagem.agente).in_(AGENTES),
                *_no_periodo(periodo),
            ],
            [UsoMensagem.projeto_id],
        )
        if projetos
        else {}
    )
    total = Resumo()
    for resumo in resumos.values():
        total.somar(resumo)
    return SemanaWorkspace(
        total=Tokens.de(total),
        projetos=[
            SemanaProjeto(slug=projetos[projeto_id], tokens=Tokens.de(resumo))
            for (projeto_id,), resumo in sorted(resumos.items())
        ],
    )
