# SPDX-License-Identifier: AGPL-3.0-or-later
"""Verificação do CHANGELOG sem avisos falsos (#4).

- `projeto.manifestos_ignorados`: manifestos (JSON, caminhos relativos) que ficam fora da
  comparação de versões, como o de uma subpasta que é outro projeto.
- `projeto.prefixo_cards_desde`: quando o prefixo dos cards foi ligado. Os cards criados
  antes valem também como `#N` na verificação. Projetos que já têm prefixo recebem a data
  desta migração, e todos os cards existentes contam como antigos.
- `card.changelog_dispensa_motivo`: motivo curto do "Sem entrada no CHANGELOG".

Revisão: 0025
Anterior: 0024
Criada em: 2026-12-08
"""

from alembic import op
import sqlalchemy as sa

revision = "0025"
down_revision = "0024"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "projeto",
        sa.Column("manifestos_ignorados", sa.Text(), nullable=False, server_default="[]"),
    )
    op.add_column("projeto", sa.Column("prefixo_cards_desde", sa.DateTime(), nullable=True))
    op.execute(
        "UPDATE projeto SET prefixo_cards_desde = CURRENT_TIMESTAMP "
        "WHERE prefixo_cards IS NOT NULL"
    )
    op.add_column(
        "card", sa.Column("changelog_dispensa_motivo", sa.String(length=120), nullable=True)
    )


def downgrade() -> None:
    raise RuntimeError("Migração aditiva: restaure um backup para voltar à versão anterior")
