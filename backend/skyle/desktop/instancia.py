# SPDX-License-Identifier: AGPL-3.0-or-later
"""Instância única: abrir o Skyle de novo traz a janela que já existe para a frente.

A primeira instância trava `instancia.lock` na pasta de dados (o sistema solta a trava se
o processo morrer) e escuta numa porta local efêmera, gravada em `instancia.json` com um
segredo aleatório. A segunda instância não consegue a trava, manda "mostrar" com o segredo
e sai. Nada disso usa a porta 8420.
"""

from __future__ import annotations

import json
import os
import secrets
import socket
import threading
from collections.abc import Callable
from pathlib import Path
from typing import IO

from skyle.desktop import plataforma

ARQUIVO_TRAVA = "instancia.lock"
ARQUIVO_CONTATO = "instancia.json"
_PEDIDO_MOSTRAR = "mostrar"
_TAMANHO_MAXIMO = 256


def _travar(arquivo: IO[bytes]) -> bool:
    return plataforma.atual().travar(arquivo)


class Instancia:
    """Trava da instância e o canal para a segunda instância pedir a janela."""

    def __init__(self, data_dir: Path) -> None:
        self.data_dir = data_dir
        self._arquivo: IO[bytes] | None = None
        self._servidor: socket.socket | None = None
        self._segredo = secrets.token_urlsafe(24)

    def adquirir(self) -> bool:
        """True se esta é a primeira instância."""
        self.data_dir.mkdir(parents=True, exist_ok=True)
        # Mantido aberto enquanto o app existir: fechar soltaria a trava.
        arquivo = open(self.data_dir / ARQUIVO_TRAVA, "a+b")  # pylint: disable=consider-using-with
        if not _travar(arquivo):
            arquivo.close()
            return False
        self._arquivo = arquivo
        return True

    def escutar(self, ao_pedir_janela: Callable[[], None]) -> None:
        """Atende os pedidos de outras instâncias numa thread própria."""
        servidor = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        servidor.bind(("127.0.0.1", 0))
        servidor.listen(4)
        self._servidor = servidor
        contato = {"porta": servidor.getsockname()[1], "segredo": self._segredo}
        destino = self.data_dir / ARQUIVO_CONTATO
        temporario = destino.with_suffix(".tmp")
        temporario.write_text(json.dumps(contato), encoding="utf-8")
        os.replace(temporario, destino)
        threading.Thread(
            target=self._atender, args=(servidor, ao_pedir_janela), daemon=True
        ).start()

    def _atender(self, servidor: socket.socket, ao_pedir_janela: Callable[[], None]) -> None:
        esperado = f"{_PEDIDO_MOSTRAR} {self._segredo}".encode()
        while True:
            try:
                conexao, _ = servidor.accept()
            except OSError:
                return
            with conexao:
                conexao.settimeout(2)
                try:
                    pedido = conexao.recv(_TAMANHO_MAXIMO).strip()
                except OSError:
                    continue
                if secrets.compare_digest(pedido, esperado):
                    ao_pedir_janela()

    def liberar(self) -> None:
        """Fecha o canal e solta a trava."""
        if self._servidor is not None:
            self._servidor.close()
            self._servidor = None
        if self._arquivo is not None:
            try:
                (self.data_dir / ARQUIVO_CONTATO).unlink(missing_ok=True)
            except OSError:
                pass
            self._arquivo.close()
            self._arquivo = None


def pedir_janela(data_dir: Path) -> bool:
    """Segunda instância: pede à primeira que mostre a janela. True se foi atendido."""
    try:
        contato = json.loads((data_dir / ARQUIVO_CONTATO).read_text(encoding="utf-8"))
        porta = int(contato["porta"])
        segredo = str(contato["segredo"])
    except (OSError, ValueError, KeyError, TypeError):
        return False
    try:
        with socket.create_connection(("127.0.0.1", porta), timeout=2) as conexao:
            conexao.sendall(f"{_PEDIDO_MOSTRAR} {segredo}".encode())
    except OSError:
        return False
    return True
