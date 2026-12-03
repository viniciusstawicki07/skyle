# SPDX-License-Identifier: AGPL-3.0-or-later
"""A porta 8420 está livre? Se não, quem está usando.

O Skyle nunca troca de porta sozinho: os hooks de presença e o MCP dos agentes apontam
para 127.0.0.1:8420. Quando ela está ocupada, o aplicativo explica e para.
"""

from __future__ import annotations

import json
import socket
import urllib.error
import urllib.request
from dataclasses import dataclass

HOST = "127.0.0.1"


@dataclass(frozen=True)
class Ocupante:
    """Quem está na porta: outro Skyle (Docker ou desktop) e/ou o processo dono."""

    skyle: bool
    versao: str | None
    processo: str | None
    pid: int | None


def livre(porta: int, host: str = HOST) -> bool:
    """Tenta abrir a porta como o Uvicorn abriria; True se deu."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as teste:
        # Sem SO_REUSEADDR: no Windows ele deixaria abrir uma porta já em uso.
        try:
            teste.bind((host, porta))
        except OSError:
            return False
    return True


def _skyle_no_ar(porta: int, host: str) -> str | None:
    """Versão do Skyle que responde em /health; None se não for um Skyle."""
    try:
        endereco = f"http://{host}:{porta}/health"
        with urllib.request.urlopen(endereco, timeout=2) as resposta:  # nosec B310
            corpo = json.loads(resposta.read(4096))
    except (urllib.error.URLError, OSError, ValueError):
        return None
    if isinstance(corpo, dict) and corpo.get("status") == "ok" and "versao" in corpo:
        return str(corpo["versao"])
    return None


def _dono_da_porta(porta: int) -> tuple[str | None, int | None]:
    """Nome e PID do processo que escuta na porta (psutil; pode faltar permissão)."""
    try:
        import psutil  # pylint: disable=import-outside-toplevel
    except ImportError:
        return None, None
    try:
        conexoes = psutil.net_connections(kind="tcp")
    except (psutil.AccessDenied, OSError):
        return None, None
    for conexao in conexoes:
        local = conexao.laddr
        if local and local.port == porta and conexao.status == psutil.CONN_LISTEN and conexao.pid:
            try:
                return psutil.Process(conexao.pid).name(), conexao.pid
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                return None, conexao.pid
    return None, None


def quem_usa(porta: int, host: str = HOST) -> Ocupante:
    """Descreve o ocupante da porta para a mensagem ao usuário."""
    versao = _skyle_no_ar(porta, host)
    processo, pid = _dono_da_porta(porta)
    return Ocupante(skyle=versao is not None, versao=versao, processo=processo, pid=pid)


def descrever_processo(ocupante: Ocupante) -> str | None:
    """`com.docker.backend.exe (PID 1234)`, ou None sem informação."""
    if ocupante.processo and ocupante.pid:
        return f"{ocupante.processo} (PID {ocupante.pid})"
    if ocupante.pid:
        return f"PID {ocupante.pid}"
    return None
