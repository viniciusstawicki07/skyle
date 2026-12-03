# SPDX-License-Identifier: AGPL-3.0-or-later
"""API de pastas (navegação, detecção e gravação) e aba Changelog."""

# pylint: disable=redefined-outer-name  # padrão de fixtures do pytest

import shutil
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from skyle.app import criar_app
from skyle.config import Ambiente
from skyle.models import ModoProjeto, Projeto, TipoProjeto, Workspace

HOST = "C:/Users/fulano/Projetos"


@pytest.fixture
def raiz(tmp_path: Path) -> Path:
    """Pasta raiz montada com alguns projetos."""
    raiz = tmp_path / "projetos"
    (raiz / "pessoal" / "bot-exemplo").mkdir(parents=True)
    (raiz / "pessoal" / "bot-exemplo" / ".git").mkdir()
    (raiz / "pessoal" / "catalogo-livros").mkdir()
    (raiz / "trabalho").mkdir()
    return raiz


@pytest.fixture
def ambiente(tmp_path: Path, raiz: Path) -> Ambiente:
    """Sobrescreve o ambiente padrão: com a pasta raiz configurada."""
    return Ambiente(
        data_dir=tmp_path / "dados",
        static_dir=tmp_path / "interface",
        raiz_projetos=raiz,
        raiz_host=HOST,
    )


def test_sem_raiz_configurada(tmp_path: Path):
    with TestClient(criar_app(Ambiente(data_dir=tmp_path, static_dir=tmp_path))) as cliente:
        cliente.headers["Authorization"] = f"Bearer {cliente.app.state.token}"
        resposta = cliente.get("/api/pastas")
    assert resposta.status_code == 409
    assert "SKYLE_RAIZ_PROJETOS" in resposta.json()["detail"]


def test_pastas_exigem_token(cliente: TestClient):
    assert cliente.get("/api/pastas").status_code == 401
    assert cliente.post("/api/pastas/detectar", json={"caminho": ""}).status_code == 401


def test_listar_raiz_e_subpasta(api: TestClient, novo_projeto):
    novo_projeto("catalogo-livros", pasta_host=HOST + "/pessoal/catalogo-livros")

    raiz = api.get("/api/pastas").json()
    assert raiz["caminho"] == ""
    assert raiz["caminho_host"] == r"C:\Users\fulano\Projetos"
    assert [p["nome"] for p in raiz["pastas"]] == ["pessoal", "trabalho"]
    assert raiz["somente_leitura"] is False

    pessoal = api.get("/api/pastas", params={"caminho": "pessoal"}).json()
    assert [t["caminho"] for t in pessoal["trilha"]] == ["", "pessoal"]
    assert [(p["nome"], p["git"], p["projeto"]) for p in pessoal["pastas"]] == [
        ("bot-exemplo", True, None),
        ("catalogo-livros", False, "catalogo-livros"),
    ]


@pytest.mark.parametrize("caminho", ["..", "pessoal/../..", "/etc", "C:/Windows"])
def test_travessia_recusada(api: TestClient, caminho: str):
    assert api.get("/api/pastas", params={"caminho": caminho}).status_code == 422
    assert api.post("/api/pastas/detectar", json={"caminho": caminho}).status_code == 422
    corpo = {"caminho": caminho, "slug": "x", "nome": "X", "arquivos": [".skyle.toml"]}
    assert api.post("/api/pastas/gravar", json=corpo).status_code == 422


def test_pasta_inexistente(api: TestClient):
    assert api.get("/api/pastas", params={"caminho": "nada"}).status_code == 404


def test_detectar(api: TestClient, raiz: Path):
    (raiz / "pessoal" / "bot-exemplo" / "pyproject.toml").write_text(
        '[project]\nversion = "2.1.0"\ndependencies = ["PySide6"]\n', encoding="utf-8"
    )
    resposta = api.post("/api/pastas/detectar", json={"caminho": "pessoal/bot-exemplo"})
    assert resposta.status_code == 200, resposta.text
    dados = resposta.json()
    assert dados["caminho"] == "pessoal/bot-exemplo"
    assert dados["pasta_host"] == r"C:\Users\fulano\Projetos\pessoal\bot-exemplo"
    assert dados["tipo"] == "desktop" and dados["versao"] == "2.1.0"
    assert dados["slug_sugerido"] == "bot-exemplo" and dados["projeto"] is None


def test_gravar_simulado_nao_escreve(api: TestClient, raiz: Path):
    corpo = {"caminho": "trabalho", "slug": "trab", "nome": "Trab", "arquivos": ["AGENTS.md"]}
    corpo["simular"] = True
    resposta = api.post("/api/pastas/gravar", json=corpo)
    assert resposta.status_code == 200, resposta.text
    (arquivo,) = resposta.json()["arquivos"]
    assert arquivo["acao"] == "criar" and "## Skyle (projeto: trab)" in arquivo["conteudo"]
    assert not (raiz / "trabalho" / "AGENTS.md").exists()


