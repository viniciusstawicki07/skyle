# SPDX-License-Identifier: AGPL-3.0-or-later
"""Prefixo das citações dos cards: `SK-24` em vez de `#24`, que num repositório público é
a issue 24 do GitHub."""

import pytest
from fastapi.testclient import TestClient

from skyle import referencias
from skyle.changelog import ler_changelog
from skyle.commits import cards_citados
from skyle.verificacao import Entradas


@pytest.mark.parametrize(
    ("mensagem", "esperado"),
    [
        ("feat: busca (SK-10 SK-11)", [10, 11]),
        ("fix sk-7: minúsculas também valem", [7]),
        ("Merge pull request #12 from fork/ramo", []),
        ("fix: corrige (#3), issue do GitHub", []),
        ("xSK-3 e SKA-4 e https://x/SK-5", []),
    ],
)
def test_com_prefixo_so_vale_a_citacao_com_prefixo(mensagem: str, esperado: list[int]):
    assert cards_citados(mensagem, "SK") == esperado


def test_sem_prefixo_continua_o_numero_com_cerquilha():
    assert cards_citados("feat: x (#10) e SK-11") == [10]
    assert referencias.referencia(None, 24) == "#24"
    assert referencias.referencia(" sk- ", 24) == "SK-24"
    assert referencias.normalizar("") is None


def test_changelog_com_prefixo_liga_e_limpa_a_citacao():
    texto = (
        "## [Unreleased]\n\n### Added\n\n"
        "- Busca por acento (SK-12, SK-13)\n"
        "- Contribuição da comunidade (#40)\n"
    )
    itens = ler_changelog(texto, prefixo="SK")[0].grupos[0].itens
    assert [(item.texto, item.cards) for item in itens] == [
        ("Busca por acento", [12, 13]),
        ("Contribuição da comunidade (#40)", []),
    ]
    assert Entradas.de(texto, "SK").cards == frozenset({12, 13})
    assert Entradas.de(texto).cards == frozenset({40})


def test_prefixo_editado_pela_api(api: TestClient, projeto: dict) -> None:
    slug = projeto["slug"]
    assert projeto["prefixo_cards"] is None
    editado = api.patch(f"/api/projetos/{slug}", json={"prefixo_cards": "sk-"}).json()
    assert editado["prefixo_cards"] == "SK"
    assert api.patch(f"/api/projetos/{slug}", json={"prefixo_cards": "1X"}).status_code == 422
    assert api.patch(f"/api/projetos/{slug}", json={"prefixo_cards": "ABCDEFGHIJK"}).status_code == 422
    assert api.patch(f"/api/projetos/{slug}", json={"prefixo_cards": ""}).json()["prefixo_cards"] is None
