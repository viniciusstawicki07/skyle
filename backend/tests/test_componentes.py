# SPDX-License-Identifier: AGPL-3.0-or-later
"""Projetos multirepo (fase 15): componentes, migração, commits e verificação por componente."""

# pylint: disable=redefined-outer-name  # padrão de fixtures do pytest

import sqlite3
from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from mcp import Client
from mcp.types import Implementation
from sqlmodel import Session, select

from apoio_git import ambiente, git_isolado, raiz, rodar_git  # pylint: disable=unused-import
from skyle.commits import varrer_todos
from skyle.config import Ambiente
from skyle.db import criar_engine, migrar
from skyle.deteccao import detectar
from skyle.models import Card, Coluna, CommitCard, UsoTempo
from skyle.uso import religar

CHANGELOG = """# Changelog

## [Unreleased]

### Added

- {linha}

## [{versao}] - 2026-10-01

### Added

- Primeira versão
"""


def repositorio(pasta: Path, versao: str, linha: str, manifesto: str) -> Path:
    """Repositório com CHANGELOG, manifesto e um commit que cita #1."""
    pasta.mkdir(parents=True)
    rodar_git(pasta, "init", "-q", "-b", "main")
    (pasta / "CHANGELOG.md").write_text(
        CHANGELOG.format(linha=linha, versao=versao), encoding="utf-8"
    )
    if manifesto == "VERSION":
        (pasta / "VERSION").write_text(f"{versao}\n", encoding="utf-8")
    else:
        (pasta / "package.json").write_text(f'{{"version": "{versao}"}}', encoding="utf-8")
    rodar_git(pasta, "add", ".")
    rodar_git(pasta, "commit", "-q", "-m", f"feat: início do {pasta.name} (#1)")
    rodar_git(pasta, "tag", f"v{versao}")
    return pasta


@pytest.fixture
def multirepo(raiz: Path) -> Path:
    """Pasta comum (não é repositório) com dois repositórios: backend e frontend."""
    pasta = raiz / "CatalogoDemo"
    repositorio(pasta / "catalogo-demo-backend", "1.3.0", "Exportar notas (#1)", "VERSION")
    repositorio(pasta / "catalogo-demo-frontend", "1.2.0", "Tela nova", "package.json")
    return pasta


@pytest.fixture
def projeto_multi(api: TestClient, workspace: dict, multirepo: Path) -> dict:
    """Projeto multirepo com os dois componentes."""
    resposta = api.post(
        "/api/projetos",
        json={
            "workspace_id": workspace["id"],
            "slug": "catalogo-demo",
            "nome": "Catálogo de Livros",
            "pasta_container": str(multirepo),
            "componentes": [
                {"nome": "backend", "pasta_container": str(multirepo / "catalogo-demo-backend")},
                {"nome": "frontend", "pasta_container": str(multirepo / "catalogo-demo-frontend")},
            ],
        },
    )
    assert resposta.status_code == 201, resposta.text
    return resposta.json()


def test_projeto_simples_ganha_um_componente_espelho(api: TestClient, novo_projeto) -> None:
    projeto = novo_projeto("app", pasta_host="C:/Projetos/app", tipo="desktop")
    componentes = projeto["componentes"]
    assert [(c["nome"], c["pasta_host"], c["tipo"]) for c in componentes] == [
        ("app", "C:/Projetos/app", "desktop")
    ]
    editado = api.patch("/api/projetos/app", json={"manifesto_versao": "backend/pyproject.toml"})
    assert editado.json()["componentes"][0]["manifesto_versao"] == "backend/pyproject.toml"


