# SPDX-License-Identifier: AGPL-3.0-or-later
"""Adiciona a checklist opcional dos cards.

Revisão: 0006
Anterior: 0005
Criada em: 2026-10-09
"""

from alembic import op
import sqlalchemy as sa

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "passo_card",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("card_id", sa.Integer(), nullable=False),
        sa.Column("ordem", sa.Integer(), nullable=False),
        sa.Column("texto", sa.String(length=120), nullable=False),
        sa.Column("concluido", sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(
            ["card_id"],
            ["card.id"],
            name="fk_passo_card_card_id_card",
            ondelete="CASCADE",
        ),
        sa.UniqueConstraint("card_id", "ordem", name="uq_passo_card_card_id_ordem"),
    )


def downgrade() -> None:
    op.drop_table("passo_card")
