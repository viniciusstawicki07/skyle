# SPDX-License-Identifier: AGPL-3.0-or-later
"""Git local: aba Commits, ligação `#N` com cards e varredura incremental."""

# pylint: disable=redefined-outer-name  # padrão de fixtures do pytest

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from apoio_git import HOST, ambiente, git_isolado, raiz, rodar_git  # pylint: disable=unused-import
from skyle import commits, git
from skyle.commits import cards_citados, varrer_todos
from skyle.models import Evento


def novo_repositorio(pasta: Path) -> Path:
    """`git init` com a branch main."""
    pasta.mkdir(parents=True, exist_ok=True)
    rodar_git(pasta, "init", "-q", "-b", "main")
    return pasta


def commitar(pasta: Path, mensagem: str, nome: str = "notas.txt") -> str:
    """Acrescenta uma linha ao arquivo e faz commit; devolve o hash."""
    arquivo = pasta / nome
    anterior = arquivo.read_text(encoding="utf-8") if arquivo.exists() else ""
    arquivo.write_text(anterior + mensagem + "\n", encoding="utf-8")
    rodar_git(pasta, "add", nome)
    rodar_git(pasta, "commit", "-q", "-m", mensagem)
    return rodar_git(pasta, "rev-parse", "HEAD")


@pytest.fixture
def repo(raiz: Path) -> Path:
    """Repositório `app` dentro da raiz, com um commit inicial."""
    pasta = novo_repositorio(raiz / "app")
    commitar(pasta, "chore: início")
    return pasta


@pytest.fixture
def projeto_git(novo_projeto, repo: Path) -> dict:
    """Projeto com pasta apontando para o repositório `app`."""
    return novo_projeto("app", modo="pasta", pasta_container=str(repo))


def criar_cards(api: TestClient, slug: str, quantidade: int) -> list[dict]:
    """Cria cards "Card 1", "Card 2"... em "A fazer"."""
    cards = []
    for indice in range(quantidade):
        resposta = api.post(f"/api/projetos/{slug}/cards", json={"titulo": f"Card {indice + 1}"})
        assert resposta.status_code == 201, resposta.text
        cards.append(resposta.json())
    return cards


def card(api: TestClient, slug: str, numero: int) -> dict:
    """Card do projeto pelo número."""
    return next(c for c in api.get(f"/api/projetos/{slug}/cards").json() if c["numero"] == numero)


def varrer(api: TestClient) -> int:
    """Uma rodada da varredura periódica."""
    app = api.app
    return varrer_todos(app.state.engine, app.state.ambiente.raiz)


def eventos_de_commit(api: TestClient) -> list[Evento]:
    """Eventos de ligação de commit, direto do banco."""
    with Session(api.app.state.engine) as sessao:
        return list(sessao.exec(select(Evento).where(Evento.tipo == "commit_ligado")))


# Citações


@pytest.mark.parametrize(
    ("mensagem", "esperado"),
    [
        ("feat: status (#10 #11)", [10, 11]),
        ("fix #7\n\nVer também #8 e #7.", [7, 8]),
        ("#3 no começo", [3]),
        ("lista: #4, #5; [#6]", [4, 5, 6]),
        ("sem número", []),
        ("a#3 e http://x/y#4 e cor #ffffff", []),
    ],
)
def test_cards_citados(mensagem: str, esperado: list[int]):
    assert cards_citados(mensagem) == esperado


# safe.directory


def test_safe_directory_restrito_a_raiz(tmp_path: Path):
    raiz = tmp_path / "projetos"
    (raiz / "app").mkdir(parents=True)
    fora = tmp_path / "fora"
    fora.mkdir()
    git.configurar_raiz(raiz)
    try:
        dentro = git._opcoes_seguranca(raiz / "app")  # pylint: disable=protected-access
        de_fora = git._opcoes_seguranca(fora)  # pylint: disable=protected-access
    finally:
        git.configurar_raiz(None)

    base = raiz.resolve().as_posix()
    assert dentro == [
        "-c", f"safe.directory={base}/*",
        "-c", f"safe.directory={(raiz / 'app').resolve().as_posix()}",
    ]
    assert de_fora == ["-c", f"safe.directory={base}/*"]
    assert "safe.directory=*" not in dentro + de_fora


def test_sem_raiz_nao_libera_nada(tmp_path: Path):
    git.configurar_raiz(None)
    assert not git._opcoes_seguranca(tmp_path)  # pylint: disable=protected-access