def test_gravar_em_pasta_existente(api: TestClient, raiz: Path, novo_projeto):
    projeto = novo_projeto("bot-exemplo", pasta_host=HOST + "/pessoal/bot-exemplo")
    corpo = {
        "caminho": "pessoal/bot-exemplo",
        "slug": "bot-exemplo",
        "nome": "Bot Exemplo",
        "arquivos": [".skyle.toml", "AGENTS.md", "CLAUDE.md"],
    }
    resposta = api.post("/api/pastas/gravar", json=corpo)
    assert resposta.status_code == 200, resposta.text
    assert [a["acao"] for a in resposta.json()["arquivos"]] == ["criar", "criar", "criar"]
    pasta = raiz / "pessoal" / "bot-exemplo"
    assert (pasta / ".skyle.toml").is_file() and not (pasta / "CHANGELOG.md").exists()

    de_novo = api.post("/api/pastas/gravar", json=corpo).json()
    assert [a["acao"] for a in de_novo["arquivos"]] == ["nada", "nada", "nada"]

    eventos = api.get(f"/api/projetos/{projeto['slug']}/eventos").json()
    assert [e["tipo"] for e in eventos].count("arquivos_gravados") == 1


@pytest.mark.skipif(shutil.which("git") is None, reason="git não instalado")
def test_criar_nova_pasta_com_git(api: TestClient, raiz: Path):
    corpo = {
        "caminho": "pessoal",
        "nova_pasta": "app-novo",
        "git_init": True,
        "slug": "app-novo",
        "nome": "App Novo",
        "arquivos": [".skyle.toml", "AGENTS.md", "CLAUDE.md", "CHANGELOG.md"],
    }
    resposta = api.post("/api/pastas/gravar", json=corpo)
    assert resposta.status_code == 200, resposta.text
    dados = resposta.json()
    assert dados["caminho"] == "pessoal/app-novo" and dados["git_iniciado"] is True
    pasta = raiz / "pessoal" / "app-novo"
    assert (pasta / ".git").is_dir()
    assert {p.name for p in pasta.iterdir()} >= set(corpo["arquivos"])

    repetida = api.post("/api/pastas/gravar", json=corpo)
    assert repetida.status_code == 409


@pytest.mark.parametrize("nome", ["..", "a/b", "nome.", " ", "a\\b"])
def test_nome_de_nova_pasta_invalido(api: TestClient, nome: str):
    corpo = {"caminho": "", "nova_pasta": nome, "slug": "x", "nome": "X"}
    assert api.post("/api/pastas/gravar", json=corpo).status_code == 422


def test_pasta_host_preenche_pasta_container(api: TestClient, novo_projeto, raiz: Path):
    projeto = novo_projeto(
        "bot-exemplo", pasta_host=r"C:\Users\fulano\Projetos\pessoal\bot-exemplo"
    )
    assert projeto["pasta_container"] == str(raiz / "pessoal" / "bot-exemplo")

    editado = api.patch(
        "/api/projetos/bot-exemplo",
        json={"pasta_container": None, "pasta_host": HOST + "/trabalho"},
    ).json()
    assert editado["pasta_container"] == str(raiz / "trabalho")


def test_inicializacao_preenche_pasta_container(ambiente: Ambiente, raiz: Path):
    # Projeto gravado sem pasta_container (como o skyle, cadastrado antes da fase 6).
    sem_raiz = Ambiente(data_dir=ambiente.data_dir, static_dir=ambiente.static_dir)
    with TestClient(criar_app(sem_raiz)) as cliente:
        with Session(cliente.app.state.engine) as sessao:
            workspace = Workspace(nome="Pessoal", cor="#2BB7A8")
            sessao.add(workspace)
            sessao.flush()
            sessao.add(
                Projeto(
                    workspace_id=workspace.id,
                    slug="skyle",
                    nome="Skyle",
                    tipo=TipoProjeto.WEB,
                    modo=ModoProjeto.PASTA,
                    pasta_host=r"C:\Users\fulano\Projetos\pessoal\catalogo-livros",
                )
            )
            sessao.commit()

    with TestClient(criar_app(ambiente)) as cliente:
        cliente.headers["Authorization"] = f"Bearer {cliente.app.state.token}"
        projeto = cliente.get("/api/projetos/skyle").json()
    assert projeto["pasta_container"] == str(raiz / "pessoal" / "catalogo-livros")


# Aba Changelog


def test_changelog_da_pasta(api: TestClient, raiz: Path, novo_projeto):
    pasta = raiz / "pessoal" / "catalogo-livros"
    (pasta / "CHANGELOG.md").write_text(
        "# Changelog\n\n## [Unreleased]\n\n### Added\n\n- PDF (#24)\n", encoding="utf-8"
    )
    novo_projeto("catalogo-livros", pasta_host=HOST + "/pessoal/catalogo-livros")
    dados = api.get("/api/projetos/catalogo-livros/changelog").json()
    assert dados["disponivel"] is True and dados["arquivo"] == "CHANGELOG.md"
    (versao,) = dados["versoes"]
    assert versao["nome"] == "Unreleased"
    assert versao["grupos"][0]["itens"] == [{"texto": "PDF", "cards": [24]}]


@pytest.mark.parametrize(
    ("campos", "motivo"),
    [
        ({"modo": "ideia"}, "sem pasta local"),
        ({"pasta_host": "D:/Outros/app"}, "não está dentro da pasta raiz"),
        ({"pasta_host": HOST + "/trabalho"}, "não tem CHANGELOG.md"),
        ({"pasta_container": "/etc"}, "não está dentro da pasta raiz"),
    ],
)
def test_changelog_indisponivel(api: TestClient, novo_projeto, campos: dict, motivo: str):
    novo_projeto("app", **campos)
    dados = api.get("/api/projetos/app/changelog").json()
    assert dados["disponivel"] is False
    assert motivo in dados["motivo"]
