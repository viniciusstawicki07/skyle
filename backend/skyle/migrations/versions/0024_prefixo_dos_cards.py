# SPDX-License-Identifier: AGPL-3.0-or-later
"""Prefixo das citações dos cards por projeto (1.7.0).

`projeto.prefixo_cards` (por exemplo `SK`) faz commits e CHANGELOG citarem os cards como
`SK-24` em vez de `#24`, que num repositório público é a issue 24 do GitHub. NULL mantém
`#24` para todos os projetos existentes.

Revisão: 0024
Anterior: 0023
Criada em: 2026-12-03
"""

from alembic import op
import sqlalchemy as sa

revision = "0024"
down_revision = "0023"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("projeto", sa.Column("prefixo_cards", sa.String(length=10), nullable=True))


def downgrade() -> None:
    raise RuntimeError("Migração aditiva: restaure um backup para voltar à versão anterior")
