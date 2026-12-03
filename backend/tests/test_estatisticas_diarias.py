# SPDX-License-Identifier: AGPL-3.0-or-later
"""Rebuild diário incremental, divisão UTC e faixas de custo."""

# pylint: disable=redefined-outer-name  # padrão das fixtures do pytest

from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import inspect
from sqlmodel import Session, select

from apoio_estatisticas import (
    configurar_downgrade,
    executar_downgrade,
    gravar_uso_tempo,
    uso_mensagem_teste,
    uso_tempo_teste,
)
from skyle.config import Ambiente
from skyle.db import criar_engine, migrar
from skyle.estatisticas_diarias import reconstruir_diarios
from skyle.models import (
    UsoDiarioMensagem,
    UsoDiarioTempo,
    UsoMensagem,
    Projeto,
)
from skyle.uso import religar


def _mensagem(
    api: TestClient,
    projeto_id: int,
    quando: datetime,
    modelo: str | None,
    entrada: int,
) -> None:
    with Session(api.app.state.engine) as sessao:
        sessao.add(
            uso_mensagem_teste(
                projeto_id,
                quando,
                modelo=modelo,
                entrada=entrada,
                saida=10,
                raciocinio=2,
            )
        )
        sessao.commit()


def test_rebuild_completo_e_incremental_eh_idempotente_e_normaliza_nulos(
    api: TestClient, projeto: dict
):
    dia = date(2026, 10, 20)
    quando = datetime(2026, 10, 20, 12, tzinfo=UTC)
    _mensagem(api, projeto["id"], quando, None, 10)
    _mensagem(api, projeto["id"], quando + timedelta(minutes=1), "", 20)

    with Session(api.app.state.engine) as sessao:
        primeiro = reconstruir_diarios(sessao)
        sessao.commit()
        linhas = sessao.exec(select(UsoDiarioMensagem)).all()
        assert primeiro[0] == 1
        assert len(linhas) == 1
        assert linhas[0].dia == dia
        assert linhas[0].modelo == ""
        assert linhas[0].mensagens == 2
        assert linhas[0].entrada == 30

        segundo = reconstruir_diarios(sessao)
        sessao.commit()
        linhas = sessao.exec(select(UsoDiarioMensagem)).all()
        assert segundo == primeiro
        assert len(linhas) == 1
        assert linhas[0].entrada == 30

        parcial = reconstruir_diarios(sessao, desde=dia)
        sessao.commit()
        assert parcial == primeiro


def test_tempo_que_cruza_meia_noite_vira_duas_diarias_sem_perder_sessao(
    api: TestClient, projeto: dict
):
    inicio = datetime(2026, 10, 20, 23, 59, 30, tzinfo=UTC)
    fim = inicio + timedelta(seconds=60)
    gravar_uso_tempo(
        api,
        inicio,
        fim,
        segundos=60,
        parte="usuario",
        motivo="resposta",
        projeto_id=projeto["id"],
        sessao_hash="sessao-abc",
        modelo="modelo-teste",
        esforco="medio",
    )
    with Session(api.app.state.engine) as sessao:
        reconstruir_diarios(sessao)
        sessao.commit()
        linhas = sessao.exec(
            select(UsoDiarioTempo).order_by(UsoDiarioTempo.dia)
        ).all()
        assert [linha.dia for linha in linhas] == [
            date(2026, 10, 20),
            date(2026, 10, 21),
        ]
        assert [linha.segundos for linha in linhas] == [30, 30]
        assert {linha.sessao_hash for linha in linhas} == {"sessao-abc"}

        reconstruir_diarios(sessao, desde=date(2026, 10, 21))
        sessao.commit()
        linhas = sessao.exec(
            select(UsoDiarioTempo).order_by(UsoDiarioTempo.dia)
        ).all()
        assert [linha.segundos for linha in linhas] == [30, 30]


def test_rebuild_de_tokens_atualiza_faixa_depois_de_mudar_limite(
    api: TestClient, projeto: dict
):
    quando = datetime(2026, 10, 20, 12, tzinfo=UTC)
    _mensagem(api, projeto["id"], quando, "modelo-faixas", 2_000)
    preco = {
        "entrada": 1,
        "saida": 1,
        "cache_lido": 1,
        "cache_criado": 1,
        "faixas": [
            {"acima_de": 1_000, "entrada": 0.5, "saida": 0.5},
        ],
    }
    resposta = api.put("/api/uso/precos/modelo-faixas", json=preco)
    assert resposta.status_code == 200, resposta.text
    with Session(api.app.state.engine) as sessao:
        linha = sessao.exec(
            select(UsoDiarioMensagem).where(
                UsoDiarioMensagem.modelo == "modelo-faixas"
            )
        ).one()
        assert linha.faixa == 1_000

    preco["faixas"] = [
        {"acima_de": 500, "entrada": 0.25, "saida": 0.25},
    ]
    resposta = api.put("/api/uso/precos/modelo-faixas", json=preco)
    assert resposta.status_code == 200, resposta.text
    with Session(api.app.state.engine) as sessao:
        linha = sessao.exec(
            select(UsoDiarioMensagem).where(
                UsoDiarioMensagem.modelo == "modelo-faixas"
            )
        ).one()
        assert linha.faixa == 500


