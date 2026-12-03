# SPDX-License-Identifier: AGPL-3.0-or-later
"""Agregados diários de tokens e tempo para estatísticas (#89).

Os dados existentes são resumidos sem texto, cwd, prompts ou resultados. A
consulta continua usando registros originais nos dias de borda dos períodos.

Revisão: 0019
Anterior: 0018
Criada em: 2026-10-29
"""

from alembic import op
import sqlalchemy as sa

revision = "0019"
down_revision = "0018"
branch_labels = None
depends_on = None


def _criar_mensagem() -> None:
    op.create_table(
        "uso_diario_mensagem",
        sa.Column("dia", sa.Date(), nullable=False),
        sa.Column("projeto_id", sa.Integer(), nullable=False),
        sa.Column("card_id", sa.Integer(), nullable=False),
        sa.Column("agente", sa.String(length=16), nullable=False),
        sa.Column("modelo", sa.String(length=120), nullable=False),
        sa.Column("faixa", sa.Integer(), nullable=False),
        sa.Column("mensagens", sa.Integer(), nullable=False),
        sa.Column("com_tokens", sa.Integer(), nullable=False),
        sa.Column("entrada", sa.Integer(), nullable=False),
        sa.Column("saida", sa.Integer(), nullable=False),
        sa.Column("raciocinio", sa.Integer(), nullable=False),
        sa.Column("cache_lido", sa.Integer(), nullable=False),
        sa.Column("cache_criado", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint(
            "dia", "projeto_id", "card_id", "agente", "modelo", "faixa",
            name="pk_uso_diario_mensagem",
        ),
    )
    op.create_index(
        "ix_uso_diario_mensagem_projeto_dia",
        "uso_diario_mensagem",
        ["projeto_id", "dia"],
    )


def _criar_tempo() -> None:
    op.create_table(
        "uso_diario_tempo",
        sa.Column("dia", sa.Date(), nullable=False),
        sa.Column("projeto_id", sa.Integer(), nullable=False),
        sa.Column("card_id", sa.Integer(), nullable=False),
        sa.Column("agente", sa.String(length=16), nullable=False),
        sa.Column("modelo", sa.String(length=120), nullable=False),
        sa.Column("esforco", sa.String(length=16), nullable=False),
        sa.Column("parte", sa.String(length=16), nullable=False),
        sa.Column("motivo", sa.String(length=16), nullable=False),
        sa.Column("sessao_hash", sa.String(length=64), nullable=False),
        sa.Column("segundos", sa.Float(), nullable=False),
        sa.PrimaryKeyConstraint(
            "dia", "projeto_id", "card_id", "agente", "modelo", "esforco",
            "parte", "motivo", "sessao_hash", name="pk_uso_diario_tempo",
        ),
    )
    op.create_index(
        "ix_uso_diario_tempo_projeto_dia",
        "uso_diario_tempo",
        ["projeto_id", "dia"],
    )


def upgrade() -> None:
    _criar_mensagem()
    _criar_tempo()
    op.create_index("ix_uso_tempo_inicio_em", "uso_tempo", ["inicio_em"])
    op.create_index("ix_uso_tempo_fim_em", "uso_tempo", ["fim_em"])
    op.create_index(
        "ix_uso_tempo_borda_agregado",
        "uso_tempo",
        [
            "inicio_em",
            "fim_em",
            "projeto_id",
            "card_id",
            "agente",
            "modelo",
            "esforco",
            "parte",
            "motivo",
            "segundos",
        ],
    )
    op.create_index(
        "ix_uso_tempo_esforco_sessao",
        "uso_tempo",
        [
            "agente",
            "modelo",
            "esforco",
            "projeto_id",
            "inicio_em",
            "fim_em",
            "sessao_hash",
        ],
    )
    # Backfill consistente na mesma transação da migration; função idempotente.
    from sqlmodel import Session

    from skyle.estatisticas_diarias import reconstruir_diarios

    with Session(bind=op.get_bind()) as sessao:
        reconstruir_diarios(sessao)
        sessao.flush()
    conexao = op.get_bind()
    conexao.exec_driver_sql("ANALYZE")
    conexao.exec_driver_sql("PRAGMA optimize")


def downgrade() -> None:
    op.drop_index("ix_uso_tempo_esforco_sessao", table_name="uso_tempo")
    op.drop_index("ix_uso_tempo_borda_agregado", table_name="uso_tempo")
    op.drop_index("ix_uso_tempo_fim_em", table_name="uso_tempo")
    op.drop_index("ix_uso_tempo_inicio_em", table_name="uso_tempo")
    op.drop_index("ix_uso_diario_tempo_projeto_dia", table_name="uso_diario_tempo")
    op.drop_table("uso_diario_tempo")
    op.drop_index(
        "ix_uso_diario_mensagem_projeto_dia",
        table_name="uso_diario_mensagem",
    )
    op.drop_table("uso_diario_mensagem")
