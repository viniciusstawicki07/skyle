# SPDX-License-Identifier: AGPL-3.0-or-later
"""Snapshot persistente para a linha do tempo de atividade.

Revisão: 0013
Anterior: 0012
Criada em: 2026-10-13
"""

from alembic import op
import sqlalchemy as sa

revision = "0013"
down_revision = "0012"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "snapshot_atividade",
        sa.Column("projeto_id", sa.Integer(), nullable=False),
        sa.Column("estado", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(
            ["projeto_id"], ["projeto.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("projeto_id"),
    )


def downgrade() -> None:
    op.drop_table("snapshot_atividade")
