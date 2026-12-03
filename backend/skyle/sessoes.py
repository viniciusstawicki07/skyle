# SPDX-License-Identifier: AGPL-3.0-or-later
"""Resumo por sessão de agente (fase 14), a partir das chamadas ao modelo já coletadas.

Só números: chamadas, duração (do início ao fim e o tempo ativo, sem as pausas), tamanho
do contexto (entrada nova + cache lido + cache criado), saída, compactações detectadas e
os cards ligados. Nenhum texto da conversa.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from sqlmodel import Session, col, delete, select

from skyle.models import UsoFerramenta, UsoMensagem, UsoSessao, agora

AGENTES = ("claude", "codex")
# Compactação: o contexto cai para no máximo esta fração do anterior, que passava do mínimo.
COMPACTACAO_MINIMO = 60_000
COMPACTACAO_FRACAO = 0.5
# Intervalo entre chamadas acima disto é pausa (a sessão foi retomada depois): não conta
# no tempo ativo. Sem isso, uma conversa retomada semanas depois "duraria" semanas.
PAUSA = timedelta(minutes=30)
# Sessões com chamada nestes dias são recalculadas a cada coleta (o resto não muda).
DIAS_RECALCULAR = 3
# Passos de ferramenta dos hooks são guardados por este tempo.
DIAS_RETER_FERRAMENTAS = 90


def contexto(entrada: int | None, cache_lido: int | None, cache_criado: int | None) -> int:
    """Tamanho do contexto da chamada: entrada nova + cache lido + cache criado."""
    return (entrada or 0) + (cache_lido or 0) + (cache_criado or 0)


def eh_compactacao(anterior: int | None, atual: int) -> bool:
    """O contexto caiu de repente: passava do mínimo e ficou com no máximo metade."""
    return (
        anterior is not None
        and anterior >= COMPACTACAO_MINIMO
        and atual <= anterior * COMPACTACAO_FRACAO
    )


@dataclass
class _Acumulador:  # pylint: disable=too-many-instance-attributes
    """Soma as chamadas de uma sessão, em ordem de horário."""

    saida_baixa: int
    agente: str = ""
    chamadas: int = 0
    soma_contexto: int = 0
    contexto_maximo: int = 0
    saida_total: int = 0
    compactacoes: int = 0
    trecho: int = 0
    maior_trecho: int = 0
    sequencia: int = 0
    maior_sequencia: int = 0
    sequencia_em: datetime | None = None
    inicio: datetime | None = None
    fim: datetime | None = None
    ativo: timedelta = timedelta(0)
    anterior: int | None = None
    projetos: Counter = field(default_factory=Counter)
    cards: Counter = field(default_factory=Counter)
    modelos: Counter = field(default_factory=Counter)

    def somar(self, linha) -> None:
        """Acrescenta uma chamada (linha de `uso_mensagem`)."""
        tamanho = contexto(linha.entrada, linha.cache_lido, linha.cache_criado)
        saida = linha.saida or 0
        self.agente = linha.agente
        self.chamadas += 1
        self.soma_contexto += tamanho
        self.contexto_maximo = max(self.contexto_maximo, tamanho)
        self.saida_total += saida
        self.inicio = self.inicio or linha.em
        if self.fim is not None and linha.em - self.fim <= PAUSA:
            self.ativo += linha.em - self.fim
        self.fim = linha.em
        if eh_compactacao(self.anterior, tamanho):
            self.compactacoes += 1
            self.trecho = 0
        self.trecho += 1
        self.maior_trecho = max(self.maior_trecho, self.trecho)
        self.anterior = tamanho
        self.sequencia = self.sequencia + 1 if saida <= self.saida_baixa else 0
        if self.sequencia > self.maior_sequencia:
            self.maior_sequencia = self.sequencia
            self.sequencia_em = linha.em
        self.projetos[linha.projeto_id] += 1
        if linha.card_id is not None:
            self.cards[linha.card_id] += 1
        if linha.modelo:
            self.modelos[linha.modelo] += 1

    def resumo(self, sessao_hash: str) -> dict:
        """Valores da linha de `uso_sessao`."""
        projeto_id = self.projetos.most_common(1)[0][0] if self.projetos else None
        return {
            "sessao_hash": sessao_hash,
            "agente": self.agente,
            "projeto_id": projeto_id,
            "card_id": self.cards.most_common(1)[0][0] if self.cards else None,
            "cards": len(self.cards),
            "modelo": self.modelos.most_common(1)[0][0] if self.modelos else None,
            "inicio_em": self.inicio,
            "fim_em": self.fim,
            "minutos_ativos": round(self.ativo.total_seconds() / 60),
            "chamadas": self.chamadas,
            "contexto_medio": round(self.soma_contexto / self.chamadas) if self.chamadas else 0,
            "contexto_maximo": self.contexto_maximo,
            "saida_total": self.saida_total,
            "compactacoes": self.compactacoes,
            "maior_trecho_sem_compactacao": self.maior_trecho,
            "maior_sequencia_saida_baixa": self.maior_sequencia,
            "sequencia_saida_baixa_em": self.sequencia_em,
            "atualizado_em": agora(),
        }


def _chamadas(sessao: Session, sessoes: Iterable[str] | None):
    consulta = (
        select(
            UsoMensagem.sessao_hash,
            UsoMensagem.agente,
            UsoMensagem.em,
            UsoMensagem.entrada,
            UsoMensagem.cache_lido,
            UsoMensagem.cache_criado,
            UsoMensagem.saida,
            UsoMensagem.modelo,
            UsoMensagem.projeto_id,
            UsoMensagem.card_id,
        )
        .where(col(UsoMensagem.agente).in_(AGENTES), col(UsoMensagem.entrada).is_not(None))
        .order_by(col(UsoMensagem.sessao_hash), col(UsoMensagem.em), col(UsoMensagem.id))
    )
    if sessoes is not None:
        consulta = consulta.where(col(UsoMensagem.sessao_hash).in_(list(sessoes)))
    return sessao.exec(consulta)


def agregar_sessoes(sessao: Session, saida_baixa: int, tudo: bool = False) -> int:
    """Recalcula o resumo das sessões recentes (ou de todas). Devolve quantas gravou.

    Sem nenhum resumo gravado ainda, recalcula todas: é a primeira importação.
    """
    tudo = tudo or sessao.exec(select(UsoSessao.sessao_hash).limit(1)).first() is None
    alvo = None
    if not tudo:
        desde = agora() - timedelta(days=DIAS_RECALCULAR)
        alvo = set(
            sessao.exec(
                select(UsoMensagem.sessao_hash)
                .where(UsoMensagem.em >= desde, col(UsoMensagem.agente).in_(AGENTES))
                .distinct()
            )
        )
        if not alvo:
            return 0
    acumuladores: dict[str, _Acumulador] = {}
    for linha in _chamadas(sessao, alvo):
        acumulador = acumuladores.setdefault(linha.sessao_hash, _Acumulador(saida_baixa))
        acumulador.somar(linha)
    for sessao_hash, acumulador in acumuladores.items():
        sessao.merge(UsoSessao(**acumulador.resumo(sessao_hash)))
    sessao.commit()
    return len(acumuladores)


def limpar_ferramentas_antigas(sessao: Session) -> None:
    """Apaga os passos de ferramenta mais antigos que a retenção."""
    limite = agora() - timedelta(days=DIAS_RETER_FERRAMENTAS)
    sessao.exec(delete(UsoFerramenta).where(col(UsoFerramenta.em) < limite))
    sessao.commit()


def linha_do_tempo(sessao: Session, sessao_hash: str) -> list[dict]:
    """Chamadas da sessão em ordem, com contexto, saída e a compactação marcada."""
    chamadas = []
    anterior = None
    for linha in _chamadas(sessao, [sessao_hash]):
        tamanho = contexto(linha.entrada, linha.cache_lido, linha.cache_criado)
        chamadas.append(
            {
                "em": linha.em,
                "contexto": tamanho,
                "entrada": linha.entrada or 0,
                "cache_lido": linha.cache_lido or 0,
                "cache_criado": linha.cache_criado or 0,
                "saida": linha.saida or 0,
                "modelo": linha.modelo,
                "card_id": linha.card_id,
                "compactacao": eh_compactacao(anterior, tamanho),
            }
        )
        anterior = tamanho
    return chamadas
