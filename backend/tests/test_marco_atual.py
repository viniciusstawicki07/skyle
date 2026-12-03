# SPDX-License-Identifier: AGPL-3.0-or-later
"""Seleção persistente do marco atual e migration 0018."""

from pathlib import Path

import pytest
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session

from apoio_estatisticas import configurar_downgrade, executar_downgrade
from skyle.config import Ambiente
from skyle.db import copiar_banco, criar_engine, migrar
from skyle.models import Ator, Bug, Coluna, TipoCard, Workspace


# pylint: disable=too-many-statements
def test_migracao_0018_preserva_marco_legado_e_downgrade_integro(
    tmp_path: Path,
) -> None:
    ambiente = Ambiente(data_dir=tmp_path / "dados", static_dir=tmp_path / "interface")
    engine = criar_engine(ambiente)
    migrar(engine, "0017")

    with Session(engine) as sessao:
        workspace = Workspace(nome="W", cor="#2BB7A8")
        sessao.add(workspace)
        sessao.flush()
        # A fixture usa o schema 0017, anterior às preferências opcionais.
        projetos = [
            sessao.execute(text("""
                INSERT INTO projeto (
                    workspace_id, slug, nome, descricao, tipo, modo, ultimo_numero_card, criado_em
                ) VALUES (:workspace, :slug, :slug, '', 'web', 'pasta', 0, '2026-10-20')
                RETURNING id
            """), {'workspace': workspace.id, 'slug': slug}).scalar_one()
            for slug in ("com-abertos", "todos-concluidos")
        ]
        conexao = sessao.connection()
        conexao.execute(
            text(
                "INSERT INTO marco (id, projeto_id, nome, versao_alvo, "
                "versoes_componentes, ordem, concluido_em) "
                "VALUES (:id, :projeto, :nome, NULL, '{}', :ordem, :concluido)"
            ),
            [
                {
                    "id": 1,
                    "projeto": projetos[0],
                    "nome": "Antigo",
                    "ordem": 5,
                    "concluido": None,
                },
                {
                    "id": 2,
                    "projeto": projetos[0],
                    "nome": "Primeiro",
                    "ordem": 1,
                    "concluido": None,
                },
                {
                    "id": 3,
                    "projeto": projetos[0],
                    "nome": "Fechado",
                    "ordem": 0,
                    "concluido": "2026-10-20",
                },
                {
                    "id": 4,
                    "projeto": projetos[1],
                    "nome": "Concluído",
                    "ordem": 0,
                    "concluido": "2026-10-20",
                },
            ],
        )
        # O schema 0017 não tem as colunas da fase 23 (testar, motivo_reabertura).
        card_id = conexao.execute(text("""
            INSERT INTO card (
                projeto_id, numero, marco_id, tipo, titulo, descricao, coluna, posicao,
                autor, changelog_confirmado, changelog_dispensado, criado_em, reaberto_vezes
            ) VALUES (:projeto, 1, 2, :tipo, 'Card ligado', '', :coluna, 0, :autor, 0, 0,
                      '2026-10-20', 0)
            RETURNING id
        """), {
            "projeto": projetos[0], "tipo": TipoCard.TAREFA.value,
            "coluna": Coluna.TODO.value, "autor": Ator.VOCE.value,
        }).scalar_one()
        sessao.add(Bug(card_id=card_id))
        sessao.commit()

    migrar(engine, "0018")
    assert list((ambiente.data_dir / "backups").glob("antes-0017-0018-*.sqlite"))
    with Session(engine) as sessao:
        # Leitura crua: o schema 0018 não tem a coluna `sugestao_dispensada` (fase 23).
        marcos = sessao.execute(text("SELECT id, atual FROM marco ORDER BY id")).all()
        assert [(marco_id, bool(atual)) for marco_id, atual in marcos] == [
            (1, False), (2, True), (3, False), (4, False)
        ]
        numero, marco_id = sessao.execute(text("SELECT numero, marco_id FROM card")).one()
        assert (numero, marco_id) == (1, 2)
        assert sessao.get(Bug, card_id) is not None
    with engine.connect() as conexao:
        indices = {indice["name"] for indice in inspect(conexao).get_indexes("marco")}
        assert "uq_marco_atual_por_projeto" in indices
        assert conexao.exec_driver_sql("PRAGMA integrity_check").scalar_one() == "ok"
        assert conexao.exec_driver_sql("PRAGMA foreign_key_check").all() == []
    with pytest.raises(IntegrityError):
        with engine.begin() as conexao:
            conexao.exec_driver_sql("UPDATE marco SET atual = 1 WHERE id = 1")

    with engine.connect() as conexao:
        config = configurar_downgrade(conexao)
        backup = copiar_banco(conexao, "antes-0018-0017")
        assert backup is not None and backup.is_file()
        executar_downgrade(conexao, config, "0017")
    assert list((ambiente.data_dir / "backups").glob("antes-0018-0017-*.sqlite"))
    with engine.connect() as conexao:
        assert "atual" not in {coluna["name"] for coluna in inspect(conexao).get_columns("marco")}
        assert conexao.exec_driver_sql("PRAGMA integrity_check").scalar_one() == "ok"
        assert conexao.exec_driver_sql("PRAGMA foreign_key_check").all() == []
        assert (
            conexao.exec_driver_sql("SELECT version_num FROM alembic_version").scalar_one()
            == "0017"
        )
        assert conexao.exec_driver_sql(
            "SELECT id, nome, ordem FROM marco ORDER BY id"
        ).all() == [
            (1, "Antigo", 5),
            (2, "Primeiro", 1),
            (3, "Fechado", 0),
            (4, "Concluído", 0),
        ]
        assert conexao.exec_driver_sql("SELECT marco_id FROM card").scalar_one() == 2
        assert conexao.exec_driver_sql("SELECT count(*) FROM bug").scalar_one() == 1
    engine.dispose()