# Ligação #N


def test_primeira_varredura_liga_mas_nao_move(api: TestClient, projeto_git: dict, repo: Path):
    criar_cards(api, "app", 3)
    commitar(repo, "feat: tela nova (#1 #2)")
    commitar(repo, "fix: corrige #3 e cita #99, que não existe")

    assert varrer(api) == 3

    assert {c["numero"]: c["coluna"] for c in api.get("/api/projetos/app/cards").json()} == {
        1: "todo", 2: "todo", 3: "todo",
    }
    eventos = eventos_de_commit(api)
    assert len(eventos) == 3
    assert {e.ator for e in eventos} == {"sistema"}
    assert any("#3 citado no commit" in e.texto for e in eventos)
    assert projeto_git["slug"] == "app"


def test_nao_duplica_pelo_hash(api: TestClient, projeto_git: dict, repo: Path):
    criar_cards(api, "app", 1)
    commitar(repo, "feat: algo #1")
    assert varrer(api) == 1
    assert varrer(api) == 0

    # Mesmo após esquecer o último hash lido, o par card+hash não se repete.
    with Session(api.app.state.engine) as sessao:
        from skyle.models import LeituraGit  # pylint: disable=import-outside-toplevel

        sessao.delete(sessao.get(LeituraGit, projeto_git["id"]))
        sessao.commit()
    assert varrer(api) == 0
    assert len(eventos_de_commit(api)) == 1
    assert len(api.get(f"/api/cards/{card(api, 'app', 1)['id']}/commits").json()) == 1


def test_rede_de_seguranca_em_commit_novo(api: TestClient, projeto_git: dict, repo: Path):
    cards = criar_cards(api, "app", 4)
    api.patch(f"/api/cards/{cards[1]['id']}", json={"coluna": "doing"})
    api.patch(f"/api/cards/{cards[2]['id']}", json={"coluna": "done"})
    api.patch(f"/api/cards/{cards[3]['id']}", json={"coluna": "testing"})
    varrer(api)  # primeira leitura: só o commit inicial

    commitar(repo, "feat: entrega (#1 #2 #3 #4)")
    assert varrer(api) == 4

    colunas = {c["numero"]: c["coluna"] for c in api.get("/api/projetos/app/cards").json()}
    assert colunas == {1: "testing", 2: "testing", 3: "done", 4: "testing"}
    movidos = [
        e for e in api.get("/api/projetos/app/eventos").json() if e["tipo"] == "card_movido"
        and e["ator"] == "sistema"
    ]
    assert {e["texto"] for e in movidos} == {
        "#1 movido para Em testes",
        "#2 movido para Em testes",
    }
    assert projeto_git["modo"] == "pasta"


def test_merge_commit_nao_liga(api: TestClient, projeto_git: dict, repo: Path):
    criar_cards(api, "app", 2)
    rodar_git(repo, "checkout", "-q", "-b", "recurso")
    commitar(repo, "feat: no ramo #1", "ramo.txt")
    rodar_git(repo, "checkout", "-q", "main")
    commitar(repo, "docs: na main")
    rodar_git(repo, "merge", "-q", "--no-ff", "recurso", "-m", "Merge pull request #2 from recurso")

    varrer(api)

    assert len(api.get(f"/api/cards/{card(api, 'app', 1)['id']}/commits").json()) == 1
    assert api.get(f"/api/cards/{card(api, 'app', 2)['id']}/commits").json() == []
    lista = api.get("/api/projetos/app/commits").json()["commits"]
    assert lista[0]["merge"] is True
    assert lista[0]["cards"] == []
    assert projeto_git


def test_abrir_a_aba_varre(api: TestClient, projeto_git: dict, repo: Path):
    criar_cards(api, "app", 1)
    commitar(repo, "feat: algo (#1)")

    dados = api.get("/api/projetos/app/commits").json()

    assert dados["commits"][0]["cards"] == [1]
    ligados = api.get(f"/api/cards/{card(api, 'app', 1)['id']}/commits").json()
    assert [c["titulo"] for c in ligados] == ["feat: algo (#1)"]
    assert ligados[0]["autor"] == "Fulano"
    assert projeto_git


# Aba Commits


