# SPDX-License-Identifier: AGPL-3.0-or-later
"""Hook de presença do Windows pelo caminho real (roda scripts/test-skyle-presenca.ps1).

Inicia cerca de 30 processos do PowerShell em sequência.
"""

import subprocess  # nosec B404
import sys
from pathlib import Path

import pytest

HARNESS = Path(__file__).resolve().parents[2] / "scripts" / "test-skyle-presenca.ps1"

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="o hook de presença é do Windows")


def test_hook_nao_executa_o_stdin_e_entrega_o_json_intacto() -> None:
    resultado = subprocess.run(  # nosec B603 B607
        [
            "powershell.exe",
            "-NoProfile",
            "-NonInteractive",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(HARNESS),
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=300,
        check=False,
    )
    saida = resultado.stdout + resultado.stderr
    assert resultado.returncode == 0, saida
    # A saída do Windows PowerShell vem na página de código do console: sem acentos aqui.
    assert "passaram" in saida
