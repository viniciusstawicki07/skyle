# SPDX-License-Identifier: AGPL-3.0-or-later
"""Segurança antes de abrir o código (fase 27): Host, CORS, token, caminhos e limites."""

import hashlib
import io
import json
import re
import secrets
import stat
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from apoio_imagens import PNG, imagem

from skyle import seguranca
from skyle.app import criar_app
from skyle.backup.pacote import ErroPacote, abrir_bytes
from skyle.config import Ambiente


# ---------- Host (DNS rebinding) ----------


@pytest.mark.parametrize("host", ["127.0.0.1:8420", "localhost:8420", "LOCALHOST:8420"])
def test_host_do_proprio_skyle_passa(cliente: TestClient, host: str):
    assert cliente.get("/health", headers={"Host": host}).status_code == 200


@pytest.mark.parametrize("host", [
    "evil.example", "evil.example:8420", "127.0.0.1", "localhost", "127.0.0.1:9999",
    "127.0.0.1.evil.example:8420", "[::1]:8420", "0.0.0.0:8420", "",
])
@pytest.mark.parametrize("rota", ["/health", "/", "/api/workspaces", "/mcp", "/README.md"])
def test_host_estranho_e_recusado_em_toda_rota(cliente: TestClient, host: str, rota: str):
    token = cliente.app.state.token
    resposta = cliente.get(rota, headers={"Host": host, "Authorization": f"Bearer {token}"})
    assert resposta.status_code == 421
    assert "Host" in resposta.json()["detail"]


def test_porta_publicada_do_docker_entra_nos_hosts_aceitos(ambiente: Ambiente, monkeypatch):
    monkeypatch.setenv("SKYLE_PORTA_PUBLICA", "9000, nada, 70000")
    carregado = Ambiente.carregar()
    assert "localhost:9000" in carregado.hosts_aceitos
    assert "127.0.0.1:8420" in carregado.hosts_aceitos
    assert not any(host.endswith(":70000") for host in carregado.hosts_aceitos)
    assert ambiente.hosts_aceitos == {"127.0.0.1:8420", "localhost:8420"}


# ---------- CORS ----------


def test_cors_fechado(api: TestClient):
    origem = {"Origin": "https://evil.example"}
    simples = api.get("/api/workspaces", headers=origem)
    previa = api.options(
        "/api/workspaces",
        headers=origem | {"Access-Control-Request-Method": "POST",
                          "Access-Control-Request-Headers": "authorization"},
    )
    for resposta in (simples, previa):
        assert not any(nome.lower().startswith("access-control-") for nome in resposta.headers)


# ---------- Token ----------


def _rotas_da_api(app) -> list[tuple[str, str]]:
    rotas = []
    for caminho, operacoes in app.openapi()["paths"].items():
        if not caminho.startswith("/api"):
            continue
        concreto = re.sub(r"\{[^}]+\}", "1", caminho)
        rotas += [(metodo, concreto) for metodo in operacoes]
    return rotas


def test_toda_rota_da_api_exige_token(cliente: TestClient):
    rotas = _rotas_da_api(cliente.app)
    assert len(rotas) > 90
    for metodo, rota in rotas:
        resposta = cliente.request(metodo, rota)
        assert resposta.status_code == 401, (metodo, rota, resposta.status_code)


def test_rotas_abertas_sao_so_as_publicas(cliente: TestClient):
    """Sem token: /health e os textos públicos (README, licença, marca e avisos)."""
    assert cliente.get("/health").status_code == 200
    mcp = cliente.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
    assert mcp.status_code == 401


def test_token_comparado_em_tempo_constante(monkeypatch):
    chamadas = []
    original = secrets.compare_digest

    def espiao(a, b):
        chamadas.append((a, b))
        return original(a, b)

    monkeypatch.setattr(seguranca.secrets, "compare_digest", espiao)
    assert seguranca.token_confere("abc", "abc")
    assert not seguranca.token_confere("abc", "abd")
    # Unicode no token recebido não quebra a comparação.
    assert not seguranca.token_confere("abc", "ãbç\U0001F600")
    assert len(chamadas) == 3


# ---------- Limites ----------


def test_corpo_json_grande_demais_da_413(api: TestClient):
    corpo = json.dumps({"nome": "x" * (3 * 1024 * 1024), "cor": "#2BB7A8"})
    resposta = api.post(
        "/api/workspaces", content=corpo, headers={"Content-Type": "application/json"}
    )
    assert resposta.status_code == 413
    assert "MB" in resposta.json()["detail"]


def test_corpo_sem_tamanho_declarado_tambem_e_contado(api: TestClient):
    def partes():
        for _ in range(3):
            yield b"x" * (1024 * 1024)

    resposta = api.post(
        "/api/workspaces", content=partes(), headers={"Content-Type": "application/json"}
    )
    assert resposta.status_code == 413


