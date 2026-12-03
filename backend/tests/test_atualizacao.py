# SPDX-License-Identifier: AGPL-3.0-or-later
"""Atualizador: verificação diária, download conferido, backup, instalação e migração segura."""

# pylint: disable=redefined-outer-name,line-too-long  # cenários longos ficam numa linha

from __future__ import annotations

import hashlib
import os
import sqlite3
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from skyle import atualizacao, db
from skyle.app import criar_app
from skyle.atualizacao import Cache, ConfigAtualizacao, ErroAtualizacao, Fonte
from skyle.atualizacao_aplicar import BACKUP, ERRO, INSTRUCOES, Aplicador, Entrega
from skyle.config import MODO_DESKTOP, Ambiente
from skyle.desktop import plataforma

from release_falsa import Release, ServidorRelease  # pylint: disable=wrong-import-order

PADRAO = "-windows-x64-setup.exe"
INSTALADOR = f"Skyle-9.9.9{PADRAO}"


@pytest.fixture
def servidor():
    """Release falsa com um instalador do Windows."""
    release = Release(arquivos={INSTALADOR: b"instalador de teste" * 100})
    with ServidorRelease(release) as rodando:
        yield rodando


def _fonte(servidor: ServidorRelease) -> Fonte:
    return Fonte(api=servidor.base, hosts=("127.0.0.1",), esquema="http")


CONFIG = ConfigAtualizacao(repositorio="exemplo/skyle")


# ---------- Versões ----------


@pytest.mark.parametrize(
    ("nova", "atual", "esperado"),
    [
        ("1.3.0", "1.2.0", True),
        ("v1.10.0", "1.9.9", True),
        ("1.3.0", "1.3.0", False),
        ("1.3.0-rc.1", "1.2.0", True),
        ("1.3.0-rc.1", "1.3.0", False),
        ("1.3.0", "1.3.0-rc.2", True),
        ("1.3.0-rc.10", "1.3.0-rc.2", True),
        ("lixo", "1.0.0", False),
    ],
)
def test_comparar_versoes(nova: str, atual: str, esperado: bool):
    assert atualizacao.mais_nova(nova, atual) is esperado


# ---------- Consulta ----------


def test_consulta_encontra_versao_nova_e_usa_etag(servidor: ServidorRelease):
    primeira = atualizacao.consultar(CONFIG, Cache(), fonte=_fonte(servidor))
    assert primeira.estado == atualizacao.DISPONIVEL
    assert primeira.release["versao"] == "9.9.9"
    assert "Novidade de teste" in primeira.release["resumo"]
    assert primeira.etag == '"etag-1"'

    # Mesma consulta com o ETag: 304, sem baixar a release de novo, e o cache continua.
    depois = datetime.now(UTC) + timedelta(days=2)
    segunda = atualizacao.consultar(CONFIG, primeira, depois, fonte=_fonte(servidor))
    assert segunda.estado == atualizacao.DISPONIVEL
    assert segunda.verificado_em == depois.isoformat()
    assert not atualizacao.devida(CONFIG, segunda, depois + timedelta(hours=1))
    assert atualizacao.devida(CONFIG, segunda, depois + timedelta(days=1, minutes=1))


def test_repositorio_privado_fica_indisponivel_sem_erro(servidor: ServidorRelease):
    servidor.release.status = 404
    cache = atualizacao.consultar(CONFIG, Cache(), fonte=_fonte(servidor))
    assert cache.estado == atualizacao.INDISPONIVEL
    assert cache.motivo == "http_404"


def test_sem_repositorio_oficial_fica_indisponivel_sem_rede(monkeypatch):
    # Um fork que apaga o repositório oficial e não configura outro não consulta a rede.
    monkeypatch.setattr(atualizacao, "REPOSITORIO_OFICIAL", "")
    cache = atualizacao.consultar(ConfigAtualizacao(), Cache(), fonte=Fonte(api="http://127.0.0.1:9"))
    assert cache.estado == atualizacao.INDISPONIVEL
    assert cache.motivo == "sem_repositorio"


def test_limite_do_github_adia_a_proxima_consulta(servidor: ServidorRelease):
    servidor.release.status = 403
    cache = atualizacao.consultar(CONFIG, Cache(), fonte=_fonte(servidor))
    assert cache.motivo == "limite"
    assert cache.proxima_em.startswith("2100-01-01")


