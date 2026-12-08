# SPDX-License-Identifier: AGPL-3.0-or-later
"""Verificação do CHANGELOG sem avisos falsos (#4): manifestos de outros projetos,
histórico antes da primeira tag, cards antigos citados como `#N`, linha guardada que mudou,
"Sem entrada no CHANGELOG" com motivo e linha commitada num branch fora do principal."""

# pylint: disable=redefined-outer-name,unused-import  # fixtures do pytest importadas

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from apoio_git import ambiente, git_isolado, raiz, rodar_git
from test_verificacao import BOM, commitar, escrever, projeto_git, repo, verificar
from skyle.changelog import ler_changelog
from skyle.models import Card, Projeto
from skyle.verificacao import (
    Entradas,
    Principal,
    atualizar_linhas,
    verificar_formato,
    verificar_pendentes,
    verificar_tags,
)


def card(numero: int, linha: str | None = None, criado: datetime | None = None) -> Card:
    """Card em memória para as regras puras."""
    return Card(
        projeto_id=1,
        numero=numero,
        tipo="tarefa",
        titulo="x",
        changelog_linha=linha,
        criado_em=criado or datetime(2026, 12, 1, tzinfo=UTC),
    )


# a. Versão: manifestos de subpastas que são outros projetos


@pytest.mark.usefixtures("projeto_git")
def test_todos_os_manifestos_entram_na_comparacao(api: TestClient, repo: Path):
    # Um lockfile próprio não tira o manifesto da comparação (o frontend tem o dele).
    escrever(repo, "frontend/package-lock.json", "{}")
    escrever(repo, "video/package.json", json.dumps({"name": "video", "version": "1.0.0"}))
    escrever(repo, "video/package-lock.json", "{}")
    versao = verificar(api)["por_chave"]["versao"]
    assert versao["estado"] == "aviso"
    # O item do manifesto de subpasta que diverge traz o caminho, para "Ignorar este manifesto".
    assert [(i["texto"], i["manifesto"]) for i in versao["itens"] if i["manifesto"]] == [
        ("video/package.json 1.0.0", "video/package.json")
    ]
    dados = verificar(api)
    assert not any(m["ignorado"] for m in dados["versoes"]["manifestos"])


@pytest.mark.usefixtures("projeto_git")
def test_manifestos_ignorados_nas_configuracoes_do_projeto(api: TestClient, repo: Path):
    escrever(repo, "docs-site/package.json", json.dumps({"version": "3.0.0"}))
    assert verificar(api)["por_chave"]["versao"]["estado"] == "aviso"

    resposta = api.patch(
        "/api/projetos/app", json={"manifestos_ignorados": ["docs-site/package.json"]}
    )
    assert resposta.status_code == 200, resposta.text
    assert resposta.json()["manifestos_ignorados"] == ["docs-site/package.json"]
    assert verificar(api)["por_chave"]["versao"]["estado"] == "ok"

    for caminho in ("../fora/package.json", "/etc/package.json"):
        recusado = api.patch("/api/projetos/app", json={"manifestos_ignorados": [caminho]})
        assert recusado.status_code == 422, caminho


@pytest.mark.usefixtures("projeto_git")
def test_manifesto_escolhido_nunca_e_ignorado(api: TestClient):
    api.patch(
        "/api/projetos/app",
        json={
            "manifesto_versao": "frontend/package.json",
            "manifestos_ignorados": ["frontend/package.json"],
        },
    )
    dados = verificar(api)
    assert dados["versoes"]["manifesto_arquivo"] == "frontend/package.json"
    assert dados["versoes"]["manifesto"] == "1.1.0"
    escolhido = next(
        m for m in dados["versoes"]["manifestos"] if m["arquivo"] == "frontend/package.json"
    )
    assert escolhido["ignorado"] is False


# b. Tags: histórico antes da primeira tag


HISTORICO = BOM + "\n## [0.9.0] - 2026-08-01\n\n### Added\n\n- Protótipo\n"


def test_secoes_antes_da_primeira_tag_sao_historico():
    _, secoes = verificar_formato(HISTORICO)
    tags = verificar_tags(secoes, {"v1.1.0"})
    # 1.0.0 e 0.9.0 são anteriores à primeira tag (1.1.0): histórico, sem aviso.
    assert tags.estado == "ok"
    assert "2 seções de histórico antes da primeira tag" in tags.mensagem
    assert [(item.texto, item.grupo) for item in tags.itens] == [
        ("[1.0.0] histórico, antes da primeira tag", "historico"),
        ("[0.9.0] histórico, antes da primeira tag", "historico"),
    ]


