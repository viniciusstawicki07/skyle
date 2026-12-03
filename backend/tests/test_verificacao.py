# SPDX-License-Identifier: AGPL-3.0-or-later
"""Verificação do CHANGELOG: regras puras, repositórios temporários e API remota simulada."""

# pylint: disable=redefined-outer-name  # padrão de fixtures do pytest

import base64
import json
from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from apoio_git import ambiente, git_isolado, raiz, rodar_git  # pylint: disable=unused-import
from skyle import provedores
from skyle.commits import varrer_todos
from skyle.git import CommitComArquivos
from skyle.models import Card
from skyle.provedores import Cliente, ErroProvedor, Repositorio, Resposta, ler_tags
from skyle.verificacao import (
    Entradas,
    ManifestoLido,
    VersoesLidas,
    arquivo_ignorado,
    chave_semver,
    mexe_em_codigo,
    selo,
    ultima_tag_semver,
    verificar_atraso,
    verificar_formato,
    verificar_tags,
    verificar_versao,
)
from skyle.verificador import verificar_todos


BOM = """# Changelog

O formato segue [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/).

## [Unreleased]

### Added

- Exportação em PDF (#93)

## [1.1.0] - 2026-10-05

### Fixed

- Upload de XML (#92)

## [1.0.0] - 2026-09-28

### Added

- Primeira versão (#91)
"""

# Seção vazia, categoria fora do padrão, categoria vazia e cabeçalho sem colchetes.
COM_RESSALVAS = """# Changelog

## [Unreleased]

### Validation

- Rodou no celular

## [1.1.0] - 2026-10-05

## 1.0.0 - 2026-09-28

### Added

### Fixed

- Algo corrigido
"""


def chaves(verificacao) -> list[str]:
    """Textos dos itens de uma verificação."""
    return [item.texto for item in verificacao.itens]


# 1. Formato


def test_formato_valido():
    verificacao, secoes = verificar_formato(BOM)
    assert verificacao.estado == "ok"
    assert [s.nome for s in secoes] == ["Unreleased", "1.1.0", "1.0.0"]


def test_formato_com_secao_vazia_e_categoria_fora_do_padrao_e_aviso():
    verificacao, _ = verificar_formato(COM_RESSALVAS)
    assert verificacao.estado == "aviso"
    assert chaves(verificacao) == [
        '[Unreleased]: categoria fora do padrão "Validation"',
        "[1.1.0]: seção vazia",
        '[1.0.0]: cabeçalho fora do padrão "## [X.Y.Z] - AAAA-MM-DD"',
        "[1.0.0]: categoria Added vazia",
    ]


@pytest.mark.parametrize(
    ("texto", "trecho"),
    [
        ("# Changelog\n\n## [1.0.0] - 2026-10-01\n\n### Added\n\n- A\n", "falta a seção"),
        (
            "# Changelog\n\n## [Unreleased]\n\n## [1.0.0] - 2026-10-01\n\n- A\n\n"
            "## [1.1.0] - 2026-10-02\n\n- B\n",
            "ordem decrescente",
        ),
        ("# Changelog\n\n## [Unreleased]\n\n## [1.0.0] - 2026-13-45\n\n- A\n", "data inválida"),
        ("# Changelog\n\n## [Unreleased]\n\n## [um] - 2026-10-01\n\n- A\n", "SemVer"),
    ],
)
def test_formato_com_erro(texto: str, trecho: str):
    verificacao, _ = verificar_formato(texto)
    assert verificacao.estado == "erro"
    assert trecho in verificacao.mensagem


def test_formato_ignora_comentarios_e_links():
    texto = BOM + "\n<!--\n## [9.9.9] - 2026-01-01\n-->\n\n[1.1.0]: https://exemplo.test\n"
    verificacao, secoes = verificar_formato(texto)
    assert verificacao.estado == "ok"
    assert len(secoes) == 3


# 2. Versão


def versoes(changelog=None, manifesto=None, tag=None, outros=None) -> VersoesLidas:
    """Versões comparadas, com o manifesto em backend/pyproject.toml."""
    lidos = [ManifestoLido(arquivo="backend/pyproject.toml", versao=manifesto)] if manifesto else []
    lidos += [ManifestoLido(arquivo=a, versao=v) for a, v in (outros or {}).items()]
    return VersoesLidas(
        changelog=changelog,
        manifesto=manifesto,
        manifesto_arquivo="backend/pyproject.toml" if manifesto else None,
        tag=tag,
        manifestos=lidos,
    )


