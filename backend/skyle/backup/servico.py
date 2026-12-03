# SPDX-License-Identifier: AGPL-3.0-or-later
"""Backup do Skyle: configuração, execução, situação e agenda.

A configuração fica na tabela `config`, em chaves `backup.*`. Elas são desta máquina:
nunca entram no pacote e sobrevivem a uma restauração.
"""

from __future__ import annotations

import logging
import shutil
import sqlite3
import threading
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta, timezone, tzinfo
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict
from sqlalchemy import Engine
from sqlmodel import Session

from skyle import __version__
from skyle.backup import retencao
from skyle.backup.destino import Destino, listar
from skyle.backup.pacote import (
    ErroPacote,
    InfoPacote,
    ModoSegredos,
    ParametrosPacote,
    criar_pacote,
    ler_manifesto,
)
from skyle.models import Config

logger = logging.getLogger("skyle")

CHAVE_MODO = "backup.modo"
CHAVE_HORARIO = "backup.horario"
CHAVE_FUSO = "backup.fuso"
CHAVE_DESLOCAMENTO = "backup.deslocamento"
CHAVE_SENHA = "backup.senha"  # nome da chave, não o segredo
CHAVE_ULTIMO = "backup.ultimo"
CHAVE_ULTIMO_OK = "backup.ultimo_ok"

HORARIO_PADRAO = "03:00"
ALERTA_DEPOIS = timedelta(hours=48)
NA_INICIALIZACAO_DEPOIS = timedelta(hours=24)


class BackupOcupado(Exception):
    """Já há um backup ou uma restauração em andamento."""


@dataclass(frozen=True)
class ConfigBackup:
    """Preferências do backup (a senha nunca sai daqui)."""

    modo: ModoSegredos
    horario: str
    fuso: str
    deslocamento: int
    tem_senha: bool


class Registro(BaseModel):
    """Resultado de uma tentativa de backup."""

    model_config = ConfigDict(frozen=True)
    em: str
    ok: bool
    motivo: str
    nome: str | None = None
    tamanho: int | None = None
    erro: str | None = None


# ---------- Configuração ----------


def _ler(sessao: Session, chave: str) -> str | None:
    return getattr(sessao.get(Config, chave), "valor", None) or None


def _gravar(sessao: Session, chave: str, valor: str | None) -> None:
    """Grava a chave; None apaga."""
    if valor is not None:
        sessao.merge(Config(chave=chave, valor=valor))
    elif (salvo := sessao.get(Config, chave)) is not None:
        sessao.delete(salvo)


def ler_config(sessao: Session) -> ConfigBackup:
    """Configuração atual, com os padrões."""
    try:
        modo = ModoSegredos(_ler(sessao, CHAVE_MODO) or ModoSegredos.EXCLUIR)
    except ValueError:
        modo = ModoSegredos.EXCLUIR
    try:
        deslocamento = int(_ler(sessao, CHAVE_DESLOCAMENTO) or "0")
    except ValueError:
        deslocamento = 0
    return ConfigBackup(
        modo=modo,
        horario=_ler(sessao, CHAVE_HORARIO) or HORARIO_PADRAO,
        fuso=_ler(sessao, CHAVE_FUSO) or "UTC",
        deslocamento=deslocamento,
        tem_senha=_ler(sessao, CHAVE_SENHA) is not None,
    )


def validar_horario(texto: str) -> str:
    """`HH:MM` de 00:00 a 23:59."""
    try:
        hora, minuto = (int(parte) for parte in texto.split(":"))
    except ValueError as erro:
        raise ValueError("horário inválido; use HH:MM") from erro
    if not (0 <= hora < 24 and 0 <= minuto < 60) or len(texto) != 5:
        raise ValueError("horário inválido; use HH:MM")
    return texto


