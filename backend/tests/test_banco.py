# SPDX-License-Identifier: AGPL-3.0-or-later
"""Banco, migrações e token de acesso."""

import logging
import sqlite3
from datetime import datetime

import pytest
import sqlalchemy as sa
from alembic.script import ScriptDirectory
from fastapi.testclient import TestClient
from sqlalchemy import inspect, text
from sqlmodel import Session, select

from skyle.app import criar_app
from skyle.config import Ambiente
from skyle.db import PASTA_MIGRACOES, criar_engine, migrar
from skyle.models import (
    Anexo,
    Ator,
    Bug,
    Card,
    Config,
    Evento,
    IntervaloPresenca,
    ModoProjeto,
    Projeto,
    TipoCard,
    TipoProjeto,
    Workspace,
    agora,
)
from skyle.seguranca import CHAVE_TOKEN, garantir_token


def _token_salvo(ambiente: Ambiente) -> str | None:
    engine = criar_engine(ambiente)
    with Session(engine) as sessao:
        item = sessao.get(Config, CHAVE_TOKEN)
        valor = item.valor if item else None
    engine.dispose()
    return valor


def test_inicializacao_cria_banco_e_aplica_migracoes(ambiente: Ambiente) -> None:
    with TestClient(criar_app(ambiente)):
        pass

    assert ambiente.db_path.is_file()
    engine = criar_engine(ambiente)
    with engine.connect() as conexao:
        tabelas = set(inspect(conexao).get_table_names())
        revisao = conexao.execute(text("SELECT version_num FROM alembic_version")).scalar()
    engine.dispose()
    assert revisao == ScriptDirectory(str(PASTA_MIGRACOES)).get_current_head()
    assert tabelas >= {
        "config",
        "workspace",
        "projeto",
        "marco",
        "card",
        "bug",
        "anexo",
        "evento",
        "intervalo_presenca",
        "passo_card",
        "commit_card",
        "leitura_git",
    }


def test_chaves_estrangeiras_ativas(ambiente: Ambiente) -> None:
    engine = criar_engine(ambiente)
    with engine.connect() as conexao:
        ativas = conexao.execute(text("PRAGMA foreign_keys")).scalar()
    engine.dispose()
    assert ativas == 1


def test_token_gerado_na_primeira_execucao_e_mantido_depois(
    ambiente: Ambiente, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.WARNING, logger="skyle"):
        with TestClient(criar_app(ambiente)):
            pass
    primeiro = _token_salvo(ambiente)

    assert primeiro is not None and len(primeiro) >= 40
    assert "Token de acesso gerado" in caplog.text

    caplog.clear()
    with caplog.at_level(logging.WARNING, logger="skyle"):
        with TestClient(criar_app(ambiente)):
            pass

    assert _token_salvo(ambiente) == primeiro
    assert "Token de acesso gerado" not in caplog.text


# pylint: disable=too-many-locals  # fixture de migração precisa de relações completas
def _inserir(conexao, tabela: str, **valores) -> int:
    """INSERT no esquema da revisão atual do banco (não no dos modelos de hoje).

    Colunas obrigatórias sem valor padrão recebem um neutro: 0, "", falso ou agora.
    """
    refletida = sa.Table(tabela, sa.MetaData(), autoload_with=conexao)
    for coluna in refletida.columns:
        if coluna.name in valores or coluna.nullable or coluna.primary_key:
            continue
        if coluna.server_default is not None:
            continue
        tipo = coluna.type.python_type
        valores[coluna.name] = agora().replace(tzinfo=None) if tipo is datetime else tipo()
    return conexao.execute(sa.insert(refletida).values(**valores)).inserted_primary_key[0]


