# SPDX-License-Identifier: AGPL-3.0-or-later
"""Tela Revisar e "Como testar" (fase 23, #126, #127, #129).

`card.testar` guarda os passos de teste do último `skyle_done` (JSON),
`card.motivo_reabertura` o motivo da última reabertura pela tela Revisar, e
`marco.sugestao_dispensada` a tag mais recente quando a sugestão de fechar o
marco foi dispensada. Migração aditiva: dados existentes ficam como estão.

Revisão: 0021
Anterior: 0020
Criada em: 2026-11-24
"""

from alembic import op
import sqlalchemy as sa

revision = "0021"
down_revision = "0020"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("card", sa.Column("testar", sa.String(), nullable=False, server_default="[]"))
    op.add_column("card", sa.Column("motivo_reabertura", sa.String(), nullable=True))
    op.add_column("marco", sa.Column("sugestao_dispensada", sa.String(length=120), nullable=True))


def downgrade() -> None:
    raise RuntimeError("Migração aditiva: restaure um backup para voltar à versão anterior")
