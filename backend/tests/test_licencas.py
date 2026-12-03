# SPDX-License-Identifier: AGPL-3.0-or-later
"""Licença do Skyle e das dependências que vão no instalador e na imagem Docker."""

# pylint: disable=redefined-outer-name  # padrão de fixtures do pytest

from pathlib import Path
import runpy

import pytest

RAIZ = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module")
def licencas():
    """Funções do script, carregadas uma vez."""
    return runpy.run_path(str(RAIZ / "scripts" / "licencas_terceiros.py"))


def test_dependencias_tem_licenca_conhecida_e_estao_nos_avisos(licencas, capsys, monkeypatch):
    monkeypatch.setattr("sys.argv", ["licencas_terceiros.py"])
    assert licencas["main"]() == 0, capsys.readouterr().out


@pytest.mark.parametrize("expressao", [
    "MIT", "Apache-2.0 OR BSD-3-Clause", "LGPL-2.1-only OR MPL-1.1", "LGPL-3.0-only",
    "GPL-2.0-or-later WITH Bootloader-exception", "OFL-1.1",
])
def test_licencas_compativeis(licencas, expressao):
    assert licencas["compativel"](expressao)


@pytest.mark.parametrize("expressao", [
    "", "Proprietary", "SSPL-1.0", "CC-BY-NC-4.0", "BUSL-1.1", "MIT AND SSPL-1.0",
    "classificador: BSD License",
])
def test_licenca_desconhecida_ou_incompativel_falha(licencas, expressao):
    assert not licencas["compativel"](expressao)


def test_dependencia_nova_fora_dos_avisos_falha(licencas):
    componente = licencas["Componente"]("pacote-novo", "1.0", "MIT", "instalador")
    problemas = licencas["conferir_avisos"]("| outro | 1.0 | MIT | instalador |\n", [componente])
    assert problemas == ["pacote-novo: não está no THIRD-PARTY-NOTICES.md; rode --gerar."]


def test_cabecalho_spdx_em_todo_o_codigo(capsys, monkeypatch):
    monkeypatch.setattr("sys.argv", ["verificar_spdx.py"])
    spdx = runpy.run_path(str(RAIZ / "scripts" / "verificar_spdx.py"))
    assert spdx["main"]() == 0, capsys.readouterr().out


def test_cabecalho_spdx_fica_depois_do_shebang():
    spdx = runpy.run_path(str(RAIZ / "scripts" / "verificar_spdx.py"))
    assert spdx["com_marca"]("a.sh", "#!/bin/sh\necho oi\n").splitlines()[:2] == [
        "#!/bin/sh", "# SPDX-License-Identifier: AGPL-3.0-or-later",
    ]
