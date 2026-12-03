# SPDX-License-Identifier: AGPL-3.0-or-later
"""Pasta raiz montada: conversão host ↔ container e bloqueio de travessia."""

# pylint: disable=redefined-outer-name  # padrão de fixtures do pytest

import os
import sys
from pathlib import Path

import pytest

from skyle.caminhos import CaminhoRecusado, RaizMontada, completar_pastas


@pytest.fixture
def raiz(tmp_path: Path) -> RaizMontada:
    """Raiz com duas pastas, mapeada para C:/Users/fulano/Projetos."""
    container = tmp_path / "projetos"
    (container / "pessoal" / "skyle").mkdir(parents=True)
    (container / "trabalho").mkdir()
    return RaizMontada(container=container, host="C:/Users/fulano/Projetos")


def test_host_para_container_e_volta(raiz: RaizMontada):
    container = raiz.para_container(r"C:\Users\fulano\Projetos\pessoal\skyle")
    assert container == str(raiz.container / "pessoal" / "skyle")
    assert raiz.para_host(container) == r"C:\Users\fulano\Projetos\pessoal\skyle"


def test_host_do_windows_ignora_maiusculas_e_barras(raiz: RaizMontada):
    assert raiz.para_container("c:/users/FULANO/projetos/pessoal") == str(
        raiz.container / "pessoal"
    )


def test_caminho_fora_da_raiz_nao_converte(raiz: RaizMontada):
    assert raiz.para_container(r"C:\Outros\app") is None
    assert raiz.para_container(r"C:\Users\fulano\ProjetosVelhos\app") is None
    assert raiz.para_host(str(raiz.container.parent / "fora")) is None


def test_sem_raiz_do_host_nao_converte(tmp_path: Path):
    raiz = RaizMontada(container=tmp_path)
    assert raiz.para_container(r"C:\Projetos\app") is None
    assert raiz.para_host(str(tmp_path / "app")) is None


def test_host_posix(tmp_path: Path):
    raiz = RaizMontada(container=tmp_path, host="/home/fulano/projetos")
    assert raiz.para_container("/home/fulano/projetos/app") == str(tmp_path / "app")
    assert raiz.para_host(str(tmp_path / "app")) == "/home/fulano/projetos/app"


def test_completar_pastas_preenche_o_que_falta(raiz: RaizMontada):
    class Projeto:  # pylint: disable=missing-class-docstring
        pasta_host = r"C:\Users\fulano\Projetos\pessoal\skyle"
        pasta_container = None

    projeto = Projeto()
    assert completar_pastas(projeto, raiz) is True
    assert projeto.pasta_container == str(raiz.container / "pessoal" / "skyle")
    assert completar_pastas(projeto, raiz) is False
    assert completar_pastas(projeto, None) is False


def test_resolver_relativo(raiz: RaizMontada):
    assert raiz.resolver("") == raiz.base
    assert raiz.resolver("pessoal/skyle") == raiz.base / "pessoal" / "skyle"
    assert raiz.resolver(r"pessoal\skyle") == raiz.base / "pessoal" / "skyle"
    assert raiz.relativo(raiz.resolver("pessoal/./skyle")) == "pessoal/skyle"


@pytest.mark.parametrize(
    "caminho",
    ["..", "pessoal/../..", "pessoal/../../fora", "/etc", "C:/Windows", r"C:\Windows", "a:b"],
)
def test_resolver_recusa_travessia_e_absolutos(raiz: RaizMontada, caminho: str):
    with pytest.raises(CaminhoRecusado):
        raiz.resolver(caminho)


def test_resolver_absoluto_fora_da_raiz(raiz: RaizMontada, tmp_path: Path):
    assert raiz.resolver_absoluto(str(raiz.container / "trabalho")) == raiz.base / "trabalho"
    with pytest.raises(CaminhoRecusado):
        raiz.resolver_absoluto(str(tmp_path))


def _link_para_fora(origem: Path, destino: Path) -> None:
    """Link simbólico ou, no Windows sem privilégio, junction."""
    try:
        os.symlink(destino, origem, target_is_directory=True)
    except OSError:
        if sys.platform != "win32":
            raise
        import _winapi  # pylint: disable=import-outside-toplevel

        _winapi.CreateJunction(str(destino), str(origem))


def test_link_para_fora_da_raiz_e_recusado(raiz: RaizMontada, tmp_path: Path):
    fora = tmp_path / "segredos"
    fora.mkdir()
    _link_para_fora(raiz.container / "atalho", fora)

    with pytest.raises(CaminhoRecusado):
        raiz.resolver("atalho")
    nomes = [pasta.nome for pasta in raiz.listar(raiz.resolver(""))]
    assert "atalho" not in nomes
    assert nomes == ["pessoal", "trabalho"]


def test_listar_esconde_ocultas_e_marca_git(raiz: RaizMontada):
    (raiz.container / ".oculta").mkdir()
    (raiz.container / "node_modules").mkdir()
    (raiz.container / "pessoal" / "skyle" / ".git").mkdir()
    (raiz.container / "arquivo.txt").write_text("x", encoding="utf-8")

    pastas = raiz.listar(raiz.resolver("pessoal"))
    assert [(p.nome, p.caminho, p.git) for p in pastas] == [("skyle", "pessoal/skyle", True)]
    assert [p.nome for p in raiz.listar(raiz.resolver(""))] == ["pessoal", "trabalho"]
