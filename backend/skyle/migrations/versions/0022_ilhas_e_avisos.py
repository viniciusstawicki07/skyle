# SPDX-License-Identifier: AGPL-3.0-or-later
"""Ilhas com variantes e tipos novos (fase 24, #132).

`projeto.variante_ilha` guarda a variante escolhida em Configurações do projeto
(0 pinheiros, 1 árvores e moinho, 2 casinha e plantação); NULL usa a padrão, que
sai do id do projeto. Os tipos novos `infra` e `jogo` cabem na coluna de texto
`tipo` de projeto e componente, sem mudar os valores existentes.

Revisão: 0022
Anterior: 0021
Criada em: 2026-11-24
"""

from alembic import op
import sqlalchemy as sa

revision = "0022"
down_revision = "0021"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("projeto", sa.Column("variante_ilha", sa.Integer(), nullable=True))


def downgrade() -> None:
    raise RuntimeError("Migração aditiva: restaure um backup para voltar à versão anterior")
