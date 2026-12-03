# SPDX-License-Identifier: AGPL-3.0-or-later
"""Processo morto no meio de uma gravação, de uma migração e de um backup.

Cada caso roda o trabalho num processo filho e o mata (kill, sem chance de limpar) em
momentos diferentes. Depois, o banco precisa passar no integrity_check e no
foreign_key_check, o Skyle precisa abrir sozinho e nenhum pacote pela metade pode
aparecer com o nome final.
"""

# pylint: disable=redefined-outer-name  # padrão de fixtures do pytest

import runpy
import shutil
import sqlite3
import subprocess
import sys
import time
from dataclasses import replace
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from skyle.app import criar_app
from skyle.backup.pacote import abrir_pacote, ler_nome
from skyle.config import Ambiente

RAIZ = Path(__file__).resolve().parents[2]

GRAVAR = r'''
import sys
from pathlib import Path
from fastapi.testclient import TestClient
from skyle.app import criar_app
from skyle.config import Ambiente
ambiente = Ambiente(data_dir=Path(sys.argv[1]), static_dir=Path(sys.argv[1]) / "x",
                    intervalo_git=0, modo=sys.argv[2])
with TestClient(criar_app(ambiente), base_url="http://127.0.0.1:8420") as c:
    c.headers["Authorization"] = f"Bearer {c.app.state.token}"
    if not c.get("/api/workspaces").json():
        w = c.post("/api/workspaces", json={"nome": "W", "cor": "#2BB7A8"}).json()
        c.post("/api/projetos", json={"workspace_id": w["id"], "slug": "p", "nome": "P"})
    print("pronto", flush=True)
    while True:
        card = c.post("/api/projetos/p/cards", json={"titulo": "t" * 50, "descricao": "d" * 2000}).json()
        c.patch(f"/api/cards/{card['id']}", json={"coluna": "doing"})
'''

MIGRAR = r'''
import sys
from pathlib import Path
from skyle.config import Ambiente
from skyle.db import criar_engine, migrar
ambiente = Ambiente(data_dir=Path(sys.argv[1]), static_dir=Path(sys.argv[1]) / "x", modo=sys.argv[2])
print("pronto", flush=True)
migrar(criar_engine(ambiente))
print("terminou", flush=True)
'''

BACKUP = r'''
import sys
from pathlib import Path
from fastapi.testclient import TestClient
from skyle.app import criar_app
from skyle.config import Ambiente
ambiente = Ambiente(data_dir=Path(sys.argv[1]), static_dir=Path(sys.argv[1]) / "x",
                    intervalo_git=0, modo=sys.argv[2])
with TestClient(criar_app(ambiente), base_url="http://127.0.0.1:8420") as c:
    print("pronto", flush=True)
    while True:
        c.app.state.backup.fazer("manual")
'''


def _matar_no_meio(codigo: str, dados: Path, modo: str, espera: float) -> None:
    """Roda o código num filho, espera ele começar e o mata depois de `espera` segundos."""
    filho = subprocess.Popen(  # pylint: disable=consider-using-with
        [sys.executable, "-c", codigo, str(dados), modo],
        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
    )
    try:
        assert filho.stdout.readline().strip() == "pronto"
        time.sleep(espera)
    finally:
        filho.kill()
        filho.wait(timeout=30)
        filho.stdout.close()


def _conectar(banco: Path) -> sqlite3.Connection:
    """No Windows, logo depois do kill, o WAL pode dar "disk I/O error" por um instante."""
    for _ in range(20):
        try:
            conexao = sqlite3.connect(banco)
            conexao.execute("SELECT 1")
            return conexao
        except sqlite3.OperationalError as erro:
            if "disk i/o" not in str(erro).lower():
                raise
            time.sleep(0.25)
    return sqlite3.connect(banco)


def _checar_banco(banco: Path) -> None:
    conexao = _conectar(banco)
    try:
        assert conexao.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert conexao.execute("PRAGMA foreign_key_check").fetchall() == []
    finally:
        conexao.close()


def _abre(ambiente: Ambiente) -> dict:
    with TestClient(criar_app(ambiente), base_url="http://127.0.0.1:8420") as cliente:
        cliente.headers["Authorization"] = f"Bearer {cliente.app.state.token}"
        assert cliente.get("/health").status_code == 200
        cards = cliente.get("/api/projetos/p/cards")
        return {"cards": cards.json() if cards.status_code == 200 else []}


@pytest.mark.parametrize("modo", ["servidor", "desktop"])
def test_morto_no_meio_de_gravacoes(ambiente: Ambiente, modo: str):
    ambiente = replace(ambiente, modo=modo)
    anterior = 0
    for espera in (0.3, 0.9, 0.05, 1.5, 0.6):
        _matar_no_meio(GRAVAR, ambiente.data_dir, modo, espera)
        _checar_banco(ambiente.data_dir / "skyle.db")
        cards = _abre(ambiente)["cards"]
        numeros = [card["numero"] for card in cards]
        # Nada some, nada duplica: os números seguem crescendo e são únicos.
        assert len(numeros) == len(set(numeros)) >= anterior
        anterior = len(numeros)
    assert anterior > 0


