# SPDX-License-Identifier: AGPL-3.0-or-later
"""Backup local: pacote, segredos, retenção, agenda, restauração pela API e pela CLI."""

# Fixtures do pytest: mesmo nome do parâmetro, e algumas só preparam o estado.
# pylint: disable=redefined-outer-name,unused-argument

import io
import json
import sqlite3
import threading
import zipfile
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, create_engine, select
from typer.testing import CliRunner

from apoio_imagens import PNG

from skyle import cli
from skyle.backup import retencao
from skyle.backup.pacote import (
    ErroPacote,
    InfoPacote,
    ModoSegredos,
    ParametrosPacote,
    abrir_pacote,
    contagens,
    criar_pacote,
    integridade,
    ler_manifesto,
)
from skyle.backup.servico import (
    CHAVE_ULTIMO,
    CHAVE_ULTIMO_OK,
    instante_agendado,
    motivo_devido,
    precisa_de_alerta,
)
from skyle.db import migrar
from skyle.models import Config, Evento

SENHA = "uma senha longa"  # nosec B105


@pytest.fixture
def dados(api: TestClient, novo_card) -> dict:
    """Workspace, projeto, dois cards, um anexo e um token do GitHub."""
    card = novo_card("Primeiro")
    novo_card("Segundo")
    arquivo = {"arquivo": ("p.png", PNG, "image/png")}
    resposta = api.post(f"/api/cards/{card['id']}/anexos", files=arquivo)
    assert resposta.status_code == 201, resposta.text
    resposta = api.put("/api/integracoes/github", json={"token": "ghp_segredo_de_teste"})
    assert resposta.status_code == 200, resposta.text
    return card


def _config(api: TestClient, modo: str = "excluir", **extra) -> dict:
    corpo = {"modo": modo, "horario": "03:00", "fuso": "UTC"} | extra
    resposta = api.put("/api/backup/config", json=corpo)
    assert resposta.status_code == 200, resposta.text
    return resposta.json()


def _agora(api: TestClient) -> dict:
    resposta = api.post("/api/backup/agora")
    assert resposta.status_code == 200, resposta.text
    return resposta.json()


def _enviar(api: TestClient, bruto: bytes, nome: str = "x.zip"):
    arquivo = {"arquivo": (nome, bruto, "application/zip")}
    return api.post("/api/backup/restaurar/envio", files=arquivo)


def _pasta(api: TestClient) -> Path:
    return api.app.state.backup.destino.pasta


def _valores_config(banco: bytes, tmp_path: Path) -> dict[str, str]:
    arquivo = tmp_path / "lido.db"
    arquivo.write_bytes(banco)
    conexao = sqlite3.connect(arquivo)
    try:
        return dict(conexao.execute("SELECT chave, valor FROM config").fetchall())
    finally:
        conexao.close()


# ---------- Pacote ----------


def test_pacote_tem_manifesto_banco_e_anexos(api: TestClient, dados: dict):
    estado = _agora(api)
    assert estado["ultimo"]["ok"] is True
    assert estado["alerta"] is None
    (pacote,) = estado["pacotes"]
    assert pacote["motivo"] == "manual" and pacote["valido"] and pacote["segredos"] == "excluir"
    conteudo = abrir_pacote(_pasta(api) / pacote["nome"])
    manifesto = conteudo.manifesto
    assert manifesto["formato"] == "skyle-backup" and manifesto["versao_formato"] == 1
    assert manifesto["schema"] and manifesto["versao_skyle"]
    assert manifesto["contagens"] | {"evento": 0} == {
        "workspace": 1, "projeto": 1, "card": 2, "evento": 0, "anexos": 1
    }
    assert manifesto["contagens"]["evento"] > 0
    caminhos = [item["caminho"] for item in manifesto["arquivos"]]
    assert caminhos[0] == "skyle.db" and caminhos[1].startswith("anexos/")
    assert all(len(item["sha256"]) == 64 for item in manifesto["arquivos"])
    assert list(conteudo.anexos.values()) == [PNG]


