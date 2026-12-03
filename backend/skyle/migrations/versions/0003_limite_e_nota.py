# SPDX-License-Identifier: AGPL-3.0-or-later
"""Limite de "Em andamento" por projeto e nota do agente no card.

Revisão: 0003
Anterior: 0002
Criada em: 2026-10-09
"""

from alembic import op
import sqlalchemy as sa

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("projeto") as tabela:
        tabela.add_column(
            sa.Column("limite_em_andamento", sa.Integer(), nullable=False, server_default="3")
        )
    with op.batch_alter_table("card") as tabela:
        tabela.add_column(sa.Column("nota_agente", sa.String(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("card") as tabela:
        tabela.drop_column("nota_agente")
    with op.batch_alter_table("projeto") as tabela:
        tabela.drop_column("limite_em_andamento")
