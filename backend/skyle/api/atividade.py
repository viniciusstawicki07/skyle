# SPDX-License-Identifier: AGPL-3.0-or-later
"""Linha do tempo global e incremental de atividade."""

from __future__ import annotations

import base64
import json
import re
import unicodedata
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Annotated
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, StrictInt, ValidationError, model_validator
from sqlalchemy import func, or_
from sqlmodel import Session, col, select

from skyle import referencias
from skyle.api.dependencias import SessaoDep
from skyle.api.esquemas import EventoLeitura
from skyle.models import Ator, Card, Config, Evento, Projeto, Workspace, agora
from skyle.erros import LIMITE_TEXTO

router = APIRouter(tags=["atividade"])
_CURSOR_RE = re.compile(r"^[A-Za-z0-9_-]{1,2048}$")
_TIPO_RE = re.compile(r"^[a-z][a-z0-9_]{0,39}$")


class EventoAtividade(EventoLeitura):
    """Evento pronto para o feed, com destino e metadados opcionais do card."""

    projeto_slug: str | None
    projeto_nome: str | None
    url: str | None
    card_numero: int | None = None
    card_titulo: str | None = None
    card_tipo: str | None = None
    comando_commit: str | None = None


class AtividadeLeitura(BaseModel):
    """Página do histórico ou lote incremental."""

    eventos: list[EventoAtividade]
    proximo_cursor: str | None
    # Com `selos=false`, na primeira página: mudanças de selo ocultas nos últimos 7 dias.
    selos_ocultos_semana: int | None = None


@dataclass
class FiltrosAtividade:  # pylint: disable=too-many-instance-attributes
    """Filtros de consulta recebidos pela API, todos expostos como query params."""

    workspace_id: int | None = Query(default=None, ge=1)
    projeto: str | None = Query(default=None, max_length=64)
    ator: str | None = Query(default=None, max_length=64)
    tipo: str | None = Query(default=None, max_length=40)
    dias: int | None = Query(default=None)
    desde: datetime | None = Query(default=None)
    ate: datetime | None = Query(default=None)
    cursor: str | None = Query(default=None, max_length=2048)
    limite: int = Query(default=30, ge=1, le=100)
    apos_id: int | None = Query(default=None, ge=0)
    semente_cursor: bool = Query(default=False)
    # Fase 23: false oculta as mudanças do selo do CHANGELOG, menos as que vão para vermelho.
    selos: bool = Query(default=True)


class CursorAtividade(BaseModel):
    """Cursor assinado estruturalmente pelo próprio payload e pelos filtros da página."""

    model_config = ConfigDict(extra="forbid", str_max_length=LIMITE_TEXTO)

    em: datetime
    id: StrictInt
    desde: datetime | None
    ate: datetime | None
    dias: StrictInt | None
    workspace_id: StrictInt | None
    projeto: str | None
    ator: str | None
    tipo: str | None
    selos: bool = True

    @model_validator(mode="after")
    def validar_limites(self) -> CursorAtividade:
        """Rejeita cursors com datas ingênuas, ids inválidos ou filtros fora do contrato."""
        datas = (self.em, self.desde, self.ate)
        if any(
            data is not None and (data.tzinfo is None or data.utcoffset() is None)
            for data in datas
        ):
            raise ValueError("datas devem incluir fuso horário")
        if self.id < 1 or (self.dias is not None and self.dias not in (7, 14, 30)):
            raise ValueError("id ou período inválido")
        if self.workspace_id is not None and self.workspace_id < 1:
            raise ValueError("workspace inválido")
        if self.desde and self.ate and self.desde > self.ate:
            raise ValueError("período invertido")
        return self


def _codificar_cursor(em: datetime, evento_id: int, janela: dict) -> str:
    payload = json.dumps(
        {"em": em.isoformat(), "id": evento_id, **janela},
        separators=(",", ":"),
        sort_keys=True,
    )
    return base64.urlsafe_b64encode(payload.encode("utf-8")).decode("ascii").rstrip("=")


