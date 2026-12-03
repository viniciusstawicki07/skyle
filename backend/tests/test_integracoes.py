# SPDX-License-Identifier: AGPL-3.0-or-later
"""GitHub e GitLab por token pessoal: tokens, teste de conexão e aba Commits.

Todas as respostas dos provedores são simuladas: nenhum teste fala com a internet.
"""

# pylint: disable=redefined-outer-name  # padrão de fixtures do pytest

import logging
from collections.abc import Callable

import pytest
from fastapi.testclient import TestClient

from skyle import provedores
from skyle.provedores import CacheProvedores, PaginaRemota, Resposta, identificar_repositorio

TOKEN_GITHUB = "ghp_tokenDeTesteMuitoSecreto1234"
TOKEN_GITLAB = "glpat-outroTokenDeTesteSecreto9876"
SHA1 = "1" * 40
SHA2 = "2" * 40
SHA3 = "3" * 40


class ApiFalsa:
    """Responde por URL exata (sem a query) e guarda cada pedido feito."""

    def __init__(self) -> None:
        self.rotas: dict[str, Callable[[str], Resposta]] = {}
        self.pedidos: list[tuple[str, dict[str, str]]] = []

    def __call__(self, url: str, cabecalhos: dict[str, str]) -> Resposta:
        self.pedidos.append((url, cabecalhos))
        base = url.split("?", 1)[0]
        if base not in self.rotas:
            raise AssertionError(f"pedido inesperado: {base}")
        return self.rotas[base](url)

    def responder(self, url: str, dados, status: int = 200, cabecalhos: dict | None = None):
        """Resposta fixa para a URL."""
        self.rotas[url] = lambda _url: Resposta(status, dados, cabecalhos or {})


@pytest.fixture
def falsa(monkeypatch: pytest.MonkeyPatch) -> ApiFalsa:
    """Troca o HTTP do provedor pela API falsa."""
    api_falsa = ApiFalsa()
    monkeypatch.setattr(provedores, "_requisitar", api_falsa)
    return api_falsa


def commit_github(sha: str, mensagem: str, pais: int = 1, data: str = "2026-10-10T12:00:00Z"):
    """Commit no formato da API do GitHub."""
    return {
        "sha": sha,
        "html_url": f"https://github.com/stawix/skyle/commit/{sha}",
        "commit": {"message": mensagem, "author": {"name": "Fulano", "date": data}},
        "parents": [{"sha": "0" * 40} for _ in range(pais)],
    }


def preparar_github(falsa: ApiFalsa, commits: list[dict], tem_mais: bool = False) -> None:
    """Repositório stawix/skyle com os commits e a tag v1.0.0."""
    base = "https://api.github.com/repos/stawix/skyle"
    falsa.responder(base, {"default_branch": "main"})
    falsa.responder(
        f"{base}/commits",
        commits,
        cabecalhos={"link": '<https://api.github.com/x?page=2>; rel="next"'} if tem_mais else {},
    )
    falsa.responder(f"{base}/tags", [{"name": "v1.0.0", "commit": {"sha": SHA2}}])


@pytest.fixture
def projeto_github(novo_projeto) -> dict:
    """Projeto só com repositório no GitHub."""
    return novo_projeto("skyle", modo="repo", repo_url="https://github.com/stawix/skyle")


def criar_cards(api: TestClient, slug: str, quantidade: int) -> None:
    """Cria cards em "A fazer"."""
    for indice in range(quantidade):
        resposta = api.post(f"/api/projetos/{slug}/cards", json={"titulo": f"Card {indice + 1}"})
        assert resposta.status_code == 201


def colunas(api: TestClient, slug: str) -> dict[int, str]:
    """Coluna de cada card, pelo número."""
    return {c["numero"]: c["coluna"] for c in api.get(f"/api/projetos/{slug}/cards").json()}


# Endereço do repositório