def test_crud_e_ordem_dos_componentes(api: TestClient, projeto_multi: dict) -> None:
    ids = [c["id"] for c in projeto_multi["componentes"]]
    assert [c["nome"] for c in projeto_multi["componentes"]] == ["backend", "frontend"]
    novo = api.post(
        "/api/projetos/catalogo-demo/componentes", json={"nome": "docs", "tipo": "desktop"}
    )
    assert novo.status_code == 201, novo.text
    repetido = api.post("/api/projetos/catalogo-demo/componentes", json={"nome": "Docs"})
    assert repetido.status_code == 409
    ordem = [novo.json()["id"], *ids]
    resposta = api.put("/api/projetos/catalogo-demo/componentes/ordem", json={"ids": ordem})
    assert [c["nome"] for c in resposta.json()] == ["docs", "backend", "frontend"]
    assert api.get("/api/projetos/catalogo-demo").json()["tipo"] == "desktop"
    assert api.patch(f"/api/componentes/{ids[1]}", json={"nome": "web"}).json()["nome"] == "web"
    for componente_id in (novo.json()["id"], ids[1]):
        assert api.delete(f"/api/componentes/{componente_id}").status_code == 204
    assert api.delete(f"/api/componentes/{ids[0]}").status_code == 409


def test_card_com_componente_e_marco_com_versao_por_componente(
    api: TestClient, projeto_multi: dict, novo_projeto
) -> None:
    backend, frontend = (c["id"] for c in projeto_multi["componentes"])
    card = api.post(
        "/api/projetos/catalogo-demo/cards", json={"titulo": "Exportar", "componente_id": backend}
    )
    assert card.json()["componente_id"] == backend
    outro = novo_projeto("outro")
    alheio = outro["componentes"][0]["id"]
    errado = api.patch(f"/api/cards/{card.json()['id']}", json={"componente_id": alheio})
    assert errado.status_code == 422
    marco = api.post(
        "/api/projetos/catalogo-demo/marcos",
        json={
            "nome": "1.4",
            "versoes_componentes": {str(backend): "1.4.0", str(frontend): "1.3.0"},
        },
    )
    assert marco.status_code == 201, marco.text
    assert marco.json()["versoes_componentes"] == {str(backend): "1.4.0", str(frontend): "1.3.0"}
    removido = api.delete(f"/api/componentes/{frontend}")
    assert removido.status_code == 204
    marcos = api.get("/api/projetos/catalogo-demo/marcos").json()
    assert marcos[0]["versoes_componentes"] == {str(backend): "1.4.0"}


def test_commits_juntam_os_repositorios_e_ligam_ao_card(
    api: TestClient, projeto_multi: dict
) -> None:
    api.post("/api/projetos/catalogo-demo/cards", json={"titulo": "Primeiro"})
    varrer_todos(api.app.state.engine, api.app.state.ambiente.raiz)
    with Session(api.app.state.engine) as sessao:
        ligacoes = sessao.exec(select(CommitCard)).all()
    assert len(ligacoes) == 2
    assert len({ligacao.componente_id for ligacao in ligacoes}) == 2
    lista = api.get("/api/projetos/catalogo-demo/commits").json()
    assert {c["componente"] for c in lista["commits"]} == {"backend", "frontend"}
    assert [c["nome"] for c in lista["componentes"]] == ["backend", "frontend"]
    assert {c["versao_manifesto"] for c in lista["componentes"]} == {"1.3.0", "1.2.0"}
    frontend = projeto_multi["componentes"][1]["id"]
    filtrado = api.get(f"/api/projetos/catalogo-demo/commits?componente={frontend}").json()
    assert {c["componente"] for c in filtrado["commits"]} == {"frontend"}


def test_verificacao_por_componente_e_selo_do_projeto(api: TestClient, projeto_multi: dict) -> None:
    resultado = api.get("/api/projetos/catalogo-demo/verificacao").json()
    assert [c["componente"] for c in resultado["componentes"]] == ["backend", "frontend"]
    versoes = {c["componente"]: c["versoes"]["manifesto"] for c in resultado["componentes"]}
    assert versoes == {"backend": "1.3.0", "frontend": "1.2.0"}
    assert versoes_manifesto_vem_do_version(resultado)
    resumo = api.get("/api/projetos/catalogo-demo/resumo").json()
    assert [(v["nome"], v["versao"]) for v in resumo["versoes"]] == [
        ("backend", "1.3.0"),
        ("frontend", "1.2.0"),
    ]
    ordem = {"cinza": 0, "verde": 1, "amarelo": 2, "vermelho": 3}
    pior = max(resultado["componentes"], key=lambda c: ordem[c["selo"]])["selo"]
    assert resultado["selo"] == pior
    frontend = projeto_multi["componentes"][1]["id"]
    changelog = api.get(f"/api/projetos/catalogo-demo/changelog?componente={frontend}").json()
    assert changelog["versoes"][1]["versao"] == "1.2.0"


