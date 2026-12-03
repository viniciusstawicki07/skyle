# SPDX-License-Identifier: AGPL-3.0-or-later
"""Reimporta o uso de tokens: a chave das sessões derivadas do Codex mudou (#28).

Uma sessão derivada (`forked_from_id`) grava o próprio `session_meta` e o da sessão
de origem; o coletor da 0.6.0 ficava com o id da origem, e os eventos com o mesmo
ordinal dos da origem se fundiam (contagem a menos). Apaga o uso coletado e as
posições de leitura; a próxima coleta relê as fontes do começo, já com a chave certa.
Os preços ficam. Antes, guarda uma cópia do banco em `backups/`.

Revisão: 0012
Anterior: 0011
Criada em: 2026-10-13
"""

from alembic import op

revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("DELETE FROM uso_mensagem")
    op.execute("DELETE FROM uso_arquivo")
    op.execute("UPDATE uso_fonte SET estado = '{}', erro = NULL")


def downgrade() -> None:
    # O uso apagado volta pela cópia em backups/ ou por uma nova coleta.
    pass