def salvar_config(  # pylint: disable=too-many-arguments
    sessao: Session,
    *,
    modo: ModoSegredos,
    horario: str,
    fuso: str,
    deslocamento: int,
    senha: str | None,
) -> None:
    """Grava a configuração. A senha só muda quando vem preenchida."""
    validar_horario(horario)
    if senha:
        _gravar(sessao, CHAVE_SENHA, senha)
    if modo == ModoSegredos.CRIPTOGRAFAR and _ler(sessao, CHAVE_SENHA) is None:
        raise ValueError("o modo criptografado precisa de uma senha")
    _gravar(sessao, CHAVE_MODO, modo.value)
    _gravar(sessao, CHAVE_HORARIO, horario)
    _gravar(sessao, CHAVE_FUSO, fuso[:64] or "UTC")
    _gravar(sessao, CHAVE_DESLOCAMENTO, str(int(deslocamento)))


def fuso_de(config: ConfigBackup) -> tzinfo:
    """Fuso do horário agendado: o nome IANA quando o sistema conhece; senão o deslocamento."""
    try:
        return ZoneInfo(config.fuso)
    except (ZoneInfoNotFoundError, ValueError):
        return timezone(timedelta(minutes=config.deslocamento))


def ultimo(sessao: Session) -> Registro | None:
    """Última tentativa (ok ou erro)."""
    return _registro(_ler(sessao, CHAVE_ULTIMO))


def ultimo_ok(sessao: Session) -> Registro | None:
    """Último backup que deu certo."""
    return _registro(_ler(sessao, CHAVE_ULTIMO_OK))


def _registro(texto: str | None) -> Registro | None:
    if not texto:
        return None
    try:
        return Registro.model_validate_json(texto)
    except ValueError:
        return None


def _registrar(engine: Engine, registro: Registro) -> None:
    with Session(engine) as sessao:
        _gravar(sessao, CHAVE_ULTIMO, registro.model_dump_json())
        if registro.ok:
            _gravar(sessao, CHAVE_ULTIMO_OK, registro.model_dump_json())
        sessao.commit()


# ---------- Execução ----------