def test_texto_gigante_num_campo_da_422_em_uma_linha(api: TestClient, projeto: dict):
    resposta = api.post(
        f"/api/projetos/{projeto['slug']}/cards",
        json={"titulo": "ok", "descricao": "d" * 30_000},
    )
    assert resposta.status_code == 422
    detalhe = resposta.json()["detail"]
    assert isinstance(detalhe, str) and "\n" not in detalhe
    assert "descricao" in detalhe and "20000" in detalhe


def test_lista_grande_demais_da_422(api: TestClient, projeto: dict):
    resposta = api.post(
        f"/api/projetos/{projeto['slug']}/cards",
        json={"titulo": "ok", "passos": ["p"] * 51},
    )
    assert resposta.status_code == 422


@pytest.mark.parametrize("rota", ["/api/cards/99999999999999999999999", "/api/cards/-1"])
def test_numero_fora_do_intervalo_nao_vira_500(api: TestClient, rota: str):
    resposta = api.patch(rota, json={"titulo": "x"})
    assert resposta.status_code in (404, 422)


def test_texto_com_surrogate_nao_vira_500(api: TestClient, projeto: dict):
    corpo = '{"titulo": "a\\ud800b"}'
    resposta = api.post(
        f"/api/projetos/{projeto['slug']}/cards",
        content=corpo, headers={"Content-Type": "application/json"},
    )
    assert resposta.status_code in (201, 422)
    assert "\n" not in resposta.text


# ---------- Tipo real dos uploads ----------


@pytest.mark.parametrize("conteudo", [
    b"\x89PNG\r\n\x1a\n" + b"\x00" * 64,  # só a assinatura
    b"\xff\xd8\xff" + b"<script>alert(1)</script>",  # JPEG falso
    b"GIF89a" + b"\x00" * 10,
    b"RIFF\x00\x00\x00\x00WEBPVP8 ",
    imagem("JPEG"),  # é imagem, mas diz ser PNG pela assinatura? não: assinatura JPEG
])
def test_anexo_confere_o_arquivo_inteiro(api: TestClient, novo_card, conteudo: bytes):
    rota = f"/api/cards/{novo_card()['id']}/anexos"
    resposta = api.post(rota, files={"arquivo": ("x.png", conteudo, "image/png")})
    if conteudo == imagem("JPEG"):
        assert resposta.status_code == 201
        assert resposta.json()["mime"] == "image/jpeg"
    else:
        assert resposta.status_code == 415


def test_anexo_ignora_o_nome_e_o_tipo_informados(api: TestClient, novo_card):
    rota = f"/api/cards/{novo_card()['id']}/anexos"
    envio = {"arquivo": ("../../evil.exe", PNG, "application/x-msdownload")}
    resposta = api.post(rota, files=envio)
    assert resposta.status_code == 201
    anexo = resposta.json()
    pasta = api.app.state.ambiente.data_dir / "anexos"
    gravados = [item.name for item in pasta.iterdir()]
    assert len(gravados) == 1 and re.fullmatch(r"[0-9a-f]{32}\.png", gravados[0])
    assert anexo["mime"] == "image/png"


# ---------- Restauração de backup ----------


def _pacote(
    arquivos: dict[str, bytes], lista: list | None = None, extra: dict | None = None
) -> bytes:
    banco = arquivos.pop("skyle.db", b"SQLite format 3\x00")
    itens = [{"caminho": "skyle.db", "sha256": hashlib.sha256(banco).hexdigest()}]
    itens += [
        {"caminho": nome, "sha256": hashlib.sha256(dados).hexdigest()}
        for nome, dados in arquivos.items()
    ]
    manifesto = {"formato": "skyle-backup", "versao_formato": 1, "segredos": "excluir",
                 "arquivos": lista if lista is not None else itens} | (extra or {})
    memoria = io.BytesIO()
    with zipfile.ZipFile(memoria, "w") as pacote:
        pacote.writestr("manifest.json", json.dumps(manifesto))
        pacote.writestr("skyle.db", banco)
        for nome, dados in arquivos.items():
            pacote.writestr(nome, dados)
    return memoria.getvalue()


@pytest.mark.parametrize("nome", [
    "../skyle.db", "anexos/../../x.png", "/etc/passwd", "C:/Windows/x.png", "anexos/a\\..\\b.png",
    "anexos/sub/x.png", "anexos/..", "anexos/", "anexos/x:y.png", "anexos/CON", "anexos/nul.txt",
    "anexos/com1.png", "anexos/x.png.", "anexos/ x.png", "anexos/\x00x.png", "anexos/x\ny.png",
    "anexos/" + "a" * 300, "anexos/ä.png", "\\\\servidor\\share\\x.png", "anexos\\x.png",
])
def test_restauracao_recusa_caminho_perigoso_no_zip(nome: str):
    with pytest.raises(ErroPacote):
        abrir_bytes(_pacote({nome: b"x"}))