def test_secao_sem_tag_depois_da_primeira_continua_aviso():
    _, secoes = verificar_formato(HISTORICO)
    tags = verificar_tags(secoes, {"v1.0.0"})
    assert tags.estado == "aviso"
    assert [(item.texto, item.grupo) for item in tags.itens] == [
        ("[1.1.0] sem tag", None),
        ("[0.9.0] histórico, antes da primeira tag", "historico"),
    ]


def test_sem_nenhuma_tag_o_aviso_continua():
    _, secoes = verificar_formato(HISTORICO)
    assert verificar_tags(secoes, set()).estado == "aviso"


# c. Cards: #N e SK-N, linha guardada atualizada, "Sem entrada no CHANGELOG"


def test_lista_mista_de_issue_e_card_com_prefixo():
    texto = "# Changelog\n\n## [Unreleased]\n\n### Added\n\n- Tela nova (#12, SK-24)\n"
    item = ler_changelog(texto, prefixo="SK")[0].grupos[0].itens[0]
    assert item.texto == "Tela nova"
    assert item.cards == [24]
    assert item.cards_sem_prefixo == [12]
    # Uma issue sozinha continua no texto mostrado.
    sozinha = ler_changelog(texto.replace("(#12, SK-24)", "(#12)"), prefixo="SK")
    assert sozinha[0].grupos[0].itens[0].texto == "Tela nova (#12)"


def test_com_prefixo_cards_antigos_valem_como_hash():
    ligado = datetime(2026, 12, 3, tzinfo=UTC)
    texto = "# Changelog\n\n## [Unreleased]\n\n### Added\n\n- Antiga (#154)\n- Nova (SK-190)\n"
    entradas = Entradas.de(texto, "SK", ligado)
    assert entradas.tem(card(154, criado=ligado - timedelta(days=5)))
    assert entradas.tem(card(190, criado=ligado + timedelta(days=1)))
    # Um card novo não vale pelo `#N`: no repositório público, `#N` é issue.
    assert not entradas.tem(card(154, criado=ligado + timedelta(days=1)))
    sem_desde = Entradas.de(texto, "SK")
    assert not sem_desde.tem(card(154, criado=ligado - timedelta(days=5)))


def test_linha_guardada_que_mudou_e_atualizada_pela_citacao():
    texto = "# Changelog\n\n## [Unreleased]\n\n### Added\n\n- Texto revisado da tela (SK-7)\n"
    entradas = Entradas.de(texto, "SK")
    mudou = card(7, linha="- Texto antigo da tela (SK-7)")
    igual = card(8, linha="- Outra coisa")
    assert entradas.tem(mudou)
    assert atualizar_linhas([mudou, igual], entradas) == [mudou]
    assert mudou.changelog_linha == "- Texto revisado da tela (SK-7)"
    assert igual.changelog_linha == "- Outra coisa"


@pytest.mark.usefixtures("projeto_git")
def test_api_atualiza_a_linha_guardada_e_passa(api: TestClient, repo: Path):
    novo = api.post("/api/projetos/app/cards", json={"titulo": "Relatórios"}).json()
    numero = novo["numero"]
    api.patch(
        f"/api/cards/{novo['id']}",
        json={"coluna": "testing", "changelog_linha": f"- Relatórios v1 (#{numero})"},
    )
    escrever(
        repo,
        "CHANGELOG.md",
        BOM.replace("- Exportação em PDF (#93)", f"- Relatórios com filtros (#{numero})"),
    )
    dados = verificar(api)
    assert dados["por_chave"]["cards"]["estado"] == "ok"
    lido = api.get("/api/projetos/app/cards").json()
    atual = next(c for c in lido if c["id"] == novo["id"])
    assert atual["changelog_linha"] == f"- Relatórios com filtros (#{numero})"


