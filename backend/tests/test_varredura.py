# SPDX-License-Identifier: AGPL-3.0-or-later
"""Botão "Atualizar" da tela de projeto: varredura de git e CHANGELOG sob demanda."""

# pylint: disable=redefined-outer-name  # padrão de fixtures do pytest

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from apoio_git import ambiente, git_isolado, raiz, rodar_git  # pylint: disable=unused-import
from skyle.api.varredura import INTERVALO_MINIMO_SEGUNDOS, LimiteVarredura


def commitar(pasta: Path, mensagem: str) -> None:
    """Acrescenta uma linha e faz commit."""
    arquivo = pasta / "notas.txt"
    anterior = arquivo.read_text(encoding="utf-8") if arquivo.exists() else ""
    arquivo.write_text(anterior + mensagem + "\n", encoding="utf-8")
    rodar_git(pasta, "add", "notas.txt")
    rodar_git(pasta, "commit", "-q", "-m", mensagem)


@pytest.fixture
def repo(raiz: Path) -> Path:
    """Repositório `app` com CHANGELOG e um commit."""
    pasta = raiz / "app"
    pasta.mkdir()
    rodar_git(pasta, "init", "-q", "-b", "main")
    (pasta / "CHANGELOG.md").write_text(
        "# Changelog\n\n## [Unreleased]\n", encoding="utf-8"
    )
    rodar_git(pasta, "add", "CHANGELOG.md")
    commitar(pasta, "chore: início")
    return pasta


def test_varredura_liga_commit_novo_na_hora(api: TestClient, novo_projeto, repo: Path):
    novo_projeto("app", modo="pasta", pasta_container=str(repo))
    api.post("/api/projetos/app/cards", json={"titulo": "Card 1"})
    primeira = api.post("/api/projetos/app/varredura")
    assert primeira.status_code == 200, primeira.text
    assert primeira.json()["selo"] in {"verde", "amarelo", "vermelho"}

    commitar(repo, "feat: algo (#1)")
    api.app.state.limite_varredura = LimiteVarredura()
    segunda = api.post("/api/projetos/app/varredura")
    assert segunda.json()["ligacoes"] == 1


def test_varredura_limitada_a_uma_vez_a_cada_10_s(api: TestClient, novo_projeto, repo: Path):
    novo_projeto("app", modo="pasta", pasta_container=str(repo))
    novo_projeto("outro")
    assert api.post("/api/projetos/app/varredura").status_code == 200
    repetida = api.post("/api/projetos/app/varredura")
    assert repetida.status_code == 429
    assert 0 < int(repetida.headers["Retry-After"]) <= INTERVALO_MINIMO_SEGUNDOS
    # O limite é por projeto.
    assert api.post("/api/projetos/outro/varredura").status_code == 200


def test_limite_libera_depois_do_intervalo():
    instante = [100.0]
    limite = LimiteVarredura(relogio=lambda: instante[0])
    assert limite.reservar(1) == 0
    instante[0] += 4
    assert limite.reservar(1) == pytest.approx(6)
    instante[0] += 6
    assert limite.reservar(1) == 0


def test_projeto_ideia_responde_cinza(api: TestClient, novo_projeto):
    novo_projeto("ideia")
    resposta = api.post("/api/projetos/ideia/varredura")
    assert resposta.json() == {"ligacoes": 0, "selo": "cinza"}


def test_varredura_exige_token(cliente: TestClient):
    assert cliente.post("/api/projetos/app/varredura").status_code == 401
