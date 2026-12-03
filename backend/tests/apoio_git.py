# SPDX-License-Identifier: AGPL-3.0-or-later
"""Apoio aos testes com repositórios git temporários: raiz montada e git isolado."""

# pylint: disable=redefined-outer-name  # padrão de fixtures do pytest

import os
import subprocess  # nosec B404
from pathlib import Path

import pytest

from skyle.config import Ambiente

HOST = "C:/Projetos"


@pytest.fixture
def raiz(tmp_path: Path) -> Path:
    """Pasta raiz montada, vazia."""
    pasta = tmp_path / "projetos"
    pasta.mkdir()
    return pasta


@pytest.fixture
def ambiente(tmp_path: Path, raiz: Path) -> Ambiente:
    """Ambiente com a pasta raiz e sem a varredura periódica (os testes chamam direto)."""
    return Ambiente(
        intervalo_git=0,
        raiz_projetos=raiz,
        raiz_host=HOST,
        data_dir=tmp_path / "dados",
        static_dir=tmp_path / "interface",
    )


@pytest.fixture(autouse=True)
def git_isolado(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Sem configuração global nem do sistema: hooks e assinaturas do usuário não entram."""
    vazio = tmp_path / "gitconfig-vazio"
    vazio.write_text("", encoding="utf-8")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(vazio))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")


def rodar_git(pasta: Path, *argumentos: str) -> str:
    """Git com autor fixo, para montar os repositórios dos testes."""
    ambiente_git = {
        **os.environ,
        "GIT_AUTHOR_NAME": "Fulano",
        "GIT_AUTHOR_EMAIL": "fulano@exemplo.test",
        "GIT_COMMITTER_NAME": "Fulano",
        "GIT_COMMITTER_EMAIL": "fulano@exemplo.test",
    }
    resultado = subprocess.run(  # nosec B603 B607
        ["git", "-C", str(pasta), *argumentos],
        check=True,
        capture_output=True,
        text=True,
        env=ambiente_git,
    )
    return resultado.stdout.strip()
