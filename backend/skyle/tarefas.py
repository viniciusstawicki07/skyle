# SPDX-License-Identifier: AGPL-3.0-or-later
"""Tarefas de fundo do servidor: varredura do git, coleta de uso e backup agendado.

Ficam num módulo próprio porque a restauração do backup para e retoma as tarefas.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
from datetime import UTC, datetime

from fastapi import FastAPI
from sqlmodel import Session

from skyle import atualizacao
from skyle.backup.pacote import ErroPacote
from skyle.backup.servico import BackupOcupado, motivo_devido
from skyle.commits import varrer_todos
from skyle.config import Ambiente
from skyle.insights import recalcular_no_banco
from skyle.verificador import verificar_todos

logger = logging.getLogger("skyle")


def _varrer_e_verificar(app_: FastAPI, ambiente: Ambiente) -> None:
    """Liga commits a cards e, em seguida, verifica o CHANGELOG dos projetos com pasta."""
    varrer_todos(app_.state.engine, ambiente.raiz)
    verificar_todos(app_.state.engine, ambiente.raiz, app_.state.verificador)


async def _varrer_git_periodicamente(app_: FastAPI, ambiente: Ambiente) -> None:
    """Varredura do git e verificação do CHANGELOG: na partida e a cada `intervalo_git` s."""
    while True:
        try:
            await asyncio.to_thread(_varrer_e_verificar, app_, ambiente)
        except Exception:  # pylint: disable=broad-exception-caught
            logger.warning("Falha na varredura do git", exc_info=True)
        await asyncio.sleep(ambiente.intervalo_git)


async def _coletar_uso_periodicamente(app_: FastAPI, ambiente: Ambiente) -> None:
    """Coleta de tokens e insights: na partida (importa o histórico) e a cada `intervalo_uso` s."""
    while True:
        try:
            await asyncio.to_thread(app_.state.coletor_uso.coletar)
            # Insights de uso: regras no servidor sobre o que acabou de ser coletado.
            await asyncio.to_thread(recalcular_no_banco, app_.state.engine)
        except Exception:  # pylint: disable=broad-exception-caught
            # Sem exc_info: a exceção poderia carregar um trecho de conversa.
            logger.warning("Falha na coleta de tokens")
        await asyncio.sleep(ambiente.intervalo_uso)


async def _backup_periodicamente(app_: FastAPI) -> None:
    """Backup na partida (se o último tiver mais de 24 h) e diário no horário escolhido."""
    inicializacao = True
    while True:
        try:
            with Session(app_.state.engine) as sessao:
                motivo = motivo_devido(sessao, datetime.now(UTC), inicializacao)
            inicializacao = False
            if motivo is not None:
                await asyncio.to_thread(app_.state.backup.fazer, motivo)
        except (BackupOcupado, ErroPacote):
            pass  # o erro já ficou registrado no último backup
        except Exception:  # pylint: disable=broad-exception-caught
            logger.warning("Falha no backup agendado", exc_info=True)
        await asyncio.sleep(60)


async def _verificar_atualizacao_periodicamente(app_: FastAPI) -> None:
    """Uma consulta por dia às releases (o cache decide se é a hora); confere de hora em hora."""
    while True:
        try:
            await asyncio.to_thread(atualizacao.verificar_no_banco, app_.state.engine)
        except Exception:  # pylint: disable=broad-exception-caught
            logger.warning("Falha na verificação de atualização", exc_info=True)
        await asyncio.sleep(3600)


def iniciar_tarefas(app_: FastAPI) -> None:
    """Tarefas de fundo: varredura do git, coleta de uso e backup agendado."""
    ambiente: Ambiente = app_.state.ambiente
    tarefas = []
    if ambiente.intervalo_git > 0:
        tarefas.append(asyncio.create_task(_varrer_git_periodicamente(app_, ambiente)))
    if ambiente.intervalo_uso > 0 and any(ambiente.fontes_de_uso.values()):
        tarefas.append(asyncio.create_task(_coletar_uso_periodicamente(app_, ambiente)))
    if ambiente.backup_automatico:
        tarefas.append(asyncio.create_task(_backup_periodicamente(app_)))
    if ambiente.verificar_atualizacao:
        tarefas.append(asyncio.create_task(_verificar_atualizacao_periodicamente(app_)))
    app_.state.tarefas = tarefas


async def parar_tarefas(app_: FastAPI) -> None:
    """Cancela as tarefas de fundo e espera cada uma terminar."""
    for tarefa in getattr(app_.state, "tarefas", []):
        tarefa.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await tarefa
    app_.state.tarefas = []
