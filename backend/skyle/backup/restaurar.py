# SPDX-License-Identifier: AGPL-3.0-or-later
"""Restauração de um pacote: preparar numa pasta ao lado e trocar de uma vez.

1. `preparar` grava o banco e os anexos do pacote numa pasta de trabalho dentro da pasta de
   dados (mesmo disco, para a troca ser um `os.replace`), confere o integrity_check, recusa
   schema mais novo, roda as migrações de um schema mais antigo e acerta os segredos.
2. Quem chama faz um backup do estado atual e para tudo que usa o banco.
3. `trocar` põe os anexos e o banco no lugar. Se a troca do banco falhar, os anexos voltam.
"""

from __future__ import annotations

import os
import shutil
import sqlite3
import uuid
from dataclasses import dataclass
from pathlib import Path

from alembic.config import Config as AlembicConfig
from alembic.script import ScriptDirectory
from sqlmodel import create_engine

from skyle.backup.pacote import (
    BANCO,
    CHAVE_TOKEN,
    PREFIXO_LOCAL,
    SEGREDOS_GIT,
    Conteudo,
    ErroPacote,
    ModoSegredos,
    integridade,
    revisao_do_schema,
)
from skyle.db import PASTA_MIGRACOES, migrar

PASTA_TRABALHO = ".restauracao"


@dataclass(frozen=True)
class Preparado:
    """Banco e anexos prontos para entrar no lugar dos atuais."""

    pasta: Path
    banco: Path
    anexos: Path
    manifesto: dict
    schema_do_pacote: str
    migrado: bool


def revisoes_conhecidas() -> tuple[set[str], str]:
    """Revisões do Alembic que este Skyle conhece e a mais nova."""
    config = AlembicConfig()
    config.set_main_option("script_location", str(PASTA_MIGRACOES))
    script = ScriptDirectory.from_config(config)
    return {revisao.revision for revisao in script.walk_revisions()}, script.get_current_head()


def ler_config_local(banco: Path) -> dict[str, str]:
    """Chaves que ficam desta máquina numa restauração: segredos e `backup.*`."""
    if not banco.is_file():
        return {}
    conexao = sqlite3.connect(f"file:{banco.as_posix()}?mode=ro", uri=True)
    try:
        linhas = conexao.execute(
            "SELECT chave, valor FROM config WHERE chave LIKE ? OR chave IN (?, ?, ?)",
            (PREFIXO_LOCAL + "%", CHAVE_TOKEN, *SEGREDOS_GIT),
        ).fetchall()
    except sqlite3.DatabaseError:
        return {}
    finally:
        conexao.close()
    return dict(linhas)


def preparar(data_dir: Path, conteudo: Conteudo, locais: dict[str, str]) -> Preparado:
    """Deixa o pacote pronto numa pasta de trabalho; nada do estado atual muda."""
    pasta = data_dir / PASTA_TRABALHO / uuid.uuid4().hex
    pasta.mkdir(parents=True)
    try:
        return _preparar(pasta, conteudo, locais)
    except Exception:
        shutil.rmtree(pasta, ignore_errors=True)
        raise


def _preparar(pasta: Path, conteudo: Conteudo, locais: dict[str, str]) -> Preparado:
    banco = pasta / BANCO
    banco.write_bytes(conteudo.banco)
    resultado = integridade(banco)
    if resultado != "ok":
        raise ErroPacote(f"o banco do pacote não passou no integrity_check: {resultado}")
    schema = revisao_do_schema(banco)
    if schema is None:
        raise ErroPacote("o banco do pacote não tem a versão do schema")
    conhecidas, mais_nova = revisoes_conhecidas()
    if schema not in conhecidas:
        raise ErroPacote(
            f"o pacote é de um Skyle mais novo (schema {schema}, este conhece até {mais_nova}); "
            "atualize o Skyle antes de restaurar"
        )
    migrado = schema != mais_nova
    if migrado:
        engine = create_engine(f"sqlite:///{banco.as_posix()}")
        try:
            migrar(engine)
        finally:
            engine.dispose()
        resultado = integridade(banco)
        if resultado != "ok":
            raise ErroPacote(f"o banco migrado não passou no integrity_check: {resultado}")
    _acertar_config(banco, conteudo.manifesto, locais)
    anexos = pasta / "anexos"
    anexos.mkdir()
    for caminho, dados in conteudo.anexos.items():
        (anexos / caminho.split("/", 1)[1]).write_bytes(dados)
    return Preparado(
        pasta=pasta,
        banco=banco,
        anexos=anexos,
        manifesto=conteudo.manifesto,
        schema_do_pacote=schema,
        migrado=migrado,
    )


def _acertar_config(banco: Path, manifesto: dict, locais: dict[str, str]) -> None:
    """`backup.*` fica sempre o desta máquina; os segredos, quando o pacote não os trouxe."""
    sem_segredos = manifesto.get("segredos") == ModoSegredos.EXCLUIR.value
    manter = {
        chave: valor
        for chave, valor in locais.items()
        if chave.startswith(PREFIXO_LOCAL) or sem_segredos
    }
    conexao = sqlite3.connect(banco)
    try:
        conexao.execute("DELETE FROM config WHERE chave LIKE ?", (PREFIXO_LOCAL + "%",))
        if sem_segredos:
            conexao.execute(
                "DELETE FROM config WHERE chave IN (?, ?, ?)", (CHAVE_TOKEN, *SEGREDOS_GIT)
            )
        conexao.executemany("INSERT INTO config (chave, valor) VALUES (?, ?)", list(manter.items()))
        conexao.commit()
    finally:
        conexao.close()


def _apagar_wal(banco: Path) -> None:
    """Tira o `-wal` e o `-shm` do banco antigo, que o SQLite aplicaria ao banco novo.

    Com todas as conexões fechadas eles já não existem; se um ainda estiver em uso, a
    exclusão falha e a restauração para antes de trocar o banco.
    """
    for sufixo in ("-wal", "-shm"):
        auxiliar = banco.with_name(banco.name + sufixo)
        if auxiliar.exists():
            auxiliar.unlink()


def trocar(data_dir: Path, preparado: Preparado) -> None:
    """Põe os anexos e o banco no lugar. Quem chama já fechou todas as conexões."""
    _apagar_wal(data_dir / BANCO)
    anexos_atuais = data_dir / "anexos"
    anexos_antigos = preparado.pasta / "anexos-anteriores"
    tinha_anexos = anexos_atuais.exists()
    if tinha_anexos:
        os.replace(anexos_atuais, anexos_antigos)
    try:
        os.replace(preparado.anexos, anexos_atuais)
        os.replace(preparado.banco, data_dir / BANCO)
    except OSError:
        if anexos_atuais.exists() and tinha_anexos:
            os.replace(anexos_atuais, preparado.anexos)
        if tinha_anexos:
            os.replace(anexos_antigos, anexos_atuais)
        raise
    descartar(preparado)


def descartar(preparado: Preparado) -> None:
    """Apaga a pasta de trabalho."""
    shutil.rmtree(preparado.pasta, ignore_errors=True)
    try:
        preparado.pasta.parent.rmdir()
    except OSError:
        pass
