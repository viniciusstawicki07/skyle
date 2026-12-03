# SPDX-License-Identifier: AGPL-3.0-or-later
"""Tempo das tarefas: trechos da linha do tempo de cada sessão (fase 15, #47).

Cria `uso_tempo` e esquece até onde cada arquivo das fontes foi lido, para que a
próxima coleta releia o histórico e calcule o tempo das sessões antigas. Os tokens já
coletados ficam: a chave de cada mensagem não muda, e a releitura não duplica. Antes,
a migração guarda uma cópia do banco em `backups/`.

Revisão: 0016
Anterior: 0015
Criada em: 2026-10-14
"""

from alembic import op
import sqlalchemy as sa

revision = "0016"
down_revision = "0015"
branch_labels = None
depends_on = None


def _fk(coluna: str, alvo: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(
        [coluna], [f"{alvo}.id"], name=f"fk_uso_tempo_{coluna}_{alvo}", ondelete="SET NULL"
    )


def upgrade() -> None:
    op.create_table(
        "uso_tempo",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("chave", sa.String(length=64), nullable=False),
        sa.Column("fonte", sa.String(length=16), nullable=False),
        sa.Column("agente", sa.String(length=16), nullable=False),
        sa.Column("sessao_hash", sa.String(length=64), nullable=False),
        sa.Column("inicio_em", sa.DateTime(), nullable=False),
        sa.Column("fim_em", sa.DateTime(), nullable=False),
        sa.Column("segundos", sa.Float(), nullable=False),
        sa.Column("parte", sa.String(length=16), nullable=False),
        sa.Column("motivo", sa.String(length=16), nullable=True),
        sa.Column("ferramenta", sa.String(length=64), nullable=True),
        sa.Column("executavel", sa.String(length=40), nullable=True),
        sa.Column("modelo", sa.String(length=120), nullable=True),
        sa.Column("esforco", sa.String(length=16), nullable=True),
        sa.Column("cwd", sa.String(length=500), nullable=True),
        sa.Column("projeto_id", sa.Integer(), nullable=True),
        sa.Column("card_id", sa.Integer(), nullable=True),
        _fk("projeto_id", "projeto"),
        _fk("card_id", "card"),
        sa.UniqueConstraint("chave", name="uq_uso_tempo_chave"),
    )
    op.create_index("ix_uso_tempo_sessao_inicio", "uso_tempo", ["sessao_hash", "inicio_em"])
    op.create_index("ix_uso_tempo_agente_inicio", "uso_tempo", ["agente", "inicio_em"])
    op.create_index("ix_uso_tempo_projeto_id", "uso_tempo", ["projeto_id"])
    op.create_index("ix_uso_tempo_card_id", "uso_tempo", ["card_id"])
    # Releitura do histórico: só as posições; os tokens ficam e não duplicam.
    op.execute("DELETE FROM uso_arquivo WHERE fonte IN ('claude', 'codex')")
    op.execute("UPDATE uso_fonte SET estado = '{}', erro = NULL WHERE fonte IN ('claude', 'codex')")


def downgrade() -> None:
    op.drop_table("uso_tempo")