@pytest.mark.usefixtures("projeto_git")
def test_prefixo_ligado_aceita_hash_nos_cards_antigos(api: TestClient, repo: Path):
    antigo = api.post("/api/projetos/app/cards", json={"titulo": "Antigo"}).json()
    api.patch(f"/api/cards/{antigo['id']}", json={"coluna": "testing"})
    escrever(
        repo,
        "CHANGELOG.md",
        BOM.replace("- Exportação em PDF (#93)", f"- Antigo (#{antigo['numero']})"),
    )
    assert api.patch("/api/projetos/app", json={"prefixo_cards": "SK"}).status_code == 200
    assert verificar(api)["por_chave"]["cards"]["estado"] == "ok"

    novo = api.post("/api/projetos/app/cards", json={"titulo": "Novo"}).json()
    with Session(api.app.state.engine) as sessao:
        projeto = sessao.get(Projeto, novo["projeto_id"])
        gravado = sessao.get(Card, novo["id"])
        gravado.criado_em = projeto.prefixo_cards_desde + timedelta(seconds=1)
        gravado.coluna = "testing"
        sessao.add(gravado)
        sessao.commit()
    escrever(
        repo,
        "CHANGELOG.md",
        BOM.replace(
            "- Exportação em PDF (#93)",
            f"- Antigo (#{antigo['numero']})\n- Novo (#{novo['numero']})",
        ),
    )
    cards = verificar(api)["por_chave"]["cards"]
    assert cards["estado"] == "aviso"
    assert [item["card"] for item in cards["itens"]] == [novo["numero"]]


@pytest.mark.usefixtures("projeto_git")
def test_sem_entrada_no_changelog_com_motivo(api: TestClient):
    novo = api.post("/api/projetos/app/cards", json={"titulo": "Retroativo"}).json()
    api.patch(f"/api/cards/{novo['id']}", json={"coluna": "done"})
    assert verificar(api)["por_chave"]["cards"]["estado"] == "aviso"

    motivo = "registro retroativo da 1.7.0"
    resposta = api.patch(
        f"/api/cards/{novo['id']}",
        json={"changelog_dispensado": True, "changelog_dispensa_motivo": f"  {motivo}  "},
    )
    assert resposta.status_code == 200, resposta.text
    assert resposta.json()["changelog_dispensa_motivo"] == motivo
    assert verificar(api)["por_chave"]["cards"]["estado"] == "ok"

    longo = api.patch(
        f"/api/cards/{novo['id']}", json={"changelog_dispensa_motivo": "x" * 121}
    )
    assert longo.status_code == 422

    desmarcado = api.patch(f"/api/cards/{novo['id']}", json={"changelog_dispensado": False})
    assert desmarcado.json()["changelog_dispensa_motivo"] is None


# d. Pendente de commit: branch × principal


def test_linha_no_branch_fora_do_principal_nao_e_aguardando_commit():
    linha = "- Tela nova (#5)"
    texto = f"# Changelog\n\n## [Unreleased]\n\n### Added\n\n{linha}\n"
    com_linha, sem_linha = Entradas.de(texto), Entradas.de("")
    alvo = card(5, linha=linha)
    principal = Principal(branch="fix/4-tela", nome="main", entradas=sem_linha)

    verificacao, confirmar = verificar_pendentes([alvo], com_linha, com_linha, principal)
    assert not confirmar
    assert verificacao.estado == "ok"
    assert [(item.texto, item.grupo) for item in verificacao.itens] == [
        ("#5: no branch fix/4-tela, ainda não está no main", "branch")
    ]

    # Quando a linha chega ao principal, o card é confirmado.
    no_main = Principal(branch="fix/4-tela", nome="main", entradas=com_linha)
    _, confirmar = verificar_pendentes([alvo], com_linha, com_linha, no_main)
    assert confirmar == [alvo]


@pytest.mark.usefixtures("projeto_git")
def test_api_linha_commitada_no_branch(api: TestClient, repo: Path):
    novo = api.post("/api/projetos/app/cards", json={"titulo": "Branch"}).json()
    linha = f"- Tela do branch (#{novo['numero']})"
    api.patch(f"/api/cards/{novo['id']}", json={"coluna": "testing", "changelog_linha": linha})
    rodar_git(repo, "switch", "-q", "-c", "fix/4-tela")
    escrever(repo, "CHANGELOG.md", BOM.replace("- Exportação em PDF (#93)", linha))
    commitar(repo, "docs: changelog", "CHANGELOG.md")

    pendente = verificar(api)["por_chave"]["pendente"]
    assert pendente["estado"] == "ok"
    assert pendente["itens"][0]["texto"].endswith("no branch fix/4-tela, ainda não está no main")
    cards = api.get("/api/projetos/app/cards").json()
    assert next(c for c in cards if c["id"] == novo["id"])["changelog_confirmado"] is False

    rodar_git(repo, "switch", "-q", "main")
    rodar_git(repo, "merge", "-q", "--squash", "fix/4-tela")
    commitar(repo, "fix: tela (#4)", "CHANGELOG.md")
    verificar(api)
    cards = api.get("/api/projetos/app/cards").json()
    assert next(c for c in cards if c["id"] == novo["id"])["changelog_confirmado"] is True
