# SPDX-License-Identifier: AGPL-3.0-or-later
"""Preços com fonte, data da consulta, gravação de cache de 1 h e faixas por contexto.

Revisão: 0011
Anterior: 0010
Criada em: 2026-10-13
"""

from alembic import op
import sqlalchemy as sa

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("preco_modelo") as tabela:
        tabela.add_column(sa.Column("cache_criado_1h", sa.Float(), nullable=True))
        tabela.add_column(
            sa.Column(
                "raciocinio_como_saida", sa.Boolean(), nullable=False, server_default=sa.true()
            )
        )
        tabela.add_column(
            sa.Column("sem_preco_publico", sa.Boolean(), nullable=False, server_default=sa.false())
        )
        tabela.add_column(sa.Column("fonte", sa.String(length=500), nullable=True))
        tabela.add_column(sa.Column("consultado_em", sa.Date(), nullable=True))
    op.create_table(
        "preco_faixa",
        sa.Column("modelo", sa.String(length=120), primary_key=True),
        sa.Column("acima_de", sa.Integer(), primary_key=True),
        sa.Column("entrada", sa.Float(), nullable=True),
        sa.Column("saida", sa.Float(), nullable=True),
        sa.Column("cache_lido", sa.Float(), nullable=True),
        sa.Column("cache_criado", sa.Float(), nullable=True),
        sa.Column("cache_criado_1h", sa.Float(), nullable=True),
        sa.ForeignKeyConstraint(
            ["modelo"],
            ["preco_modelo.modelo"],
            name="fk_preco_faixa_modelo_preco_modelo",
            ondelete="CASCADE",
        ),
    )


def downgrade() -> None:
    op.drop_table("preco_faixa")
    with op.batch_alter_table("preco_modelo") as tabela:
        tabela.drop_column("consultado_em")
        tabela.drop_column("fonte")
        tabela.drop_column("sem_preco_publico")
        tabela.drop_column("raciocinio_como_saida")
        tabela.drop_column("cache_criado_1h")
