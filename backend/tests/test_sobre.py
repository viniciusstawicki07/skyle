# SPDX-License-Identifier: AGPL-3.0-or-later
"""Seção "Sobre" das configurações do Skyle e o README servido em /README.md."""

from dataclasses import replace
from pathlib import Path

from fastapi.testclient import TestClient

from skyle import __version__, atualizacao, licenca
from skyle.app import criar_app
from skyle.config import Ambiente


def test_sobre_exige_token(cliente: TestClient):
    assert cliente.get("/api/sobre").status_code == 401


def test_sobre_sem_raiz_montada(api: TestClient, ambiente: Ambiente):
    resposta = api.get("/api/sobre")

    assert resposta.status_code == 200
    assert resposta.json() == {
        "versao": __version__,
        "raiz_container": None,
        "raiz_host": None,
        "banco": ambiente.db_path.as_posix(),
        "readme": "/README.md",
        "modo": "servidor",
        "pasta_dados": str(ambiente.data_dir.resolve()),
        # Nunca verificou: sem data nem link de release.
        "verificado_em": None,
        "estado_atualizacao": "pendente",
        "url_release": None,
        "licenca": "AGPL-3.0-or-later",
        "url_licenca": "/LICENSE",
        "url_marca": "/TRADEMARKS.md",
        "url_avisos_terceiros": "/THIRD-PARTY-NOTICES.md",
        # O código desta versão no repositório oficial (a tag vX.Y.Z).
        "url_codigo_fonte": licenca.url_codigo_fonte(atualizacao.REPOSITORIO_OFICIAL, __version__),
    }


def test_sobre_com_raiz_montada(ambiente: Ambiente, tmp_path: Path):
    montado = replace(ambiente, raiz_projetos=tmp_path / "projetos", raiz_host="C:/Projetos")
    with TestClient(criar_app(montado)) as cliente:
        cliente.headers["Authorization"] = f"Bearer {cliente.app.state.token}"
        dados = cliente.get("/api/sobre").json()

    assert dados["raiz_container"] == (tmp_path / "projetos").as_posix()
    assert dados["raiz_host"] == "C:/Projetos"


def test_readme_servido_sem_token(ambiente: Ambiente, tmp_path: Path):
    readme = tmp_path / "README.md"
    readme.write_text("# Skyle\n\nComo instalar.\n", encoding="utf-8")
    with TestClient(criar_app(replace(ambiente, readme=readme))) as cliente:
        resposta = cliente.get("/README.md")

    assert resposta.status_code == 200
    assert "Como instalar." in resposta.text
    assert resposta.headers["content-type"].startswith("text/plain")


def test_readme_ausente_da_404(cliente: TestClient):
    assert cliente.get("/README.md").status_code == 404


def test_licenca_marca_e_avisos_servidos_sem_token(ambiente: Ambiente, tmp_path: Path):
    (tmp_path / "README.md").write_text("# Skyle", encoding="utf-8")
    (tmp_path / "LICENSE").write_text("GNU AFFERO GENERAL PUBLIC LICENSE", encoding="utf-8")
    (tmp_path / "TRADEMARKS.md").write_text("# Marca do Skyle", encoding="utf-8")
    with TestClient(criar_app(replace(ambiente, readme=tmp_path / "README.md"))) as cliente:
        assert "AFFERO" in cliente.get("/LICENSE").text
        assert "Marca" in cliente.get("/TRADEMARKS.md").text
        # Arquivo que falta responde 404, sem erro.
        assert cliente.get("/THIRD-PARTY-NOTICES.md").status_code == 404


def test_url_do_codigo_fonte_aponta_para_a_tag_da_versao():
    assert licenca.url_codigo_fonte("", "1.6.0") is None
    assert licenca.url_codigo_fonte("dono/skyle", "1.6.0") == (
        "https://github.com/dono/skyle/tree/v1.6.0"
    )
    assert licenca.url_codigo_fonte("dono/skyle", "0.0.0") == "https://github.com/dono/skyle"


def test_licenca_do_repositorio_e_dos_manifestos():
    raiz = Path(__file__).resolve().parents[2]
    assert "GNU AFFERO GENERAL PUBLIC LICENSE" in (raiz / "LICENSE").read_text(encoding="utf-8")
    pyproject = (raiz / "backend/pyproject.toml").read_text(encoding="utf-8")
    pacote = (raiz / "frontend/package.json").read_text(encoding="utf-8")
    assert 'license = "AGPL-3.0-or-later"' in pyproject
    assert '"license": "AGPL-3.0-or-later"' in pacote