@pytest.mark.parametrize(
    ("url", "esperado"),
    [
        ("https://github.com/stawix/skyle", ("github", "stawix/skyle")),
        ("git@github.com:stawix/skyle.git", ("github", "stawix/skyle")),
        ("https://github.com/stawix/skyle/tree/main", ("github", "stawix/skyle")),
        ("https://gitlab.com/grupo/sub/projeto", ("gitlab", "grupo/sub/projeto")),
    ],
)
def test_identifica_o_repositorio(url: str, esperado: tuple[str, str]):
    repo = identificar_repositorio(url, "https://gitlab.com")
    assert (repo.provedor, repo.caminho) == esperado


def test_gitlab_proprio_e_repositorio_desconhecido():
    proprio = identificar_repositorio(
        "https://git.exemplo.com/time/app.git", "https://git.exemplo.com"
    )
    assert (proprio.provedor, proprio.caminho) == ("gitlab", "time/app")
    assert identificar_repositorio("https://bitbucket.org/a/b", "https://gitlab.com") == (
        "repositório fora do GitHub e do GitLab configurado"
    )
    assert identificar_repositorio(None, "https://gitlab.com") == (
        "o projeto não tem endereço de repositório"
    )


# Tokens


def test_integracoes_exigem_token(cliente: TestClient):
    assert cliente.get("/api/integracoes").status_code == 401
    assert cliente.put("/api/integracoes/github", json={"token": TOKEN_GITHUB}).status_code == 401


def test_sem_tokens_no_inicio(api: TestClient):
    assert api.get("/api/integracoes").json() == {
        "github": {"configurado": False, "final": None, "url": None},
        "gitlab": {"configurado": False, "final": None, "url": "https://gitlab.com"},
    }


def test_token_salvo_volta_so_com_os_4_ultimos(api: TestClient, projeto: dict):
    resposta = api.put("/api/integracoes/github", json={"token": TOKEN_GITHUB})

    assert resposta.status_code == 200
    assert resposta.headers["cache-control"] == "no-store"
    assert resposta.json()["github"] == {"configurado": True, "final": "1234", "url": None}
    assert TOKEN_GITHUB not in resposta.text
    assert TOKEN_GITHUB not in api.get("/api/integracoes").text
    eventos = api.get(f"/api/projetos/{projeto['slug']}/eventos").text + str(
        api.get("/api/workspaces/1/eventos").json()
    )
    assert TOKEN_GITHUB not in eventos


def test_gitlab_com_instancia_propria(api: TestClient):
    resposta = api.put(
        "/api/integracoes/gitlab", json={"token": TOKEN_GITLAB, "url": "git.exemplo.com/"}
    )
    assert resposta.json()["gitlab"] == {
        "configurado": True,
        "final": "9876",
        "url": "https://git.exemplo.com",
    }


@pytest.mark.parametrize(
    ("provedor", "corpo"),
    [
        ("gitlab", {"token": TOKEN_GITLAB, "url": "ftp://gitlab.exemplo.com"}),
        ("gitlab", {"token": TOKEN_GITLAB, "url": "https://usuario:senha@gitlab.exemplo.com"}),
        ("github", {"token": TOKEN_GITHUB, "url": "https://github.exemplo.com"}),
        ("github", {"token": "curto"}),
        ("bitbucket", {"token": TOKEN_GITHUB}),
    ],
)
def test_recusa_dados_invalidos(api: TestClient, provedor: str, corpo: dict):
    assert api.put(f"/api/integracoes/{provedor}", json=corpo).status_code == 422


def test_remover_token(api: TestClient):
    api.put("/api/integracoes/github", json={"token": TOKEN_GITHUB})
    resposta = api.delete("/api/integracoes/github")
    assert resposta.json()["github"] == {"configurado": False, "final": None, "url": None}


def test_testar_conexao(api: TestClient, falsa: ApiFalsa):
    api.put("/api/integracoes/github", json={"token": TOKEN_GITHUB})
    falsa.responder("https://api.github.com/user", {"login": "fulano"})

    resposta = api.post("/api/integracoes/github/testar")

    assert resposta.json() == {"ok": True, "mensagem": "conectado como fulano"}
    url, cabecalhos = falsa.pedidos[0]
    assert url == "https://api.github.com/user"
    assert cabecalhos["Authorization"] == f"Bearer {TOKEN_GITHUB}"


