# SPDX-License-Identifier: AGPL-3.0-or-later
"""Somas de tokens por tipo e custo equivalente em API (tabela de preços oficial).

O custo é sempre "equivalente em API": em plano de assinatura não é o valor pago.
Cada requisição usa o preço da sua faixa (pelo tamanho da entrada, que conta entrada
nova, cache lido e cache criado). Modelos sem preço, marcados "sem preço público" ou
sem o preço de algum tipo de token usado ficam fora do custo, e os tokens deles são
contados em `tokens_sem_preco`. O raciocínio já está dentro da saída: não é cobrado
de novo.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field

from sqlalchemy import ColumnElement, case, func, literal
from sqlmodel import Session, col, select

from skyle.models import PrecoFaixa, PrecoModelo, UsoMensagem

POR_MILHAO = 1_000_000
TIPOS = ("entrada", "saida", "cache_lido", "cache_criado", "raciocinio")
# Tipos cobrados; o raciocínio vem dentro da saída.
TIPOS_COBRADOS = ("entrada", "saida", "cache_lido", "cache_criado")


@dataclass
class Resumo:  # pylint: disable=too-many-instance-attributes
    """Tokens por tipo de um grupo, com o custo equivalente dos modelos com preço."""

    mensagens: int = 0
    chamadas_sem_tokens: int = 0
    entrada: int = 0
    saida: int = 0
    cache_lido: int = 0
    cache_criado: int = 0
    raciocinio: int = 0
    custo: float | None = None
    tokens_sem_preco: int = 0
    modelos_sem_preco: set[str] = field(default_factory=set)

    @property
    def tokens_cobrados(self) -> int:
        """Entrada nova + saída + cache lido + cache criado (o raciocínio está na saída).

        Serve para ordenar e para proporções; a interface mostra sempre os tipos.
        """
        return self.entrada + self.saida + self.cache_lido + self.cache_criado

    def somar(self, outro: Resumo) -> None:
        """Acumula outro resumo neste."""
        self.mensagens += outro.mensagens
        self.chamadas_sem_tokens += outro.chamadas_sem_tokens
        for tipo in TIPOS:
            setattr(self, tipo, getattr(self, tipo) + getattr(outro, tipo))
        if outro.custo is not None:
            self.custo = (self.custo or 0) + outro.custo
        self.tokens_sem_preco += outro.tokens_sem_preco
        self.modelos_sem_preco |= outro.modelos_sem_preco


@dataclass
class TabelaPrecos:
    """Preços salvos e as faixas de cada modelo (da maior para a menor)."""

    precos: dict[str, PrecoModelo]
    faixas: dict[str, list[PrecoFaixa]]

    @classmethod
    def carregar(cls, sessao: Session) -> TabelaPrecos:
        """Lê a tabela inteira (é pequena)."""
        faixas: dict[str, list[PrecoFaixa]] = {}
        for faixa in sessao.exec(select(PrecoFaixa).order_by(col(PrecoFaixa.acima_de).desc())):
            faixas.setdefault(faixa.modelo, []).append(faixa)
        return cls({p.modelo: p for p in sessao.exec(select(PrecoModelo))}, faixas)

    def expressao_faixa(self) -> ColumnElement[int]:
        """Limite da faixa de cada mensagem (0 = preço base), calculado no SQL."""
        entrada = (
            func.coalesce(UsoMensagem.entrada, 0)
            + func.coalesce(UsoMensagem.cache_lido, 0)
            + func.coalesce(UsoMensagem.cache_criado, 0)
        )
        casos = [
            ((UsoMensagem.modelo == modelo) & (entrada > faixa.acima_de), faixa.acima_de)
            for modelo, faixas in self.faixas.items()
            for faixa in faixas
        ]
        return case(*casos, else_=0) if casos else literal(0)

    def preco_por_milhao(self, modelo: str | None, faixa: int) -> PrecoModelo | PrecoFaixa | None:
        """Preço aplicável; None se o modelo não tem preço público."""
        preco = self.precos.get(modelo or "")
        if preco is None or preco.sem_preco_publico:
            return None
        if faixa:
            return next((f for f in self.faixas.get(preco.modelo, []) if f.acima_de == faixa), None)
        return preco

    def custo(self, modelo: str | None, faixa: int, tokens: dict[str, int]) -> float | None:
        """Custo em dólares; None se faltar o preço de algum tipo de token usado."""
        preco = self.preco_por_milhao(modelo, faixa)
        if preco is None:
            return None
        total = 0.0
        for tipo in TIPOS_COBRADOS:
            quantidade = tokens.get(tipo) or 0
            valor = getattr(preco, tipo)
            if quantidade and valor is None:
                return None
            total += quantidade * (valor or 0) / POR_MILHAO
        return total


def resumir(
    sessao: Session,
    condicoes: Sequence[ColumnElement[bool]],
    por: Sequence[ColumnElement] = (),
    tabela: TabelaPrecos | None = None,
) -> dict[tuple, Resumo]:
    """Soma as mensagens que atendem às `condicoes`, agrupadas pelas colunas `por`.

    A chave do resultado é a tupla dos valores de `por` (vazia sem agrupamento).
    """
    tabela = tabela or TabelaPrecos.carregar(sessao)
    faixa = tabela.expressao_faixa().label("faixa")
    linhas = sessao.exec(
        select(
            *por,
            UsoMensagem.modelo,
            faixa,
            func.count().label("mensagens"),
            func.count(UsoMensagem.entrada).label("com_tokens"),
            *(func.coalesce(func.sum(getattr(UsoMensagem, tipo)), 0).label(tipo) for tipo in TIPOS),
        )
        .where(*condicoes)
        .group_by(*por, UsoMensagem.modelo, faixa)
    ).all()
    return resumir_linhas(linhas, len(por), tabela)


def resumir_linhas(
    linhas: Sequence,
    quantidade_chaves: int,
    tabela: TabelaPrecos,
) -> dict[tuple, Resumo]:
    """Converte linhas agrupadas pelo SQL em resumos com custo equivalente."""
    resultado: dict[tuple, Resumo] = {}
    for linha in linhas:
        chave = tuple(linha[:quantidade_chaves])
        tokens = {tipo: getattr(linha, tipo) for tipo in TIPOS}
        parte = Resumo(
            mensagens=linha.mensagens,
            chamadas_sem_tokens=linha.mensagens - linha.com_tokens,
            **tokens,
        )
        if linha.com_tokens:
            custo = tabela.custo(linha.modelo, linha.faixa, tokens)
            if custo is None:
                parte.tokens_sem_preco = parte.tokens_cobrados
                parte.modelos_sem_preco.add(linha.modelo or "(sem modelo)")
            else:
                parte.custo = custo
        resultado.setdefault(chave, Resumo()).somar(parte)
    return resultado
