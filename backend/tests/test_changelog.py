# SPDX-License-Identifier: AGPL-3.0-or-later
"""Leitura do CHANGELOG.md para a linha do tempo."""

from skyle.changelog import ler_changelog

TEXTO = """# Changelog

O formato segue [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/).

## [Unreleased]

### Added

- Exportação de notas em PDF (#24)
- Entrada longa que continua
  na linha de baixo (#25, #26)

### Fixed

- Upload de XML acima de 5 MB

## [1.4.2] - 2026-10-05

### Changed

<!-- ai-memory-local:changelog:start -->
- Banco migrado para PostgreSQL 17 (#22)
<!-- ai-memory-local:changelog:end -->
- Cita o card #19 no meio do texto

## 1.4.0 - 2026-09-28

- Item sem categoria

[1.4.2]: https://github.com/stawix/notas/compare/v1.4.0...v1.4.2
"""


def test_versoes_grupos_e_itens():
    versoes = ler_changelog(TEXTO, tags={"v1.4.2"})
    assert [(v.nome, v.versao, v.data, v.tag) for v in versoes] == [
        ("Unreleased", None, None, False),
        ("1.4.2", "1.4.2", "2026-10-05", True),
        ("1.4.0", "1.4.0", "2026-09-28", False),
    ]
    unreleased = versoes[0]
    assert [g.nome for g in unreleased.grupos] == ["Added", "Fixed"]
    adicionados = unreleased.grupos[0].itens
    assert [(i.texto, i.cards) for i in adicionados] == [
        ("Exportação de notas em PDF", [24]),
        ("Entrada longa que continua na linha de baixo", [25, 26]),
    ]
    assert unreleased.grupos[1].itens[0].cards == []


def test_comentarios_e_links_ignorados():
    versoes = ler_changelog(TEXTO)
    mudancas = versoes[1].grupos[0].itens
    assert [(i.texto, i.cards) for i in mudancas] == [
        ("Banco migrado para PostgreSQL 17", [22]),
        ("Cita o card #19 no meio do texto", []),
    ]
    sem_categoria = versoes[2].grupos
    assert [(g.nome, [i.texto for i in g.itens]) for g in sem_categoria] == [
        ("", ["Item sem categoria"])
    ]


def test_tag_sem_prefixo_v():
    versoes = ler_changelog("## [0.1.0] - 2026-10-09\n", tags={"0.1.0"})
    assert [v.tag for v in versoes] == [True]


def test_arquivo_sem_versoes():
    assert not ler_changelog("# Changelog\n\nNada ainda.\n")


def test_cards_separados_por_espaco():
    versoes = ler_changelog("## [Unreleased]\n\n### Added\n\n- Três de uma vez (#12 #13 #14)\n")
    item = versoes[0].grupos[0].itens[0]
    assert (item.texto, item.cards) == ("Três de uma vez", [12, 13, 14])


EM_PORTUGUES = """# Changelog

## [Não lançado]

### Adicionado

- Filtro por fornecedor (#7)

### Corrigido

- Total da nota com desconto

## [1.1.0] - 2026-10-01

### Modificado

- Tela de importação

### Segurança

- Sessão expira em 30 min
"""


def test_titulo_e_categorias_em_portugues_viram_o_padrao():
    versoes = ler_changelog(EM_PORTUGUES)
    assert [(v.nome, v.versao) for v in versoes] == [("Unreleased", None), ("1.1.0", "1.1.0")]
    assert [g.nome for g in versoes[0].grupos] == ["Added", "Fixed"]
    assert [g.nome for g in versoes[1].grupos] == ["Changed", "Security"]
    assert versoes[0].grupos[0].itens[0].cards == [7]


def test_sinonimos_do_titulo_aberto():
    for titulo in ("Não lançado", "Não publicado", "Não lançada", "nao lancado", "Unreleased"):
        versoes = ler_changelog(f"# Changelog\n\n## [{titulo}]\n\n### Added\n\n- Algo\n")
        assert versoes[0].versao is None, titulo