def test_testar_conexao_recusada_sem_expor_o_token(
    api: TestClient, falsa: ApiFalsa, caplog: pytest.LogCaptureFixture
):
    caplog.set_level(logging.DEBUG)
    api.put(
        "/api/integracoes/gitlab", json={"token": TOKEN_GITLAB, "url": "https://git.exemplo.com"}
    )
    falsa.responder("https://git.exemplo.com/api/v4/user", None, status=401)

    resposta = api.post("/api/integracoes/gitlab/testar")

    assert resposta.json() == {
        "ok": False,
        "mensagem": "o GitLab recusou o token; confira em Configurações › Integrações git",
    }
    assert falsa.pedidos[0][1]["PRIVATE-TOKEN"] == TOKEN_GITLAB
    assert TOKEN_GITLAB not in resposta.text
    assert TOKEN_GITLAB not in caplog.text


def test_testar_sem_token(api: TestClient):
    resposta = api.post("/api/integracoes/github/testar")
    assert resposta.status_code == 409
    assert resposta.json()["detail"] == "nenhum token do GitHub salvo"


# Aba Commits pelo provedor


def test_commits_do_github_com_ligacao(api: TestClient, falsa: ApiFalsa, projeto_github: dict):
    criar_cards(api, "skyle", 2)
    api.put("/api/integracoes/github", json={"token": TOKEN_GITHUB})
    preparar_github(
        falsa,
        [
            commit_github(SHA1, "Merge pull request #2 from x", pais=2),
            commit_github(SHA2, "feat: tela (#1 #99)\n\ncorpo"),
        ],
        tem_mais=True,
    )

    dados = api.get("/api/projetos/skyle/commits").json()

    assert dados["disponivel"] is True
    assert dados["fonte"] == "github"
    assert dados["branch"] == "main"
    assert dados["ultima_tag"] == "v1.0.0"
    assert dados["tem_mais"] is True
    assert dados["divergencia"] is None
    merge, feat = dados["commits"]
    assert merge["merge"] is True and merge["cards"] == []
    assert feat["titulo"] == "feat: tela (#1 #99)"
    assert feat["cards"] == [1]
    assert feat["tags"] == ["v1.0.0"]
    assert feat["hash_curto"] == SHA2[:7]
    assert feat["url"] == f"https://github.com/stawix/skyle/commit/{SHA2}"
    card1 = next(c for c in api.get("/api/projetos/skyle/cards").json() if c["numero"] == 1)
    assert [c["hash"] for c in api.get(f"/api/cards/{card1['id']}/commits").json()] == [SHA2]
    # Primeira leitura: liga, mas não move.
    assert colunas(api, "skyle") == {1: "todo", 2: "todo"}
    assert projeto_github["modo"] == "repo"
    assert all(url.startswith("https://api.github.com/") for url, _ in falsa.pedidos)


def test_cache_de_5_minutos(api: TestClient, falsa: ApiFalsa, projeto_github: dict):
    api.put("/api/integracoes/github", json={"token": TOKEN_GITHUB})
    preparar_github(falsa, [commit_github(SHA1, "feat: algo")])

    api.get("/api/projetos/skyle/commits")
    pedidos = len(falsa.pedidos)
    api.get("/api/projetos/skyle/commits")

    assert len(falsa.pedidos) == pedidos
    assert projeto_github


def test_cache_expira():
    agora = [0.0]
    cache = CacheProvedores(relogio=lambda: agora[0])
    pagina = PaginaRemota("main", None, [], {}, False)
    cache.guardar(("github", "a/b", 1, 30), pagina)

    agora[0] = 299
    assert cache.obter(("github", "a/b", 1, 30)) is pagina
    agora[0] = 300
    assert cache.obter(("github", "a/b", 1, 30)) is None


