# SPDX-License-Identifier: AGPL-3.0-or-later
"""Índice FTS5 para a busca global.

Revisão: 0014
Anterior: 0013
Criada em: 2026-10-13
"""

from alembic import op

revision = "0014"
down_revision = "0013"
branch_labels = None
depends_on = None


_CRIAR_DOCUMENTOS = """
CREATE TABLE busca_documentos (
    id INTEGER PRIMARY KEY,
    tipo TEXT NOT NULL CHECK (tipo IN ('projeto', 'card', 'bug')),
    registro_id INTEGER NOT NULL,
    projeto_id INTEGER NOT NULL,
    projeto_slug TEXT NOT NULL,
    projeto_nome TEXT NOT NULL,
    numero INTEGER,
    titulo TEXT NOT NULL,
    descricao TEXT NOT NULL,
    contexto TEXT NOT NULL
)
"""

_CRIAR_INDICE_FTS = """
CREATE VIRTUAL TABLE busca_fts USING fts5(
    titulo,
    descricao,
    contexto,
    content='busca_documentos',
    content_rowid='id',
    tokenize='unicode61 remove_diacritics 2',
    prefix='2 3 4'
)
"""

_CRIAR_INDICE_TRIGRAMA = """
CREATE VIRTUAL TABLE busca_trigramas USING fts5(
    titulo,
    descricao,
    contexto,
    content='busca_documentos',
    content_rowid='id',
    tokenize='trigram remove_diacritics 1'
)
"""

_TRIGGERS_INDICES = (
    """
    CREATE TRIGGER busca_documentos_ai AFTER INSERT ON busca_documentos BEGIN
        INSERT INTO busca_fts(rowid, titulo, descricao, contexto)
        VALUES (NEW.id, NEW.titulo, NEW.descricao, NEW.contexto);
        INSERT INTO busca_trigramas(rowid, titulo, descricao, contexto)
        VALUES (NEW.id, NEW.titulo, NEW.descricao, NEW.contexto);
    END
    """,
    """
    CREATE TRIGGER busca_documentos_au AFTER UPDATE ON busca_documentos BEGIN
        INSERT INTO busca_fts(busca_fts, rowid, titulo, descricao, contexto)
        VALUES ('delete', OLD.id, OLD.titulo, OLD.descricao, OLD.contexto);
        INSERT INTO busca_trigramas(busca_trigramas, rowid, titulo, descricao, contexto)
        VALUES ('delete', OLD.id, OLD.titulo, OLD.descricao, OLD.contexto);
        INSERT INTO busca_fts(rowid, titulo, descricao, contexto)
        VALUES (NEW.id, NEW.titulo, NEW.descricao, NEW.contexto);
        INSERT INTO busca_trigramas(rowid, titulo, descricao, contexto)
        VALUES (NEW.id, NEW.titulo, NEW.descricao, NEW.contexto);
    END
    """,
    """
    CREATE TRIGGER busca_documentos_ad AFTER DELETE ON busca_documentos BEGIN
        INSERT INTO busca_fts(busca_fts, rowid, titulo, descricao, contexto)
        VALUES ('delete', OLD.id, OLD.titulo, OLD.descricao, OLD.contexto);
        INSERT INTO busca_trigramas(busca_trigramas, rowid, titulo, descricao, contexto)
        VALUES ('delete', OLD.id, OLD.titulo, OLD.descricao, OLD.contexto);
    END
    """,
)

