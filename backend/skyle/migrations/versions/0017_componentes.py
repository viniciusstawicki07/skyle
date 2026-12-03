# SPDX-License-Identifier: AGPL-3.0-or-later
"""Projetos multirepo: componentes (fase 15, #51).

Cria `componente` e transforma cada projeto existente num projeto com um componente só,
com a pasta, o repositório, o manifesto, a versão e o tipo do projeto: nada muda na
interface. Cards, commits ligados e trechos de tempo ganham a etiqueta opcional do
componente; marcos, a versão-alvo por componente; e a leitura do git passa a ser por
componente. Antes, a migração guarda uma cópia do banco em `backups/`.

Revisão: 0017
Anterior: 0016
Criada em: 2026-10-14
"""

from alembic import op
import sqlalchemy as sa

revision = "0017"
down_revision = "0016"
branch_labels = None
depends_on = None


def _coluna_componente(tabela: str) -> None:
    # ADD COLUMN com REFERENCES, sem recriar a tabela: `card` tem os gatilhos da busca
    # (0014), que o modo batch do Alembic quebraria ao renomear a tabela temporária.
    op.execute(
        f"ALTER TABLE {tabela} ADD COLUMN componente_id INTEGER "
        "REFERENCES componente (id) ON DELETE SET NULL"
    )
    op.create_index(f"ix_{tabela}_componente_id", tabela, ["componente_id"])


def upgrade() -> None:
    op.create_table(
        "componente",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("projeto_id", sa.Integer(), nullable=False),
        sa.Column("nome", sa.String(length=64), nullable=False),
        sa.Column("ordem", sa.Integer(), nullable=False),
        sa.Column("tipo", sa.String(length=16), nullable=False),
        sa.Column("pasta_container", sa.String(), nullable=True),
        sa.Column("pasta_host", sa.String(), nullable=True),
        sa.Column("repo_url", sa.String(), nullable=True),
        sa.Column("manifesto_versao", sa.String(length=200), nullable=True),
        sa.Column("versao", sa.String(length=40), nullable=True),
        sa.Column("criado_em", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(
            ["projeto_id"], ["projeto.id"], name="fk_componente_projeto_id_projeto",
            ondelete="CASCADE",
        ),
        sa.UniqueConstraint("projeto_id", "nome", name="uq_componente_projeto_id_nome"),
    )
    op.create_index("ix_componente_projeto_id", "componente", ["projeto_id"])
    op.execute(
        """
        INSERT INTO componente (projeto_id, nome, ordem, tipo, pasta_container, pasta_host,
                                repo_url, manifesto_versao, versao, criado_em)
        SELECT id, slug, 0, tipo, pasta_container, pasta_host, repo_url, manifesto_versao,
               versao, criado_em
        FROM projeto
        """
    )
    for tabela in ("card", "commit_card", "uso_tempo"):
        _coluna_componente(tabela)
    op.execute(
        """
        UPDATE commit_card SET componente_id = (
            SELECT componente.id FROM componente WHERE componente.projeto_id = commit_card.projeto_id
        )
        """
    )
    op.add_column(
        "marco",
        sa.Column("versoes_componentes", sa.String(), nullable=False, server_default="{}"),
    )
    # A leitura do git passa a ser por componente: o último hash lido de cada projeto
    # vai para o componente único dele (a varredura segue incremental, sem reler tudo).
    op.create_table(
        "leitura_git_nova",
        sa.Column("componente_id", sa.Integer(), primary_key=True),
        sa.Column("ultimo_hash", sa.String(length=64), nullable=False),
        sa.Column("lido_em", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(
            ["componente_id"], ["componente.id"],
            name="fk_leitura_git_componente_id_componente", ondelete="CASCADE",
        ),
    )
    op.execute(
        """
        INSERT INTO leitura_git_nova (componente_id, ultimo_hash, lido_em)
        SELECT componente.id, leitura_git.ultimo_hash, leitura_git.lido_em
        FROM leitura_git JOIN componente ON componente.projeto_id = leitura_git.projeto_id
        """
    )
    op.drop_table("leitura_git")
    op.rename_table("leitura_git_nova", "leitura_git")


def downgrade() -> None:
    op.create_table(
        "leitura_git_antiga",
        sa.Column("projeto_id", sa.Integer(), primary_key=True),
        sa.Column("ultimo_hash", sa.String(length=64), nullable=False),
        sa.Column("lido_em", sa.DateTime(), nullable=False),
    )
    op.execute(
        """
        INSERT OR IGNORE INTO leitura_git_antiga (projeto_id, ultimo_hash, lido_em)
        SELECT componente.projeto_id, leitura_git.ultimo_hash, leitura_git.lido_em
        FROM leitura_git JOIN componente ON componente.id = leitura_git.componente_id
        """
    )
    op.drop_table("leitura_git")
    op.rename_table("leitura_git_antiga", "leitura_git")
    op.drop_column("marco", "versoes_componentes")
    for tabela in ("uso_tempo", "commit_card", "card"):
        op.drop_index(f"ix_{tabela}_componente_id", tabela)
        op.drop_column(tabela, "componente_id")
    op.drop_table("componente")
