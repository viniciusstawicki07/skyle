# SPDX-License-Identifier: AGPL-3.0-or-later
"""Snapshots e remoção confirmada de cópias locais anteriores a migrações."""

from __future__ import annotations

import os
import re
import stat
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

_NOME_ELEGIVEL = re.compile(r"(?:fase.*|antes-.*)\.sqlite\Z")


class ErroBackupsAntigos(Exception):
    """Falha segura ao acessar a pasta ou confirmar um snapshot de backups antigos."""


class SnapshotAlterado(ErroBackupsAntigos):
    """A lista ou algum arquivo mudou desde a confirmação do usuário."""


@dataclass(frozen=True)
class BackupAntigo:
    """Identidade estável o bastante para confirmar um arquivo sem enviar caminhos."""

    nome: str
    tamanho: int
    modificado_em: str
    modificado_ns: int
    identidade: str


@dataclass(frozen=True)
class FalhaRemocao:
    """Falha individual ao remover um arquivo confirmado."""

    nome: str
    erro: str


@dataclass(frozen=True)
class ResultadoRemocao:
    """Arquivos removidos e falhas parciais, sem ocultar o que aconteceu."""

    removidos: tuple[str, ...]
    falhas: tuple[FalhaRemocao, ...]
    bytes_removidos: int


def _diretorio(data_dir: Path) -> Path | None:
    pasta = data_dir / "backups"
    try:
        status_pasta = pasta.lstat()
    except FileNotFoundError:
        return None
    except OSError as erro:
        raise ErroBackupsAntigos("não foi possível ler a pasta de backups antigos") from erro
    if pasta.is_symlink() or _eh_juncao(pasta) or not stat.S_ISDIR(status_pasta.st_mode):
        raise ErroBackupsAntigos("a pasta de backups antigos precisa ser uma pasta local real")
    return pasta


def _eh_juncao(caminho: Path) -> bool:
    verificar = getattr(caminho, "is_junction", None)
    return bool(verificar and verificar())


def _nome_elegivel(nome: str) -> bool:
    return (
        "/" not in nome
        and "\\" not in nome
        and _NOME_ELEGIVEL.fullmatch(nome) is not None
    )


def _identidade(status_arquivo: os.stat_result) -> str:
    return f"{status_arquivo.st_dev:x}:{status_arquivo.st_ino:x}"


def _snapshot(nome: str, status_arquivo: os.stat_result) -> BackupAntigo:
    return BackupAntigo(
        nome=nome,
        tamanho=status_arquivo.st_size,
        modificado_em=datetime.fromtimestamp(status_arquivo.st_mtime, UTC).isoformat(
            timespec="seconds"
        ),
        modificado_ns=status_arquivo.st_mtime_ns,
        identidade=_identidade(status_arquivo),
    )


def _ler_arquivo(pasta: Path, nome: str) -> BackupAntigo | None:
    if not _nome_elegivel(nome):
        return None
    caminho = pasta / nome
    try:
        status_arquivo = caminho.lstat()
    except FileNotFoundError:
        return None
    except OSError as erro:
        raise ErroBackupsAntigos(f"não foi possível verificar {nome}") from erro
    if caminho.is_symlink() or _eh_juncao(caminho) or not stat.S_ISREG(status_arquivo.st_mode):
        return None
    return _snapshot(nome, status_arquivo)


def listar(data_dir: Path) -> list[BackupAntigo]:
    """Lista apenas arquivos regulares elegíveis na raiz `data_dir/backups`."""
    pasta = _diretorio(data_dir)
    if pasta is None:
        return []
    try:
        with os.scandir(pasta) as entradas:
            nomes = sorted(entrada.name for entrada in entradas if _nome_elegivel(entrada.name))
        arquivos = [_ler_arquivo(pasta, nome) for nome in nomes]
    except OSError as erro:
        raise ErroBackupsAntigos("não foi possível listar os backups antigos") from erro
    return sorted(
        (arquivo for arquivo in arquivos if arquivo is not None),
        key=lambda arquivo: (arquivo.modificado_ns, arquivo.nome),
        reverse=True,
    )


def remover(
    data_dir: Path, confirmados: list[BackupAntigo]
) -> ResultadoRemocao:
    """Remove só o snapshot completo e inalterado que o usuário acabou de confirmar."""
    if not confirmados:
        raise SnapshotAlterado("não há backups antigos selecionados para remover")
    nomes = [arquivo.nome for arquivo in confirmados]
    if len(set(nomes)) != len(nomes) or any(not _nome_elegivel(nome) for nome in nomes):
        raise SnapshotAlterado("a lista confirmada de backups antigos é inválida")

    atuais = listar(data_dir)
    esperados = {arquivo.nome: arquivo for arquivo in confirmados}
    encontrados = {arquivo.nome: arquivo for arquivo in atuais}
    if esperados != encontrados:
        raise SnapshotAlterado(
            "a lista de backups antigos mudou; atualize a tela e confirme novamente"
        )

    pasta = _diretorio(data_dir)
    if pasta is None:
        raise SnapshotAlterado("a pasta de backups antigos desapareceu; atualize a tela")

    # Valida todos antes de iniciar qualquer remoção, para evitar apagar só parte
    # quando a confirmação já ficou desatualizada.
    for arquivo in confirmados:
        if _ler_arquivo(pasta, arquivo.nome) != arquivo:
            raise SnapshotAlterado(
                "um backup antigo mudou; atualize a tela e confirme novamente"
            )

    removidos: list[str] = []
    falhas: list[FalhaRemocao] = []
    bytes_removidos = 0
    for arquivo in confirmados:
        try:
            pasta_atual = _diretorio(data_dir)
            if pasta_atual != pasta:
                falhas.append(FalhaRemocao(arquivo.nome, "a pasta mudou após a confirmação"))
                continue
            caminho = pasta_atual / arquivo.nome
            # Segunda checagem reduz a janela entre a validação do conjunto e unlink.
            if _ler_arquivo(pasta_atual, arquivo.nome) != arquivo:
                falhas.append(FalhaRemocao(arquivo.nome, "o arquivo mudou após a confirmação"))
                continue
            caminho.unlink()
            removidos.append(arquivo.nome)
            bytes_removidos += arquivo.tamanho
        except ErroBackupsAntigos:
            falhas.append(
                FalhaRemocao(arquivo.nome, "a pasta ou o arquivo mudou após a confirmação")
            )
        except OSError:
            falhas.append(FalhaRemocao(arquivo.nome, "não foi possível remover este arquivo"))
    return ResultadoRemocao(
        removidos=tuple(removidos), falhas=tuple(falhas), bytes_removidos=bytes_removidos
    )