class Backup:
    """Faz pacotes, um por vez, e aplica a retenção."""

    def __init__(
        self,
        engine: Engine,
        data_dir: Path,
        destino: Destino,
        pastas: Callable[[], dict[str, str]] | None = None,
    ) -> None:
        self.engine = engine
        self.data_dir = data_dir
        self.destino = destino
        self.trava = threading.Lock()
        # Pastas que o pacote leva como sugestão (#124); lidas a cada backup.
        self.pastas = pastas

    @property
    def banco(self) -> Path:
        """Arquivo do banco."""
        return self.data_dir / "skyle.db"

    @property
    def anexos(self) -> Path:
        """Pasta dos anexos."""
        return self.data_dir / "anexos"

    def limpar_sobras(self) -> int:
        """Apaga o que um backup ou uma restauração interrompidos deixaram para trás.

        Um processo morto no meio de um backup deixa a pasta `skyle-backup-*` (com a
        cópia do banco) no destino; no meio de uma restauração, `.restauracao/` na pasta
        de dados. Nenhuma das duas vira pacote nem banco: o nome final só aparece completo.
        Roda na partida, antes de qualquer backup. Devolve quantas pastas apagou.
        """
        sobras = []
        if self.destino.pasta.is_dir():
            sobras += [item for item in self.destino.pasta.glob("skyle-backup-*") if item.is_dir()]
        restauracao = self.data_dir / ".restauracao"
        if restauracao.is_dir():
            sobras.append(restauracao)
        apagadas = 0
        for pasta in sobras:
            if not self.trava.acquire(blocking=False):  # pylint: disable=consider-using-with
                break
            try:
                shutil.rmtree(pasta)
                apagadas += 1
            except OSError as erro:
                logger.warning("Não deu para apagar a sobra de backup %s: %s", pasta, erro)
            finally:
                self.trava.release()
        if apagadas:
            logger.warning("Apaguei %d sobra(s) de backup ou restauração interrompidos", apagadas)
        return apagadas

    def fazer(self, motivo: str) -> tuple[Path, dict]:
        """Um pacote agora; erro `BackupOcupado` se já houver um em andamento."""
        if not self.trava.acquire(blocking=False):  # pylint: disable=consider-using-with
            raise BackupOcupado("já há um backup ou uma restauração em andamento")
        try:
            return self.fazer_sem_trava(motivo)
        finally:
            self.trava.release()

    def fazer_sem_trava(self, motivo: str) -> tuple[Path, dict]:
        """Para quem já segura a trava (a restauração faz um backup antes de trocar)."""
        with Session(self.engine) as sessao:
            config = ler_config(sessao)
            senha = _ler(sessao, CHAVE_SENHA)
        agora = datetime.now(UTC).isoformat(timespec="seconds")
        try:
            arquivo, manifesto = criar_pacote(
                self.banco,
                self.anexos,
                self.destino.pasta,
                ParametrosPacote(
                    versao_skyle=__version__,
                    motivo=motivo,
                    modo=config.modo,
                    senha=senha,
                    pastas=self.pastas() if self.pastas is not None else None,
                ),
            )
        except (ErroPacote, OSError, ValueError, sqlite3.Error) as erro:
            mensagem = str(erro).splitlines()[0][:200] if str(erro) else type(erro).__name__
            _registrar(self.engine, Registro(em=agora, ok=False, motivo=motivo, erro=mensagem))
            raise ErroPacote(mensagem) from erro
        _registrar(
            self.engine,
            Registro(
                em=agora, ok=True, motivo=motivo, nome=arquivo.name, tamanho=arquivo.stat().st_size
            ),
        )
        self.aplicar_retencao(fuso_de(config))
        return arquivo, manifesto

    def aplicar_retencao(self, fuso: tzinfo) -> list[str]:
        """Apaga os pacotes válidos que a regra 7/4/6 não guarda."""
        validos = [info for info in listar(self.destino) if self._legivel(info)]
        apagados = []
        for nome in retencao.apagar(validos, fuso):
            try:
                (self.destino.pasta / nome).unlink()
                apagados.append(nome)
            except OSError:
                logger.warning("Não deu para apagar o pacote antigo %s", nome)
        return apagados

    def _legivel(self, info: InfoPacote) -> bool:
        try:
            ler_manifesto(self.destino.pasta / info.nome)
        except ErroPacote:
            return False
        return True


# ---------- Situação e agenda ----------


def precisa_de_alerta(sessao: Session, agora: datetime | None = None) -> str | None:
    """Motivo do aviso na home: último falhou, mais de 48 h ou nenhum backup."""
    agora = agora or datetime.now(UTC)
    tentativa = ultimo(sessao)
    if tentativa is not None and not tentativa.ok:
        return "o último backup falhou"
    certo = ultimo_ok(sessao)
    if certo is None:
        return "nenhum backup feito ainda"
    if agora - datetime.fromisoformat(certo.em) > ALERTA_DEPOIS:
        return "o último backup tem mais de 48 h"
    return None


def instante_agendado(agora: datetime, horario: str, fuso: tzinfo) -> datetime:
    """Último instante agendado até agora (hoje no horário, ou ontem se ainda não chegou)."""
    hora, minuto = (int(parte) for parte in horario.split(":"))
    local = agora.astimezone(fuso)
    hoje = local.replace(hour=hora, minute=minuto, second=0, microsecond=0)
    return hoje if hoje <= local else hoje - timedelta(days=1)


def motivo_devido(sessao: Session, agora: datetime, inicializacao: bool) -> str | None:
    """`inicializacao`, `diario` ou None, conforme a agenda."""
    config = ler_config(sessao)
    certo = ultimo_ok(sessao)
    antigo = certo is None or agora - datetime.fromisoformat(certo.em) > NA_INICIALIZACAO_DEPOIS
    if inicializacao and antigo:
        return "inicializacao"
    tentativa = ultimo(sessao)
    marco = instante_agendado(agora, config.horario, fuso_de(config))
    if tentativa is None or datetime.fromisoformat(tentativa.em) < marco:
        return "diario"
    return None
