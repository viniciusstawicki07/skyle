# SPDX-License-Identifier: AGPL-3.0-or-later
"""Versão desktop: modo num ponto só, pastas nativas, importação do Docker e o aplicativo."""

# Fixtures do pytest: mesmo nome do parâmetro, e algumas só preparam o estado.
# pylint: disable=redefined-outer-name,unused-argument

import socket
import sqlite3
import sys
import threading
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from apoio_imagens import PNG

from skyle import config_desktop
from skyle.app import criar_app
from skyle.backup.pacote import ModoSegredos, ParametrosPacote, criar_pacote
from skyle.caminhos import RaizMontada, alinhar_pastas
from skyle.config import MODO_DESKTOP, MODO_SERVIDOR, Ambiente
from skyle.desktop import autostart, porta, textos
from skyle.desktop.icone import desenhar
from skyle.desktop.instancia import Instancia, pedir_janela

TOKEN_ANTIGO = "token-antigo-do-docker-com-43-caracteres-xx"  # nosec B105
SENHA = "uma senha longa"  # nosec B105


class Pastas:
    """Objeto com as duas pastas, como Projeto e Componente."""

    def __init__(self, pasta_host: str | None, pasta_container: str | None) -> None:
        self.pasta_host = pasta_host
        self.pasta_container = pasta_container


# ---------- Configuração: o único ponto em que os modos diferem ----------


def test_modo_servidor_continua_lendo_as_variaveis(monkeypatch, tmp_path: Path):
    monkeypatch.setenv("SKYLE_DATA_DIR", str(tmp_path / "dados"))
    monkeypatch.setenv("SKYLE_RAIZ_PROJETOS", "/projetos")
    monkeypatch.setenv("SKYLE_RAIZ_HOST", "C:/Projetos")
    ambiente = Ambiente.carregar()
    assert ambiente.modo == MODO_SERVIDOR
    assert not ambiente.desktop
    assert ambiente.raiz.para_container("C:/Projetos/app") == str(Path("/projetos/app"))


def test_modo_desktop_usa_pastas_nativas(monkeypatch, tmp_path: Path):
    dados = tmp_path / "dados"
    raiz = tmp_path / "Projetos"
    (raiz / "app").mkdir(parents=True)
    backup = tmp_path / "copias"
    backup.mkdir()
    monkeypatch.setenv("SKYLE_DATA_DIR", str(dados))
    # Variáveis do Docker não valem no desktop.
    monkeypatch.setenv("SKYLE_RAIZ_PROJETOS", "/projetos")
    config_desktop.gravar_pastas(
        dados, config_desktop.PastasDesktop(raiz_projetos=str(raiz), pasta_backup=str(backup))
    )
    ambiente = Ambiente.carregar(MODO_DESKTOP)
    assert ambiente.desktop
    assert ambiente.data_dir == dados
    assert ambiente.raiz_projetos == raiz
    # Sem conversão: o caminho lido é o mesmo que se abre no editor.
    assert ambiente.raiz.para_container(str(raiz / "app")) == str(raiz / "app")
    assert ambiente.raiz.para_host(str(raiz / "app")) == str(raiz / "app")
    assert ambiente.backup_dir == backup
    assert ambiente.fonte_codex is None
    assert ambiente.pasta_logs == dados / "logs"


def test_pasta_de_dados_padrao_e_a_do_usuario_do_sistema(monkeypatch):
    monkeypatch.delenv("SKYLE_DATA_DIR", raising=False)
    pasta = config_desktop.pasta_de_dados()
    assert pasta.is_absolute()
    assert pasta.name == "Skyle"


def test_validar_pastas_recusa_relativo_e_inexistente(tmp_path: Path):
    with pytest.raises(config_desktop.PastaInvalida):
        config_desktop.validar_pastas(config_desktop.PastasDesktop(raiz_projetos="relativa"))
    with pytest.raises(config_desktop.PastaInvalida):
        config_desktop.validar_pastas(
            config_desktop.PastasDesktop(fonte_codex=str(tmp_path / "nao-existe"))
        )
    validas = config_desktop.validar_pastas(config_desktop.PastasDesktop(fonte_codex=str(tmp_path)))
    assert validas.fonte_codex == str(tmp_path)
    assert validas.raiz_projetos == ""


