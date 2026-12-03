# SPDX-License-Identifier: AGPL-3.0-or-later
"""Coleta de tokens: uso por mensagem, leitura incremental, fontes e preços por modelo.

Revisão: 0010
Anterior: 0009
Criada em: 2026-10-13
"""

from alembic import op
import sqlalchemy as sa

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "uso_mensagem",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("chave", sa.String(length=64), nullable=False),
        sa.Column("fonte", sa.String(length=16), nullable=False),
        sa.Column("agente", sa.String(length=16), nullable=False),
        sa.Column("sessao_hash", sa.String(length=64), nullable=False),
        sa.Column("modelo", sa.String(length=120), nullable=True),
        sa.Column("em", sa.DateTime(), nullable=False),
        sa.Column("entrada", sa.Integer(), nullable=True),
        sa.Column("saida", sa.Integer(), nullable=True),
        sa.Column("cache_lido", sa.Integer(), nullable=True),
        sa.Column("cache_criado", sa.Integer(), nullable=True),
        sa.Column("raciocinio", sa.Integer(), nullable=True),
        sa.Column("cwd", sa.String(length=500), nullable=True),
        sa.Column("projeto_id", sa.Integer(), nullable=True),
        sa.Column("card_id", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(
            ["projeto_id"],
            ["projeto.id"],
            name="fk_uso_mensagem_projeto_id_projeto",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["card_id"], ["card.id"], name="fk_uso_mensagem_card_id_card", ondelete="SET NULL"
        ),
        sa.UniqueConstraint("chave", name="uq_uso_mensagem_chave"),
    )
    op.create_index("ix_uso_mensagem_sessao_hash", "uso_mensagem", ["sessao_hash"])
    op.create_index("ix_uso_mensagem_projeto_id", "uso_mensagem", ["projeto_id"])
    op.create_index("ix_uso_mensagem_card_id", "uso_mensagem", ["card_id"])
    op.create_index("ix_uso_mensagem_agente_em", "uso_mensagem", ["agente", "em"])
    op.create_table(
        "uso_arquivo",
        sa.Column("fonte", sa.String(length=16), primary_key=True),
        sa.Column("caminho", sa.String(length=500), primary_key=True),
        sa.Column("tamanho", sa.Integer(), nullable=False),
        sa.Column("posicao", sa.Integer(), nullable=False),
        sa.Column("modificado", sa.Float(), nullable=False),
        sa.Column("estado", sa.String(), nullable=False),
        sa.Column("lido_em", sa.DateTime(), nullable=False),
    )
    op.create_table(
        "uso_fonte",
        sa.Column("fonte", sa.String(length=16), primary_key=True),
        sa.Column("lido_em", sa.DateTime(), nullable=True),
        sa.Column("ultimo_arquivo", sa.String(length=200), nullable=True),
        sa.Column("erro", sa.String(), nullable=True),
        sa.Column("estado", sa.String(), nullable=False),
    )
    op.create_table(
        "preco_modelo",
        sa.Column("modelo", sa.String(length=120), primary_key=True),
        sa.Column("entrada", sa.Float(), nullable=True),
        sa.Column("saida", sa.Float(), nullable=True),
        sa.Column("cache_lido", sa.Float(), nullable=True),
        sa.Column("cache_criado", sa.Float(), nullable=True),
    )


def downgrade() -> None:
    op.drop_table("preco_modelo")
    op.drop_table("uso_fonte")
    op.drop_table("uso_arquivo")
    op.drop_index("ix_uso_mensagem_agente_em", table_name="uso_mensagem")
    op.drop_index("ix_uso_mensagem_card_id", table_name="uso_mensagem")
    op.drop_index("ix_uso_mensagem_projeto_id", table_name="uso_mensagem")
    op.drop_index("ix_uso_mensagem_sessao_hash", table_name="uso_mensagem")
    op.drop_table("uso_mensagem")