def test_backup_com_escritas_acontecendo(api: TestClient, projeto: dict, tmp_path: Path):
    parar = threading.Event()

    def escrever():
        numero = 0
        while not parar.is_set():
            numero += 1
            api.post(f"/api/projetos/{projeto['slug']}/cards", json={"titulo": f"Card {numero}"})

    escritor = threading.Thread(target=escrever)
    escritor.start()
    try:
        # A retenção pode remover o pacote anterior ao criar o próximo no mesmo dia.
        # Confira cada snapshot antes disso, ainda com as escritas concorrentes ativas.
        for _ in range(3):
            nome = _agora(api)["ultimo"]["nome"]
            conteudo = abrir_pacote(_pasta(api) / nome)
            copia = tmp_path / nome.replace(".zip", ".db")
            copia.write_bytes(conteudo.banco)
            assert integridade(copia) == "ok"
            assert contagens(copia)["card"] == conteudo.manifesto["contagens"]["card"]
    finally:
        parar.set()
        escritor.join()


# ---------- Segredos ----------


def test_excluir_segredos_mantem_os_da_maquina(api: TestClient, dados: dict, tmp_path: Path):
    _config(api, "excluir")
    nome = _agora(api)["ultimo"]["nome"]
    config = _valores_config(abrir_pacote(_pasta(api) / nome).banco, tmp_path)
    assert "token" not in config and "integracao.github.token" not in config
    assert not any(chave.startswith("backup.") for chave in config)
    token = api.app.state.token
    resposta = api.post("/api/backup/restaurar", json={"nome": nome})
    assert resposta.status_code == 200, resposta.text
    assert resposta.json()["token_trocado"] is False
    assert api.app.state.token == token
    assert api.get("/api/integracoes").json()["github"]["configurado"] is True


def test_incluir_segredos_leva_e_traz_o_token(api: TestClient, dados: dict, tmp_path: Path):
    _config(api, "incluir")
    nome = _agora(api)["ultimo"]["nome"]
    config = _valores_config(abrir_pacote(_pasta(api) / nome).banco, tmp_path)
    assert config["token"] == api.app.state.token
    assert config["integracao.github.token"] == "ghp_segredo_de_teste"
    assert not any(chave.startswith("backup.") for chave in config)
    antigo = api.app.state.token
    novo = api.post("/api/token/rotacionar").json()["token"]
    api.headers["Authorization"] = f"Bearer {novo}"
    resposta = api.post("/api/backup/restaurar", json={"nome": nome})
    assert resposta.status_code == 200, resposta.text
    assert resposta.json()["token_trocado"] is True
    assert api.app.state.token == antigo


def test_criptografado_exige_senha_e_confere(api: TestClient, dados: dict):
    sem_senha = {"modo": "criptografar", "horario": "03:00"}
    assert api.put("/api/backup/config", json=sem_senha).status_code == 422
    estado = _config(api, "criptografar", senha=SENHA)
    assert estado["tem_senha"] is True and SENHA not in json.dumps(estado)
    nome = _agora(api)["ultimo"]["nome"]
    arquivo = _pasta(api) / nome
    with zipfile.ZipFile(arquivo) as pacote:
        assert sorted(pacote.namelist()) == ["manifest.json", "pacote.bin"]
        assert b"skyle.db" not in pacote.read("pacote.bin")[:4096]
    cabecalho = ler_manifesto(arquivo)
    assert cabecalho["segredos"] == "criptografar"
    assert cabecalho["criptografia"]["algoritmo"] == "AES-256-GCM"
    with pytest.raises(ErroPacote, match="informe a senha"):
        abrir_pacote(arquivo)
    errada = api.post("/api/backup/restaurar", json={"nome": nome, "senha": "outra senha qualquer"})
    assert errada.status_code == 422 and "senha errada" in errada.json()["detail"]
    certa = api.post("/api/backup/restaurar", json={"nome": nome, "senha": SENHA})
    assert certa.status_code == 200, certa.text
    # A senha guardada é desta máquina: continua lá depois da restauração.
    assert api.get("/api/backup").json()["tem_senha"] is True


# ---------- Restauração ----------