def test_falha_de_rede_fica_indisponivel():
    cache = atualizacao.consultar(CONFIG, Cache(), fonte=Fonte(api="http://127.0.0.1:9", hosts=("127.0.0.1",), esquema="http"))
    assert cache.estado == atualizacao.INDISPONIVEL
    assert cache.motivo == "rede"


def test_falha_de_rede_mantem_a_versao_nova_ja_conhecida(servidor: ServidorRelease):
    conhecida = atualizacao.consultar(CONFIG, Cache(), fonte=_fonte(servidor))
    sem_rede = Fonte(api=servidor.base.replace(str(servidor.porta), "9"), hosts=("127.0.0.1",), esquema="http")
    conhecida.consulta = f"{sem_rede.api}/repos/exemplo/skyle/releases/latest"
    depois = atualizacao.consultar(CONFIG, conhecida, fonte=sem_rede)
    assert depois.estado == atualizacao.DISPONIVEL and depois.motivo == "rede"
    assert depois.release["versao"] == "9.9.9"


def test_canal_estavel_ignora_prerelease(servidor: ServidorRelease):
    servidor.release.prerelease = True
    estavel = atualizacao.consultar(CONFIG, Cache(), fonte=_fonte(servidor))
    assert estavel.estado == atualizacao.ATUALIZADO
    com_pre = replace(CONFIG, prerelease=True)
    assert atualizacao.consultar(com_pre, Cache(), fonte=_fonte(servidor)).estado == atualizacao.DISPONIVEL


def test_variavel_de_teste_so_aceita_loopback(monkeypatch):
    monkeypatch.setenv(atualizacao.VARIAVEL_TESTE, "http://exemplo.com:8000")
    assert Fonte.padrao() == Fonte()
    monkeypatch.setenv(atualizacao.VARIAVEL_TESTE, "http://127.0.0.1:8765")
    assert Fonte.padrao().hosts == ("127.0.0.1",)


def test_repositorio_validado():
    assert atualizacao.validar_repositorio("https://github.com/dono/repo/") == "dono/repo"
    assert atualizacao.validar_repositorio("") == ""
    with pytest.raises(ValueError):
        atualizacao.validar_repositorio("../etc/passwd")


# ---------- Download conferido ----------


def _release_do_cache(servidor: ServidorRelease) -> dict:
    return atualizacao.consultar(CONFIG, Cache(), fonte=_fonte(servidor)).release


def test_download_confere_sha256(servidor: ServidorRelease, tmp_path: Path):
    arquivo = atualizacao.baixar_conferido(_release_do_cache(servidor), PADRAO, tmp_path, _fonte(servidor))
    assert arquivo.read_bytes() == servidor.release.arquivos[INSTALADOR]


def test_sha256_errado_aborta_e_apaga(servidor: ServidorRelease, tmp_path: Path):
    servidor.release.sha_errado = True
    with pytest.raises(ErroAtualizacao, match="SHA-256"):
        atualizacao.baixar_conferido(_release_do_cache(servidor), PADRAO, tmp_path, _fonte(servidor))
    assert not list(tmp_path.iterdir())


def test_redirecionamento_para_outro_dominio_e_recusado(servidor: ServidorRelease, tmp_path: Path):
    release = _release_do_cache(servidor)
    servidor.release.redirecionar_para = "http://outro.exemplo/instalador.exe"
    with pytest.raises(ErroAtualizacao, match="recusado"):
        atualizacao.baixar_conferido(release, PADRAO, tmp_path, _fonte(servidor))
    assert not list(tmp_path.iterdir())


def test_so_baixa_por_https_do_github():
    fonte = Fonte()
    assert fonte.permitido("https://github.com/dono/repo/releases/download/v1/a.exe")
    assert fonte.permitido("https://objects.githubusercontent.com/x")
    assert fonte.permitido("https://release-assets.githubusercontent.com/x")
    assert not fonte.permitido("https://release-assets.githubusercontent.com.exemplo.com/x")
    assert not fonte.permitido("http://github.com/dono/repo")
    assert not fonte.permitido("https://github.com.exemplo.com/x")
    assert not fonte.permitido("https://usuario:senha@github.com/x")
    with pytest.raises(ErroAtualizacao):
        atualizacao.baixar("https://exemplo.com/a.exe", Path("nunca"), fonte)