def test_versao_confere():
    verificacao = verificar_versao(versoes("1.1.0", "1.1.0", "v1.1.0"))
    assert verificacao.estado == "ok"
    assert verificacao.mensagem == "CHANGELOG, backend/pyproject.toml, tag conferem (1.1.0)"


def test_versao_divergente_entre_changelog_e_manifesto_e_erro():
    verificacao = verificar_versao(versoes("1.1.0", "1.2.0", "v1.1.0"))
    assert verificacao.estado == "erro"


def test_tag_a_frente_e_erro_e_tag_atras_e_aviso():
    assert verificar_versao(versoes("1.1.0", "1.1.0", "v1.2.0")).estado == "erro"
    atras = verificar_versao(versoes("1.1.0", "1.1.0", "v1.0.0"))
    assert atras.estado == "aviso"
    assert "falta rodar o git tag" in atras.mensagem


def test_manifestos_com_versoes_diferentes_e_aviso():
    verificacao = verificar_versao(
        versoes("1.1.0", "1.1.0", "v1.1.0", {"frontend/package.json": "1.0.9"})
    )
    assert verificacao.estado == "aviso"
    assert "frontend/package.json 1.0.9" in chaves(verificacao)


def test_manifesto_escolhido_ausente_e_erro():
    verificacao = verificar_versao(versoes("1.1.0"), manifesto_ausente="app/package.json")
    assert verificacao.estado == "erro"


def test_semver():
    assert chave_semver("v1.2.3") == chave_semver("1.2.3")
    assert chave_semver("1.2.3-beta.2") < chave_semver("1.2.3")
    assert chave_semver("1.10.0") > chave_semver("1.9.9")
    assert chave_semver("release-1") is None
    assert ultima_tag_semver(["v1.9.0", "v1.10.0", "nightly", "v1.10.0-rc.1"]) == "v1.10.0"


# 3. Tags


def test_tag_sem_secao_e_erro_e_secao_sem_tag_e_aviso():
    _, secoes = verificar_formato(BOM)
    assert verificar_tags(secoes, {"v1.0.0", "v1.1.0"}).estado == "ok"
    sem_tag = verificar_tags(secoes, {"v1.0.0"})
    assert sem_tag.estado == "aviso"
    assert "falta rodar o git tag" in sem_tag.mensagem
    assert chaves(sem_tag) == ["[1.1.0] sem tag"]
    sem_secao = verificar_tags(secoes, {"v1.0.0", "v1.1.0", "v0.9.0", "experimento"})
    assert sem_secao.estado == "erro"
    assert chaves(sem_secao) == ["tag v0.9.0 sem seção no CHANGELOG"]


# 4. Atraso


@pytest.mark.parametrize(
    ("caminho", "ignorado"),
    [
        ("docs/ESCOPO.md", True),
        ("README.md", True),
        ("backend/tests/test_app.py", True),
        ("frontend/src/App.test.tsx", True),
        ("docs/diagrama.png", True),
        ("backend/skyle/app.py", False),
        ("frontend/src/App.tsx", False),
        ("Dockerfile", False),
    ],
)
def test_arquivo_ignorado(caminho: str, ignorado: bool):
    assert arquivo_ignorado(caminho) is ignorado


def commit(titulo: str, *arquivos: str, pais: int = 1) -> CommitComArquivos:
    """Commit simulado com os arquivos alterados."""
    return CommitComArquivos(
        hash="a" * 40,
        hash_curto="aaaaaaa",
        em=datetime(2026, 10, 13, tzinfo=UTC),
        pais=tuple("0" * 40 for _ in range(pais)),
        titulo=titulo,
        arquivos=arquivos,
    )


def test_atraso_ignora_merge_release_docs_e_testes():
    assert not mexe_em_codigo(commit("Merge branch x", "app.py", pais=2))
    assert not mexe_em_codigo(commit("chore(release): v1.0.0", "pyproject.toml"))
    assert not mexe_em_codigo(commit("docs: escopo", "docs/ESCOPO.md", "README.md"))
    assert not mexe_em_codigo(commit("test: caso novo", "tests/test_app.py"))
    assert mexe_em_codigo(commit("feat: tela", "src/tela.tsx", "README.md"))
    verificacao = verificar_atraso(
        [commit("feat: tela", "src/tela.tsx"), commit("docs: x", "docs/x.md")],
        changelog_commitado=True,
    )
    assert verificacao.estado == "aviso"
    assert chaves(verificacao) == ["aaaaaaa feat: tela"]


