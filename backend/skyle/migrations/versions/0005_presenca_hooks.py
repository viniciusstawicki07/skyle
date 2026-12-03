# SPDX-License-Identifier: AGPL-3.0-or-later
"""Registra janelas de atividade dos hooks por projeto e card.

Revisão: 0005
Anterior: 0004
Criada em: 2026-10-09
"""

from alembic import op
import sqlalchemy as sa

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "intervalo_presenca",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("projeto_id", sa.Integer(), nullable=True),
        sa.Column("card_id", sa.Integer(), nullable=True),
        sa.Column("agente", sa.String(length=16), nullable=False),
        sa.Column("inicio_em", sa.DateTime(), nullable=False),
        sa.Column("fim_em", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(
            ["projeto_id"],
            ["projeto.id"],
            name="fk_intervalo_presenca_projeto_id_projeto",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["card_id"],
            ["card.id"],
            name="fk_intervalo_presenca_card_id_card",
            ondelete="SET NULL",
        ),
    )
    op.create_index("ix_intervalo_presenca_projeto_id", "intervalo_presenca", ["projeto_id"])
    op.create_index("ix_intervalo_presenca_card_id", "intervalo_presenca", ["card_id"])


def downgrade() -> None:
    op.drop_index("ix_intervalo_presenca_card_id", table_name="intervalo_presenca")
    op.drop_index("ix_intervalo_presenca_projeto_id", table_name="intervalo_presenca")
    op.drop_table("intervalo_presenca")