def test_desktop_json_ilegivel_desliga_tudo(tmp_path: Path):
    (tmp_path / config_desktop.ARQUIVO_CONFIG).write_text("{quebrado", encoding="utf-8")
    assert config_desktop.ler_pastas(tmp_path) == config_desktop.PastasDesktop()


def test_alinhar_pastas_entre_docker_e_desktop(tmp_path: Path):
    nativo = str(tmp_path / "Projetos" / "app")
    # Backup do Docker aberto no desktop: lê a pasta nativa.
    vindo_do_docker = Pastas(pasta_host=nativo, pasta_container="/projetos/app")
    assert alinhar_pastas(vindo_do_docker, None, desktop=True)
    assert vindo_do_docker.pasta_container == nativo
    assert not alinhar_pastas(vindo_do_docker, None, desktop=True)
    # De volta ao Docker: recalcula o caminho do container a partir do host.
    raiz = RaizMontada(container=Path("/projetos"), host=str(tmp_path / "Projetos"))
    assert alinhar_pastas(vindo_do_docker, raiz, desktop=False)
    assert vindo_do_docker.pasta_container == str(Path("/projetos/app"))


# ---------- API ----------


@pytest.fixture
def ambiente_desktop(tmp_path: Path) -> Ambiente:
    """Desktop com a pasta de dados temporária."""
    return Ambiente(
        data_dir=tmp_path / "desktop",
        static_dir=tmp_path / "interface",
        intervalo_git=0,
        modo=MODO_DESKTOP,
    )


@pytest.fixture
def desktop(ambiente_desktop: Ambiente):
    """Cliente autenticado de um Skyle desktop vazio."""
    with TestClient(criar_app(ambiente_desktop)) as cliente_http:
        cliente_http.headers["Authorization"] = f"Bearer {cliente_http.app.state.token}"
        yield cliente_http


def test_health_informa_o_modo(cliente: TestClient, desktop: TestClient):
    assert cliente.get("/health").json()["modo"] == "servidor"
    assert desktop.get("/health").json()["modo"] == "desktop"


def test_rotas_do_desktop_no_docker(api: TestClient):
    estado = api.get("/api/desktop").json()
    assert estado["modo"] == "servidor"
    assert estado["pastas"] is None
    assert api.put("/api/desktop/pastas", json={}).status_code == 404
    assert api.post("/api/desktop/reiniciar").status_code == 404
    sobre = api.get("/api/sobre").json()
    assert sobre["modo"] == "servidor"
    assert sobre["pasta_dados"]


def test_salvar_pastas_pede_reinicio(desktop: TestClient, tmp_path: Path):
    estado = desktop.get("/api/desktop").json()
    assert estado["modo"] == "desktop"
    assert estado["sem_dados"] is True
    assert estado["reiniciar_necessario"] is False
    recusado = desktop.put("/api/desktop/pastas", json={"raiz_projetos": "relativa"})
    assert recusado.status_code == 422
    salvo = desktop.put("/api/desktop/pastas", json={"raiz_projetos": str(tmp_path)})
    assert salvo.status_code == 200, salvo.text
    assert salvo.json()["pastas"]["raiz_projetos"] == str(tmp_path)
    assert salvo.json()["reiniciar_necessario"] is True
    # Sem o aplicativo em volta, não há como reiniciar.
    assert desktop.post("/api/desktop/reiniciar").status_code == 409
    pedidos = []
    desktop.app.state.reiniciar = lambda: pedidos.append(True)
    assert desktop.post("/api/desktop/reiniciar").status_code == 202
    assert pedidos == [True]


