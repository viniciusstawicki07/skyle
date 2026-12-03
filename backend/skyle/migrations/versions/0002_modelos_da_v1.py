# SPDX-License-Identifier: AGPL-3.0-or-later
"""Modelos da v1: workspace, projeto, marco, card, bug, anexo e evento.

Revisão: 0002
Anterior: 0001
Criada em: 2026-10-09

Tipos escritos com SQLAlchemy puro, sem importar o app, para a migração não
mudar se os modelos mudarem. Datas ficam em UTC sem fuso.
"""

from alembic import op
import sqlalchemy as sa

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def _fk(coluna: str, alvo: str, tabela: str, ao_excluir: str = "CASCADE"):
    return sa.ForeignKeyConstraint(
        [coluna],
        [f"{alvo}.id"],
        name=f"fk_{tabela}_{coluna}_{alvo}",
        ondelete=ao_excluir,
    )


def upgrade() -> None:
    op.create_table(
        "workspace",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("nome", sa.String(80), nullable=False),
        sa.Column("cor", sa.String(7), nullable=False),
        sa.Column("ordem", sa.Integer(), nullable=False),
        sa.Column("criado_em", sa.DateTime(), nullable=False),
    )

    op.create_table(
        "projeto",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("workspace_id", sa.Integer(), nullable=False),
        sa.Column("slug", sa.String(64), nullable=False),
        sa.Column("nome", sa.String(120), nullable=False),
        sa.Column("descricao", sa.String(), nullable=False),
        sa.Column("tipo", sa.String(16), nullable=False),
        sa.Column("modo", sa.String(16), nullable=False),
        sa.Column("pasta_container", sa.String(), nullable=True),
        sa.Column("pasta_host", sa.String(), nullable=True),
        sa.Column("repo_url", sa.String(), nullable=True),
        sa.Column("wiki_url", sa.String(), nullable=True),
        sa.Column("versao", sa.String(40), nullable=True),
        sa.Column("onde_parei_resumo", sa.String(), nullable=True),
        sa.Column("onde_parei_proximo", sa.String(), nullable=True),
        sa.Column("onde_parei_autor", sa.String(16), nullable=True),
        sa.Column("onde_parei_em", sa.DateTime(), nullable=True),
        sa.Column("ultima_atividade_em", sa.DateTime(), nullable=True),
        sa.Column("ultimo_numero_card", sa.Integer(), nullable=False),
        sa.Column("criado_em", sa.DateTime(), nullable=False),
        _fk("workspace_id", "workspace", "projeto"),
    )
    op.create_index("ix_projeto_slug", "projeto", ["slug"], unique=True)
    op.create_index("ix_projeto_workspace_id", "projeto", ["workspace_id"])

    op.create_table(
        "marco",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("projeto_id", sa.Integer(), nullable=False),
        sa.Column("nome", sa.String(120), nullable=False),
        sa.Column("versao_alvo", sa.String(40), nullable=True),
        sa.Column("ordem", sa.Integer(), nullable=False),
        sa.Column("concluido_em", sa.DateTime(), nullable=True),
        _fk("projeto_id", "projeto", "marco"),
    )
    op.create_index("ix_marco_projeto_id", "marco", ["projeto_id"])

    op.create_table(
        "card",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("projeto_id", sa.Integer(), nullable=False),
        sa.Column("numero", sa.Integer(), nullable=False),
        sa.Column("marco_id", sa.Integer(), nullable=True),
        sa.Column("tipo", sa.String(16), nullable=False),
        sa.Column("titulo", sa.String(200), nullable=False),
        sa.Column("descricao", sa.String(), nullable=False),
        sa.Column("coluna", sa.String(16), nullable=False),
        sa.Column("posicao", sa.Integer(), nullable=False),
        sa.Column("autor", sa.String(16), nullable=False),
        sa.Column("agente_atual", sa.String(16), nullable=True),
        sa.Column("changelog_linha", sa.String(), nullable=True),
        sa.Column("changelog_confirmado", sa.Boolean(), nullable=False),
        sa.Column("criado_em", sa.DateTime(), nullable=False),
        sa.Column("iniciado_em", sa.DateTime(), nullable=True),
        sa.Column("em_testes_em", sa.DateTime(), nullable=True),
        sa.Column("concluido_em", sa.DateTime(), nullable=True),
        sa.Column("reaberto_vezes", sa.Integer(), nullable=False),
        _fk("projeto_id", "projeto", "card"),
        _fk("marco_id", "marco", "card", ao_excluir="SET NULL"),
        sa.UniqueConstraint("projeto_id", "numero", name="uq_card_projeto_id_numero"),
    )
    op.create_index("ix_card_projeto_id", "card", ["projeto_id"])
    op.create_index("ix_card_marco_id", "card", ["marco_id"])

    op.create_table(
        "bug",
        sa.Column("card_id", sa.Integer(), primary_key=True),
        sa.Column("severidade", sa.String(8), nullable=False),
        sa.Column("passos", sa.String(), nullable=False),
        sa.Column("esperado", sa.String(), nullable=False),
        sa.Column("obtido", sa.String(), nullable=False),
        sa.Column("causa", sa.String(), nullable=True),
        _fk("card_id", "card", "bug"),
    )

    op.create_table(
        "anexo",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("card_id", sa.Integer(), nullable=False),
        sa.Column("arquivo", sa.String(80), nullable=False),
        sa.Column("mime", sa.String(40), nullable=False),
        sa.Column("criado_em", sa.DateTime(), nullable=False),
        _fk("card_id", "card", "anexo"),
    )
    op.create_index("ix_anexo_card_id", "anexo", ["card_id"])

    op.create_table(
        "evento",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("projeto_id", sa.Integer(), nullable=True),
        sa.Column("card_id", sa.Integer(), nullable=True),
        sa.Column("ator", sa.String(16), nullable=False),
        sa.Column("tipo", sa.String(40), nullable=False),
        sa.Column("texto", sa.String(), nullable=False),
        sa.Column("em", sa.DateTime(), nullable=False),
        _fk("projeto_id", "projeto", "evento"),
        _fk("card_id", "card", "evento", ao_excluir="SET NULL"),
    )
    op.create_index("ix_evento_projeto_id", "evento", ["projeto_id"])
    op.create_index("ix_evento_card_id", "evento", ["card_id"])
    op.create_index("ix_evento_em", "evento", ["em"])


def downgrade() -> None:
    for tabela in ("evento", "anexo", "bug", "card", "marco", "projeto", "workspace"):
        op.drop_table(tabela)