def test_ida_e_volta_com_contagens_iguais(api: TestClient, dados: dict, novo_card, ambiente):
    nome = _agora(api)["ultimo"]["nome"]
    manifesto = ler_manifesto(_pasta(api) / nome)
    novo_card("Depois do backup")
    resposta = api.post("/api/backup/restaurar", json={"nome": nome})
    assert resposta.status_code == 200, resposta.text
    corpo = resposta.json()
    assert corpo["migrado"] is False and corpo["copia_anterior"].endswith("-antes-de-restaurar.zip")
    atuais = contagens(ambiente.db_path)
    assert atuais["card"] == manifesto["contagens"]["card"] == 2
    assert atuais["projeto"] == manifesto["contagens"]["projeto"]
    assert len(list((ambiente.data_dir / "anexos").iterdir())) == 1
    eventos = api.get("/api/atividade").json()["eventos"]
    assert any(evento["tipo"] == "backup_restaurado" for evento in eventos)
    assert not (ambiente.data_dir / ".restauracao").exists()
    # O app segue funcionando com o banco novo.
    assert api.get("/api/projetos/catalogo-livros").status_code == 200


def test_restaurar_pacote_enviado(api: TestClient, dados: dict):
    nome = _agora(api)["ultimo"]["nome"]
    bruto = (_pasta(api) / nome).read_bytes()
    resposta = _enviar(api, bruto, nome)
    assert resposta.status_code == 200, resposta.text


def test_zip_corrompido_e_recusado(api: TestClient, dados: dict):
    nome = _agora(api)["ultimo"]["nome"]
    bruto = bytearray((_pasta(api) / nome).read_bytes())
    meio = len(bruto) // 2
    bruto[meio : meio + 64] = b"\x00" * 64
    resposta = _enviar(api, bytes(bruto))
    assert resposta.status_code == 422
    lixo = _enviar(api, b"nada")
    assert lixo.status_code == 422 and "corrompido" in lixo.json()["detail"]


def test_sha256_alterado_e_recusado(api: TestClient, dados: dict):
    nome = _agora(api)["ultimo"]["nome"]
    with zipfile.ZipFile(_pasta(api) / nome) as original:
        itens = {item: original.read(item) for item in original.namelist()}
    manifesto = json.loads(itens["manifest.json"])
    manifesto["arquivos"][0]["sha256"] = "0" * 64
    itens["manifest.json"] = json.dumps(manifesto).encode()
    memoria = io.BytesIO()
    with zipfile.ZipFile(memoria, "w") as novo:
        for item, conteudo in itens.items():
            novo.writestr(item, conteudo)
    resposta = _enviar(api, memoria.getvalue())
    assert resposta.status_code == 422 and "sha256" in resposta.json()["detail"]


def _pacote_com_schema(
    tmp_path: Path, revisao_sql: str | None = None, migrar_ate: str | None = None
) -> Path:
    banco = tmp_path / "outro" / "skyle.db"
    banco.parent.mkdir()
    engine = create_engine(f"sqlite:///{banco.as_posix()}")
    migrar(engine, migrar_ate or "head")
    engine.dispose()
    if revisao_sql:
        conexao = sqlite3.connect(banco)
        conexao.execute("UPDATE alembic_version SET version_num = ?", (revisao_sql,))
        conexao.commit()
        conexao.close()
    arquivo, _ = criar_pacote(
        banco,
        tmp_path / "sem-anexos",
        tmp_path / "pacotes",
        ParametrosPacote("9.9.9", "manual", ModoSegredos.EXCLUIR),
    )
    return arquivo


def test_schema_mais_novo_e_recusado(api: TestClient, dados: dict, tmp_path: Path, ambiente):
    arquivo = _pacote_com_schema(tmp_path, revisao_sql="9999_do_futuro")
    resposta = _enviar(api, arquivo.read_bytes(), arquivo.name)
    assert resposta.status_code == 422
    detalhe = resposta.json()["detail"]
    assert "mais novo" in detalhe and "9999_do_futuro" in detalhe
    assert contagens(ambiente.db_path)["card"] == 2


