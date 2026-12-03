# SPDX-License-Identifier: AGPL-3.0-or-later
"""Liga cards sem marco ao marco atual do projeto.

Revisão: 0004
Anterior: 0003
Criada em: 2026-10-09
"""

from alembic import op
import sqlalchemy as sa

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        sa.text(
            """
            UPDATE card
            SET marco_id = (
                SELECT marco.id
                FROM marco
                WHERE marco.projeto_id = card.projeto_id
                  AND marco.concluido_em IS NULL
                ORDER BY marco.ordem, marco.id
                LIMIT 1
            )
            WHERE card.marco_id IS NULL
              AND EXISTS (
                SELECT 1
                FROM marco
                WHERE marco.projeto_id = card.projeto_id
                  AND marco.concluido_em IS NULL
              )
            """
        )
    )


def downgrade() -> None:
    # Não é possível reconstruir quais vínculos nulos vieram do backfill.
    pass
