# SPDX-License-Identifier: AGPL-3.0-or-later
"""Quantos cards a coluna "Concluído" mostra antes do "Mostrar tudo".

Revisão: 0009
Anterior: 0008
Criada em: 2026-10-13
"""

from alembic import op
import sqlalchemy as sa

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("projeto") as tabela:
        tabela.add_column(
            sa.Column("visiveis_concluido", sa.Integer(), nullable=False, server_default="5")
        )


def downgrade() -> None:
    with op.batch_alter_table("projeto") as tabela:
        tabela.drop_column("visiveis_concluido")