def test_schema_mais_antigo_e_migrado(api: TestClient, dados: dict, tmp_path: Path):
    arquivo = _pacote_com_schema(tmp_path, migrar_ate="0016")
    resposta = _enviar(api, arquivo.read_bytes(), arquivo.name)
    assert resposta.status_code == 200, resposta.text
    assert resposta.json()["migrado"] is True
    assert resposta.json()["schema_do_pacote"].startswith("0016")


# ---------- Download ----------


def test_download_e_nomes_invalidos(api: TestClient, dados: dict):
    nome = _agora(api)["ultimo"]["nome"]
    resposta = api.get(f"/api/backup/pacotes/{nome}")
    assert resposta.status_code == 200 and resposta.content[:2] == b"PK"
    assert api.get("/api/backup/pacotes/..%2Fskyle.db").status_code == 404
    assert api.post("/api/backup/restaurar", json={"nome": "../skyle.db"}).status_code == 404


def test_lista_e_remove_apenas_sqlites_antigos_confirmados(api: TestClient, tmp_path: Path):
    pasta = _pasta(api)
    pasta.mkdir(parents=True, exist_ok=True)
    fase = pasta / "fase-0001.sqlite"
    antes = pasta / "antes-0015-0016.sqlite"
    ignorado = pasta / "outro.sqlite"
    fase.write_bytes(b"fase antiga")
    antes.write_bytes(b"antes de migrar")
    ignorado.write_bytes(b"nao elegivel")
    subpasta = pasta / "subpasta"
    subpasta.mkdir()
    aninhado = subpasta / "fase-aninhada.sqlite"
    aninhado.write_bytes(b"nao e filho direto")
    (pasta / "skyle-20261020T030000Z-diario.zip").write_bytes(b"PK pacote")

    estado = api.get("/api/backup").json()
    backups = estado["backups_antigos"]
    assert {item["nome"] for item in backups} == {fase.name, antes.name}
    assert all(isinstance(item["modificado_ns"], str) for item in backups)
    assert all(item["identidade"] for item in backups)

    resposta = api.post(
        "/api/backup/desenvolvimento/remover",
        json={"confirmar": True, "arquivos": backups},
    )
    assert resposta.status_code == 200, resposta.text
    assert set(resposta.json()["removidos"]) == {fase.name, antes.name}
    assert resposta.json()["bytes_removidos"] == len(b"fase antiga") + len(b"antes de migrar")
    assert not fase.exists() and not antes.exists()
    assert ignorado.exists() and aninhado.exists()
    assert (pasta / "skyle-20261020T030000Z-diario.zip").read_bytes() == b"PK pacote"

    with Session(api.app.state.engine) as sessao:
        evento = sessao.exec(
            select(Evento).where(Evento.tipo == "backup_antigo_removido")
        ).one()
    assert evento.ator == "voce"
    assert "2 backups antigos" in evento.texto and "bytes liberados" in evento.texto
    assert fase.name not in evento.texto and str(pasta) not in evento.texto


@pytest.mark.parametrize("corpo", [{"arquivos": []}, {"confirmar": False, "arquivos": []}])
def test_remocao_exige_confirmacao_explicita_e_token(
    api: TestClient, cliente: TestClient, corpo: dict
):
    pasta = _pasta(api)
    pasta.mkdir(parents=True, exist_ok=True)
    arquivo = pasta / "fase-0002.sqlite"
    arquivo.write_bytes(b"preservado")
    snapshot = api.get("/api/backup").json()["backups_antigos"]

    sem_token = cliente.post(
        "/api/backup/desenvolvimento/remover",
        json={"confirmar": True, "arquivos": snapshot},
        headers={"Authorization": "Bearer invalido"},
    )
    sem_confirmacao = api.post("/api/backup/desenvolvimento/remover", json=corpo)

    assert sem_token.status_code == 401
    assert sem_confirmacao.status_code == 422
    assert arquivo.read_bytes() == b"preservado"