def _decodificar_cursor(cursor: str) -> CursorAtividade:
    if not _CURSOR_RE.fullmatch(cursor):
        raise HTTPException(status_code=422, detail="cursor inválido")
    try:
        payload = json.loads(base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4)))
        return CursorAtividade.model_validate(payload)
    except (TypeError, ValueError, ValidationError):
        raise HTTPException(status_code=422, detail="cursor inválido") from None


def _url_evento_global(tipo: str) -> str | None:
    if tipo == "token_trocado":
        return "/configuracoes/token"
    if tipo == "backup_antigo_removido":
        return "/configuracoes/backup"
    if tipo.startswith("workspace_"):
        return "/configuracoes/workspaces"
    return None


def _url_evento_projeto(tipo: str, base: str, card: Card | None) -> str:
    if tipo in {"commit_ligado", "tag_criada"}:
        return f"{base}/commits"
    if tipo in {"versao_publicada", "changelog_alerta", "selo_alterado"}:
        return f"{base}/changelog"
    if card is not None:
        aba = "bugs" if card.tipo == "bug" or tipo.startswith("bug_") else "kanban"
        return f"{base}/{aba}?card_id={card.id}"
    if tipo.startswith("bug_"):
        return f"{base}/bugs"
    if tipo.startswith(("card_", "skyle_")):
        return f"{base}/kanban"
    return base


def _url_evento(evento: Evento, projeto: Projeto | None, card: Card | None) -> str | None:
    if projeto is None:
        return _url_evento_global(evento.tipo)
    base = f"/projetos/{quote(projeto.slug, safe='')}"
    return _url_evento_projeto(evento.tipo, base, card)


def _montar_evento(evento: Evento, projeto: Projeto | None, card: Card | None) -> EventoAtividade:
    comando_commit = None
    tipo_card = getattr(card.tipo, "value", card.tipo) if card is not None else None
    if evento.tipo == "skyle_done" and projeto is not None and card is not None:
        titulo = "".join(
            caractere
            for caractere in card.titulo
            if unicodedata.category(caractere)[0] in {"L", "M", "N"}
            or caractere in " -"
        )
        titulo = " ".join(titulo.split()) or "card"
        tipo_commit = {"bug": "fix", "feature": "feat", "tarefa": "chore"}.get(
            tipo_card, "chore"
        )
        citacao = referencias.referencia(projeto.prefixo_cards, card.numero)
        comando_commit = f'git commit -m "{tipo_commit}: {projeto.slug} {citacao} {titulo}"'
    return EventoAtividade(
        id=evento.id,
        projeto_id=evento.projeto_id,
        card_id=evento.card_id,
        ator=evento.ator,
        tipo=evento.tipo,
        texto=evento.texto,
        em=evento.em,
        projeto_slug=projeto.slug if projeto else None,
        projeto_nome=projeto.nome if projeto else None,
        url=_url_evento(evento, projeto, card),
        card_numero=card.numero if card else None,
        card_titulo=card.titulo if card else None,
        card_tipo=tipo_card,
        comando_commit=comando_commit,
    )


def _validar_filtros(filtros: FiltrosAtividade, sessao: Session) -> None:
    if (filtros.ator is not None and filtros.ator not in {item.value for item in Ator}
            and sessao.get(Config, f"agente.{filtros.ator}") is None):
        raise HTTPException(status_code=422, detail="ator inválido")
    if filtros.tipo is not None and not _TIPO_RE.fullmatch(filtros.tipo):
        raise HTTPException(status_code=422, detail="tipo inválido")
    if filtros.projeto is not None and not re.fullmatch(
        r"[a-z0-9]+(?:-[a-z0-9]+)*", filtros.projeto
    ):
        raise HTTPException(status_code=422, detail="projeto inválido")
    if filtros.dias is not None and filtros.dias not in (7, 14, 30):
        raise HTTPException(status_code=422, detail="dias deve ser 7, 14 ou 30")
    _validar_periodo(filtros)


