# SPDX-License-Identifier: AGPL-3.0-or-later
"""Pastas no backup (#124): o pacote leva as pastas como sugestão; a importação e a
restauração no desktop devolvem só as que existem neste computador, sem gravar nada."""

# pylint: disable=redefined-outer-name

import json
import zipfile
from pathlib import Path

from fastapi.testclient import TestClient

from skyle import config_desktop
from skyle.backup.pacote import MANIFESTO, ModoSegredos, ParametrosPacote, criar_pacote
from skyle.config_desktop import PastasDesktop, pastas_para_confirmar, pastas_sugeridas

TOKEN_ANTIGO = "token-antigo-do-docker-com-43-caracteres-xx"  # nosec B105


def _manifesto(pacote: Path) -> dict:
    with zipfile.ZipFile(pacote) as arquivo:
        return json.loads(arquivo.read(MANIFESTO))


def test_backup_do_docker_leva_a_pasta_raiz_e_a_dos_backups(api: TestClient):
    ambiente = api.app.state.ambiente
    object.__setattr__(ambiente, "raiz_host", "C:/Projetos")
    object.__setattr__(ambiente, "backup_host", "")
    assert pastas_sugeridas(ambiente) == {"raiz_projetos": "C:/Projetos"}

    resposta = api.post("/api/backup/agora")
    assert resposta.status_code in (200, 201), resposta.text
    pacote = api.app.state.backup.destino.pasta / resposta.json()["ultimo"]["nome"]
    assert _manifesto(pacote)["pastas_sugeridas"] == {"raiz_projetos": "C:/Projetos"}


def test_backup_do_desktop_leva_as_pastas_configuradas(desktop: TestClient, tmp_path: Path):
    raiz = tmp_path / "Projetos"
    raiz.mkdir()
    ambiente = desktop.app.state.ambiente
    config_desktop.gravar_pastas(ambiente.data_dir, PastasDesktop(raiz_projetos=str(raiz)))
    assert pastas_sugeridas(ambiente) == {"raiz_projetos": str(raiz)}


def test_pacote_sem_pastas_e_o_de_antes(api: TestClient, tmp_path: Path):
    ambiente = api.app.state.ambiente
    pacote, manifesto = criar_pacote(
        ambiente.db_path,
        ambiente.data_dir / "anexos",
        tmp_path / "pacotes",
        ParametrosPacote("1.4.0", "manual", ModoSegredos.EXCLUIR),
    )
    assert "pastas_sugeridas" not in manifesto
    assert "pastas_sugeridas" not in _manifesto(pacote)


def test_so_sugere_o_que_existe_e_muda_algo(tmp_path: Path):
    existe = tmp_path / "Projetos"
    existe.mkdir()
    backups = tmp_path / "Backups"
    backups.mkdir()
    config_desktop.gravar_pastas(tmp_path, PastasDesktop(pasta_backup=str(backups)))
    manifesto = {
        "pastas_sugeridas": {
            "raiz_projetos": str(existe),
            "fonte_claude": str(tmp_path / "nao-existe"),
            "fonte_codex": "relativa",
            "pasta_backup": str(backups),  # já é a configurada
            "outra": str(existe),  # campo desconhecido
        }
    }
    assert pastas_para_confirmar(manifesto, tmp_path) == {"raiz_projetos": str(existe)}
    assert not pastas_para_confirmar({}, tmp_path)
    assert not pastas_para_confirmar({"pastas_sugeridas": "x"}, tmp_path)


def test_importacao_devolve_as_pastas_sem_gravar(
    api: TestClient, novo_card, desktop: TestClient, tmp_path: Path
):
    raiz = tmp_path / "Projetos"
    raiz.mkdir()
    novo_card("Um card")
    ambiente = api.app.state.ambiente
    pacote, _ = criar_pacote(
        ambiente.db_path,
        ambiente.data_dir / "anexos",
        tmp_path / "pacotes",
        ParametrosPacote(
            "1.4.0",
            "manual",
            ModoSegredos.EXCLUIR,
            pastas={"raiz_projetos": str(raiz), "pasta_backup": str(tmp_path / "sumiu")},
        ),
    )
    resposta = desktop.post(
        "/api/desktop/importar",
        files={"arquivo": (pacote.name, pacote.read_bytes(), "application/zip")},
        data={"token_antigo": TOKEN_ANTIGO},
    )
    assert resposta.status_code == 200, resposta.text
    assert resposta.json()["pastas_sugeridas"] == {"raiz_projetos": str(raiz)}
    # Nada foi gravado: a interface pergunta antes.
    dados = desktop.app.state.ambiente.data_dir
    assert config_desktop.ler_pastas(dados).raiz_projetos == ""


def test_mesma_pasta_escrita_de_outro_jeito_nao_e_sugerida(tmp_path: Path):
    pasta = tmp_path / "Backups"
    pasta.mkdir()
    config_desktop.gravar_pastas(tmp_path, PastasDesktop(pasta_backup=str(pasta)))
    outra_grafia = str(pasta).replace("\\", "/") + "/"
    manifesto = {"pastas_sugeridas": {"pasta_backup": outra_grafia}}
    assert not pastas_para_confirmar(manifesto, tmp_path)
