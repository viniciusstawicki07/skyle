# SPDX-License-Identifier: AGPL-3.0-or-later
"""Detecção de stack, versão, git, CHANGELOG, AGENTS.md e ai-memory."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from skyle.deteccao import detectar, nome_de_pasta, slugificar
from skyle.git import normalizar_remoto

sem_git = pytest.mark.skipif(shutil.which("git") is None, reason="git não instalado")


def criar_repositorio(pasta: Path, remoto: str | None = None, tag: str | None = None) -> None:
    """Repositório com um commit (para poder ter tag)."""

    def git(*argumentos: str) -> None:
        subprocess.run(
            ["git", "-c", "user.name=Teste", "-c", "user.email=t@t", "-C", str(pasta), *argumentos],
            check=True,
            capture_output=True,
        )

    git("init", "-q")
    if remoto:
        git("remote", "add", "origin", remoto)
    if tag:
        git("commit", "-q", "--allow-empty", "-m", "inicio")
        git("tag", tag)


@pytest.mark.parametrize(
    ("url", "esperado"),
    [
        ("git@github.com:stawix/skyle.git", "https://github.com/stawix/skyle"),
        ("https://github.com/stawix/skyle.git", "https://github.com/stawix/skyle"),
        ("https://usuario:ghp_segredo@github.com/stawix/skyle", "https://github.com/stawix/skyle"),
        ("ssh://git@gitlab.com:2222/grupo/sub/app.git", "https://gitlab.com/grupo/sub/app"),
        ("/caminho/local/repo", None),
    ],
)
def test_normalizar_remoto(url: str, esperado: str | None):
    assert normalizar_remoto(url) == esperado


def test_slug_e_nome_sugeridos():
    assert slugificar("Bot Exemplo (v2)") == "bot-exemplo-v2"
    assert slugificar("Ação Fácil") == "acao-facil"
    assert nome_de_pasta("bot-exemplo") == "Bot Exemplo"
    assert nome_de_pasta("OrcamentoDemo") == "OrcamentoDemo"


def test_pasta_vazia(tmp_path: Path):
    pasta = tmp_path / "radar-oportunidades"
    pasta.mkdir()
    deteccao = detectar(pasta)
    assert deteccao.slug_sugerido == "radar-oportunidades"
    assert deteccao.nome_sugerido == "Radar Oportunidades"
    assert not deteccao.git and deteccao.remoto is None
    assert deteccao.stack is None and deteccao.tipo == "web"
    assert not deteccao.changelog and not deteccao.agents and not deteccao.ai_memory
    assert [(a.arquivo, a.acao) for a in deteccao.arquivos] == [
        (".skyle.toml", "criar"),
        ("AGENTS.md", "criar"),
        ("CLAUDE.md", "criar"),
        ("CHANGELOG.md", "criar"),
    ]


def test_python_desktop_com_versao(tmp_path: Path):
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nname = "bot"\nversion = "2.1.0"\ndependencies = ["PySide6>=6.7", "httpx"]\n',
        encoding="utf-8",
    )
    deteccao = detectar(tmp_path)
    assert deteccao.stack == "Python · PySide6"
    assert deteccao.tipo == "desktop"
    assert (deteccao.versao, deteccao.manifesto) == ("2.1.0", "pyproject.toml")


def test_monorepo_backend_e_frontend(tmp_path: Path):
    (tmp_path / "backend").mkdir()
    (tmp_path / "backend" / "pyproject.toml").write_text(
        '[project]\nversion = "0.3.0"\ndependencies = ["fastapi"]\n', encoding="utf-8"
    )
    (tmp_path / "frontend").mkdir()
    (tmp_path / "frontend" / "package.json").write_text(
        json.dumps({"version": "9.9.9", "dependencies": {"react": "^19"}}), encoding="utf-8"
    )
    deteccao = detectar(tmp_path)
    assert deteccao.stack == "Python · FastAPI + Node · React"
    assert deteccao.tipo == "web"
    assert (deteccao.versao, deteccao.manifesto) == ("0.3.0", "backend/pyproject.toml")


@pytest.mark.parametrize(
    ("arquivo", "conteudo", "tipo"),
    [
        ("package.json", json.dumps({"dependencies": {"react-native": "1"}}), "mobile"),
        ("package.json", json.dumps({"devDependencies": {"electron": "30"}}), "desktop"),
        ("pubspec.yaml", "name: app\nversion: 1.2.3+4\ndependencies:\n  flutter:\n", "mobile"),
        ("requirements.txt", "frida-tools\ncapstone==5\n", "reverse"),
        ("projeto.gpr", "", "reverse"),
        ("project.godot", "config_version=5\n", "jogo"),
        ("requirements.txt", "pygame==2.6\n", "jogo"),
        ("package.json", json.dumps({"dependencies": {"phaser": "3"}}), "jogo"),
        ("main.tf", 'terraform {}\n', "infra"),
        ("Pulumi.yaml", "name: rede\n", "infra"),
        ("requirements.txt", "ansible-core\nansible==10\n", "infra"),
    ],
)
def test_tipo_da_ilha_pela_stack(tmp_path: Path, arquivo: str, conteudo: str, tipo: str):
    (tmp_path / arquivo).write_text(conteudo, encoding="utf-8")
    assert detectar(tmp_path).tipo == tipo


def test_versao_do_pubspec(tmp_path: Path):
    (tmp_path / "pubspec.yaml").write_text("name: app\nversion: 1.2.3+4\n", encoding="utf-8")
    assert detectar(tmp_path).versao == "1.2.3"


def test_arquivos_existentes(tmp_path: Path):
    (tmp_path / "CHANGELOG.md").write_text(
        "# Changelog\n\n## [Unreleased]\n\n## [1.4.2] - 2026-10-05\n", encoding="utf-8"
    )
    arquivos = {
        "AGENTS.md": "<!-- skyle:start -->\n## Skyle (projeto: notas)\n<!-- skyle:end -->\n",
        "CLAUDE.md": "@AGENTS.md\n",
        ".ai-memory.toml": 'workspace = "personal"\nproject = "notas"\n',
        ".skyle.toml": 'projeto = "notas"\n',
    }
    for nome, conteudo in arquivos.items():
        (tmp_path / nome).write_text(conteudo, encoding="utf-8")

    deteccao = detectar(tmp_path)
    assert deteccao.changelog and deteccao.changelog_keep
    assert deteccao.changelog_versao == "1.4.2"
    assert deteccao.agents_slug == "notas"
    assert deteccao.claude_importa
    assert (deteccao.ai_memory, deteccao.ai_memory_workspace, deteccao.ai_memory_projeto) == (
        True,
        "personal",
        "notas",
    )
    assert deteccao.skyle_slug == "notas"
    assert deteccao.slug_sugerido == "notas"


@sem_git
def test_git_com_remoto_e_tag(tmp_path: Path):
    criar_repositorio(tmp_path, "git@github.com:stawix/bot-exemplo.git", "v2.1.0")
    deteccao = detectar(tmp_path)
    assert deteccao.git
    assert deteccao.remoto == "https://github.com/stawix/bot-exemplo"
    assert deteccao.tag == "v2.1.0"


@sem_git
def test_git_sem_remoto_nem_tag(tmp_path: Path):
    criar_repositorio(tmp_path)
    deteccao = detectar(tmp_path)
    assert deteccao.git and deteccao.remoto is None and deteccao.tag is None


def test_changelog_em_portugues_e_keep_a_changelog(tmp_path: Path):
    (tmp_path / "CHANGELOG.md").write_text(
        "# Changelog\n\n## [Não lançado]\n\n## [1.1.0] - 2026-10-05\n", encoding="utf-8"
    )
    deteccao = detectar(tmp_path)
    assert deteccao.changelog_keep
    assert deteccao.changelog_versao == "1.1.0"


def test_jogo_e_infra_vencem_a_web(tmp_path: Path):
    """Pasta mista: jogo vence a web, e infra vence a web genérica (Go)."""
    (tmp_path / "project.godot").write_text("", encoding="utf-8")
    (tmp_path / "package.json").write_text(json.dumps({"dependencies": {"react": "18"}}), encoding="utf-8")
    assert detectar(tmp_path).tipo == "jogo"
    outra = tmp_path / "infra"
    outra.mkdir()
    (outra / "main.tf").write_text("", encoding="utf-8")
    (outra / "go.mod").write_text("module x\n", encoding="utf-8")
    assert detectar(outra).tipo == "infra"
