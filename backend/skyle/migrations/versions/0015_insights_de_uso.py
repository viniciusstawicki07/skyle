# SPDX-License-Identifier: AGPL-3.0-or-later
"""Insights de uso: passos de ferramenta dos hooks, resumo por sessão e insights.

Revisão: 0015
Anterior: 0014
Criada em: 2026-10-14
"""

from alembic import op
import sqlalchemy as sa

revision = "0015"
down_revision = "0014"
branch_labels = None
depends_on = None


def _fk(tabela: str, coluna: str, alvo: str, ao_excluir: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(
        [coluna], [f"{alvo}.id"], name=f"fk_{tabela}_{coluna}_{alvo}", ondelete=ao_excluir
    )


def upgrade() -> None:
    op.create_table(
        "uso_ferramenta",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("agente", sa.String(length=16), nullable=False),
        sa.Column("sessao_hash", sa.String(length=64), nullable=False),
        sa.Column("em", sa.DateTime(), nullable=False),
        sa.Column("ferramenta", sa.String(length=64), nullable=False),
        sa.Column("arquivo", sa.String(length=120), nullable=True),
        sa.Column("projeto_id", sa.Integer(), nullable=True),
        _fk("uso_ferramenta", "projeto_id", "projeto", "SET NULL"),
    )
    op.create_index("ix_uso_ferramenta_sessao_em", "uso_ferramenta", ["sessao_hash", "em"])
    op.create_index("ix_uso_ferramenta_em", "uso_ferramenta", ["em"])
    op.create_index("ix_uso_ferramenta_projeto_id", "uso_ferramenta", ["projeto_id"])
    op.create_table(
        "uso_sessao",
        sa.Column("sessao_hash", sa.String(length=64), primary_key=True),
        sa.Column("agente", sa.String(length=16), nullable=False),
        sa.Column("projeto_id", sa.Integer(), nullable=True),
        sa.Column("card_id", sa.Integer(), nullable=True),
        sa.Column("cards", sa.Integer(), nullable=False),
        sa.Column("modelo", sa.String(length=120), nullable=True),
        sa.Column("inicio_em", sa.DateTime(), nullable=False),
        sa.Column("fim_em", sa.DateTime(), nullable=False),
        sa.Column("minutos_ativos", sa.Integer(), nullable=False),
        sa.Column("chamadas", sa.Integer(), nullable=False),
        sa.Column("contexto_medio", sa.Integer(), nullable=False),
        sa.Column("contexto_maximo", sa.Integer(), nullable=False),
        sa.Column("saida_total", sa.Integer(), nullable=False),
        sa.Column("compactacoes", sa.Integer(), nullable=False),
        sa.Column("maior_trecho_sem_compactacao", sa.Integer(), nullable=False),
        sa.Column("maior_sequencia_saida_baixa", sa.Integer(), nullable=False),
        sa.Column("sequencia_saida_baixa_em", sa.DateTime(), nullable=True),
        sa.Column("atualizado_em", sa.DateTime(), nullable=False),
        _fk("uso_sessao", "projeto_id", "projeto", "SET NULL"),
        _fk("uso_sessao", "card_id", "card", "SET NULL"),
    )
    op.create_index("ix_uso_sessao_projeto_id", "uso_sessao", ["projeto_id"])
    op.create_index("ix_uso_sessao_card_id", "uso_sessao", ["card_id"])
    op.create_index("ix_uso_sessao_fim_em", "uso_sessao", ["fim_em"])
    op.create_table(
        "insight",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("chave", sa.String(length=200), nullable=False),
        sa.Column("tipo", sa.String(length=32), nullable=False),
        sa.Column("projeto_id", sa.Integer(), nullable=True),
        sa.Column("card_id", sa.Integer(), nullable=True),
        sa.Column("sessao_hash", sa.String(length=64), nullable=True),
        sa.Column("agente", sa.String(length=16), nullable=True),
        sa.Column("severidade", sa.String(length=8), nullable=False),
        sa.Column("titulo", sa.String(length=120), nullable=False),
        sa.Column("valor", sa.String(length=80), nullable=False),
        sa.Column("medida", sa.Float(), nullable=False),
        sa.Column("explicacao", sa.String(), nullable=False),
        sa.Column("acao", sa.String(), nullable=False),
        sa.Column("link", sa.String(), nullable=False),
        sa.Column("ativo", sa.Boolean(), nullable=False),
        sa.Column("detectado_em", sa.DateTime(), nullable=False),
        sa.Column("atualizado_em", sa.DateTime(), nullable=False),
        sa.Column("entendido_medida", sa.Float(), nullable=True),
        sa.Column("entendido_severidade", sa.String(length=8), nullable=True),
        _fk("insight", "projeto_id", "projeto", "CASCADE"),
        _fk("insight", "card_id", "card", "SET NULL"),
        sa.UniqueConstraint("chave", name="uq_insight_chave"),
    )
    op.create_index("ix_insight_projeto_id", "insight", ["projeto_id"])
    op.create_index("ix_insight_card_id", "insight", ["card_id"])
    op.create_table(
        "insight_ignorado",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("projeto_id", sa.Integer(), nullable=True),
        sa.Column("tipo", sa.String(length=32), nullable=False),
        sa.Column("criado_em", sa.DateTime(), nullable=False),
        _fk("insight_ignorado", "projeto_id", "projeto", "CASCADE"),
        sa.UniqueConstraint("projeto_id", "tipo", name="uq_insight_ignorado_projeto_id"),
    )
    op.create_index("ix_insight_ignorado_projeto_id", "insight_ignorado", ["projeto_id"])


def downgrade() -> None:
    op.drop_table("insight_ignorado")
    op.drop_table("insight")
    op.drop_table("uso_sessao")
    op.drop_table("uso_ferramenta")
