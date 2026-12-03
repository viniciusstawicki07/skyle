# SPDX-License-Identifier: AGPL-3.0-or-later
"""Regressão dos gargalos achados no estresse da fase 27 (#165, #166, #167).

Em vez de medir tempo (que varia de máquina para máquina), confere o que causava a
lentidão: consultas a mais, o índice que o SQLite escolhe e o INSERT compilado por lote.
"""

# pylint: disable=redefined-outer-name,line-too-long

import sqlite3
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import event
from sqlmodel import Session, func, select

from skyle.models import UsoMensagem, UsoTempo
from skyle.uso import Registro, gravar


@contextmanager
def _sql(engine):
    """Comandos executados (texto, parâmetros, executemany) enquanto o bloco roda."""
    vistos = []

    def depois(_conn, _cursor, statement, params, _context, executemany):
        vistos.append((statement, params, executemany))

    event.listen(engine, "after_cursor_execute", depois)
    try:
        yield vistos
    finally:
        event.remove(engine, "after_cursor_execute", depois)


def _plano(api: TestClient, sql: str, params) -> str:
    conexao = sqlite3.connect(api.app.state.ambiente.db_path)
    try:
        return " | ".join(linha[-1] for linha in conexao.execute("EXPLAIN QUERY PLAN " + sql, params))
    finally:
        conexao.close()


def _uso_tempo(api: TestClient, projeto_id: int, card_id: int | None, quantos: int = 30) -> None:
    agora = datetime.now(UTC)
    with Session(api.app.state.engine) as sessao:
        for indice in range(quantos):
            inicio = agora - timedelta(days=indice, hours=1)
            sessao.add(UsoTempo(
                fonte="claude", chave=f"t{projeto_id}-{indice}", sessao_hash="s" * 64,
                agente="claude", projeto_id=projeto_id, card_id=card_id, inicio_em=inicio,
                fim_em=inicio + timedelta(minutes=20), segundos=1200, parte="ferramenta",
                executavel="pytest",
            ))
        sessao.commit()


def test_lista_de_projetos_nao_carrega_os_cards_inteiros(api, projeto, novo_card):
    """#165: a ilha só precisa de tipo, coluna e marco; nada de checklist nem descrição."""
    for numero in range(5):
        novo_card(f"Card {numero}", passos=["a", "b"])
    with _sql(api.app.state.engine) as vistos:
        assert api.get("/api/projetos").status_code == 200
    textos = [sql for sql, _, _ in vistos]
    assert not any("FROM passo_card" in sql for sql in textos)
    assert not any("card.descricao" in sql for sql in textos)


def test_agentes_do_card_usam_o_indice_do_card(api, projeto, novo_card):
    """#165: filtrar o uso pelo agente no SQL fazia o SQLite ler o uso inteiro."""
    card = novo_card("Com uso")
    _uso_tempo(api, projeto["id"], card["id"])
    with _sql(api.app.state.engine) as vistos:
        assert api.get(f"/api/projetos/{projeto['slug']}/cards").status_code == 200
    consultas = [(sql, params) for sql, params, _ in vistos if "FROM uso_tempo" in sql]
    assert consultas
    for sql, params in consultas:
        # Com poucos dados o SQLite acerta o índice de qualquer jeito; o que importa é não
        # filtrar pelo agente no SQL, que com muito uso o faz trocar de índice.
        assert "uso_tempo.agente IN" not in sql
        assert "ix_uso_tempo_agente_inicio" not in _plano(api, sql, params)


def test_estatisticas_nao_usam_o_indice_por_agente_nos_trechos(api, projeto):
    """#166: com `agente IN (...)` e só `inicio_em < fim`, o SQLite lia todo o histórico."""
    _uso_tempo(api, projeto["id"], None)
    with _sql(api.app.state.engine) as vistos:
        resposta = api.get("/api/estatisticas-gerais", params={"dias": 30})
    assert resposta.status_code == 200, resposta.text
    trechos = [(sql, params) for sql, params, _ in vistos
               if "FROM uso_tempo" in sql or "JOIN uso_tempo" in sql]
    assert trechos
    for sql, params in trechos:
        assert "ix_uso_tempo_agente_inicio" not in _plano(api, sql, params), sql[:200]
    eventos = [(sql, params) for sql, params, _ in vistos
               if "FROM evento" in sql and "evento.tipo IN" in sql and "projeto_id IN" in sql]
    assert eventos
    for sql, params in eventos:
        assert "ix_evento_projeto_tipo_em" in _plano(api, sql, params)


def test_coleta_grava_cada_lote_com_um_insert_compilado_uma_vez(api):
    """#167: `.values(lista)` montava um INSERT com milhares de parâmetros por lote."""
    agora = datetime.now(UTC)
    registros = [
        Registro(chave=f"m{indice}", sessao_hash="s" * 64, agente="claude", modelo="modelo-teste",
                 em=agora - timedelta(minutes=indice), tokens={"entrada": 10, "saida": 20})
        for indice in range(300)
    ]
    with _sql(api.app.state.engine) as vistos, Session(api.app.state.engine) as sessao:
        gravar(sessao, "claude", registros)
        sessao.commit()
    inserts = [(sql, params, muitos) for sql, params, muitos in vistos if "INSERT INTO uso_mensagem" in sql]
    assert inserts
    # Um comando com os parâmetros de uma linha, executado para a lista (ou em poucos lotes).
    assert all(sql.count("?") < 40 or muitos for sql, _, muitos in inserts)
    with Session(api.app.state.engine) as sessao:
        total = sessao.exec(select(func.count()).select_from(UsoMensagem)).one()  # pylint: disable=not-callable
    assert total == 300
