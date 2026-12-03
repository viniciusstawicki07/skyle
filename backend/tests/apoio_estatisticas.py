# SPDX-License-Identifier: AGPL-3.0-or-later
"""Construtores reutilizados nos testes das estatísticas e suas migrações."""

from datetime import datetime
from typing import Any
from uuid import uuid4

from alembic import command
from alembic.config import Config as AlembicConfig
from fastapi.testclient import TestClient
from sqlalchemy.engine import Connection
from sqlmodel import Session

from skyle.db import PASTA_MIGRACOES
from skyle.models import Ator, Evento, UsoMensagem, UsoTempo


def evento_teste(
    projeto_id: int,
    card_id: int,
    *,
    ator: Ator,
    tipo: str,
    texto: str,
    em: datetime,
) -> Evento:
    """Cria um evento de card com todos os campos de auditoria explícitos."""
    return Evento(
        projeto_id=projeto_id,
        card_id=card_id,
        ator=ator,
        tipo=tipo,
        texto=texto,
        em=em,
    )


def uso_mensagem_teste(projeto_id: int | None, em: datetime, **campos: Any) -> UsoMensagem:
    """Cria uma mensagem com metadados determinísticos e campos explícitos do teste."""
    valores: dict[str, Any] = {
        "chave": uuid4().hex,
        "fonte": "claude",
        "agente": "claude",
        "sessao_hash": uuid4().hex,
        "modelo": "modelo-teste",
        "em": em,
        "entrada": 0,
        "saida": 0,
        "raciocinio": 0,
        "cache_lido": 0,
        "cache_criado": 0,
        "projeto_id": projeto_id,
        "card_id": None,
    }
    valores.update(campos)
    return UsoMensagem(**valores)


def uso_tempo_teste(inicio_em: datetime, fim_em: datetime, **campos: Any) -> UsoTempo:
    """Cria um trecho temporal derivando a duração, salvo quando o teste a define."""
    valores: dict[str, Any] = {
        "chave": uuid4().hex,
        "fonte": "claude",
        "agente": "claude",
        "sessao_hash": uuid4().hex,
        "inicio_em": inicio_em,
        "fim_em": fim_em,
        "segundos": (fim_em - inicio_em).total_seconds(),
        "parte": "modelo",
        "motivo": None,
        "ferramenta": None,
        "executavel": None,
        "modelo": "modelo-teste",
        "esforco": "alto",
        "cwd": None,
        "projeto_id": None,
        "card_id": None,
        "componente_id": None,
    }
    valores.update(campos)
    return UsoTempo(**valores)


def gravar_uso_tempo(
    api: TestClient, inicio_em: datetime, fim_em: datetime, **campos: Any
) -> None:
    """Persiste um trecho temporal construído com os defaults compartilhados."""
    with Session(api.app.state.engine) as sessao:
        sessao.add(uso_tempo_teste(inicio_em, fim_em, **campos))
        sessao.commit()


def configurar_downgrade(conexao: Connection) -> AlembicConfig:
    """Prepara a conexão SQLite para uma migração descendente no teste."""
    config = AlembicConfig()
    config.set_main_option("script_location", str(PASTA_MIGRACOES))
    conexao.exec_driver_sql("PRAGMA foreign_keys=OFF")
    conexao.commit()
    return config


def executar_downgrade(conexao: Connection, config: AlembicConfig, revisao: str) -> None:
    """Executa downgrade na conexão da fixture e reativa as chaves estrangeiras."""
    with conexao.begin():
        config.attributes["connection"] = conexao
        command.downgrade(config, revisao)
    conexao.exec_driver_sql("PRAGMA foreign_keys=ON")
    conexao.commit()