def test_remocao_recusa_caminho_arbitrario(api: TestClient):
    pasta = _pasta(api)
    pasta.mkdir(parents=True, exist_ok=True)
    arquivo = pasta / "fase-0003.sqlite"
    arquivo.write_bytes(b"nao apagar")
    snapshot = api.get("/api/backup").json()["backups_antigos"]
    snapshot[0]["nome"] = "..\\skyle.db"

    resposta = api.post(
        "/api/backup/desenvolvimento/remover",
        json={"confirmar": True, "arquivos": snapshot},
    )

    assert resposta.status_code == 422
    assert arquivo.read_bytes() == b"nao apagar"
    assert api.app.state.backup.banco.exists()


@pytest.mark.parametrize("mudanca", ["arquivo", "novo"])
def test_remocao_recusa_snapshot_alterado_ou_com_arquivo_novo(
    api: TestClient, mudanca: str
):
    pasta = _pasta(api)
    pasta.mkdir(parents=True, exist_ok=True)
    arquivo = pasta / "fase-0004.sqlite"
    arquivo.write_bytes(b"snapshot")
    snapshot = api.get("/api/backup").json()["backups_antigos"]
    novo = pasta / "antes-0017-0018.sqlite"
    if mudanca == "arquivo":
        arquivo.write_bytes(b"snapshot alterado")
    else:
        novo.write_bytes(b"criado depois da leitura")

    resposta = api.post(
        "/api/backup/desenvolvimento/remover",
        json={"confirmar": True, "arquivos": snapshot},
    )

    assert resposta.status_code == 409
    assert arquivo.exists() and (novo.exists() if mudanca == "novo" else True)


def test_remocao_recusa_link_simbolico_substituido_e_nao_segue_alvo(
    api: TestClient, tmp_path: Path
):
    pasta = _pasta(api)
    pasta.mkdir(parents=True, exist_ok=True)
    arquivo = pasta / "fase-0005.sqlite"
    alvo = tmp_path / "alvo.sqlite"
    arquivo.write_bytes(b"original")
    alvo.write_bytes(b"alvo externo")
    snapshot = api.get("/api/backup").json()["backups_antigos"]
    arquivo.unlink()
    try:
        arquivo.symlink_to(alvo)
    except OSError as erro:
        pytest.skip(f"criar link simbólico não está disponível: {erro}")

    resposta = api.post(
        "/api/backup/desenvolvimento/remover",
        json={"confirmar": True, "arquivos": snapshot},
    )

    assert resposta.status_code == 409
    assert arquivo.is_symlink() and alvo.read_bytes() == b"alvo externo"


def test_remocao_recusa_pasta_de_backups_marcada_como_juncao(api: TestClient, monkeypatch):
    if not hasattr(Path, "is_junction"):
        pytest.skip("Path.is_junction requer Python 3.12")
    pasta = _pasta(api)
    pasta.mkdir(parents=True, exist_ok=True)
    arquivo = pasta / "fase-0007.sqlite"
    arquivo.write_bytes(b"preservado")
    snapshot = api.get("/api/backup").json()["backups_antigos"]
    monkeypatch.setattr(Path, "is_junction", lambda caminho: caminho == pasta)

    resposta = api.post(
        "/api/backup/desenvolvimento/remover",
        json={"confirmar": True, "arquivos": snapshot},
    )

    assert resposta.status_code == 409
    assert arquivo.read_bytes() == b"preservado"


def test_remocao_parcial_retorna_falha_e_registra_so_o_que_removeu(
    api: TestClient, monkeypatch
):
    pasta = _pasta(api)
    pasta.mkdir(parents=True, exist_ok=True)
    sucesso = pasta / "fase-0008.sqlite"
    falha = pasta / "antes-falha.sqlite"
    sucesso.write_bytes(b"remover")
    falha.write_bytes(b"manter")
    snapshot = api.get("/api/backup").json()["backups_antigos"]
    unlink_original = Path.unlink

    def unlink_com_falha(caminho: Path, *args, **kwargs):
        if caminho.name == falha.name:
            raise OSError("bloqueado")
        return unlink_original(caminho, *args, **kwargs)

    monkeypatch.setattr(Path, "unlink", unlink_com_falha)

    resposta = api.post(
        "/api/backup/desenvolvimento/remover",
        json={"confirmar": True, "arquivos": snapshot},
    )

    assert resposta.status_code == 200, resposta.text
    resultado = resposta.json()
    assert resultado["removidos"] == [sucesso.name]
    assert resultado["falhas"] == [
        {"nome": falha.name, "erro": "não foi possível remover este arquivo"}
    ]
    assert not sucesso.exists() and falha.read_bytes() == b"manter"
    with Session(api.app.state.engine) as sessao:
        evento = sessao.exec(
            select(Evento).where(Evento.tipo == "backup_antigo_removido")
        ).one()
    assert sucesso.name not in evento.texto and falha.name not in evento.texto


