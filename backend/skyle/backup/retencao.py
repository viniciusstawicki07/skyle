# SPDX-License-Identifier: AGPL-3.0-or-later
"""Retenção dos pacotes: 7 diários, 4 semanais e 6 mensais.

Para cada período (dia, semana ISO e mês, no fuso escolhido), fica o pacote mais novo
daquele período, nos últimos N períodos que têm pacote. Um pacote pode valer por mais de
um período. O mais novo sempre fica, então o único backup válido nunca é apagado.
Pacotes ilegíveis não entram na conta e não são apagados por aqui.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import datetime, tzinfo

from skyle.backup.pacote import InfoPacote

DIARIOS = 7
SEMANAIS = 4
MENSAIS = 6


@dataclass(frozen=True)
class Politica:
    """Quantos períodos de cada tipo guardar."""

    diarios: int = DIARIOS
    semanais: int = SEMANAIS
    mensais: int = MENSAIS


def _dia(quando: datetime) -> tuple:
    return (quando.year, quando.month, quando.day)


def _semana(quando: datetime) -> tuple:
    ano, semana, _ = quando.isocalendar()
    return (ano, semana)


def _mes(quando: datetime) -> tuple:
    return (quando.year, quando.month)


def _mais_novos_por_periodo(
    ordenados: list[InfoPacote], fuso: tzinfo, periodo: Callable[[datetime], tuple], quantos: int
) -> set[str]:
    escolhidos: set[str] = set()
    vistos: set[tuple] = set()
    for pacote in ordenados:
        chave = periodo(pacote.criado_em.astimezone(fuso))
        if chave in vistos:
            continue
        if len(vistos) >= quantos:
            break
        vistos.add(chave)
        escolhidos.add(pacote.nome)
    return escolhidos


def manter(
    pacotes: Iterable[InfoPacote], fuso: tzinfo, politica: Politica = Politica()
) -> set[str]:
    """Nomes dos pacotes que ficam."""
    ordenados = sorted(pacotes, key=lambda pacote: pacote.criado_em, reverse=True)
    if not ordenados:
        return set()
    return (
        {ordenados[0].nome}
        | _mais_novos_por_periodo(ordenados, fuso, _dia, politica.diarios)
        | _mais_novos_por_periodo(ordenados, fuso, _semana, politica.semanais)
        | _mais_novos_por_periodo(ordenados, fuso, _mes, politica.mensais)
    )


def apagar(
    pacotes: Iterable[InfoPacote], fuso: tzinfo, politica: Politica = Politica()
) -> list[str]:
    """Nomes dos pacotes válidos que saem pela retenção, do mais antigo ao mais novo."""
    lista = list(pacotes)
    ficam = manter(lista, fuso, politica)
    saem = [pacote for pacote in lista if pacote.nome not in ficam]
    return [pacote.nome for pacote in sorted(saem, key=lambda pacote: pacote.criado_em)]
