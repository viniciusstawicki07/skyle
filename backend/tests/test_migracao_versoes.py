# SPDX-License-Identifier: AGPL-3.0-or-later
"""Bancos de cada versão (1.0.0 a 1.5.0) migram para a atual sem perder nem corromper nada.

Os bancos são gerados por `scripts/bancos_de_exemplo.py`, que roda o código de cada tag
com dados sintéticos. Sem as tags no checkout (clone raso), o teste é pulado.
"""

# pylint: disable=redefined-outer-name  # padrão de fixtures do pytest

import runpy
import shutil
import sqlite3
import subprocess
from dataclasses import replace
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from skyle.app import criar_app
from skyle.backup.restaurar import revisoes_conhecidas
from skyle.config import Ambiente

RAIZ = Path(__file__).resolve().parents[2]
GERADOR = runpy.run_path(str(RAIZ / "scripts" / "bancos_de_exemplo.py"))
VERSOES = GERADOR["VERSOES"]


def _tags_disponiveis() -> bool:
    tags = subprocess.run(["git", "tag"], cwd=RAIZ, capture_output=True, text=True, check=False)
    return all(tag in tags.stdout.split() for tag in VERSOES)


@pytest.fixture(scope="module")
def bancos(tmp_path_factory) -> Path:
    """Um banco de cada versão, gerado uma vez para o módulo."""
    if not _tags_disponiveis():
        pytest.skip("checkout sem as tags v1.0.0 a v1.5.0")
    saida = tmp_path_factory.mktemp("bancos")
    for tag in VERSOES:
        assert GERADOR["gerar"](tag, saida) == [], tag
    return saida


def _checar(banco: Path) -> None:
    conexao = sqlite3.connect(banco)
    try:
        assert conexao.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert conexao.execute("PRAGMA foreign_key_check").fetchall() == []
        revisao = conexao.execute("SELECT version_num FROM alembic_version").fetchone()[0]
    finally:
        conexao.close()
    assert revisao == revisoes_conhecidas()[1]


@pytest.mark.parametrize("tag", VERSOES)
@pytest.mark.parametrize("modo", ["servidor", "desktop"])
def test_banco_da_versao_migra_para_a_atual(
    bancos: Path, ambiente: Ambiente, tag: str, modo: str
):
    dados = ambiente.data_dir
    shutil.copytree(bancos / tag.removeprefix("v"), dados)
    with TestClient(criar_app(replace(ambiente, modo=modo))) as cliente:
        cliente.headers["Authorization"] = f"Bearer {cliente.app.state.token}"
        projetos = {p["slug"]: p for p in cliente.get("/api/projetos").json()}
        cards = cliente.get("/api/projetos/loja-exemplo/cards").json()
        colunas = sorted(card["coluna"] for card in cards)
        conexao = sqlite3.connect(dados / "skyle.db")
        (anexo_id,) = conexao.execute("SELECT id FROM anexo").fetchone()
        conexao.close()
        imagem = cliente.get(f"/api/anexos/{anexo_id}")
        agentes = cliente.get("/api/projetos/app-exemplo/cards").json()

    assert set(projetos) == {"loja-exemplo", "app-exemplo", "ideia-exemplo"}
    assert projetos["ideia-exemplo"]["modo"] == "ideia"
    # Quatro cards, um em cada coluna, e o bug (a fazer).
    assert colunas == ["doing", "done", "testing", "todo", "todo"]
    assert imagem.status_code == 200 and imagem.content[1:4] == b"PNG"
    assert {card["agente_atual"] for card in agentes} == {"claude", "codex"}
    _checar(dados / "skyle.db")
    # Toda versão anterior tem o que migrar; a cópia de antes fica em backups/.
    assert list((dados / "backups").glob("antes-*.sqlite"))