def test_aba_commits_com_branch_tags_versao_e_paginas(
    api: TestClient, projeto_git: dict, repo: Path
):
    (repo / "pyproject.toml").write_text('[project]\nname = "app"\nversion = "1.2.0"\n', "utf-8")
    rodar_git(repo, "add", "pyproject.toml")
    commitar(repo, "chore(release): v1.2.0")
    rodar_git(repo, "tag", "-a", "v1.2.0", "-m", "v1.2.0")
    for indice in range(4):
        commitar(repo, f"feat: passo {indice} #{indice + 50}")

    pagina1 = api.get("/api/projetos/app/commits?por_pagina=3").json()
    pagina2 = api.get("/api/projetos/app/commits?por_pagina=3&pagina=2").json()

    assert pagina1["disponivel"] is True
    assert pagina1["fonte"] == "local"
    assert pagina1["branch"] == "main"
    assert pagina1["ultima_tag"] == "v1.2.0"
    assert pagina1["versao_manifesto"] == "1.2.0"
    assert pagina1["manifesto"] == "pyproject.toml"
    assert pagina1["divergencia"] is None
    assert [c["titulo"] for c in pagina1["commits"]] == [
        "feat: passo 3 #53", "feat: passo 2 #52", "feat: passo 1 #51",
    ]
    assert pagina1["commits"][0]["cards"] == []  # #53 não existe no projeto
    assert pagina1["tem_mais"] is True
    assert len(pagina1["commits"][0]["hash_curto"]) >= 7
    marcado = next(c for c in pagina2["commits"] if c["titulo"] == "chore(release): v1.2.0")
    assert marcado["tags"] == ["v1.2.0"]
    assert pagina2["tem_mais"] is False
    assert projeto_git


def test_a_frente_e_atras_pela_referencia_local(
    api: TestClient, novo_projeto, raiz: Path, repo: Path
):
    clone = raiz / "clone"
    rodar_git(raiz, "clone", "-q", str(repo), str(clone))
    commitar(clone, "feat: local 1")
    commitar(clone, "feat: local 2")
    novo_projeto("clone", modo="pasta", pasta_container=str(clone))

    dados = api.get("/api/projetos/clone/commits").json()

    assert dados["divergencia"] == {"referencia": "origin/main", "a_frente": 2, "atras": 0}


def test_repositorio_sem_commits(api: TestClient, novo_projeto, raiz: Path):
    vazio = novo_repositorio(raiz / "vazio")
    novo_projeto("vazio", modo="pasta", pasta_container=str(vazio))

    dados = api.get("/api/projetos/vazio/commits").json()

    assert dados["disponivel"] is True
    assert dados["commits"] == []
    assert dados["branch"] == "main"
    assert dados["ultima_tag"] is None
    assert varrer(api) == 0


def test_pasta_que_nao_e_repositorio(api: TestClient, novo_projeto, raiz: Path):
    (raiz / "solta").mkdir()
    novo_projeto("solta", modo="pasta", pasta_container=str(raiz / "solta"))

    dados = api.get("/api/projetos/solta/commits").json()

    assert dados == {
        **dados,
        "disponivel": False,
        "motivo": "a pasta não é um repositório git",
        "commits": [],
    }
    assert varrer(api) == 0


def test_projeto_ideia_sem_commits(api: TestClient, novo_projeto):
    novo_projeto("ideia", modo="ideia")
    dados = api.get("/api/projetos/ideia/commits").json()
    assert dados["disponivel"] is False
    assert dados["motivo"] == "projeto sem pasta local"


def test_commits_exigem_token(cliente: TestClient):
    assert cliente.get("/api/projetos/app/commits").status_code == 401
    assert cliente.get("/api/cards/1/commits").status_code == 401


def test_erro_numa_pasta_nao_afeta_as_outras(
    api: TestClient, novo_projeto, raiz: Path, monkeypatch: pytest.MonkeyPatch
):
    for nome in ("quebrado", "bom"):
        pasta = novo_repositorio(raiz / nome)
        novo_projeto(nome, modo="pasta", pasta_container=str(pasta))
        criar_cards(api, nome, 1)
        commitar(pasta, "feat: algo #1")
    original = commits.varrer_projeto

    def varrer_com_falha(sessao, projeto, raiz_montada):
        if projeto.slug == "quebrado":
            raise RuntimeError("git travou")
        return original(sessao, projeto, raiz_montada)

    monkeypatch.setattr(commits, "varrer_projeto", varrer_com_falha)

    assert varrer(api) == 1
    assert len(api.get(f"/api/cards/{card(api, 'bom', 1)['id']}/commits").json()) == 1