def _validar_periodo(filtros: FiltrosAtividade) -> None:
    datas = (filtros.desde, filtros.ate)
    if any(
        data is not None and (data.tzinfo is None or data.utcoffset() is None)
        for data in datas
    ):
        raise HTTPException(status_code=422, detail="desde e ate devem incluir fuso horário")
    if filtros.desde and filtros.ate and filtros.desde > filtros.ate:
        raise HTTPException(status_code=422, detail="desde deve ser anterior ou igual a ate")
    if filtros.dias is not None and any(data is not None for data in datas):
        raise HTTPException(status_code=422, detail="use dias ou desde/ate")
    if filtros.apos_id is not None and (
        filtros.cursor is not None or filtros.dias is not None or any(datas)
    ):
        raise HTTPException(status_code=422, detail="apos_id não aceita cursor ou período")


def _projeto_filtrado(sessao: SessaoDep, filtros: FiltrosAtividade) -> Projeto | None:
    if filtros.projeto is not None:
        projeto = sessao.exec(select(Projeto).where(Projeto.slug == filtros.projeto)).first()
        if projeto is None:
            raise HTTPException(status_code=404, detail=f"projeto {filtros.projeto} não existe")
        if filtros.workspace_id is not None and projeto.workspace_id != filtros.workspace_id:
            raise HTTPException(status_code=422, detail="projeto não pertence ao workspace")
        return projeto
    if filtros.workspace_id is not None and sessao.get(Workspace, filtros.workspace_id) is None:
        raise HTTPException(status_code=404, detail=f"workspace {filtros.workspace_id} não existe")
    return None


def _semente_cursor(sessao: SessaoDep, filtros: FiltrosAtividade) -> AtividadeLeitura:
    valores = (
        filtros.apos_id,
        filtros.cursor,
        filtros.desde,
        filtros.ate,
        filtros.projeto,
        filtros.ator,
        filtros.tipo,
        filtros.workspace_id,
        filtros.dias,
    )
    if any(valor is not None for valor in valores):
        raise HTTPException(status_code=422, detail="semente de cursor não aceita filtros")
    ultimo_id = sessao.exec(select(func.coalesce(func.max(Evento.id), 0))).one()
    return AtividadeLeitura(eventos=[], proximo_cursor=str(ultimo_id))


def _consulta_filtrada(filtros: FiltrosAtividade, projeto: Projeto | None):
    consulta = (
        select(Evento, Projeto, Card)
        .outerjoin(Projeto, col(Projeto.id) == col(Evento.projeto_id))
        .outerjoin(Card, col(Card.id) == col(Evento.card_id))
    )
    if projeto is not None:
        consulta = consulta.where(Evento.projeto_id == projeto.id)
    elif filtros.workspace_id is not None:
        ids_projetos = select(Projeto.id).where(Projeto.workspace_id == filtros.workspace_id)
        consulta = consulta.where(
            or_(col(Evento.projeto_id).in_(ids_projetos), col(Evento.projeto_id).is_(None))
        )
    if filtros.ator is not None:
        consulta = consulta.where(Evento.ator == Ator(filtros.ator))
    if filtros.tipo is not None:
        consulta = consulta.where(Evento.tipo == filtros.tipo)
    if not filtros.selos:
        consulta = consulta.where(~_selo_oculto())
    return consulta


def _selo_oculto():
    """Mudança de selo que some com `selos=false`: toda, menos a que vai para vermelho."""
    return (col(Evento.tipo) == "selo_alterado") & ~col(Evento.texto).contains(
        "para vermelho"
    )


def _contar_selos_ocultos(sessao: SessaoDep, filtros: FiltrosAtividade, projeto) -> int:
    consulta = select(func.count()).select_from(Evento).where(
        _selo_oculto(), col(Evento.em) >= agora() - timedelta(days=7)
    )
    if projeto is not None:
        consulta = consulta.where(Evento.projeto_id == projeto.id)
    elif filtros.workspace_id is not None:
        ids_projetos = select(Projeto.id).where(Projeto.workspace_id == filtros.workspace_id)
        consulta = consulta.where(col(Evento.projeto_id).in_(ids_projetos))
    if filtros.ator is not None:
        consulta = consulta.where(Evento.ator == Ator(filtros.ator))
    return sessao.exec(consulta).one()


def _listar_incremental(
    sessao: SessaoDep, consulta, filtros: FiltrosAtividade
) -> AtividadeLeitura:
    consulta = consulta.where(col(Evento.id) > filtros.apos_id).order_by(col(Evento.id))
    linhas = sessao.exec(consulta.limit(filtros.limite)).all()
    eventos = [_montar_evento(evento, projeto, card) for evento, projeto, card in linhas]
    proximo = str(eventos[-1].id) if eventos else str(filtros.apos_id)
    return AtividadeLeitura(eventos=eventos, proximo_cursor=proximo)