def versoes_manifesto_vem_do_version(resultado: dict) -> bool:
    """O backend usa o arquivo VERSION como manifesto."""
    backend = resultado["componentes"][0]["versoes"]
    return backend["manifesto_arquivo"] == "VERSION"


@pytest.mark.usefixtures("projeto_multi")
def test_card_sem_componente_vai_para_o_changelog_que_traz_a_entrada(api: TestClient) -> None:
    card = api.post("/api/projetos/catalogo-demo/cards", json={"titulo": "Tela"}).json()
    api.patch(f"/api/cards/{card['id']}", json={"changelog_linha": "Tela nova", "coluna": "doing"})
    with Session(api.app.state.engine) as sessao:
        registro = sessao.get(Card, card["id"])
        registro.coluna = Coluna.TESTING
        sessao.add(registro)
        sessao.commit()
    resultado = api.get("/api/projetos/catalogo-demo/verificacao").json()
    cards = {c["componente"]: c["verificacoes"][4] for c in resultado["componentes"]}
    assert cards["frontend"]["estado"] == "ok"
    assert cards["backend"]["estado"] == "ok"


def test_detecta_versao_no_arquivo_version(tmp_path: Path) -> None:
    pasta = tmp_path / "api"
    pasta.mkdir()
    (pasta / "VERSION").write_text("v2.4.1\n", encoding="utf-8")
    deteccao = detectar(pasta)
    assert (deteccao.versao, deteccao.manifesto) == ("2.4.1", "VERSION")


def test_migracao_0017_cria_um_componente_por_projeto(tmp_path: Path) -> None:
    ambiente_ = Ambiente(data_dir=tmp_path / "dados", static_dir=tmp_path / "interface")
    engine = criar_engine(ambiente_)
    migrar(engine, "0016")
    with engine.begin() as conexao:
        conexao.exec_driver_sql(
            "INSERT INTO workspace (id, nome, cor, ordem, criado_em)"
            " VALUES (1, 'W', '#2BB7A8', 0, '2026-10-01')"
        )
        conexao.exec_driver_sql(
            "INSERT INTO projeto (id, workspace_id, slug, nome, descricao, tipo, modo,"
            " pasta_host, manifesto_versao, versao, ultimo_numero_card, limite_em_andamento,"
            " visiveis_concluido, criado_em) VALUES (7, 1, 'app', 'App', '', 'mobile', 'pasta',"
            " 'C:/Projetos/app', 'pubspec.yaml', '1.0.0', 0, 3, 5, '2026-10-01')"
        )
        conexao.exec_driver_sql(
            "INSERT INTO leitura_git (projeto_id, ultimo_hash, lido_em)"
            " VALUES (7, 'abc1234', '2026-10-01')"
        )
    migrar(engine)
    engine.dispose()
    assert list((tmp_path / "dados" / "backups").glob("antes-0016-*.sqlite"))
    banco = sqlite3.connect(tmp_path / "dados" / "skyle.db")
    try:
        componente = banco.execute(
            "SELECT id, projeto_id, nome, tipo, pasta_host, manifesto_versao, versao"
            " FROM componente"
        ).fetchall()
        assert componente == [(1, 7, "app", "mobile", "C:/Projetos/app", "pubspec.yaml", "1.0.0")]
        assert banco.execute("SELECT componente_id, ultimo_hash FROM leitura_git").fetchall() == [
            (1, "abc1234")
        ]
        assert banco.execute("PRAGMA foreign_key_check").fetchall() == []
    finally:
        banco.close()