def test_religar_sem_commit_em_lotes_rollback_pasta_fk_e_agregado(
    api: TestClient, projeto: dict, monkeypatch
):
    monkeypatch.setattr("skyle.uso.TAMANHO_LOTE", 1)
    quando = datetime(2026, 10, 20, 12, tzinfo=UTC)
    with Session(api.app.state.engine) as sessao:
        alvo = sessao.get(Projeto, projeto["id"])
        alvo.pasta_container = "/repos/antigo"
        alvo.pasta_host = None
        sessao.add(uso_mensagem_teste(None, quando, entrada=17, saida=1, cwd="/repos/novo"))
        sessao.commit()

    with Session(api.app.state.engine) as sessao:
        alvo = sessao.get(Projeto, projeto["id"])
        alvo.pasta_container = "/repos/novo"
        sessao.flush()
        assert religar(sessao, confirmar_lotes=False) == 1
        reconstruir_diarios(sessao)
        sessao.flush()
        assert sessao.exec(select(UsoDiarioMensagem)).one().projeto_id == projeto["id"]
        sessao.rollback()

    with Session(api.app.state.engine) as sessao:
        salvo = sessao.get(Projeto, projeto["id"])
        mensagem = sessao.exec(select(UsoMensagem)).one()
        assert salvo.pasta_container == "/repos/antigo"
        assert mensagem.projeto_id is None
        assert sessao.exec(select(UsoDiarioMensagem)).all() == []


def test_migracao_0019_backfill_normalizado_downgrade_preserva_fontes(tmp_path: Path):
    ambiente = Ambiente(data_dir=tmp_path / "dados", static_dir=tmp_path / "interface")
    engine = criar_engine(ambiente)
    migrar(engine, "0018")
    quando = datetime(2026, 10, 20, 23, 59, 30, tzinfo=UTC)
    token_quando = datetime(2026, 10, 20, 12, tzinfo=UTC)
    with Session(engine) as sessao:
        for indice, modelo in enumerate((None, "")):
            sessao.add(
                uso_mensagem_teste(
                    None,
                    token_quando + timedelta(minutes=indice),
                    chave=f"migracao-token-{indice}",
                    sessao_hash=f"sessao-token-{indice}",
                    modelo=modelo,
                    entrada=10 * (indice + 1),
                    saida=2,
                    raciocinio=1,
                )
            )
        sessao.add(
            uso_tempo_teste(
                quando,
                quando + timedelta(seconds=60),
                chave="migracao-tempo",
                sessao_hash="sessao-tempo",
                segundos=60,
                parte="usuario",
                motivo="resposta",
                projeto_id=None,
                card_id=None,
                modelo="modelo-teste",
                esforco="medio",
            )
        )
        sessao.commit()

    migrar(engine, "0019")
    with Session(engine) as sessao:
        tokens = sessao.exec(select(UsoDiarioMensagem)).all()
        tempos = sessao.exec(select(UsoDiarioTempo).order_by(UsoDiarioTempo.dia)).all()
        assert len(tokens) == 1
        assert tokens[0].modelo == ""
        assert tokens[0].mensagens == 2
        assert tokens[0].entrada == 30
        assert [linha.segundos for linha in tempos] == [30, 30]
    with engine.connect() as conexao:
        indices = {item["name"] for item in inspect(conexao).get_indexes("uso_tempo")}
        assert "ix_uso_tempo_borda_agregado" in indices
        assert "ix_uso_tempo_esforco_sessao" in indices
        assert conexao.exec_driver_sql("PRAGMA integrity_check").scalar_one() == "ok"
        assert conexao.exec_driver_sql("PRAGMA foreign_key_check").all() == []

    with engine.connect() as conexao:
        config = configurar_downgrade(conexao)
        executar_downgrade(conexao, config, "0018")
        tabelas = inspect(conexao).get_table_names()
        assert "uso_diario_mensagem" not in tabelas
        assert "uso_diario_tempo" not in tabelas
        assert conexao.exec_driver_sql("SELECT count(*) FROM uso_mensagem").scalar_one() == 2
        assert conexao.exec_driver_sql("SELECT count(*) FROM uso_tempo").scalar_one() == 1
    engine.dispose()