def test_remocao_usa_trava_compartilhada_com_backup_e_restauracao(api: TestClient):
    pasta = _pasta(api)
    pasta.mkdir(parents=True, exist_ok=True)
    arquivo = pasta / "fase-0006.sqlite"
    arquivo.write_bytes(b"preservado")
    snapshot = api.get("/api/backup").json()["backups_antigos"]
    api.app.state.backup.trava.acquire()
    try:
        resposta = api.post(
            "/api/backup/desenvolvimento/remover",
            json={"confirmar": True, "arquivos": snapshot},
        )
    finally:
        api.app.state.backup.trava.release()

    assert resposta.status_code == 409
    assert arquivo.read_bytes() == b"preservado"


# ---------- Retenção ----------


def _info(quando: datetime) -> InfoPacote:
    nome = f"skyle-{quando:%Y%m%dT%H%M%SZ}-diario.zip"
    return InfoPacote(nome=nome, criado_em=quando, motivo="diario", tamanho=1)


def test_retencao_7_diarios_4_semanais_6_mensais():
    inicio = datetime(2026, 1, 1, 3, 0, tzinfo=UTC)
    pacotes = [_info(inicio + timedelta(days=dia)) for dia in range(300)]
    ficam = retencao.manter(pacotes, UTC)
    datas = sorted(datetime.strptime(nome[6:22], "%Y%m%dT%H%M%SZ") for nome in ficam)
    ultimo = pacotes[-1].criado_em.replace(tzinfo=None)
    diarios = [d for d in datas if (ultimo - d).days < 7]
    assert len(diarios) == 7
    # Semanas e meses: um pacote (o mais novo) por período.
    semanas = {d.isocalendar()[:2] for d in datas}
    meses = {(d.year, d.month) for d in datas}
    assert len(meses) == 6
    assert len(ficam) <= 7 + 4 + 6
    assert len(semanas) >= 4
    apagar = retencao.apagar(pacotes, UTC)
    assert len(apagar) == len(pacotes) - len(ficam)
    assert pacotes[-1].nome not in apagar


def test_retencao_nunca_apaga_o_unico_e_varios_no_mesmo_dia():
    unico = [_info(datetime(2020, 1, 1, tzinfo=UTC))]
    assert retencao.apagar(unico, UTC) == []
    mesmo_dia = [_info(datetime(2026, 5, 10, hora, tzinfo=UTC)) for hora in (1, 9, 18)]
    assert retencao.manter(mesmo_dia, UTC) == {mesmo_dia[-1].nome}


def test_retencao_usa_o_fuso():
    # 01:00 UTC de 11/05 ainda é 10/05 em UTC-3: os dois caem no mesmo dia local.
    a = _info(datetime(2026, 5, 10, 20, tzinfo=UTC))
    b = _info(datetime(2026, 5, 11, 1, tzinfo=UTC))
    menos_tres = timezone(timedelta(hours=-3))
    assert retencao.manter([a, b], menos_tres, retencao.Politica(1, 0, 0)) == {b.nome}
    assert retencao.manter([a, b], UTC, retencao.Politica(2, 0, 0)) == {a.nome, b.nome}