_TRIGGERS_FONTES = (
    """
    CREATE TRIGGER busca_projeto_ai AFTER INSERT ON projeto BEGIN
        INSERT INTO busca_documentos(
            id, tipo, registro_id, projeto_id, projeto_slug, projeto_nome,
            numero, titulo, descricao, contexto
        ) VALUES (
            NEW.id, 'projeto', NEW.id, NEW.id, NEW.slug, NEW.nome,
            NULL, NEW.nome, COALESCE(NEW.descricao, ''), NEW.slug
        );
    END
    """,
    """
    CREATE TRIGGER busca_projeto_au AFTER UPDATE OF nome, slug, descricao ON projeto BEGIN
        UPDATE busca_documentos
        SET projeto_slug = NEW.slug,
            projeto_nome = NEW.nome,
            titulo = NEW.nome,
            descricao = COALESCE(NEW.descricao, ''),
            contexto = NEW.slug
        WHERE id = NEW.id;
        UPDATE busca_documentos
        SET projeto_slug = NEW.slug,
            projeto_nome = NEW.nome,
            contexto = NEW.nome || ' ' || NEW.slug || ' #' || numero || ' ' || numero
        WHERE projeto_id = NEW.id AND id <> NEW.id;
    END
    """,
    """
    CREATE TRIGGER busca_projeto_ad AFTER DELETE ON projeto BEGIN
        DELETE FROM busca_documentos WHERE id = OLD.id;
    END
    """,
    """
    CREATE TRIGGER busca_card_ai AFTER INSERT ON card BEGIN
        INSERT INTO busca_documentos(
            id, tipo, registro_id, projeto_id, projeto_slug, projeto_nome,
            numero, titulo, descricao, contexto
        )
        SELECT
            -NEW.id,
            CASE WHEN NEW.tipo = 'bug' THEN 'bug' ELSE 'card' END,
            NEW.id,
            p.id,
            p.slug,
            p.nome,
            NEW.numero,
            NEW.titulo,
            TRIM(COALESCE(NEW.descricao, '') || ' ' || COALESCE(b.passos, '') || ' ' ||
                 COALESCE(b.esperado, '') || ' ' || COALESCE(b.obtido, '') || ' ' ||
                 COALESCE(b.causa, '')),
            p.nome || ' ' || p.slug || ' #' || NEW.numero || ' ' || NEW.numero
        FROM projeto AS p
        LEFT JOIN bug AS b ON b.card_id = NEW.id
        WHERE p.id = NEW.projeto_id;
    END
    """,
    """
    CREATE TRIGGER busca_card_au
    AFTER UPDATE OF id, projeto_id, numero, tipo, titulo, descricao ON card BEGIN
        DELETE FROM busca_documentos WHERE id = -OLD.id;
        INSERT INTO busca_documentos(
            id, tipo, registro_id, projeto_id, projeto_slug, projeto_nome,
            numero, titulo, descricao, contexto
        )
        SELECT
            -NEW.id,
            CASE WHEN NEW.tipo = 'bug' THEN 'bug' ELSE 'card' END,
            NEW.id,
            p.id,
            p.slug,
            p.nome,
            NEW.numero,
            NEW.titulo,
            TRIM(COALESCE(NEW.descricao, '') || ' ' || COALESCE(b.passos, '') || ' ' ||
                 COALESCE(b.esperado, '') || ' ' || COALESCE(b.obtido, '') || ' ' ||
                 COALESCE(b.causa, '')),
            p.nome || ' ' || p.slug || ' #' || NEW.numero || ' ' || NEW.numero
        FROM projeto AS p
        LEFT JOIN bug AS b ON b.card_id = NEW.id
        WHERE p.id = NEW.projeto_id;
    END
    """,
    """
    CREATE TRIGGER busca_card_ad AFTER DELETE ON card BEGIN
        DELETE FROM busca_documentos WHERE id = -OLD.id;
    END
    """,
    """
    CREATE TRIGGER busca_bug_ai AFTER INSERT ON bug BEGIN
        DELETE FROM busca_documentos WHERE id = -NEW.card_id;
        INSERT INTO busca_documentos(
            id, tipo, registro_id, projeto_id, projeto_slug, projeto_nome,
            numero, titulo, descricao, contexto
        )
        SELECT
            -c.id,
            CASE WHEN c.tipo = 'bug' THEN 'bug' ELSE 'card' END,
            c.id,
            p.id,
            p.slug,
            p.nome,
            c.numero,
            c.titulo,
            TRIM(COALESCE(c.descricao, '') || ' ' || COALESCE(b.passos, '') || ' ' ||
                 COALESCE(b.esperado, '') || ' ' || COALESCE(b.obtido, '') || ' ' ||
                 COALESCE(b.causa, '')),
            p.nome || ' ' || p.slug || ' #' || c.numero || ' ' || c.numero
        FROM card AS c
        JOIN projeto AS p ON p.id = c.projeto_id
        LEFT JOIN bug AS b ON b.card_id = c.id
        WHERE c.id = NEW.card_id;
    END
    """,
    """
    CREATE TRIGGER busca_bug_au AFTER UPDATE ON bug BEGIN
        DELETE FROM busca_documentos WHERE id = -OLD.card_id;
        DELETE FROM busca_documentos WHERE id = -NEW.card_id;
        INSERT INTO busca_documentos(
            id, tipo, registro_id, projeto_id, projeto_slug, projeto_nome,
            numero, titulo, descricao, contexto
        )
        SELECT
            -c.id,
            CASE WHEN c.tipo = 'bug' THEN 'bug' ELSE 'card' END,
            c.id,
            p.id,
            p.slug,
            p.nome,
            c.numero,
            c.titulo,
            TRIM(COALESCE(c.descricao, '') || ' ' || COALESCE(b.passos, '') || ' ' ||
                 COALESCE(b.esperado, '') || ' ' || COALESCE(b.obtido, '') || ' ' ||
                 COALESCE(b.causa, '')),
            p.nome || ' ' || p.slug || ' #' || c.numero || ' ' || c.numero
        FROM card AS c
        JOIN projeto AS p ON p.id = c.projeto_id
        LEFT JOIN bug AS b ON b.card_id = c.id
        WHERE c.id = OLD.card_id AND OLD.card_id <> NEW.card_id;
        INSERT INTO busca_documentos(
            id, tipo, registro_id, projeto_id, projeto_slug, projeto_nome,
            numero, titulo, descricao, contexto
        )
        SELECT
            -c.id,
            CASE WHEN c.tipo = 'bug' THEN 'bug' ELSE 'card' END,
            c.id,
            p.id,
            p.slug,
            p.nome,
            c.numero,
            c.titulo,
            TRIM(COALESCE(c.descricao, '') || ' ' || COALESCE(b.passos, '') || ' ' ||
                 COALESCE(b.esperado, '') || ' ' || COALESCE(b.obtido, '') || ' ' ||
                 COALESCE(b.causa, '')),
            p.nome || ' ' || p.slug || ' #' || c.numero || ' ' || c.numero
        FROM card AS c
        JOIN projeto AS p ON p.id = c.projeto_id
        LEFT JOIN bug AS b ON b.card_id = c.id
        WHERE c.id = NEW.card_id;
    END
    """,
    """
    CREATE TRIGGER busca_bug_ad AFTER DELETE ON bug BEGIN
        DELETE FROM busca_documentos WHERE id = -OLD.card_id;
        INSERT INTO busca_documentos(
            id, tipo, registro_id, projeto_id, projeto_slug, projeto_nome,
            numero, titulo, descricao, contexto
        )
        SELECT
            -c.id,
            CASE WHEN c.tipo = 'bug' THEN 'bug' ELSE 'card' END,
            c.id,
            p.id,
            p.slug,
            p.nome,
            c.numero,
            c.titulo,
            COALESCE(c.descricao, ''),
            p.nome || ' ' || p.slug || ' #' || c.numero || ' ' || c.numero
        FROM card AS c
        JOIN projeto AS p ON p.id = c.projeto_id
        WHERE c.id = OLD.card_id;
    END
    """,
)


