# SPDX-License-Identifier: AGPL-3.0-or-later
"""Seleção persistente do marco atual (#82).

Cada projeto passa a ter no máximo um marco aberto marcado como atual. Os
projetos existentes preservam a escolha que a ilha já fazia: o primeiro aberto
pela ordem e pelo id. Antes do upgrade, a rotina de migração guarda uma cópia.

Revisão: 0018
Anterior: 0017
Criada em: 2026-10-22
"""

from alembic import op
import sqlalchemy as sa

revision = "0018"
down_revision = "0017"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "marco",
        sa.Column("atual", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.execute(
        """
        UPDATE marco
        SET atual = 1
        WHERE concluido_em IS NULL
          AND id = (
              SELECT candidato.id
              FROM marco AS candidato
              WHERE candidato.projeto_id = marco.projeto_id
                AND candidato.concluido_em IS NULL
              ORDER BY candidato.ordem, candidato.id
              LIMIT 1
          )
        """
    )
    op.create_index(
        "uq_marco_atual_por_projeto",
        "marco",
        ["projeto_id"],
        unique=True,
        sqlite_where=sa.text("atual = 1"),
    )


def downgrade() -> None:
    op.drop_index("uq_marco_atual_por_projeto", table_name="marco")
    op.drop_column("marco", "atual")