def test_selo():
    ok, _ = verificar_formato(BOM)
    aviso, _ = verificar_formato(COM_RESSALVAS)
    erro = verificar_versao(versoes("1.1.0", "1.2.0"))
    assert selo([ok]) == "verde"
    assert selo([ok, aviso]) == "amarelo"
    assert selo([ok, aviso, erro]) == "vermelho"


def test_entradas_acham_card_pela_citacao_ou_pela_linha():
    entradas = Entradas.de(BOM + "\n- Várias de uma vez (#7 #8)\n")
    assert entradas.tem(Card(projeto_id=1, numero=8, tipo="tarefa", titulo="x"))
    pela_linha = Card(
        projeto_id=1, numero=99, tipo="tarefa", titulo="x", changelog_linha="- Upload de XML"
    )
    assert entradas.tem(pela_linha)
    assert not entradas.tem(Card(projeto_id=1, numero=50, tipo="tarefa", titulo="x"))


# Repositórios temporários


def escrever(pasta: Path, caminho: str, texto: str) -> None:
    """Grava um arquivo do repositório (criando as pastas)."""
    destino = pasta / caminho
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(texto, encoding="utf-8")


def commitar(pasta: Path, mensagem: str, *caminhos: str) -> None:
    """`git add` dos caminhos e commit."""
    rodar_git(pasta, "add", *caminhos)
    rodar_git(pasta, "commit", "-q", "-m", mensagem)


@pytest.fixture
def repo(raiz: Path) -> Path:
    """Repositório com CHANGELOG 1.1.0, backend e frontend em 1.1.0 e tags v1.0.0 e v1.1.0."""
    pasta = raiz / "app"
    pasta.mkdir()
    rodar_git(pasta, "init", "-q", "-b", "main")
    escrever(pasta, "CHANGELOG.md", BOM)
    escrever(pasta, "backend/pyproject.toml", '[project]\nname = "app"\nversion = "1.1.0"\n')
    escrever(pasta, "frontend/package.json", json.dumps({"name": "app", "version": "1.1.0"}))
    escrever(pasta, "backend/app.py", "print('oi')\n")
    commitar(pasta, "feat: primeira versão", ".")
    rodar_git(pasta, "tag", "v1.0.0")
    rodar_git(pasta, "tag", "v1.1.0")
    return pasta


@pytest.fixture
def projeto_git(novo_projeto, repo: Path) -> dict:
    """Projeto com pasta no repositório `app`."""
    return novo_projeto("app", modo="pasta", pasta_container=str(repo))


def verificar(api: TestClient, slug: str = "app") -> dict:
    """GET da verificação; devolve o resultado com as verificações por chave."""
    resposta = api.get(f"/api/projetos/{slug}/verificacao")
    assert resposta.status_code == 200, resposta.text
    dados = resposta.json()
    dados["por_chave"] = {v["chave"]: v for v in dados["verificacoes"]}
    return dados


def estados(dados: dict) -> dict[str, str]:
    """Estado de cada verificação."""
    return {chave: v["estado"] for chave, v in dados["por_chave"].items()}


@pytest.mark.usefixtures("projeto_git")
def test_repositorio_em_dia_tem_selo_verde(api: TestClient):
    dados = verificar(api)
    assert dados["selo"] == "verde", dados
    assert estados(dados) == {
        "formato": "ok",
        "versao": "ok",
        "tags": "ok",
        "atraso": "ok",
        "cards": "ok",
        "pendente": "ok",
    }
    assert dados["versoes"]["manifesto_sugerido"] == "backend/pyproject.toml"
    assert {m["arquivo"] for m in dados["versoes"]["manifestos"]} == {
        "backend/pyproject.toml",
        "frontend/package.json",
    }
    # A home recebe o selo da última verificação.
    projetos = api.get("/api/projetos").json()
    assert projetos[0]["selo_changelog"] == "verde"
    assert projetos[0]["manifesto_versao"] is None


@pytest.mark.usefixtures("projeto_git")
def test_commit_em_codigo_sem_changelog_e_atraso(api: TestClient, repo: Path):
    escrever(repo, "backend/app.py", "print('tchau')\n")
    commitar(repo, "feat: despedida", "backend/app.py")
    escrever(repo, "docs/guia.md", "# Guia\n")
    commitar(repo, "docs: guia", "docs/guia.md")
    rodar_git(repo, "commit", "-q", "--allow-empty", "-m", "chore(release): v1.1.1")
    dados = verificar(api)
    atraso = dados["por_chave"]["atraso"]
    assert atraso["estado"] == "aviso"
    assert [item["texto"].split(" ", 1)[1] for item in atraso["itens"]] == ["feat: despedida"]
    assert atraso["itens"][0]["hash"]
    assert dados["selo"] == "amarelo"