def test_falha_de_rede_no_download(tmp_path: Path):
    release = {
        "arquivos": {INSTALADOR: "http://127.0.0.1:9/a", "SHA256SUMS": "http://127.0.0.1:9/s"}
    }
    fonte = Fonte(api="http://127.0.0.1:9", hosts=("127.0.0.1",), esquema="http")
    with pytest.raises(ErroAtualizacao, match="rede"):
        atualizacao.baixar_conferido(release, PADRAO, tmp_path, fonte)


def test_somas_no_formato_do_sha256sum():
    soma = hashlib.sha256(b"x").hexdigest()
    assert atualizacao.ler_somas(f"{soma}  a.exe\n{soma} *b.dmg\nlixo\n") == {"a.exe": soma, "b.dmg": soma}


# ---------- Aplicar: backup antes e instalador só depois de conferir ----------


def test_aplicar_baixa_confere_faz_backup_e_instala(servidor: ServidorRelease, tmp_path: Path):
    passos: list[str] = []
    entregue: list[Path] = []

    def instalar(arquivo: Path) -> Entrega:
        passos.append("instalar")
        entregue.append(arquivo)
        return Entrega(fechar=True)

    aplicador = Aplicador(tmp_path, passos.append, instalar, _fonte(servidor))
    progresso = aplicador.executar(_release_do_cache(servidor), PADRAO)
    assert passos == ["antes-de-atualizar", "instalar"]
    assert entregue[0].read_bytes() == servidor.release.arquivos[INSTALADOR]
    assert progresso.fase == "instalando"


def test_aplicar_com_sha_errado_nao_faz_backup_nem_instala(servidor: ServidorRelease, tmp_path: Path):
    servidor.release.sha_errado = True
    passos: list[str] = []
    aplicador = Aplicador(
        tmp_path, passos.append, lambda _a: passos.append("instalar") or Entrega(True), _fonte(servidor)
    )
    progresso = aplicador.executar(_release_do_cache(servidor), PADRAO)
    assert progresso.fase == ERRO and "SHA-256" in progresso.erro
    assert not passos


def test_aplicar_para_se_o_backup_falhar(servidor: ServidorRelease, tmp_path: Path):
    def backup_falha(_motivo):
        raise OSError("disco cheio")

    instalados: list[Path] = []
    aplicador = Aplicador(
        tmp_path, backup_falha, lambda a: instalados.append(a) or Entrega(True), _fonte(servidor)
    )
    progresso = aplicador.executar(_release_do_cache(servidor), PADRAO)
    assert progresso.fase == ERRO and "backup" in progresso.erro
    assert not instalados
    assert not list((tmp_path / "atualizacoes").glob("*.exe"))


def test_macos_mostra_instrucoes(servidor: ServidorRelease, tmp_path: Path):
    aplicador = Aplicador(
        tmp_path, lambda _m: None, lambda _a: Entrega(False, "instrucoes_dmg"), _fonte(servidor)
    )
    progresso = aplicador.executar(_release_do_cache(servidor), PADRAO)
    assert progresso.fase == INSTRUCOES and progresso.instrucoes == "instrucoes_dmg"
    assert BACKUP != progresso.fase


# ---------- API ----------


def test_api_no_docker_mostra_comandos_e_nao_atualiza(api: TestClient):
    estado = api.get("/api/atualizacao").json()
    assert estado["estado"] == atualizacao.PENDENTE
    assert estado["comandos_docker"] == list(atualizacao.COMANDOS_DOCKER)
    assert not estado["pode_atualizar"]
    assert api.post("/api/atualizacao/aplicar").status_code == 404


def test_api_salva_preferencias_e_desliga(api: TestClient):
    resposta = api.put(
        "/api/atualizacao/config", json={"ativa": False, "prerelease": True, "repositorio": "dono/repo"}
    )
    assert resposta.status_code == 200
    corpo = resposta.json()
    assert corpo["estado"] == atualizacao.DESLIGADA
    assert corpo["prerelease"] and corpo["repositorio"] == "dono/repo"
    assert api.put("/api/atualizacao/config", json={"repositorio": "a b"}).status_code == 422


