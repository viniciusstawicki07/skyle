# SPDX-License-Identifier: AGPL-3.0-or-later
"""Ambiente do Alembic.

Em execução, o app passa a conexão por `config.attributes["connection"]`.
Pelo terminal (`alembic revision --autogenerate`), usa SKYLE_DATA_DIR.
"""

from alembic import context
from alembic.runtime.migration import MigrationContext
from sqlmodel import SQLModel

from skyle import models  # pylint: disable=unused-import  # registra as tabelas
from skyle.config import Ambiente
from skyle.db import copiar_banco, criar_engine

target_metadata = SQLModel.metadata


def _rodar(conexao) -> None:
    context.configure(
        connection=conexao,
        target_metadata=target_metadata,
        render_as_batch=True,  # SQLite não tem ALTER TABLE completo
    )
    with context.begin_transaction():
        context.run_migrations()


def _copiar_antes_da_migracao(conexao) -> None:
    """Protege upgrades feitos diretamente pela CLI do Alembic."""
    destino = context.get_revision_argument()
    if destino is None:
        return
    revisao_atual = MigrationContext.configure(conexao).get_current_revision()
    revisao_alvo = context.script.get_revision(destino)
    revisao_alvo = revisao_alvo.revision if revisao_alvo is not None else None
    tem_tabelas = conexao.exec_driver_sql(
        "SELECT 1 FROM sqlite_master WHERE type='table' "
        "AND name NOT LIKE 'sqlite_%' LIMIT 1"
    ).first()
    conexao.commit()
    if revisao_atual != revisao_alvo and tem_tabelas:
        atual = revisao_atual or "sem-revisao"
        alvo = revisao_alvo or "base"
        copiar_banco(conexao, f"antes-{atual}-{alvo}")


conexao_recebida = context.config.attributes.get("connection")
if conexao_recebida is not None:
    _rodar(conexao_recebida)
else:
    engine = criar_engine(Ambiente.carregar())
    with engine.connect() as conexao_nova:
        _copiar_antes_da_migracao(conexao_nova)
        _rodar(conexao_nova)
    engine.dispose()