@pytest.fixture
def anyio_backend() -> str:
    """Os testes assíncronos rodam no asyncio."""
    return "asyncio"


async def _mcp(api: TestClient, ferramenta: str, **argumentos) -> tuple[str, bool]:
    async with Client(
        api.app.state.servidor_mcp, client_info=Implementation(name="claude-code", version="1")
    ) as mcp:
        resultado = await mcp.call_tool(ferramenta, argumentos)
    return "".join(bloco.text for bloco in resultado.content), resultado.is_error


@pytest.mark.anyio
@pytest.mark.usefixtures("projeto_multi")
async def test_mcp_marca_componente_pelo_nome_ou_pela_linha_do_changelog(api: TestClient) -> None:
    projeto = "catalogo-demo"
    texto, erro = await _mcp(
        api, "skyle_start", projeto=projeto, titulo="Api", componente="backend"
    )
    assert (texto, erro) == ("ok #1", False)
    texto, erro = await _mcp(api, "skyle_start", projeto=projeto, titulo="X", componente="docs")
    assert erro and "use backend, frontend" in texto
    await _mcp(api, "skyle_start", projeto="catalogo-demo", titulo="Tela")
    texto, _ = await _mcp(
        api, "skyle_done", projeto="catalogo-demo", card=2, resumo="Feito.", proximo="Testar.",
        changelog="- Tela nova",
    )
    assert texto == "ok #2"
    cards = {c["numero"]: c for c in api.get("/api/projetos/catalogo-demo/cards").json()}
    lidos = api.get("/api/projetos/catalogo-demo/componentes").json()
    componentes = {c["nome"]: c["id"] for c in lidos}
    assert cards[1]["componente_id"] == componentes["backend"]
    assert cards[2]["componente_id"] == componentes["frontend"]


def test_detecta_repositorios_em_pasta_comum_e_simula_os_arquivos(
    api: TestClient, multirepo: Path
) -> None:
    (multirepo / "media").mkdir()
    (multirepo / "dados.csv").write_text("nao,deve,ser,lido\n", encoding="utf-8")
    deteccao = detectar(multirepo)
    assert [(r.caminho, r.nome_sugerido, r.versao, r.manifesto) for r in deteccao.repositorios] == [
        ("catalogo-demo-backend", "backend", "1.3.0", "VERSION"),
        ("catalogo-demo-frontend", "frontend", "1.2.0", "package.json"),
    ]
    resposta = api.post(
        "/api/pastas/gravar",
        json={
            "caminho": "CatalogoDemo/catalogo-demo-backend",
            "slug": "catalogo-demo",
            "nome": "Catálogo de Livros",
            "arquivos": [".skyle.toml", "AGENTS.md"],
            "componente": "backend",
            "simular": True,
        },
    )
    assert resposta.status_code == 200, resposta.text
    conteudos = {a["arquivo"]: a["conteudo"] for a in resposta.json()["arquivos"]}
    assert 'componente = "backend"' in conteudos[".skyle.toml"]
    assert '`componente="backend"`' in conteudos["AGENTS.md"]
    assert not (multirepo / "catalogo-demo-backend" / ".skyle.toml").exists()


def test_tempo_e_tokens_de_cwd_no_componente_vao_para_o_projeto(
    api: TestClient, projeto_multi: dict, multirepo: Path
) -> None:
    agora_ = datetime.now(UTC)
    with Session(api.app.state.engine) as sessao:
        sessao.add(
            UsoTempo(
                chave="t" * 64, fonte="claude", agente="claude", sessao_hash="s" * 64,
                inicio_em=agora_, fim_em=agora_, segundos=10, parte="modelo",
                cwd=str(multirepo / "catalogo-demo-frontend" / "src"),
            )
        )
        sessao.commit()
        religar(sessao)
        sessao.commit()
        trecho = sessao.exec(select(UsoTempo)).one()
    assert trecho.projeto_id == projeto_multi["id"]
    assert trecho.componente_id == projeto_multi["componentes"][1]["id"]