def test_api_no_desktop_atualiza_com_o_clique(ambiente: Ambiente, servidor: ServidorRelease, monkeypatch):
    monkeypatch.setenv(atualizacao.VARIAVEL_TESTE, servidor.base)
    desktop = replace(ambiente, modo=MODO_DESKTOP)
    instalados: list[Path] = []
    with TestClient(criar_app(desktop)) as cliente:
        cliente.headers["Authorization"] = f"Bearer {cliente.app.state.token}"
        app = cliente.app
        app.state.padrao_instalador = PADRAO
        app.state.aplicador = Aplicador(
            desktop.data_dir, app.state.backup.fazer, lambda a: instalados.append(a) or Entrega(True)
        )
        assert cliente.put("/api/atualizacao/config", json={"repositorio": "exemplo/skyle"}).status_code == 200
        estado = cliente.post("/api/atualizacao/verificar").json()
        assert estado["estado"] == atualizacao.DISPONIVEL and estado["pode_atualizar"]
        assert not instalados  # nada é baixado sem o clique
        assert cliente.post("/api/atualizacao/aplicar").status_code == 202
        for _ in range(100):
            if instalados:
                break
            import time  # pylint: disable=import-outside-toplevel

            time.sleep(0.05)
        assert instalados
        pacotes = list(app.state.backup.destino.pasta.glob("skyle-*-antes-de-atualizar.zip"))
        assert len(pacotes) == 1


def test_sobre_mostra_ultima_verificacao(api: TestClient):
    engine = api.app.state.engine
    with Session(engine) as sessao:
        atualizacao.gravar_cache(
            sessao,
            Cache(
                estado=atualizacao.ATUALIZADO,
                verificado_em="2026-11-18T12:00:00+00:00",
                release={"versao": "1.0.0", "url": "https://github.com/dono/repo/releases/tag/v1.0.0"},
            ),
        )
    sobre = api.get("/api/sobre").json()
    assert sobre["verificado_em"] == "2026-11-18T12:00:00+00:00"
    assert sobre["url_release"].endswith("v1.0.0")


# ---------- Migração segura ----------


def _banco_antigo(ambiente: Ambiente) -> None:
    engine = db.criar_engine(ambiente)
    db.migrar(engine, "0018")
    with engine.begin() as conexao:
        conexao.exec_driver_sql(
            "INSERT INTO workspace (nome, cor, ordem, criado_em) VALUES ('Antigo', '#2BB7A8', 0, '2026-01-01')"
        )
    engine.dispose()


def test_migracao_pendente_faz_backup_antes(ambiente: Ambiente):
    _banco_antigo(ambiente)
    with TestClient(criar_app(ambiente)):
        pass
    pacotes = list((ambiente.data_dir / "backups").glob("skyle-*-antes-de-migrar.zip"))
    assert len(pacotes) == 1
    assert db.ler_falha(ambiente.data_dir) is None


def test_migracao_com_falha_nao_abre_e_volta_o_banco(ambiente: Ambiente, monkeypatch):
    _banco_antigo(ambiente)
    original = db.command.upgrade

    def falhar(config, _revisao):
        original(config, "0019")  # aplica uma parte e então quebra
        raise RuntimeError("coluna inesperada")

    monkeypatch.setattr(db.command, "upgrade", falhar)
    with pytest.raises(db.MigracaoFalhou):
        with TestClient(criar_app(ambiente)):
            pass
    falha = db.ler_falha(ambiente.data_dir)
    assert falha["erro"] == "coluna inesperada"
    assert falha["pacote"] and Path(falha["pacote"]).is_file()
    # O banco ficou exatamente como antes: revisão antiga e o workspace preservado.
    conexao = sqlite3.connect(ambiente.db_path)
    try:
        assert conexao.execute("SELECT version_num FROM alembic_version").fetchone()[0].startswith("0018")
        assert conexao.execute("SELECT nome FROM workspace").fetchall() == [("Antigo",)]
    finally:
        conexao.close()

    # Na próxima abertura, com a migração boa, o aviso some.
    monkeypatch.setattr(db.command, "upgrade", original)
    with TestClient(criar_app(ambiente)):
        pass
    assert db.ler_falha(ambiente.data_dir) is None


# ---------- Plataformas ----------