def upgrade() -> None:
    """Cria os índices auxiliares e os preenche sem alterar os registros de origem."""
    op.execute(_CRIAR_DOCUMENTOS)
    op.execute(_CRIAR_INDICE_FTS)
    op.execute(_CRIAR_INDICE_TRIGRAMA)
    for trigger in _TRIGGERS_INDICES:
        op.execute(trigger)
    for trigger in _TRIGGERS_FONTES:
        op.execute(trigger)

    op.execute(
        """
        INSERT INTO busca_documentos(
            id, tipo, registro_id, projeto_id, projeto_slug, projeto_nome,
            numero, titulo, descricao, contexto
        )
        SELECT
            p.id, 'projeto', p.id, p.id, p.slug, p.nome,
            NULL, p.nome, COALESCE(p.descricao, ''), p.slug
        FROM projeto AS p
        """
    )
    op.execute(
        """
        INSERT INTO busca_documentos(
            id, tipo, registro_id, projeto_id, projeto_slug, projeto_nome,
            numero, titulo, descricao, contexto
        )
        SELECT
            -c.id,
            CASE WHEN c.tipo = 'bug' THEN 'bug' ELSE 'card' END,
            c.id,
            p.id,
            p.slug,
            p.nome,
            c.numero,
            c.titulo,
            TRIM(COALESCE(c.descricao, '') || ' ' || COALESCE(b.passos, '') || ' ' ||
                 COALESCE(b.esperado, '') || ' ' || COALESCE(b.obtido, '') || ' ' ||
                 COALESCE(b.causa, '')),
            p.nome || ' ' || p.slug || ' #' || c.numero || ' ' || c.numero
        FROM card AS c
        JOIN projeto AS p ON p.id = c.projeto_id
        LEFT JOIN bug AS b ON b.card_id = c.id
        """
    )


def downgrade() -> None:
    """Remove os índices da busca sem alterar projetos, cards ou bugs."""
    for nome in (
        "busca_bug_ad",
        "busca_bug_au",
        "busca_bug_ai",
        "busca_card_ad",
        "busca_card_au",
        "busca_card_ai",
        "busca_projeto_ad",
        "busca_projeto_au",
        "busca_projeto_ai",
        "busca_documentos_ad",
        "busca_documentos_au",
        "busca_documentos_ai",
    ):
        op.execute(f"DROP TRIGGER {nome}")
    op.execute("DROP TABLE busca_trigramas")
    op.execute("DROP TABLE busca_fts")
    op.execute("DROP TABLE busca_documentos")