def _pacote_do_docker(api: TestClient, novo_card, tmp_path: Path, modo: ModoSegredos) -> Path:
    """Pacote de um Skyle "Docker" com workspace, projeto com pasta, três cards e um anexo."""
    card = novo_card("Primeiro")
    novo_card("Segundo")
    novo_card("Terceiro")
    arquivo = {"arquivo": ("p.png", PNG, "image/png")}
    assert api.post(f"/api/cards/{card['id']}/anexos", files=arquivo).status_code == 201
    ambiente = api.app.state.ambiente
    conexao = sqlite3.connect(ambiente.db_path)
    try:
        conexao.execute(
            "UPDATE projeto SET pasta_host = ?, pasta_container = ?",
            (str(tmp_path / "Projetos" / "catalogo"), "/projetos/catalogo"),
        )
        conexao.commit()
    finally:
        conexao.close()
    pacote, _ = criar_pacote(
        ambiente.db_path,
        ambiente.data_dir / "anexos",
        tmp_path / "pacotes",
        ParametrosPacote("1.2.0", "manual", modo, SENHA if modo == ModoSegredos.CRIPTOGRAFAR else None),
    )
    return pacote


def _importar(desktop: TestClient, pacote: Path, **campos):
    return desktop.post(
        "/api/desktop/importar",
        files={"arquivo": (pacote.name, pacote.read_bytes(), "application/zip")},
        data=campos,
    )


def test_importar_sem_segredos_pede_o_token_antigo(
    api: TestClient, novo_card, desktop: TestClient, tmp_path: Path
):
    pacote = _pacote_do_docker(api, novo_card, tmp_path, ModoSegredos.EXCLUIR)
    sem_token = _importar(desktop, pacote)
    assert sem_token.status_code == 422
    assert sem_token.json()["detail"] == "token_necessario"
    invalido = _importar(desktop, pacote, token_antigo="curto")
    assert invalido.status_code == 422

    resposta = _importar(desktop, pacote, token_antigo=TOKEN_ANTIGO)
    assert resposta.status_code == 200, resposta.text
    resumo = resposta.json()
    assert (resumo["workspaces"], resumo["projetos"], resumo["cards"], resumo["anexos"]) == (1, 1, 3, 1)
    assert resumo["token_preservado"] is True
    # O token antigo vale; o gerado no primeiro início do desktop não vale mais.
    assert desktop.app.state.token == TOKEN_ANTIGO
    assert desktop.get("/api/workspaces").status_code == 401
    desktop.headers["Authorization"] = f"Bearer {TOKEN_ANTIGO}"
    projetos = desktop.get("/api/projetos").json()
    # A pasta passa a ser a nativa, sem o caminho do container.
    assert projetos[0]["pasta_container"] == str(tmp_path / "Projetos" / "catalogo")
    # Já tem dados: uma segunda importação é recusada.
    assert _importar(desktop, pacote, token_antigo=TOKEN_ANTIGO).status_code == 409


def test_importar_com_segredos_mantem_o_token_do_pacote(
    api: TestClient, novo_card, desktop: TestClient, tmp_path: Path
):
    token_docker = api.app.state.token
    pacote = _pacote_do_docker(api, novo_card, tmp_path, ModoSegredos.CRIPTOGRAFAR)
    sem_senha = _importar(desktop, pacote)
    assert sem_senha.status_code == 422
    assert sem_senha.json()["detail"] == "senha_necessaria"
    resposta = _importar(desktop, pacote, senha=SENHA, token_antigo=TOKEN_ANTIGO)
    assert resposta.status_code == 200, resposta.text
    assert resposta.json()["cards"] == 3
    # O pacote trouxe o token: ele vence o informado.
    assert desktop.app.state.token == token_docker


def test_importar_so_existe_no_desktop(api: TestClient, tmp_path: Path):
    pacote = tmp_path / "x.zip"
    pacote.write_bytes(b"nada")
    assert _importar(api, pacote).status_code == 404