def test_retencao_apaga_arquivos_na_pasta(api: TestClient, dados: dict):
    pasta = _pasta(api)
    pasta.mkdir(parents=True, exist_ok=True)
    nome = _agora(api)["ultimo"]["nome"]
    modelo = (pasta / nome).read_bytes()
    for dia in range(1, 40):
        quando = datetime.now(UTC) - timedelta(days=dia)
        (pasta / f"skyle-{quando:%Y%m%dT%H%M%SZ}-diario.zip").write_bytes(modelo)
    (pasta / "skyle-20000101T000000Z-diario.zip").write_bytes(b"ilegivel")
    estado = _agora(api)
    nomes = [pacote["nome"] for pacote in estado["pacotes"]]
    assert "skyle-20000101T000000Z-diario.zip" in nomes  # ilegível: fica, sem apagar
    assert len([p for p in estado["pacotes"] if p["valido"]]) <= 7 + 4 + 6


# ---------- Agenda e aviso ----------


def test_agenda_diaria_e_na_inicializacao(api: TestClient):
    engine = api.app.state.engine
    agora = datetime(2026, 10, 20, 12, 0, tzinfo=UTC)
    with Session(engine) as sessao:
        assert motivo_devido(sessao, agora, inicializacao=True) == "inicializacao"
        antes = (agora - timedelta(hours=2)).isoformat()
        registro = json.dumps({"em": antes, "ok": True, "motivo": "manual"})
        sessao.add(Config(chave=CHAVE_ULTIMO, valor=registro))
        sessao.add(Config(chave=CHAVE_ULTIMO_OK, valor=registro))
        sessao.commit()
        assert motivo_devido(sessao, agora, inicializacao=True) is None
        assert motivo_devido(sessao, agora + timedelta(hours=16), inicializacao=False) == "diario"
        assert precisa_de_alerta(sessao, agora) is None
        depois = agora + timedelta(hours=49)
        assert precisa_de_alerta(sessao, depois) == "o último backup tem mais de 48 h"
    assert instante_agendado(agora, "03:00", UTC) == datetime(2026, 10, 20, 3, 0, tzinfo=UTC)
    assert instante_agendado(agora, "13:30", UTC) == datetime(2026, 10, 19, 13, 30, tzinfo=UTC)


def test_falha_aparece_no_aviso(api: TestClient, dados: dict, ambiente):
    api.app.state.backup.data_dir = ambiente.data_dir / "nao-existe"
    resposta = api.post("/api/backup/agora")
    assert resposta.status_code == 409 and "backup falhou" in resposta.json()["detail"]
    estado = api.get("/api/backup").json()
    assert estado["ultimo"]["ok"] is False and estado["alerta"] == "o último backup falhou"


def test_destino_padrao_avisa_mesmo_lugar(api: TestClient):
    estado = api.get("/api/backup").json()
    assert estado["mesmo_lugar_dos_dados"] is True and estado["destino"].endswith("/backups")
    assert estado["alerta"] == "nenhum backup feito ainda"


# ---------- CLI ----------


def test_cli_backup_e_restaurar(api: TestClient, dados: dict, ambiente, monkeypatch):
    monkeypatch.setenv("SKYLE_DATA_DIR", str(ambiente.data_dir))
    monkeypatch.delenv("SKYLE_BACKUP_DIR", raising=False)
    executar = CliRunner().invoke
    resultado = executar(cli.app, ["backup"])
    assert resultado.exit_code == 0, resultado.output
    assert "segredos: excluir" in resultado.output
    nome = Path(resultado.output.split()[1]).name
    # Com o servidor no ar, recusa; o teste aponta para uma porta sem ninguém.
    monkeypatch.setattr("skyle.backup.cli._no_ar", lambda _servidor: True)
    recusado = executar(cli.app, ["restaurar", str(ambiente.data_dir / "backups" / nome)])
    assert recusado.exit_code == 1 and "está no ar" in recusado.output
    monkeypatch.setattr("skyle.backup.cli._no_ar", lambda _servidor: False)
    api.app.state.engine.dispose()
    resultado = executar(cli.app, ["restaurar", str(ambiente.data_dir / "backups" / nome)])
    assert resultado.exit_code == 0, resultado.output
    assert "ok restaurado" in resultado.output and "estado anterior salvo" in resultado.output
