# SPDX-License-Identifier: AGPL-3.0-or-later
"""Conexão com o SQLite e migrações do Alembic."""

from __future__ import annotations

import json
import logging
import shutil
import sqlite3
import time
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

from alembic import command
from alembic.config import Config as AlembicConfig
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import Connection, Engine, event
from sqlalchemy.exc import OperationalError
from sqlmodel import create_engine

from skyle import __version__
from skyle.config import Ambiente

PASTA_MIGRACOES = Path(__file__).parent / "migrations"


def criar_engine(ambiente: Ambiente) -> Engine:
    """Cria a pasta de dados, se preciso, e o engine do SQLite."""
    ambiente.data_dir.mkdir(parents=True, exist_ok=True)
    # timeout: espera até 15 s por um lock de escrita (a coleta de tokens grava em lotes).
    engine = create_engine(
        ambiente.db_url, connect_args={"check_same_thread": False, "timeout": 15}
    )

    # No desktop, o banco fica num disco local: o modo WAL deixa as leituras (a tela de
    # estatísticas) seguirem enquanto a coleta de uso grava, e não cria e apaga um arquivo
    # de journal a cada gravação, o que no Windows passa pelo antivírus toda vez (#143).
    # No Docker o banco costuma estar numa pasta do host montada no container, onde o
    # arquivo de memória compartilhada do WAL não é confiável: lá fica o modo padrão.
    wal = ambiente.desktop

    @event.listens_for(engine, "connect")
    def _ativar_chaves_estrangeiras(conexao, _registro):
        cursor = conexao.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        if wal:
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.execute("PRAGMA synchronous=NORMAL")
        cursor.close()

    return engine


def copiar_banco(conexao: Connection, rotulo: str) -> Path | None:
    """Cópia do banco em `backups/`, ao lado dele, antes de uma migração que apaga dados.

    Usa a API de backup do SQLite, consistente com o banco aberto. Banco em memória
    não tem cópia: devolve None.
    """
    arquivo = conexao.engine.url.database
    if not arquivo or arquivo == ":memory:":
        return None
    pasta = Path(arquivo).parent / "backups"
    pasta.mkdir(parents=True, exist_ok=True)
    destino = pasta / f"{rotulo}-{datetime.now(UTC):%Y%m%dT%H%M%SZ}.sqlite"
    copia = sqlite3.connect(destino)
    try:
        conexao.connection.driver_connection.backup(copia)
    finally:
        copia.close()
    return destino


ARQUIVO_FALHA = "migracao-falhou.json"


class MigracaoFalhou(RuntimeError):
    """A migração falhou e o banco voltou à cópia de antes; o Skyle não deve abrir."""

    def __init__(self, de: str | None, para: str | None, erro: str, copia: Path | None,
                 pacote: Path | None) -> None:
        super().__init__(f"migração {de or 'base'} → {para} falhou: {erro}")
        self.de = de
        self.para = para
        self.erro = erro
        self.copia = copia
        self.pacote = pacote

    def como_dict(self) -> dict:
        """Para o arquivo `migracao-falhou.json` e a mensagem do aplicativo."""
        return {
            "versao": __version__,
            "de": self.de,
            "para": self.para,
            "erro": self.erro,
            "copia": str(self.copia) if self.copia else None,
            "pacote": str(self.pacote) if self.pacote else None,
            "em": datetime.now(UTC).isoformat(timespec="seconds"),
        }


def migracao_pendente(engine: Engine) -> tuple[str | None, str | None] | None:
    """(revisão atual, revisão alvo) se um banco com dados tem migração pendente."""
    config = AlembicConfig()
    config.set_main_option("script_location", str(PASTA_MIGRACOES))
    alvo = ScriptDirectory.from_config(config).get_current_head()
    with engine.connect() as conexao:
        atual = MigrationContext.configure(conexao).get_current_revision()
        tem_tabelas = conexao.exec_driver_sql(
            "SELECT 1 FROM sqlite_master WHERE type='table' "
            "AND name NOT LIKE 'sqlite_%' LIMIT 1"
        ).first()
    if atual == alvo or not tem_tabelas:
        return None
    return atual, alvo


ARQUIVO_EM_ANDAMENTO = "migracao-em-andamento.json"


def _voltar_copia(engine: Engine, copia: Path | None) -> None:
    """Põe a cópia de antes da migração no lugar do banco (o original fica intacto ou igual).

    O `-wal` e o `-shm` do banco migrado pela metade saem antes: o SQLite os aplicaria
    por cima da cópia.
    """
    arquivo = engine.url.database
    engine.dispose()
    if copia is None or not arquivo or arquivo == ":memory:":
        return
    for sufixo in ("-wal", "-shm"):
        Path(arquivo + sufixo).unlink(missing_ok=True)
    shutil.copyfile(copia, arquivo)


def _marcador(engine: Engine) -> Path | None:
    arquivo = engine.url.database
    if not arquivo or arquivo == ":memory:":
        return None
    return Path(arquivo).parent / ARQUIVO_EM_ANDAMENTO