def test_periodo_desde_o_inicio(api: TestClient, projeto: dict, novo_card):
    novo_card("Antigo")
    conexao = sqlite3.connect(api.app.state.ambiente.db_path)
    try:
        inicio = (datetime.now(UTC) - timedelta(days=400)).strftime("%Y-%m-%d %H:%M:%S")
        conexao.execute("UPDATE card SET criado_em = ?", (inicio,))
        conexao.commit()
    finally:
        conexao.close()
    gerais = api.get("/api/estatisticas-gerais?todo=true")
    assert gerais.status_code == 200, gerais.text
    periodo = gerais.json()["periodo"]
    # Mais de 366 dias: "desde o início" não tem o limite dos outros períodos.
    assert periodo["dias"] > 399
    assert periodo["desde"].startswith(inicio[:10])
    do_projeto = api.get(f"/api/projetos/{projeto['slug']}/estatisticas?todo=true")
    assert do_projeto.status_code == 200, do_projeto.text
    assert do_projeto.json()["periodo"]["dias"] > 399
    assert api.get("/api/uso/projetos?todo=true").status_code == 200
    exportado = api.get("/api/estatisticas-gerais/exportar?todo=true&formato=zip")
    assert exportado.status_code == 200


# ---------- Aplicativo ----------


def test_textos_nos_dois_idiomas():
    assert textos.chaves("pt-BR") == textos.chaves("en")
    assert "docker compose down" in textos.texto("porta_skyle", "pt-BR", porta=8420, processo="")
    assert "WebView2" in textos.texto("sem_webview2", "en")


def test_porta_ocupada_e_identificada():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as ocupada:
        ocupada.bind((porta.HOST, 0))
        ocupada.listen(1)
        numero = ocupada.getsockname()[1]
        assert not porta.livre(numero)
        ocupante = porta.quem_usa(numero)
        assert ocupante.skyle is False
    assert porta.descrever_processo(porta.Ocupante(False, None, "docker.exe", 12)) == "docker.exe (PID 12)"


def test_instancia_unica_traz_a_janela(tmp_path: Path):
    primeira = Instancia(tmp_path)
    assert primeira.adquirir()
    chamado = threading.Event()
    primeira.escutar(chamado.set)
    try:
        segunda = Instancia(tmp_path)
        assert not segunda.adquirir()
        assert pedir_janela(tmp_path)
        assert chamado.wait(5)
    finally:
        primeira.liberar()
    # Solta a trava ao sair: a próxima abertura volta a ser a primeira.
    terceira = Instancia(tmp_path)
    assert terceira.adquirir()
    terceira.liberar()
    assert not pedir_janela(tmp_path)


@pytest.mark.parametrize("plataforma", ["linux", "darwin"])
def test_iniciar_com_o_sistema_sem_administrador(plataforma: str, monkeypatch, tmp_path: Path):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    comando = ["/opt/skyle/skyle", autostart.ARGUMENTO_MINIMIZADO]
    assert not autostart.ativo(plataforma)
    autostart.definir(True, comando, plataforma)
    assert autostart.ativo(plataforma)
    autostart.definir(False, comando, plataforma)
    assert not autostart.ativo(plataforma)


def test_comando_de_inicio_abre_minimizado():
    assert autostart.comando_atual()[-1] == autostart.ARGUMENTO_MINIMIZADO
    if not getattr(sys, "frozen", False):
        assert autostart.comando_atual()[1:3] == ["-m", "skyle.desktop"]


def test_icone_desenhado_da_marca():
    imagem = desenhar(32)
    assert imagem.size == (32, 32)
    assert imagem.mode == "RGBA"
    assert imagem.getbbox() is not None


def test_git_nao_abre_janela_de_console(monkeypatch, tmp_path: Path):
    """No desktop (sem console), cada chamada do git abria uma janela do cmd no Windows."""
    import subprocess  # pylint: disable=import-outside-toplevel

    from skyle import git  # pylint: disable=import-outside-toplevel

    chamadas: list[dict] = []

    def falso(comando, **opcoes):
        chamadas.append(opcoes)
        return subprocess.CompletedProcess(comando, 0, stdout="main\n", stderr="")

    monkeypatch.setattr(git.subprocess, "run", falso)
    git._git("rev-parse", "--abbrev-ref", "HEAD", pasta=tmp_path)  # pylint: disable=protected-access
    assert chamadas, "o git não foi chamado"
    assert chamadas[0]["creationflags"] == getattr(subprocess, "CREATE_NO_WINDOW", 0)
    assert chamadas[0]["stdin"] is subprocess.DEVNULL