def test_migracao_vincula_cards_antigos_e_preserva_registros_filhos(tmp_path) -> None:
    ambiente = Ambiente(data_dir=tmp_path / "migracao", static_dir=tmp_path / "interface")
    engine = criar_engine(ambiente)
    migrar(engine, "0003")

    with engine.begin() as conexao:
        workspace = _inserir(conexao, "workspace", nome="Pessoal", cor="#2BB7A8")
        projeto = _inserir(
            conexao, "projeto", workspace_id=workspace, slug="com-marcos", nome="Com marcos",
            tipo="web", modo="pasta",
        )
        projeto_sem_marco_aberto = _inserir(
            conexao, "projeto", workspace_id=workspace, slug="sem-marco-aberto",
            nome="Sem marco aberto", tipo="web", modo="pasta",
        )
        _inserir(conexao, "marco", projeto_id=projeto, nome="v0", ordem=0, concluido_em=agora())
        primeiro_aberto = _inserir(conexao, "marco", projeto_id=projeto, nome="v1", ordem=1)
        empate_por_id = _inserir(conexao, "marco", projeto_id=projeto, nome="v1b", ordem=1)
        _inserir(
            conexao, "marco", projeto_id=projeto_sem_marco_aberto, nome="v0",
            concluido_em=agora(),
        )
        card_antigo = _inserir(
            conexao, "card", projeto_id=projeto, numero=1, marco_id=None, tipo="bug",
            titulo="Bug antigo", coluna="todo", autor="voce",
        )
        card_com_marco = _inserir(
            conexao, "card", projeto_id=projeto, numero=2, marco_id=empate_por_id,
            tipo="tarefa", titulo="Marco preservado", coluna="todo", autor="voce",
        )
        card_sem_opcao = _inserir(
            conexao, "card", projeto_id=projeto_sem_marco_aberto, numero=1, marco_id=None,
            tipo="tarefa", titulo="Sem marco aberto", coluna="todo", autor="voce",
        )
        _inserir(conexao, "bug", card_id=card_antigo, severidade="media")
        _inserir(conexao, "anexo", card_id=card_antigo, arquivo="print.png", mime="image/png")
        _inserir(
            conexao, "evento", projeto_id=projeto, card_id=card_antigo, ator="voce",
            tipo="teste_migracao", texto="Filho preservado", em=agora(),
        )
        ids = (card_antigo, card_com_marco, card_sem_opcao, primeiro_aberto, empate_por_id)

    migrar(engine)

    with Session(engine) as sessao:
        antigo, com_marco, sem_opcao = (sessao.get(Card, card_id) for card_id in ids[:3])
        assert antigo.marco_id == ids[3]
        assert com_marco.marco_id == ids[4]
        assert sem_opcao.marco_id is None
        assert sessao.get(Bug, antigo.id) is not None
        assert len(sessao.exec(select(Anexo).where(Anexo.card_id == antigo.id)).all()) == 1
        assert len(sessao.exec(select(Evento).where(Evento.card_id == antigo.id)).all()) == 1
    engine.dispose()


def test_garantir_token_gera_tokens_diferentes_por_banco(tmp_path) -> None:
    tokens = []
    for nome in ("a", "b"):
        engine = criar_engine(Ambiente(data_dir=tmp_path / nome, static_dir=tmp_path))
        migrar(engine)
        with Session(engine) as sessao:
            token, novo = garantir_token(sessao)
            assert novo
            assert garantir_token(sessao) == (token, False)
        engine.dispose()
        tokens.append(token)

    assert tokens[0] != tokens[1]


def test_intervalo_de_presenca_sobrevive_a_exclusao_do_projeto(tmp_path) -> None:
    engine = criar_engine(Ambiente(data_dir=tmp_path, static_dir=tmp_path))
    migrar(engine)

    with Session(engine) as sessao:
        workspace = Workspace(nome="Pessoal", cor="#2BB7A8")
        sessao.add(workspace)
        sessao.flush()
        projeto = Projeto(
            workspace_id=workspace.id,
            slug="presenca",
            nome="Presença",
            tipo=TipoProjeto.WEB,
            modo=ModoProjeto.PASTA,
        )
        sessao.add(projeto)
        sessao.flush()
        card = Card(
            projeto_id=projeto.id,
            numero=1,
            tipo=TipoCard.TAREFA,
            titulo="Card",
            autor=Ator.VOCE,
        )
        sessao.add(card)
        sessao.flush()
        intervalo = IntervaloPresenca(
            projeto_id=projeto.id,
            card_id=card.id,
            agente=Ator.CLAUDE,
            inicio_em=agora(),
            fim_em=agora(),
        )
        sessao.add(intervalo)
        sessao.commit()
        intervalo_id = intervalo.id
        sessao.delete(projeto)
        sessao.commit()

    with Session(engine) as sessao:
        intervalo = sessao.get(IntervaloPresenca, intervalo_id)
        assert intervalo is not None
        assert intervalo.projeto_id is None
        assert intervalo.card_id is None
    engine.dispose()


