# SPDX-License-Identifier: AGPL-3.0-or-later
"""Manifesto de versão do projeto e card dispensado da verificação de CHANGELOG.

Revisão: 0008
Anterior: 0007
Criada em: 2026-10-13
"""

from alembic import op
import sqlalchemy as sa

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("projeto") as tabela:
        tabela.add_column(sa.Column("manifesto_versao", sa.String(length=200), nullable=True))
    with op.batch_alter_table("card") as tabela:
        tabela.add_column(
            sa.Column(
                "changelog_dispensado",
                sa.Boolean(),
                nullable=False,
                server_default=sa.text("0"),
            )
        )


def downgrade() -> None:
    with op.batch_alter_table("card") as tabela:
        tabela.drop_column("changelog_dispensado")
    with op.batch_alter_table("projeto") as tabela:
        tabela.drop_column("manifesto_versao")
