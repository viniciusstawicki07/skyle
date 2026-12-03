# SPDX-License-Identifier: AGPL-3.0-or-later
"""Snapshots dos projetos e eventos de atividade derivados da verificação."""

from __future__ import annotations

import json
import threading
from typing import TYPE_CHECKING

from sqlmodel import Session

from skyle.models import Ator, Projeto, SnapshotAtividade
from skyle.servicos import registrar_evento

if TYPE_CHECKING:
    from skyle.verificacao import ResultadoVerificacao

_TRAVA_SNAPSHOT = threading.Lock()


def _estado_anterior(snapshot: SnapshotAtividade | None) -> dict:
    if snapshot is None:
        return {}
    try:
        return json.loads(snapshot.estado)
    except (TypeError, json.JSONDecodeError):
        return {}


def _estado_atual(
    resultado: ResultadoVerificacao,
    anterior: dict,
    observacao: tuple[bool, frozenset[str], frozenset[str] | None, str | None],
) -> dict:
    tags_disponiveis, tags_detectadas, versoes_lidas, head_detectado = observacao
    tags = (
        sorted(tags_detectadas)
        if tags_disponiveis
        else anterior.get("tags", [])
    )
    versoes = sorted(
        versoes_lidas if versoes_lidas is not None else anterior.get("versoes", [])
    )
    disponivel = resultado.disponivel
    return {
        "head": head_detectado
        if tags_disponiveis
        else anterior.get("head"),
        "selo": resultado.selo if disponivel else anterior.get("selo"),
        "tags": tags,
        "tags_observadas": anterior.get("tags_observadas", False) or tags_disponiveis,
        "versoes": versoes,
        "versoes_observadas": anterior.get("versoes_observadas", False)
        or versoes_lidas is not None,
        "motivos": _motivos(resultado) if disponivel else anterior.get("motivos", []),
    }


def _motivos(resultado: ResultadoVerificacao) -> list[str]:
    return [
        verificacao.mensagem
        for verificacao in resultado.verificacoes
        if verificacao.estado in ("aviso", "erro")
    ]


def _registrar_tags_novas(
    sessao: Session, projeto: Projeto, anterior: dict, atual: dict, disponiveis: bool
) -> None:
    tags_novas = (
        sorted(set(atual["tags"]) - set(anterior.get("tags", [])))
        if anterior.get("tags_observadas", False) and disponiveis
        else []
    )
    for tag in tags_novas:
        registrar_evento(
            sessao,
            Ator.SISTEMA,
            "tag_criada",
            f"Tag {tag} criada",
            projeto=projeto,
        )


def _registrar_versoes_novas(
    sessao: Session,
    projeto: Projeto,
    anterior: dict,
    atual: dict,
    versoes_lidas: frozenset[str] | None,
) -> None:
    versoes_novas = (
        sorted(set(atual["versoes"]) - set(anterior.get("versoes", [])))
        if anterior.get("versoes_observadas", False) and versoes_lidas is not None
        else []
    )
    for versao in versoes_novas:
        registrar_evento(
            sessao,
            Ator.SISTEMA,
            "versao_publicada",
            f"Versão {versao} publicada no CHANGELOG",
            projeto=projeto,
        )


def _registrar_transicao_selo(
    sessao: Session, projeto: Projeto, resultado: ResultadoVerificacao, anterior: dict, atual: dict
) -> None:
    selo_anterior = anterior.get("selo")
    selo_atual = atual["selo"]
    if not resultado.disponivel or selo_anterior is None or selo_anterior == selo_atual:
        return
    motivo = "; ".join(atual["motivos"]) or "todas as verificações passaram"
    registrar_evento(
        sessao,
        Ator.SISTEMA,
        "selo_alterado",
        f"Selo do CHANGELOG mudou de {selo_anterior} para {selo_atual}: {motivo[:500]}",
        projeto=projeto,
    )


def registrar_mudancas_observadas(
    sessao: Session, projeto: Projeto, resultado: ResultadoVerificacao
) -> None:
    """Registra tags, versões e alertas novos sem repetir eventos após reinícios.

    O snapshot exclui horários de verificação: só mudanças de conteúdo alteram
    o estado persistido. A primeira leitura cria apenas a linha de base.
    """
    observacao = resultado.snapshot_atividade()
    tags_disponiveis, _, versoes_lidas, _ = observacao
    if not resultado.disponivel and not tags_disponiveis and versoes_lidas is None:
        return

    with _TRAVA_SNAPSHOT:
        anterior = sessao.get(SnapshotAtividade, projeto.id)
        estado_anterior = _estado_anterior(anterior)
        estado = _estado_atual(resultado, estado_anterior, observacao)
        serializado = json.dumps(estado, ensure_ascii=False, sort_keys=True)

        if anterior is None:
            sessao.add(SnapshotAtividade(projeto_id=projeto.id, estado=serializado))
            sessao.commit()
            return

        if anterior.estado == serializado:
            return

        _registrar_tags_novas(sessao, projeto, estado_anterior, estado, tags_disponiveis)
        _registrar_versoes_novas(sessao, projeto, estado_anterior, estado, versoes_lidas)
        _registrar_transicao_selo(sessao, projeto, resultado, estado_anterior, estado)

        anterior.estado = serializado
        sessao.add(anterior)
        sessao.commit()