@pytest.fixture(scope="module")
def banco_antigo(tmp_path_factory) -> Path:
    """Banco da 1.0.0, gerado uma vez para o módulo."""
    gerador = runpy.run_path(str(RAIZ / "scripts" / "bancos_de_exemplo.py"))
    tags = subprocess.run(["git", "tag"], cwd=RAIZ, capture_output=True, text=True, check=False)
    if "v1.0.0" not in tags.stdout.split():
        pytest.skip("checkout sem a tag v1.0.0")
    saida = tmp_path_factory.mktemp("antigo")
    assert gerador["gerar"]("v1.0.0", saida) == []
    return saida / "1.0.0"


@pytest.mark.parametrize("modo", ["servidor", "desktop"])
@pytest.mark.parametrize("espera", [0.0, 0.1, 0.15, 0.25, 0.4, 0.6, 0.8, 1.1, 1.5])
def test_morto_no_meio_da_migracao(banco_antigo: Path, ambiente: Ambiente, modo: str, espera):
    ambiente = replace(ambiente, modo=modo)
    shutil.copytree(banco_antigo, ambiente.data_dir)
    _matar_no_meio(MIGRAR, ambiente.data_dir, modo, espera)
    _checar_banco(ambiente.data_dir / "skyle.db")
    # O Skyle abre sozinho: termina a migração que ficou pendente, sem perder dados.
    with TestClient(criar_app(ambiente), base_url="http://127.0.0.1:8420") as cliente:
        cliente.headers["Authorization"] = f"Bearer {cliente.app.state.token}"
        projetos = {p["slug"] for p in cliente.get("/api/projetos").json()}
        cards = cliente.get("/api/projetos/loja-exemplo/cards").json()
    assert projetos == {"loja-exemplo", "app-exemplo", "ideia-exemplo"}
    assert len(cards) == 5
    _checar_banco(ambiente.data_dir / "skyle.db")


@pytest.mark.parametrize("modo", ["servidor", "desktop"])
def test_morto_no_meio_do_backup(ambiente: Ambiente, modo: str):
    ambiente = replace(ambiente, modo=modo)
    with TestClient(criar_app(ambiente), base_url="http://127.0.0.1:8420") as cliente:
        cliente.headers["Authorization"] = f"Bearer {cliente.app.state.token}"
        w = cliente.post("/api/workspaces", json={"nome": "W", "cor": "#2BB7A8"}).json()
        cliente.post("/api/projetos", json={"workspace_id": w["id"], "slug": "p", "nome": "P"})
        for numero in range(200):
            corpo = {"titulo": f"c{numero}", "descricao": "x" * 5000}
            cliente.post("/api/projetos/p/cards", json=corpo)
        destino = cliente.app.state.backup.destino.pasta
    for espera in (0.2, 0.5, 1.0, 0.05):
        _matar_no_meio(BACKUP, ambiente.data_dir, modo, espera)
        _checar_banco(ambiente.data_dir / "skyle.db")
        # Cada pacote com o nome final abre e confere.
        for arquivo in destino.glob("skyle-*.zip"):
            assert ler_nome(arquivo) is not None
            abrir_pacote(arquivo)
    # Na partida seguinte, as pastas temporárias do backup interrompido somem.
    with TestClient(criar_app(ambiente), base_url="http://127.0.0.1:8420") as cliente:
        assert cliente.get("/health").status_code == 200
    assert not list(destino.glob("skyle-backup-*"))


@pytest.mark.parametrize("modo", ["servidor", "desktop"])
def test_migracao_pela_metade_volta_a_copia_e_roda_de_novo(
    banco_antigo: Path, ambiente: Ambiente, modo: str
):
    """#169: o DDL do SQLite não fica numa transação só; um kill deixava tabela nova sem
    a revisão nova, e a migração seguinte falhava para sempre."""
    import json  # pylint: disable=import-outside-toplevel

    ambiente = replace(ambiente, modo=modo)
    shutil.copytree(banco_antigo, ambiente.data_dir)
    banco = ambiente.data_dir / "skyle.db"
    copia = ambiente.data_dir / "backups" / "antes-0018-0023-teste.sqlite"
    copia.parent.mkdir(exist_ok=True)
    shutil.copyfile(banco, copia)
    # O que um processo morto deixa: uma tabela da 0019 criada, a revisão ainda 0018.
    conexao = sqlite3.connect(banco)
    conexao.execute("CREATE TABLE uso_diario_mensagem (id INTEGER PRIMARY KEY)")
    conexao.commit()
    conexao.close()
    (ambiente.data_dir / "migracao-em-andamento.json").write_text(
        json.dumps({"copia": str(copia), "de": "0018", "para": "0023"}), encoding="utf-8"
    )
    with TestClient(criar_app(ambiente), base_url="http://127.0.0.1:8420") as cliente:
        cliente.headers["Authorization"] = f"Bearer {cliente.app.state.token}"
        cards = cliente.get("/api/projetos/loja-exemplo/cards").json()
    assert len(cards) == 5
    assert not (ambiente.data_dir / "migracao-em-andamento.json").exists()
    _checar_banco(banco)