@pytest.mark.usefixtures("projeto_git")
def test_versao_e_tags(api: TestClient, repo: Path):
    escrever(repo, "frontend/package.json", json.dumps({"version": "1.2.0"}))
    rodar_git(repo, "tag", "v0.9.0")
    dados = verificar(api)
    assert dados["por_chave"]["versao"]["estado"] == "aviso"  # manifestos divergem
    assert dados["por_chave"]["tags"]["estado"] == "erro"
    assert dados["selo"] == "vermelho"

    # Escolher o frontend como manifesto torna a divergência um erro de versão.
    resposta = api.patch("/api/projetos/app", json={"manifesto_versao": "frontend/package.json"})
    assert resposta.status_code == 200, resposta.text
    dados = verificar(api)
    assert dados["versoes"]["manifesto_arquivo"] == "frontend/package.json"
    assert dados["por_chave"]["versao"]["estado"] == "erro"


@pytest.mark.usefixtures("projeto_git")
def test_manifesto_invalido_recusado(api: TestClient):
    for caminho in ("../fora/package.json", "/etc/passwd", "C:/x/package.json"):
        resposta = api.patch("/api/projetos/app", json={"manifesto_versao": caminho})
        assert resposta.status_code == 422, caminho


@pytest.mark.usefixtures("projeto_git")
def test_card_sem_entrada_pendente_e_confirmado(api: TestClient, repo: Path):
    # Card em testes sem linha nenhuma: aviso em Cards.
    sem_linha = api.post("/api/projetos/app/cards", json={"titulo": "Sem linha"}).json()
    api.patch(f"/api/cards/{sem_linha['id']}", json={"coluna": "testing"})
    dados = verificar(api)
    assert dados["por_chave"]["cards"]["estado"] == "aviso"
    assert dados["por_chave"]["cards"]["itens"][0]["card"] == sem_linha["numero"]

    # "Não precisa de entrada" tira o card da verificação.
    api.patch(f"/api/cards/{sem_linha['id']}", json={"changelog_dispensado": True})
    assert verificar(api)["por_chave"]["cards"]["estado"] == "ok"

    # A linha do skyle_done está na pasta, mas não no HEAD: pendente de commit.
    linha = "- Tela de relatórios (#5)"
    card = api.post("/api/projetos/app/cards", json={"titulo": "Relatórios"}).json()
    api.patch(
        f"/api/cards/{card['id']}",
        json={"coluna": "testing", "changelog_linha": linha.replace("#5", f"#{card['numero']}")},
    )
    texto = BOM.replace(
        "- Exportação em PDF (#93)",
        f"- Exportação em PDF (#93)\n- Tela de relatórios (#{card['numero']})",
    )
    escrever(repo, "CHANGELOG.md", texto)
    dados = verificar(api)
    assert dados["por_chave"]["pendente"]["estado"] == "aviso"
    assert dados["por_chave"]["pendente"]["itens"][0]["card"] == card["numero"]
    assert dados["por_chave"]["cards"]["estado"] == "ok"

    # Quando o commit chega ao HEAD, o card fica confirmado.
    commitar(repo, "docs: changelog", "CHANGELOG.md")
    dados = verificar(api)
    assert dados["por_chave"]["pendente"]["estado"] == "ok"
    confirmado = api.get("/api/projetos/app/cards").json()
    assert next(c for c in confirmado if c["id"] == card["id"])["changelog_confirmado"] is True


@pytest.mark.usefixtures("projeto_git")
def test_card_com_linha_que_nao_esta_no_arquivo(api: TestClient):
    card = api.post("/api/projetos/app/cards", json={"titulo": "Sumida"}).json()
    api.patch(
        f"/api/cards/{card['id']}",
        json={"coluna": "testing", "changelog_linha": "- Linha que nunca foi escrita"},
    )
    cards = verificar(api)["por_chave"]["cards"]
    assert cards["estado"] == "aviso"
    assert "a linha informada não está no arquivo" in cards["itens"][0]["texto"]