def retomar_migracao_interrompida(engine: Engine) -> Path | None:
    """Se o processo morreu no meio de uma migração, volta o banco à cópia de antes dela.

    No SQLite, o DDL das migrações não fica numa transação só: um processo morto no meio
    deixava tabelas novas sem a revisão nova, e a migração seguinte falhava para sempre
    (#169). O marcador gravado antes de migrar aponta a cópia; achá-lo na partida quer
    dizer que a migração não terminou. Devolve a cópia usada, ou None.
    """
    marcador = _marcador(engine)
    if marcador is None or not marcador.is_file():
        return None
    try:
        copia = Path(json.loads(marcador.read_text(encoding="utf-8"))["copia"])
    except (OSError, ValueError, KeyError, TypeError):
        marcador.unlink(missing_ok=True)
        return None
    if not copia.is_file():
        marcador.unlink(missing_ok=True)
        return None
    _voltar_copia(engine, copia)
    marcador.unlink(missing_ok=True)
    return copia


def esperar_banco(engine: Engine, tentativas: int = 20, intervalo: float = 0.25) -> None:
    """Espera o banco abrir depois de um processo morto no meio de uma gravação.

    No Windows, logo depois de o processo anterior morrer, abrir um banco em WAL pode
    falhar com "disk I/O error" por alguns instantes, enquanto o sistema solta o
    `-shm`; a partida do Skyle espera em vez de desistir (fase 27).
    """
    for tentativa in range(tentativas):
        try:
            with engine.connect() as conexao:
                conexao.exec_driver_sql("SELECT 1").close()
            return
        except OperationalError as erro:
            if "disk i/o" not in str(erro).lower() or tentativa == tentativas - 1:
                raise
            engine.dispose()
            time.sleep(intervalo)


def migrar(  # pylint: disable=too-many-locals
    engine: Engine,
    revisao: str = "head",
    antes: Callable[[str | None, str | None], Path | None] | None = None,
) -> None:
    """Aplica as migrações pendentes até `revisao`.

    Antes de migrar um banco com dados, guarda uma cópia do SQLite em `backups/` e, se
    `antes` for dado, chama-o para fazer um backup completo (pacote). Se a migração falhar,
    o banco volta à cópia e `MigracaoFalhou` é levantada: o servidor não abre num estado
    parcial.

    As chaves estrangeiras ficam desligadas durante a migração: no SQLite, o
    modo batch do Alembic recria tabelas com DROP TABLE, e com elas ligadas o
    ON DELETE CASCADE apagaria os registros filhos.
    """
    config = AlembicConfig()
    config.set_main_option("script_location", str(PASTA_MIGRACOES))
    script = ScriptDirectory.from_config(config)
    copia: Path | None = None
    pacote: Path | None = None
    atual = alvo = None
    retomada = retomar_migracao_interrompida(engine)
    if retomada is not None:
        logging.getLogger("skyle").warning(
            "A última migração foi interrompida; o banco voltou à cópia de antes (%s) "
            "e a migração vai rodar de novo", retomada,
        )
    esperar_banco(engine)
    try:
        with engine.connect() as conexao:
            conexao.exec_driver_sql("PRAGMA foreign_keys=OFF")
            conexao.commit()
            try:
                atual = MigrationContext.configure(conexao).get_current_revision()
                alvo = (
                    script.get_current_head() if revisao == "head" else script.get_revision(revisao)
                )
                alvo = alvo.revision if hasattr(alvo, "revision") else alvo
                tem_tabelas = conexao.exec_driver_sql(
                    "SELECT 1 FROM sqlite_master WHERE type='table' "
                    "AND name NOT LIKE 'sqlite_%' LIMIT 1"
                ).first()
                conexao.commit()
                if atual != alvo and tem_tabelas:
                    rotulo_atual = atual or "sem-revisao"
                    rotulo_alvo = alvo or "base"
                    copia = copiar_banco(conexao, f"antes-{rotulo_atual}-{rotulo_alvo}")
                    marcador = _marcador(engine)
                    if copia is not None and marcador is not None:
                        marcador.write_text(
                            json.dumps({"copia": str(copia), "de": atual, "para": alvo}),
                            encoding="utf-8",
                        )
                    if antes is not None:
                        pacote = antes(atual, alvo)
                with conexao.begin():
                    config.attributes["connection"] = conexao
                    command.upgrade(config, revisao)
                if (marcador_final := _marcador(engine)) is not None:
                    marcador_final.unlink(missing_ok=True)
            finally:
                conexao.exec_driver_sql("PRAGMA foreign_keys=ON")
                conexao.commit()
    except Exception as erro:  # pylint: disable=broad-exception-caught
        if copia is None:
            raise
        resumo = (str(erro).splitlines() or [type(erro).__name__])[0][:300]
        _voltar_copia(engine, copia)
        if (marcador_erro := _marcador(engine)) is not None:
            marcador_erro.unlink(missing_ok=True)
        raise MigracaoFalhou(atual, alvo, resumo, copia, pacote) from erro


def registrar_falha(data_dir: Path, falha: MigracaoFalhou | None) -> None:
    """Grava (ou apaga, com None) o aviso de migração com falha na pasta de dados."""
    arquivo = data_dir / ARQUIVO_FALHA
    if falha is None:
        arquivo.unlink(missing_ok=True)
        return
    texto = json.dumps(falha.como_dict(), ensure_ascii=False, indent=2)
    arquivo.write_text(texto, encoding="utf-8")


def ler_falha(data_dir: Path) -> dict | None:
    """O aviso gravado pela última migração com falha, se houver."""
    try:
        dados = json.loads((data_dir / ARQUIVO_FALHA).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return dados if isinstance(dados, dict) else None
