# SPDX-License-Identifier: AGPL-3.0-or-later
"""Interface React compilada servida pelo FastAPI."""

from fastapi.testclient import TestClient

from skyle.app import criar_app
from skyle.config import Ambiente


def _criar_build(ambiente: Ambiente) -> None:
    (ambiente.static_dir / "assets").mkdir(parents=True)
    (ambiente.static_dir / "index.html").write_text("<h1>skyle</h1>", encoding="utf-8")
    (ambiente.static_dir / "assets" / "app.js").write_text("console.log(1)", encoding="utf-8")


def test_serve_o_build_e_cai_no_index_nas_rotas_da_interface(ambiente: Ambiente) -> None:
    _criar_build(ambiente)
    with TestClient(criar_app(ambiente)) as cliente:
        assert cliente.get("/").text == "<h1>skyle</h1>"
        assert cliente.get("/assets/app.js").text == "console.log(1)"
        assert cliente.get("/projetos/catalogo-livros").text == "<h1>skyle</h1>"
        assert cliente.get("/health").json()["status"] == "ok"


def test_nao_cai_no_index_para_api_mcp_ou_arquivo_inexistente(ambiente: Ambiente) -> None:
    _criar_build(ambiente)
    with TestClient(criar_app(ambiente)) as cliente:
        assert cliente.get("/api/nada").status_code == 404
        assert cliente.get("/mcp").status_code == 401
        assert cliente.get("/mcp/outra").status_code == 404
        assert cliente.get("/assets/nao-existe.js").status_code == 404


def test_sem_build_mostra_aviso(cliente: TestClient) -> None:
    resposta = cliente.get("/")

    assert resposta.status_code == 200
    assert "npm run build" in resposta.text


def test_index_nao_fica_em_cache_e_assets_ficam(ambiente: Ambiente) -> None:
    """Depois de atualizar, o WebView2 não pode reaproveitar o index.html da versão anterior."""
    _criar_build(ambiente)
    with TestClient(criar_app(ambiente)) as cliente:
        assert cliente.get("/").headers["cache-control"] == "no-cache"
        assert cliente.get("/revisar").headers["cache-control"] == "no-cache"
        assert "immutable" in cliente.get("/assets/app.js").headers["cache-control"]
        etag = cliente.get("/").headers["etag"]
        revalidado = cliente.get("/", headers={"if-none-match": etag})
        assert revalidado.status_code == 304
