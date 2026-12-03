# SPDX-License-Identifier: AGPL-3.0-or-later
"""Índices para estatísticas com muito uso (fase 27, #149, #166).

As estatísticas leem as conclusões e as versões publicadas dos eventos de um conjunto de
projetos num período. Só com o índice por projeto, o SQLite lia todos os eventos de cada
projeto: com 100 mil eventos, "Desde o início" gastava 290 ms nessa consulta; com o índice
composto, 25 ms.

Com um milhão de mensagens e 1,6 milhão de trechos de tempo, as estatísticas de um
workspace liam o uso inteiro de cada projeto pelo índice só de projeto. Os índices
(projeto, início do trecho) e (projeto, data da mensagem), com as colunas somadas, leem só o
período pedido: Estatísticas do projeto em 30 dias de 3,9 s para 0,16 s. O índice por
`segundos` dá a duração do trecho mais longo, que limita por baixo o
recorte das bordas dos períodos. Num banco grande,
criar os índices leva alguns segundos na primeira abertura depois da atualização.

Revisão: 0023
Anterior: 0022
Criada em: 2026-11-25
"""

from alembic import op

revision = "0023"
down_revision = "0022"
branch_labels = None
depends_on = None

# Colunas dos índices de uso: as do filtro primeiro, depois as que as consultas somam.
TEMPO = ("projeto_id", "inicio_em", "fim_em", "card_id", "agente", "modelo", "esforco",
         "parte", "motivo", "segundos")
MENSAGEM = ("projeto_id", "em", "agente", "modelo", "card_id", "entrada", "saida",
            "cache_lido", "cache_criado", "raciocinio")


def upgrade() -> None:
    op.create_index("ix_evento_projeto_tipo_em", "evento", ["projeto_id", "tipo", "em"])
    op.create_index("ix_uso_tempo_projeto_inicio", "uso_tempo", list(TEMPO))
    op.create_index("ix_uso_mensagem_projeto_em", "uso_mensagem", list(MENSAGEM))
    op.create_index("ix_uso_tempo_segundos", "uso_tempo", ["segundos"])


def downgrade() -> None:
    op.drop_index("ix_uso_tempo_segundos", table_name="uso_tempo")
    op.drop_index("ix_uso_mensagem_projeto_em", table_name="uso_mensagem")
    op.drop_index("ix_uso_tempo_projeto_inicio", table_name="uso_tempo")
    op.drop_index("ix_evento_projeto_tipo_em", table_name="evento")
