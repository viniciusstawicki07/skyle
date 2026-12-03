# SPDX-License-Identifier: AGPL-3.0-or-later
"""Blocos do Skyle no AGENTS.md e no CLAUDE.md: idempotentes e sem tocar no resto."""

from pathlib import Path

import pytest

from skyle import arquivos
from skyle.arquivos import MARCA_FIM, MARCA_INICIO, Acao, Arquivo

_SKILL = Path(__file__).resolve().parents[2] / ".claude/skills/stawix-pipeline/templates"

AI_MEMORY = (
    "<!-- ai-memory-local:instructions:start -->\n"
    "<!-- ai-memory:start -->\n"
    "## Long-term memory (ai-memory)\n"
    "<!-- ai-memory:end -->\n"
    "<!-- ai-memory-local:instructions:end -->\n"
)


@pytest.mark.skipif(not _SKILL.is_dir(), reason="skill stawix-pipeline fora do checkout")
@pytest.mark.parametrize("nome", ["CHANGELOG.md"])
def test_modelos_iguais_aos_da_skill(nome: str):
    empacotado = Path(arquivos.__file__).parent / "modelos" / nome
    assert empacotado.read_text(encoding="utf-8") == (_SKILL / nome).read_text(encoding="utf-8")


def test_bloco_agents_tem_o_slug():
    bloco = arquivos.bloco_agents("catalogo-livros")
    assert bloco.startswith("## Skyle (projeto: catalogo-livros)")
    assert "stawix-pipeline" not in bloco
    assert "skyle_start" in bloco
    assert "<slug-do-projeto>" not in bloco


def test_aplicar_bloco_acrescenta_no_fim_sem_tocar_no_ai_memory():
    texto = "# Projeto\n\nRegras.\n\n" + AI_MEMORY
    novo = arquivos.aplicar_bloco(texto, "## Skyle (projeto: x)")
    assert novo.startswith(texto)
    assert novo.endswith(f"{MARCA_INICIO}\n## Skyle (projeto: x)\n{MARCA_FIM}\n")


def test_aplicar_bloco_e_idempotente_e_substitui_so_o_bloco():
    texto = "# Projeto\n" + AI_MEMORY
    uma = arquivos.aplicar_bloco(texto, "versão 1")
    assert arquivos.aplicar_bloco(uma, "versão 1") == uma
    duas = arquivos.aplicar_bloco(uma, "versão 2")
    assert duas.count(MARCA_INICIO) == 1
    assert "versão 1" not in duas and "versão 2" in duas
    assert duas.startswith(texto)


def test_aplicar_bloco_respeita_crlf():
    novo = arquivos.aplicar_bloco("# Projeto\r\n", "linha a\nlinha b")
    assert novo == f"# Projeto\r\n\r\n{MARCA_INICIO}\r\nlinha a\r\nlinha b\r\n{MARCA_FIM}\r\n"


def test_bloco_no_meio_do_arquivo_fica_no_lugar():
    texto = f"antes\n{MARCA_INICIO}\nvelho\n{MARCA_FIM}\ndepois\n"
    esperado = f"antes\n{MARCA_INICIO}\nnovo\n{MARCA_FIM}\ndepois\n"
    assert arquivos.aplicar_bloco(texto, "novo") == esperado


def test_gravar_em_pasta_vazia_cria_tudo(tmp_path: Path):
    planos = arquivos.gravar(tmp_path, list(Arquivo), "app", "App")
    assert [p.acao for p in planos] == [Acao.CRIAR] * 4
    assert 'projeto = "app"' in (tmp_path / ".skyle.toml").read_text(encoding="utf-8")
    agents = (tmp_path / "AGENTS.md").read_text(encoding="utf-8")
    assert agents.startswith("# App\n") and "## Skyle (projeto: app)" in agents
    claude = (tmp_path / "CLAUDE.md").read_text(encoding="utf-8")
    assert "@AGENTS.md" in claude
    assert "## [Unreleased]" in (tmp_path / "CHANGELOG.md").read_text(encoding="utf-8")


def test_gravar_de_novo_nao_duplica(tmp_path: Path):
    arquivos.gravar(tmp_path, list(Arquivo), "app", "App")
    antes = {a: (tmp_path / a).read_bytes() for a in Arquivo}
    planos = arquivos.gravar(tmp_path, list(Arquivo), "app", "App")
    assert {p.acao for p in planos} == {Acao.NADA}
    assert {a: (tmp_path / a).read_bytes() for a in Arquivo} == antes


def test_gravar_preserva_agents_e_claude_existentes(tmp_path: Path):
    agents = "# Regras\r\n\r\n" + AI_MEMORY.replace("\n", "\r\n")
    (tmp_path / "AGENTS.md").write_bytes(agents.encode())
    (tmp_path / "CLAUDE.md").write_text("Contexto do Claude.\n" + AI_MEMORY, encoding="utf-8")
    (tmp_path / "CHANGELOG.md").write_text("meu changelog\n", encoding="utf-8")

    planos = {p.arquivo: p for p in arquivos.gravar(tmp_path, list(Arquivo), "app", "App")}

    assert planos[Arquivo.AGENTS].acao == Acao.ATUALIZAR
    novo_agents = (tmp_path / "AGENTS.md").read_bytes().decode()
    assert novo_agents.startswith(agents)
    assert "\r\n## Skyle (projeto: app)\r\n" in novo_agents
    novo_claude = (tmp_path / "CLAUDE.md").read_text(encoding="utf-8")
    assert novo_claude.startswith("Contexto do Claude.\n" + AI_MEMORY)
    assert novo_claude.count("@AGENTS.md") == 1
    assert planos[Arquivo.CHANGELOG].acao == Acao.NADA
    assert (tmp_path / "CHANGELOG.md").read_text(encoding="utf-8") == "meu changelog\n"


def test_claude_que_ja_importa_nao_muda(tmp_path: Path):
    (tmp_path / "CLAUDE.md").write_text("@AGENTS.md\n", encoding="utf-8")
    plano = arquivos.planejar(tmp_path, Arquivo.CLAUDE, "app", "App")
    assert plano.acao == Acao.NADA


def test_bloco_escrito_a_mao_nao_e_duplicado(tmp_path: Path):
    (tmp_path / "AGENTS.md").write_text("## Skyle (projeto: app)\n- regra\n", encoding="utf-8")
    plano = arquivos.planejar(tmp_path, Arquivo.AGENTS, "app", "App")
    assert plano.acao == Acao.NADA


def test_trocar_o_slug_atualiza_o_bloco(tmp_path: Path):
    arquivos.gravar(tmp_path, [Arquivo.AGENTS, Arquivo.SKYLE_TOML], "app", "App")
    planos = arquivos.gravar(tmp_path, [Arquivo.AGENTS, Arquivo.SKYLE_TOML], "app-2", "App")
    assert [p.acao for p in planos] == [Acao.ATUALIZAR, Acao.ATUALIZAR]
    agents = (tmp_path / "AGENTS.md").read_text(encoding="utf-8")
    assert agents.count(MARCA_INICIO) == 1 and "projeto: app-2" in agents