@pytest.mark.parametrize("lista", [["texto"], [None], [1], [{"caminho": None}]])
def test_restauracao_recusa_lista_de_arquivos_estranha(lista):
    with pytest.raises(ErroPacote):
        abrir_bytes(_pacote({}, lista=lista))


def test_restauracao_nao_cria_link_simbolico_do_zip(api: TestClient):
    """Um item marcado como link no zip vira, no máximo, um arquivo comum com o texto."""
    memoria = io.BytesIO()
    info = zipfile.ZipInfo("anexos/link.png")
    info.external_attr = (stat.S_IFLNK | 0o777) << 16
    with zipfile.ZipFile(memoria, "w") as pacote:
        pacote.writestr(info, "../../../segredo")
    dados = memoria.getvalue()
    with zipfile.ZipFile(io.BytesIO(dados)) as pacote:
        conteudo = pacote.read("anexos/link.png")
    with pytest.raises(ErroPacote):
        abrir_bytes(_pacote({"anexos/link.png": conteudo}, extra={"formato": "outro"}))
    resposta = api.post(
        "/api/backup/restaurar/envio",
        files={"arquivo": ("x.zip", _pacote({"anexos/link.png": conteudo}), "application/zip")},
    )
    assert resposta.status_code == 422  # o banco falso não passa no integrity_check
    anexos = api.app.state.ambiente.data_dir / "anexos"
    assert not anexos.exists() or not any(item.is_symlink() for item in anexos.iterdir())


def test_restauracao_recusa_zip_bomba_antes_de_descompactar(monkeypatch):
    from skyle.backup import pacote  # pylint: disable=import-outside-toplevel

    monkeypatch.setattr(pacote, "MAXIMO_TOTAL", 1000)
    grande = _pacote({"anexos/a.png": b"\x00" * 5000})
    with pytest.raises(ErroPacote, match="grande demais"):
        abrir_bytes(grande)


def test_restauracao_de_zip_invalido_explica_em_uma_linha(api: TestClient):
    for bruto in (b"", b"PK\x03\x04lixo", b"nao e zip", _pacote({}, extra={"versao_formato": "x"})):
        resposta = api.post(
            "/api/backup/restaurar/envio", files={"arquivo": ("x.zip", bruto, "application/zip")}
        )
        assert resposta.status_code == 422, resposta.text
        assert "\n" not in resposta.json()["detail"]


# ---------- Pastas ----------


@pytest.mark.parametrize("caminho", [
    "..", "../..", "a/../../b", "/", "/etc", "C:/Windows", "C:", "\\\\servidor\\share",
    "a\\..\\..\\b", "x\x00y", "a:b", "nao-existe",
])
def test_pastas_recusa_caminho_fora_da_raiz(tmp_path: Path, ambiente: Ambiente, caminho: str):
    from dataclasses import replace  # pylint: disable=import-outside-toplevel

    raiz = tmp_path / "raiz"
    (raiz / "projeto").mkdir(parents=True)
    with TestClient(criar_app(replace(ambiente, raiz_projetos=raiz, raiz_host=str(raiz)))) as cli:
        cli.headers["Authorization"] = f"Bearer {cli.app.state.token}"
        resposta = cli.get("/api/pastas", params={"caminho": caminho})
    assert resposta.status_code in (404, 422), (caminho, resposta.status_code)
    assert "\n" not in resposta.json()["detail"]


def test_pastas_nao_seguem_link_para_fora_da_raiz(tmp_path: Path, ambiente: Ambiente):
    from dataclasses import replace  # pylint: disable=import-outside-toplevel

    raiz = tmp_path / "raiz"
    fora = tmp_path / "fora"
    raiz.mkdir()
    fora.mkdir()
    try:
        (raiz / "atalho").symlink_to(fora, target_is_directory=True)
    except OSError:
        pytest.skip("sem permissão para criar links simbólicos neste sistema")
    with TestClient(criar_app(replace(ambiente, raiz_projetos=raiz, raiz_host=str(raiz)))) as cli:
        cli.headers["Authorization"] = f"Bearer {cli.app.state.token}"
        assert cli.get("/api/pastas", params={"caminho": "atalho"}).status_code == 422
        listagem = cli.get("/api/pastas").json()
    assert all(item["nome"] != "atalho" for item in listagem["pastas"])


# ---------- Hooks ----------


def test_hooks_nao_passam_stdin_por_shell():
    """O hook POSIX lê o stdin como corpo HTTP; o do Windows também; nenhum usa eval."""
    raiz = Path(__file__).resolve().parents[2] / "scripts"
    posix = (raiz / "skyle-presenca.sh").read_text(encoding="utf-8")
    windows = (raiz / "skyle-presenca.ps1").read_text(encoding="utf-8")
    for texto in (posix, windows):
        assert "eval" not in texto.lower()
        assert "invoke-expression" not in texto.lower()
        assert "iex " not in texto.lower()
    assert "--data-binary @-" in posix or "--data-binary" in posix
