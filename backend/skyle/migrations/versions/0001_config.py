# SPDX-License-Identifier: AGPL-3.0-or-later
"""Tabela config (token e preferências).

Revisão: 0001
Anterior:
Criada em: 2026-10-09
"""

from alembic import op
import sqlalchemy as sa

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "config",
        sa.Column("chave", sa.String(length=64), primary_key=True),
        sa.Column("valor", sa.String(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("config")