@pytest.mark.usefixtures("projeto_git")
def test_cards_anteriores_ao_cadastro_ficam_de_fora(api: TestClient):
    card = api.post("/api/projetos/app/cards", json={"titulo": "Antigo"}).json()
    api.patch(f"/api/cards/{card['id']}", json={"coluna": "done"})
    with Session(api.app.state.engine) as sessao:
        antigo = sessao.get(Card, card["id"])
        antigo.criado_em = datetime(2020, 1, 1, tzinfo=UTC)
        sessao.add(antigo)
        sessao.commit()
    assert verificar(api)["por_chave"]["cards"]["estado"] == "ok"


def test_sem_changelog_e_cinza(api: TestClient, novo_projeto, raiz: Path):
    pasta = raiz / "vazio"
    pasta.mkdir()
    novo_projeto("vazio", modo="pasta", pasta_container=str(pasta))
    dados = verificar(api, "vazio")
    assert dados["selo"] == "cinza"
    assert dados["disponivel"] is False
    assert dados["motivo"] == "a pasta não tem CHANGELOG.md"


def test_changelog_ilegivel_e_vermelho(api: TestClient, novo_projeto, raiz: Path):
    pasta = raiz / "latin"
    pasta.mkdir()
    (pasta / "CHANGELOG.md").write_bytes(
        "# Changelog\n\n## [Unreleased]\n\n- ação\n".encode("latin-1")
    )
    novo_projeto("latin", modo="pasta", pasta_container=str(pasta))
    dados = verificar(api, "latin")
    assert dados["selo"] == "vermelho"
    assert dados["por_chave"]["formato"]["mensagem"].startswith("CHANGELOG ilegível")


def test_pasta_sem_git_marca_verificacoes_do_git_como_indisponiveis(
    api: TestClient, novo_projeto, raiz: Path
):
    pasta = raiz / "sem-git"
    pasta.mkdir()
    (pasta / "CHANGELOG.md").write_text(BOM, encoding="utf-8")
    novo_projeto("sem-git", modo="pasta", pasta_container=str(pasta))
    dados = verificar(api, "sem-git")
    assert estados(dados)["atraso"] == "indisponivel"
    assert estados(dados)["pendente"] == "indisponivel"
    assert dados["selo"] == "verde"


@pytest.mark.parametrize("payload", ["inválido", [None], [{}], [{"name": None}]])
def test_tags_remotas_malformadas_sao_indisponiveis(
    monkeypatch: pytest.MonkeyPatch, payload
) -> None:
    monkeypatch.setattr(
        provedores,
        "_requisitar",
        lambda *_args: Resposta(status=200, dados=payload),
    )
    repo = Repositorio("github", "stawix/notas", "https://github.com/stawix/notas")
    cliente = Cliente("github", "token-sintético")

    with pytest.raises(ErroProvedor, match="resposta inválida ao consultar tags"):
        ler_tags(cliente, repo)


@pytest.mark.usefixtures("projeto_git")
def test_cache_refaz_quando_o_changelog_ou_as_tags_mudam(api: TestClient, repo: Path):
    primeiro = verificar(api)
    assert verificar(api)["verificado_em"] == primeiro["verificado_em"]
    rodar_git(repo, "tag", "v2.0.0")
    depois_da_tag = verificar(api)
    assert depois_da_tag["verificado_em"] != primeiro["verificado_em"]
    assert depois_da_tag["por_chave"]["tags"]["estado"] == "erro"
    escrever(repo, "CHANGELOG.md", BOM.replace("## [Unreleased]", "## [Sem versão]"))
    assert verificar(api)["por_chave"]["formato"]["estado"] == "erro"


def test_varredura_periodica_verifica_os_projetos_com_pasta(api: TestClient, projeto_git: dict):
    app = api.app
    assert app.state.verificador.ultimo(projeto_git["id"]) is None
    varrer_todos(app.state.engine, app.state.ambiente.raiz)
    assert verificar_todos(app.state.engine, app.state.ambiente.raiz, app.state.verificador) == 1
    assert app.state.verificador.ultimo(projeto_git["id"]).selo == "verde"


@pytest.mark.usefixtures("projeto_git")
def test_skyle_nunca_altera_o_changelog(api: TestClient, repo: Path):
    antes = (repo / "CHANGELOG.md").read_bytes()
    card = api.post("/api/projetos/app/cards", json={"titulo": "X"}).json()
    api.patch(f"/api/cards/{card['id']}", json={"coluna": "testing", "changelog_linha": "- X"})
    verificar(api)
    assert (repo / "CHANGELOG.md").read_bytes() == antes
    assert rodar_git(repo, "status", "--porcelain") == ""