def test_migracao_0012_para_head_faz_backup_consistente_e_preserva_dados(tmp_path) -> None:
    ambiente = Ambiente(data_dir=tmp_path / "populado", static_dir=tmp_path / "interface")
    engine = criar_engine(ambiente)
    migrar(engine, "0012")
    with Session(engine) as sessao:
        sessao.add(Workspace(nome="Pessoal", cor="#2BB7A8"))
        sessao.commit()

    migrar(engine)

    backups = list((ambiente.data_dir / "backups").glob("antes-0012-*.sqlite"))
    assert len(backups) == 1
    with sqlite3.connect(backups[0]) as copia:
        assert copia.execute("PRAGMA integrity_check").fetchone() == ("ok",)
        assert copia.execute("PRAGMA foreign_key_check").fetchall() == []
        assert copia.execute("SELECT version_num FROM alembic_version").fetchone() == ("0012",)
        assert copia.execute("SELECT nome FROM workspace").fetchall() == [("Pessoal",)]

    with engine.connect() as conexao:
        assert conexao.exec_driver_sql("PRAGMA integrity_check").scalar_one() == "ok"
        assert conexao.exec_driver_sql("PRAGMA foreign_key_check").all() == []
        assert conexao.exec_driver_sql(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='snapshot_atividade'"
        ).first()
    engine.dispose()


def test_migracao_fresh_0001_para_head_nao_cria_backup_inutil(tmp_path) -> None:
    ambiente = Ambiente(data_dir=tmp_path / "novo", static_dir=tmp_path / "interface")
    engine = criar_engine(ambiente)

    migrar(engine)

    assert not (ambiente.data_dir / "backups").exists()
    with engine.connect() as conexao:
        assert conexao.exec_driver_sql("PRAGMA integrity_check").scalar_one() == "ok"
        assert conexao.exec_driver_sql("PRAGMA foreign_key_check").all() == []
        assert conexao.exec_driver_sql(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='snapshot_atividade'"
        ).first()
    engine.dispose()


def test_migracao_checklist_preserva_registros_e_chaves_dos_filhos(tmp_path) -> None:
    ambiente = Ambiente(data_dir=tmp_path / "migracao-checklist", static_dir=tmp_path)
    engine = criar_engine(ambiente)
    migrar(engine, "0005")

    with engine.begin() as conexao:
        workspace = _inserir(conexao, "workspace", nome="Pessoal", cor="#2BB7A8")
        projeto = _inserir(
            conexao, "projeto", workspace_id=workspace, slug="checklist", nome="Checklist",
            tipo="web", modo="pasta",
        )
        card_id = _inserir(
            conexao, "card", projeto_id=projeto, numero=1, tipo="tarefa",
            titulo="Card existente", coluna="todo", autor="voce",
        )
        _inserir(conexao, "bug", card_id=card_id, severidade="media")
        _inserir(conexao, "anexo", card_id=card_id, arquivo="print.png", mime="image/png")
        _inserir(
            conexao, "evento", projeto_id=projeto, card_id=card_id, ator="voce",
            tipo="antes_checklist", texto="Registro existente", em=agora(),
        )
        _inserir(
            conexao, "intervalo_presenca", projeto_id=projeto, card_id=card_id,
            agente="claude", inicio_em=agora(), fim_em=agora(),
        )

    tabelas_filhas = ("bug", "anexo", "evento", "intervalo_presenca")
    with engine.connect() as conexao:
        fks_antes = {
            tabela: tuple(conexao.execute(text(f'PRAGMA foreign_key_list("{tabela}")')).all())
            for tabela in tabelas_filhas
        }

    migrar(engine)

    with engine.connect() as conexao:
        fks_depois = {
            tabela: tuple(conexao.execute(text(f'PRAGMA foreign_key_list("{tabela}")')).all())
            for tabela in tabelas_filhas
        }
        assert fks_depois == fks_antes
        assert conexao.execute(text("SELECT COUNT(*) FROM passo_card")).scalar_one() == 0
        fks_passo = conexao.execute(text('PRAGMA foreign_key_list("passo_card")')).all()
        assert len(fks_passo) == 1
        assert fks_passo[0][2] == "card"
        assert fks_passo[0][6] == "CASCADE"

    with Session(engine) as sessao:
        assert sessao.get(Bug, card_id) is not None
        assert len(sessao.exec(select(Anexo).where(Anexo.card_id == card_id)).all()) == 1
        assert len(sessao.exec(select(Evento).where(Evento.card_id == card_id)).all()) == 1
        assert len(
            sessao.exec(select(IntervaloPresenca).where(IntervaloPresenca.card_id == card_id)).all()
        ) == 1
    engine.dispose()
