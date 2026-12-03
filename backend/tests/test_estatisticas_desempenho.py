# SPDX-License-Identifier: AGPL-3.0-or-later
"""Estatísticas gerais no Windows (#143): o banco em WAL no desktop e o resumo diário que
lê o agregado em vez de recortar todos os trechos."""

# pylint: disable=redefined-outer-name


from fastapi.testclient import TestClient


def test_desktop_usa_wal_e_o_docker_nao(api: TestClient, desktop: TestClient):
    """#143: no desktop as leituras não esperam a coleta gravar; no Docker, modo padrão."""
    with desktop.app.state.engine.connect() as conexao:
        assert conexao.exec_driver_sql("PRAGMA journal_mode").scalar() == "wal"
    with api.app.state.engine.connect() as conexao:
        assert conexao.exec_driver_sql("PRAGMA journal_mode").scalar() == "delete"


def test_resumo_diario_usa_o_agregado_e_bate_com_os_trechos(api: TestClient, projeto: dict):
    """#143: dias inteiros vêm do agregado diário; só o começo e o fim recortam trechos."""
    # pylint: disable=import-outside-toplevel,protected-access,too-many-locals
    from datetime import UTC, datetime, timedelta

    from sqlmodel import Session

    from apoio_estatisticas import uso_tempo_teste as uso_tempo
    from skyle.api import estatisticas_gerais_visual as visual
    from skyle.estatisticas_diarias import reconstruir_diarios

    agora = datetime.now(UTC)
    with Session(api.app.state.engine) as sessao:
        for dias, horas, parte in ((9, 3, "modelo"), (5, 30, "ferramenta"), (2, 1, "usuario"),
                                   (1, 2, "pausa"), (0, 0.5, "modelo")):
            inicio = agora - timedelta(days=dias, hours=1)
            sessao.add(uso_tempo(inicio, inicio + timedelta(hours=horas), parte=parte,
                                 projeto_id=projeto["id"]))
        sessao.commit()
        reconstruir_diarios(sessao)
        sessao.commit()
        desde = agora - timedelta(days=10)
        janelas, inicio = [], desde
        while inicio < agora:
            fim = min(inicio.replace(hour=0, minute=0, second=0, microsecond=0)
                      + timedelta(days=1), agora)
            janelas.append((inicio, fim, len(janelas)))
            inicio = fim
        for ids, fora in (([projeto["id"]], False), ([projeto["id"]], True), ([], True)):
            cru = visual._tempo_cru(sessao, janelas, ids, fora)
            novo = visual._tempo_diario(sessao, janelas, ids, fora)
            assert set(cru) == set(novo)
            for indice, segundos in cru.items():
                assert abs(novo[indice] - segundos) < 0.01  # julianday tem resolução de ~0,1 ms
        assert sum(visual._tempo_diario(sessao, janelas, [projeto["id"]], False).values()) > 0