# Projeto só com repositório (API simulada)


def conteudo(texto: str) -> dict:
    """Arquivo no formato da API de conteúdo do GitHub."""
    return {"encoding": "base64", "content": base64.b64encode(texto.encode()).decode()}


@pytest.fixture
def github(monkeypatch: pytest.MonkeyPatch) -> dict[str, Resposta]:
    """API do GitHub simulada: CHANGELOG e tags de stawix/notas."""
    base = "https://api.github.com/repos/stawix/notas"
    rotas = {
        f"{base}/contents/CHANGELOG.md": Resposta(200, conteudo(BOM)),
        f"{base}/tags": Resposta(200, [{"name": "v1.1.0"}, {"name": "v1.0.0"}]),
        f"{base}/contents/package.json": Resposta(200, conteudo('{"version": "1.1.0"}')),
    }

    def requisitar(url: str, _cabecalhos: dict[str, str]) -> Resposta:
        return rotas.get(url.split("?", 1)[0], Resposta(404, None))

    monkeypatch.setattr(provedores, "_requisitar", requisitar)
    return rotas


def test_projeto_so_com_repositorio_verifica_pela_api(
    api: TestClient, novo_projeto, github: dict
):
    assert github
    novo_projeto("notas", modo="repo", repo_url="https://github.com/stawix/notas")
    sem_token = verificar(api, "notas")
    assert sem_token["selo"] == "cinza"
    assert "token do GitHub" in sem_token["motivo"]

    api.put("/api/integracoes/github", json={"token": "ghp_teste123456"})
    dados = verificar(api, "notas")
    assert dados["fonte"] == "github"
    assert estados(dados) == {
        "formato": "ok",
        "versao": "ok",
        "tags": "ok",
        "atraso": "indisponivel",
        "cards": "ok",
        "pendente": "indisponivel",
    }
    assert dados["por_chave"]["atraso"]["mensagem"] == "indisponível sem pasta local"
    assert dados["selo"] == "verde"

    api.patch("/api/projetos/notas", json={"manifesto_versao": "package.json"})
    dados = verificar(api, "notas")
    assert dados["versoes"]["manifesto"] == "1.1.0"
    assert dados["por_chave"]["versao"]["estado"] == "ok"


def test_repositorio_sem_changelog_e_cinza(api: TestClient, novo_projeto, github: dict):
    github.pop("https://api.github.com/repos/stawix/notas/contents/CHANGELOG.md")
    novo_projeto("notas", modo="repo", repo_url="https://github.com/stawix/notas")
    api.put("/api/integracoes/github", json={"token": "ghp_teste123456"})
    dados = verificar(api, "notas")
    assert dados["selo"] == "cinza"
    assert "não tem CHANGELOG.md" in dados["motivo"]


def test_formato_em_portugues_e_valido():
    texto = """# Changelog

## [Não lançado]

### Adicionado

- Filtro por fornecedor

## [1.1.0] - 2026-10-01

### Alterado

- Tela de importação

### Obsoleto

- Importação antiga

### Descontinuado

- Relatório em XLS

### Removido

- Botão duplicado

### Corrigido

- Total da nota

### Segurança

- Sessão expira

## [1.0.0] - 2026-09-01

### Modificado

- Primeira versão
"""
    formato, secoes = verificar_formato(texto)
    assert formato.estado == "ok", formato.itens
    assert secoes[0].unreleased


def test_mistura_de_idiomas_e_aviso():
    texto = """# Changelog

## [Unreleased]

### Corrigido

- Total da nota

## [1.0.0] - 2026-09-01

### Added

- Primeira versão
"""
    formato, _ = verificar_formato(texto)
    assert formato.estado == "aviso"
    assert any("use um idioma só" in item.texto for item in formato.itens)


def test_categoria_desconhecida_em_portugues_continua_aviso():
    texto = "# Changelog\n\n## [Não lançado]\n\n### Melhorias\n\n- Algo\n"
    formato, _ = verificar_formato(texto)
    assert formato.estado == "aviso"
    assert any('"Melhorias"' in item.texto for item in formato.itens)


def test_titulo_aberto_com_nota_vira_aviso_e_nao_erro():
    texto = "# Changelog\n\n## [Não lançado] - previsto para 1.1.0\n\n### Adicionado\n\n- Algo\n"
    formato, secoes = verificar_formato(texto)
    assert secoes[0].unreleased
    assert formato.estado == "aviso"
    assert any("cabeçalho fora do padrão" in item.texto for item in formato.itens)
