# SPDX-License-Identifier: AGPL-3.0-or-later
"""CLI `skyle init`: detecção, cadastro pela API e gravação dos arquivos."""

# Fixtures do pytest: mesmo nome do parâmetro, e algumas só preparam o estado.
# pylint: disable=redefined-outer-name,unused-argument

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from typer.testing import CliRunner

from skyle import cli

executar = CliRunner().invoke


@pytest.fixture
def pasta(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Pasta de projeto atual, com um pyproject."""
    pasta = tmp_path / "bot-exemplo"
    pasta.mkdir()
    (pasta / "pyproject.toml").write_text(
        '[project]\nversion = "2.1.0"\ndependencies = ["PySide6"]\n', encoding="utf-8"
    )
    monkeypatch.chdir(pasta)
    return pasta


@pytest.fixture
def servidor(api: TestClient, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    """A CLI fala com o app de teste em vez da rede; o token vem de SKYLE_TOKEN."""
    monkeypatch.setenv("SKYLE_TOKEN", api.app.state.token)

    def requisitar(_servidor, token, metodo, caminho, corpo=None):
        resposta = api.request(
            metodo, caminho, json=corpo, headers={"Authorization": f"Bearer {token}"}
        )
        if resposta.status_code >= 400:
            raise cli.ErroDaApi(resposta.status_code, resposta.json()["detail"])
        return resposta.json()

    monkeypatch.setattr(cli, "requisitar", requisitar)
    return api


def test_sem_token(pasta: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("SKYLE_TOKEN", raising=False)
    resultado = executar(cli.app, ["init", "--sim"])
    assert resultado.exit_code == 1
    assert "SKYLE_TOKEN" in resultado.output
    assert not (pasta / ".skyle.toml").exists()


def test_init_cadastra_e_grava(pasta: Path, servidor: TestClient, workspace: dict):
    resultado = executar(cli.app, ["init", "--sim"])
    assert resultado.exit_code == 0, resultado.output
    assert "Python · PySide6 → ilha desktop" in resultado.output
    assert "ok bot-exemplo · cadastrado em Pessoal" in resultado.output
    assert "Memória não cadastrada" not in resultado.output
    assert "git add .skyle.toml AGENTS.md CLAUDE.md CHANGELOG.md" in resultado.output

    projeto = servidor.get("/api/projetos/bot-exemplo").json()
    assert projeto["workspace_id"] == workspace["id"]
    assert (projeto["tipo"], projeto["modo"], projeto["versao"]) == ("desktop", "pasta", "2.1.0")
    assert Path(projeto["pasta_host"]) == pasta
    assert "## Skyle (projeto: bot-exemplo)" in (pasta / "AGENTS.md").read_text(encoding="utf-8")


def test_init_de_novo_nao_duplica(pasta: Path, servidor: TestClient, workspace: dict):
    assert executar(cli.app, ["init", "--sim"]).exit_code == 0
    agents = (pasta / "AGENTS.md").read_text(encoding="utf-8")

    resultado = executar(cli.app, ["init", "--sim"])
    assert resultado.exit_code == 0, resultado.output
    assert "já estava cadastrado nesta pasta" in resultado.output
    assert "git add" not in resultado.output
    assert (pasta / "AGENTS.md").read_text(encoding="utf-8") == agents


def test_init_pergunta_slug_e_arquivos(pasta: Path, servidor: TestClient, workspace: dict):
    # Slug, nome, e depois: .skyle.toml sim, AGENTS.md sim, CLAUDE.md não, CHANGELOG.md não.
    entrada = "exemplo\nExemplo Bot\ny\ny\nn\nn\n"
    resultado = executar(cli.app, ["init"], input=entrada)
    assert resultado.exit_code == 0, resultado.output
    assert servidor.get("/api/projetos/exemplo").json()["nome"] == "Exemplo Bot"
    assert (pasta / "AGENTS.md").exists() and (pasta / ".skyle.toml").exists()
    assert not (pasta / "CLAUDE.md").exists() and not (pasta / "CHANGELOG.md").exists()


def test_slug_de_outra_pasta_e_recusado(pasta: Path, servidor: TestClient, novo_projeto):
    novo_projeto("bot-exemplo", pasta_host=r"C:\outra\pasta")
    resultado = executar(cli.app, ["init", "--sim"])
    assert resultado.exit_code == 1
    assert "já existe projeto com o slug bot-exemplo" in resultado.output
    assert not (pasta / "AGENTS.md").exists()


def test_workspace_inexistente(pasta: Path, servidor: TestClient, workspace: dict):
    resultado = executar(cli.app, ["init", "--sim", "--workspace", "Trabalho"])
    assert resultado.exit_code == 1
    assert "workspace Trabalho não existe" in resultado.output


def test_servidor_fora_do_ar():
    with pytest.raises(cli.ErroDaApi, match="fora do ar"):
        cli.requisitar("http://127.0.0.1:9", "token", "GET", "/api/workspaces")
    with pytest.raises(cli.ErroDaApi, match="endereço inválido"):
        cli.requisitar("file:///etc/passwd", "token", "GET", "/")


def test_init_multirepo_cadastra_componentes_e_grava_em_cada_um(
    tmp_path: Path, servidor: TestClient, workspace: dict, monkeypatch: pytest.MonkeyPatch
):
    pasta = tmp_path / "CatalogoDemo"
    for nome, manifesto, conteudo in (
        ("catalogo-demo-backend", "VERSION", "1.3.0\n"),
        ("catalogo-demo-frontend", "package.json", '{"version": "1.2.0"}'),
    ):
        repositorio = pasta / nome
        (repositorio / ".git").mkdir(parents=True)
        (repositorio / manifesto).write_text(conteudo, encoding="utf-8")
    monkeypatch.chdir(pasta)

    resultado = executar(cli.app, ["init", "--sim", "--slug", "catalogo-demo"])

    assert resultado.exit_code == 0, resultado.output
    assert "Detectei 2 repositórios" in resultado.output
    projeto = servidor.get("/api/projetos/catalogo-demo").json()
    componentes = [(c["nome"], c["versao"], c["manifesto_versao"]) for c in projeto["componentes"]]
    assert componentes == [("backend", "1.3.0", "VERSION"), ("frontend", "1.2.0", "package.json")]
    toml = (pasta / "catalogo-demo-backend" / ".skyle.toml").read_text(encoding="utf-8")
    assert 'projeto = "catalogo-demo"' in toml and 'componente = "backend"' in toml
    agents = (pasta / "catalogo-demo-frontend" / "AGENTS.md").read_text(encoding="utf-8")
    assert '`componente="frontend"`' in agents
    assert not (pasta / ".skyle.toml").exists()
    assert not (pasta / "catalogo-demo-backend" / "CHANGELOG.md").exists()
