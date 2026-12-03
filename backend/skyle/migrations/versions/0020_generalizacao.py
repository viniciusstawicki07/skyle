# SPDX-License-Identifier: AGPL-3.0-or-later
"""Preferências opcionais; NULL preserva a detecção das instalações existentes."""

from alembic import op
import sqlalchemy as sa

revision = "0020"
down_revision = "0019"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("projeto", sa.Column("ai_memory", sa.Boolean(), nullable=True))
    op.add_column("projeto", sa.Column("modelo_pipeline", sa.String(), nullable=True))


def downgrade() -> None:
    raise RuntimeError("Migração aditiva: restaure um backup para voltar à versão anterior")
