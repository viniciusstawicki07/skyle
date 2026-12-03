# SPDX-License-Identifier: AGPL-3.0-or-later
"""Ciclo completo de backup e restauração, sem e com criptografia (fase 27).

Faz o pacote, bagunça os dados, restaura e confere tabela por tabela e anexo por anexo
que tudo voltou como estava, inclusive pelo envio do arquivo e pela linha de comando.
"""

# pylint: disable=too-many-locals,too-many-positional-arguments,too-many-arguments,line-too-long

import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from apoio_imagens import imagem

SENHA = "senha de teste longa o bastante"
# Tabelas que mudam com o próprio backup e a restauração (eventos e chaves locais).
IGNORADAS = {"evento", "alembic_version", "config", "busca_fts", "busca_fts_data",
             "busca_fts_idx", "busca_fts_docsize", "busca_fts_config", "busca_fts_content"}


def _retrato(banco: Path) -> dict[str, list[tuple]]:
    conexao = sqlite3.connect(banco)
    try:
        tabelas = [linha[0] for linha in conexao.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
        )]
        return {
            tabela: sorted(conexao.execute(f"SELECT * FROM {tabela}").fetchall(), key=repr)  # nosec B608
            for tabela in tabelas if tabela not in IGNORADAS
        }
    finally:
        conexao.close()


def _anexos(pasta: Path) -> dict[str, bytes]:
    return {item.name: item.read_bytes() for item in pasta.iterdir()} if pasta.is_dir() else {}


@pytest.mark.parametrize("modo", ["excluir", "criptografar", "incluir"])
@pytest.mark.parametrize("por", ["lista", "envio"])
def test_ida_e_volta_completa(api: TestClient, projeto: dict, novo_card, ambiente, modo, por):
    for numero, formato in enumerate(("PNG", "JPEG", "GIF", "WEBP")):
        card = novo_card(f"Card {numero} — acentuação e emoji 🚀", descricao="x" * 3000,
                         passos=["um", "dois"])
        envio = {"arquivo": (f"a.{formato.lower()}", imagem(formato, (8 + numero, 8)), "image/x")}
        assert api.post(f"/api/cards/{card['id']}/anexos", files=envio).status_code == 201
    api.post(f"/api/projetos/{projeto['slug']}/bugs",
             json={"titulo": "Bug", "severidade": "alta", "passos": "a", "esperado": "b", "obtido": "c"})
    corpo = {"modo": modo, "horario": "03:00", "fuso": "UTC"}
    if modo == "criptografar":
        corpo["senha"] = SENHA
    assert api.put("/api/backup/config", json=corpo).status_code == 200
    antes = _retrato(ambiente.db_path)
    anexos_antes = _anexos(ambiente.data_dir / "anexos")
    nome = api.post("/api/backup/agora").json()["ultimo"]["nome"]

    # Bagunça: apaga um card, cria outro e troca um título.
    cards = api.get(f"/api/projetos/{projeto['slug']}/cards").json()
    api.delete(f"/api/cards/{cards[0]['id']}")
    novo_card("Depois do backup")
    api.patch(f"/api/cards/{cards[1]['id']}", json={"titulo": "Mudado"})
    assert _retrato(ambiente.db_path) != antes

    senha = SENHA if modo == "criptografar" else None
    if por == "lista":
        resposta = api.post("/api/backup/restaurar", json={"nome": nome, "senha": senha})
    else:
        bruto = (api.app.state.backup.destino.pasta / nome).read_bytes()
        dados = {"senha": senha} if senha else {}
        resposta = api.post("/api/backup/restaurar/envio",
                            files={"arquivo": (nome, bruto, "application/zip")}, data=dados)
    assert resposta.status_code == 200, resposta.text
    if resposta.json()["token_trocado"]:
        api.headers["Authorization"] = f"Bearer {api.app.state.token}"

    assert _retrato(ambiente.db_path) == antes
    assert _anexos(ambiente.data_dir / "anexos") == anexos_antes
    conexao = sqlite3.connect(ambiente.db_path)
    try:
        assert conexao.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert conexao.execute("PRAGMA foreign_key_check").fetchall() == []
    finally:
        conexao.close()
    # Todos os anexos continuam abrindo pela API.
    with sqlite3.connect(ambiente.db_path) as conexao:
        ids = [linha[0] for linha in conexao.execute("SELECT id FROM anexo")]
    assert len(ids) == 4
    assert all(api.get(f"/api/anexos/{anexo}").status_code == 200 for anexo in ids)


def test_senha_errada_nao_mexe_em_nada(api: TestClient, novo_card, ambiente):
    novo_card("Original")
    api.put("/api/backup/config", json={"modo": "criptografar", "horario": "03:00", "senha": SENHA})
    nome = api.post("/api/backup/agora").json()["ultimo"]["nome"]
    novo_card("Depois")
    antes = _retrato(ambiente.db_path)
    resposta = api.post("/api/backup/restaurar", json={"nome": nome, "senha": "outra senha qualquer"})
    assert resposta.status_code == 422 and "\n" not in resposta.json()["detail"]
    assert _retrato(ambiente.db_path) == antes