def test_cada_sistema_tem_instalador_e_backend():
    windows, mac, linux = (plataforma.para(s) for s in ("win32", "darwin", "linux"))
    assert windows.padrao_do_instalador().endswith("setup.exe") and windows.gui == "edgechromium"
    assert mac.padrao_do_instalador().endswith(".dmg") and mac.gui == "cocoa"
    assert linux.padrao_do_instalador().endswith(".AppImage")


def test_linux_sem_sessao_grafica_explica(monkeypatch):
    monkeypatch.delenv("DISPLAY", raising=False)
    monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)
    falta = plataforma.Linux().dependencia_faltando()
    assert falta is not None and falta.chave == "sem_sessao_grafica"


def test_linux_sem_gtk_mostra_como_instalar(monkeypatch):
    monkeypatch.setenv("DISPLAY", ":0")
    monkeypatch.setattr(plataforma, "_gtk_disponivel", lambda: False)
    monkeypatch.setattr(plataforma, "_qt_disponivel", lambda: False)
    falta = plataforma.Linux().dependencia_faltando()
    assert falta.chave == "sem_gtk" and "apt install" in falta.detalhe


def test_appimage_troca_no_mesmo_lugar_e_reabre(monkeypatch, tmp_path: Path):
    atual = tmp_path / "Skyle.AppImage"
    atual.write_bytes(b"antigo")
    novo = tmp_path / "baixado.AppImage"
    novo.write_bytes(b"novo")
    abertos: list[list[str]] = []
    monkeypatch.setenv("APPIMAGE", str(atual))
    monkeypatch.setattr(plataforma, "_destacado", abertos.append)
    linux = plataforma.Linux()
    assert linux.executavel_instalado() == str(atual)
    resultado = linux.aplicar_atualizacao(novo, ["--aguardar-pid", "1"])
    assert resultado.fechar and atual.read_bytes() == b"novo"
    assert abertos == [[str(atual), "--aguardar-pid", "1"]]


def test_inicio_com_o_sistema_aponta_para_o_appimage(monkeypatch, tmp_path: Path):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    monkeypatch.setenv("APPIMAGE", "/home/exemplo/Apps/Skyle.AppImage")
    monkeypatch.setattr("sys.frozen", True, raising=False)
    linux = plataforma.Linux()
    linux.definir_inicio(True)
    texto = (tmp_path / "autostart" / "skyle.desktop").read_text(encoding="utf-8")
    assert "Exec=/home/exemplo/Apps/Skyle.AppImage --minimizado" in texto


def test_atualizar_inicio_so_regrava_quando_o_comando_muda(monkeypatch, tmp_path: Path):
    """Regravar a entrada de início a cada abertura parece persistência para os antivírus."""
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    monkeypatch.setenv("APPIMAGE", "/home/exemplo/Apps/Skyle.AppImage")
    monkeypatch.setattr("sys.frozen", True, raising=False)
    linux = plataforma.Linux()
    linux.definir_inicio(True)
    gravacoes: list[bool] = []
    original = linux.definir_inicio
    monkeypatch.setattr(linux, "definir_inicio", lambda ligar, comando=None: gravacoes.append(ligar) or original(ligar, comando))
    linux.atualizar_inicio()
    assert not gravacoes and linux.inicio_em_dia()
    monkeypatch.setenv("APPIMAGE", "/home/exemplo/Novo/Skyle.AppImage")
    assert not linux.inicio_em_dia()
    linux.atualizar_inicio()
    assert gravacoes == [True] and linux.inicio_em_dia()


def test_atualizar_inicio_nao_liga_quem_desligou(monkeypatch, tmp_path: Path):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    linux = plataforma.Linux()
    linux.atualizar_inicio()
    assert not linux.inicio_ativo()


def test_icone_dos_avisos_so_e_regravado_quando_muda(tmp_path: Path):
    from skyle.desktop.icone import gravar_png  # pylint: disable=import-outside-toplevel

    destino = gravar_png(tmp_path / "icone-avisos.png", lado=32)
    os.utime(destino, (1_000_000, 1_000_000))
    gravar_png(destino, lado=32)
    assert destino.stat().st_mtime == 1_000_000
    gravar_png(destino, lado=48)
    assert destino.stat().st_mtime != 1_000_000
