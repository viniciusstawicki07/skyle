# SPDX-License-Identifier: AGPL-3.0-or-later
"""Commits ligados aos cards (#N na mensagem) e último hash lido de cada projeto.

Revisão: 0007
Anterior: 0006
Criada em: 2026-10-10
"""

from alembic import op
import sqlalchemy as sa

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "leitura_git",
        sa.Column("projeto_id", sa.Integer(), primary_key=True),
        sa.Column("ultimo_hash", sa.String(length=64), nullable=False),
        sa.Column("lido_em", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(
            ["projeto_id"],
            ["projeto.id"],
            name="fk_leitura_git_projeto_id_projeto",
            ondelete="CASCADE",
        ),
    )
    op.create_table(
        "commit_card",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("projeto_id", sa.Integer(), nullable=False),
        sa.Column("card_id", sa.Integer(), nullable=False),
        sa.Column("hash", sa.String(length=64), nullable=False),
        sa.Column("hash_curto", sa.String(length=16), nullable=False),
        sa.Column("titulo", sa.String(length=200), nullable=False),
        sa.Column("autor", sa.String(length=120), nullable=False),
        sa.Column("em", sa.DateTime(), nullable=False),
        sa.Column("ligado_em", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(
            ["projeto_id"],
            ["projeto.id"],
            name="fk_commit_card_projeto_id_projeto",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["card_id"],
            ["card.id"],
            name="fk_commit_card_card_id_card",
            ondelete="CASCADE",
        ),
        sa.UniqueConstraint("card_id", "hash", name="uq_commit_card_card_id_hash"),
    )
    op.create_index("ix_commit_card_projeto_id", "commit_card", ["projeto_id"])
    op.create_index("ix_commit_card_card_id", "commit_card", ["card_id"])


def downgrade() -> None:
    op.drop_index("ix_commit_card_card_id", table_name="commit_card")
    op.drop_index("ix_commit_card_projeto_id", table_name="commit_card")
    op.drop_table("commit_card")
    op.drop_table("leitura_git")