def test_rede_de_seguranca_na_leitura_seguinte(
    api: TestClient, falsa: ApiFalsa, projeto_github: dict
):
    criar_cards(api, "skyle", 2)
    api.put("/api/integracoes/github", json={"token": TOKEN_GITHUB})
    preparar_github(falsa, [commit_github(SHA1, "chore: início")])
    api.get("/api/projetos/skyle/commits")

    api.app.state.cache_provedores.limpar()
    preparar_github(
        falsa,
        [
            commit_github(SHA3, "feat: entrega #2", data="2099-01-01T00:00:00Z"),
            commit_github(SHA1, "chore: início"),
        ],
    )
    api.get("/api/projetos/skyle/commits")

    assert colunas(api, "skyle") == {1: "todo", 2: "testing"}
    assert projeto_github


def test_commits_do_gitlab_proprio(api: TestClient, falsa: ApiFalsa, novo_projeto):
    novo_projeto("app", modo="repo", repo_url="https://git.exemplo.com/time/sub/app")
    criar_cards(api, "app", 1)
    api.put(
        "/api/integracoes/gitlab", json={"token": TOKEN_GITLAB, "url": "https://git.exemplo.com"}
    )
    base = "https://git.exemplo.com/api/v4/projects/time%2Fsub%2Fapp"
    falsa.responder(base, {"default_branch": "develop"})
    falsa.responder(
        f"{base}/repository/commits",
        [
            {
                "id": SHA1,
                "short_id": SHA1[:8],
                "title": "fix: corrige #1",
                "message": "fix: corrige #1\n",
                "author_name": "Beltrano",
                "authored_date": "2026-10-09T10:00:00.000-03:00",
                "parent_ids": [SHA2],
                "web_url": f"https://git.exemplo.com/time/sub/app/-/commit/{SHA1}",
            }
        ],
        cabecalhos={"x-next-page": ""},
    )
    falsa.responder(f"{base}/repository/tags", [{"name": "v0.2.0", "commit": {"id": SHA2}}])

    dados = api.get("/api/projetos/app/commits").json()

    assert dados["fonte"] == "gitlab"
    assert dados["branch"] == "develop"
    assert dados["ultima_tag"] == "v0.2.0"
    assert dados["tem_mais"] is False
    assert dados["commits"][0]["cards"] == [1]
    assert dados["commits"][0]["autor"] == "Beltrano"
    assert all(cab["PRIVATE-TOKEN"] == TOKEN_GITLAB for _, cab in falsa.pedidos)


def test_commits_sem_token(api: TestClient, projeto_github: dict):
    dados = api.get("/api/projetos/skyle/commits").json()
    assert dados["disponivel"] is False
    assert dados["fonte"] == "github"
    assert dados["motivo"] == "salve um token do GitHub em Configurações › Integrações git"
    assert projeto_github


def test_erro_do_provedor_vira_motivo(
    api: TestClient, falsa: ApiFalsa, projeto_github: dict, caplog: pytest.LogCaptureFixture
):
    caplog.set_level(logging.DEBUG)
    api.put("/api/integracoes/github", json={"token": TOKEN_GITHUB})
    falsa.responder("https://api.github.com/repos/stawix/skyle", None, status=404)

    resposta = api.get("/api/projetos/skyle/commits")

    assert resposta.json()["motivo"] == (
        "repositório não encontrado no GitHub ou sem acesso com este token"
    )
    assert TOKEN_GITHUB not in resposta.text
    assert TOKEN_GITHUB not in caplog.text
    assert projeto_github


def test_trocar_o_token_limpa_o_cache(api: TestClient, falsa: ApiFalsa, projeto_github: dict):
    api.put("/api/integracoes/github", json={"token": TOKEN_GITHUB})
    preparar_github(falsa, [commit_github(SHA1, "feat: algo")])
    api.get("/api/projetos/skyle/commits")
    pedidos = len(falsa.pedidos)

    api.put("/api/integracoes/github", json={"token": TOKEN_GITHUB + "novo"})
    api.get("/api/projetos/skyle/commits")

    assert len(falsa.pedidos) > pedidos
    assert falsa.pedidos[-1][1]["Authorization"] == f"Bearer {TOKEN_GITHUB}novo"
    assert projeto_github