def _filtros_do_cursor(filtros: FiltrosAtividade) -> dict:
    return {
        "dias": filtros.dias,
        "workspace_id": filtros.workspace_id,
        "projeto": filtros.projeto,
        "ator": filtros.ator,
        "tipo": filtros.tipo,
        "selos": filtros.selos,
    }


def _validar_cursor_filtros(cursor: CursorAtividade, filtros: FiltrosAtividade) -> None:
    if any(getattr(cursor, chave) != valor for chave, valor in _filtros_do_cursor(filtros).items()):
        raise HTTPException(status_code=422, detail="cursor não corresponde aos filtros")
    if filtros.desde is not None and filtros.desde != cursor.desde:
        raise HTTPException(status_code=422, detail="cursor não corresponde ao período")
    if filtros.ate is not None and filtros.ate != cursor.ate:
        raise HTTPException(status_code=422, detail="cursor não corresponde ao período")


def _janela_historico(
    filtros: FiltrosAtividade, cursor: CursorAtividade | None
) -> tuple[datetime | None, datetime | None, dict]:
    if cursor is not None:
        _validar_cursor_filtros(cursor, filtros)
        desde, ate = cursor.desde, cursor.ate
    else:
        desde, ate = filtros.desde, filtros.ate
        if desde is None and ate is None:
            desde = agora() - timedelta(days=filtros.dias or 7)
    janela = {
        "desde": desde.isoformat() if desde else None,
        "ate": ate.isoformat() if ate else None,
        **_filtros_do_cursor(filtros),
    }
    return desde, ate, janela


def _consulta_historica(consulta, filtros: FiltrosAtividade, cursor: CursorAtividade | None):
    desde, ate, janela = _janela_historico(filtros, cursor)
    if cursor is not None:
        consulta = consulta.where(
            or_(
                col(Evento.em) < cursor.em,
                (col(Evento.em) == cursor.em) & (col(Evento.id) < cursor.id),
            )
        )
    if desde is not None:
        consulta = consulta.where(col(Evento.em) >= desde)
    if ate is not None:
        consulta = consulta.where(col(Evento.em) < ate)
    return consulta, janela


def _listar_historico(
    sessao: SessaoDep, consulta, filtros: FiltrosAtividade
) -> AtividadeLeitura:
    cursor = _decodificar_cursor(filtros.cursor) if filtros.cursor is not None else None
    consulta, janela = _consulta_historica(consulta, filtros, cursor)
    consulta = consulta.order_by(col(Evento.em).desc(), col(Evento.id).desc())
    linhas = sessao.exec(consulta.limit(filtros.limite + 1)).all()
    tem_mais = len(linhas) > filtros.limite
    linhas = linhas[: filtros.limite]
    eventos = [_montar_evento(evento, projeto, card) for evento, projeto, card in linhas]
    proximo = (
        _codificar_cursor(linhas[-1][0].em, linhas[-1][0].id, janela)
        if tem_mais and linhas
        else None
    )
    return AtividadeLeitura(eventos=eventos, proximo_cursor=proximo)


@router.get("/atividade", response_model=AtividadeLeitura)
def listar_atividade(
    sessao: SessaoDep, filtros: Annotated[FiltrosAtividade, Depends()]
) -> AtividadeLeitura:
    """Histórico com cursor estável ou lote incremental em ordem crescente de ID."""
    _validar_filtros(filtros, sessao)
    if filtros.semente_cursor:
        return _semente_cursor(sessao, filtros)
    projeto = _projeto_filtrado(sessao, filtros)
    consulta = _consulta_filtrada(filtros, projeto)
    if filtros.apos_id is not None:
        return _listar_incremental(sessao, consulta, filtros)
    pagina = _listar_historico(sessao, consulta, filtros)
    if not filtros.selos and filtros.cursor is None:
        pagina.selos_ocultos_semana = _contar_selos_ocultos(sessao, filtros, projeto)
    return pagina
