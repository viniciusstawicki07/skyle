# SPDX-License-Identifier: AGPL-3.0-or-later
"""Executa o mesmo harness POSIX usado em CI e no WSL."""

import subprocess  # nosec B404
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="Use sh no Linux/macOS/WSL")


def test_hooks_posix() -> None:
    """Exercita transporte real e mesclagem em pastas temporárias."""
    harness = Path(__file__).resolve().parents[2] / "scripts" / "test-skyle-presenca.sh"
    resultado = subprocess.run(  # nosec B603 B607
        ["sh", str(harness)], capture_output=True, text=True, timeout=60, check=False,
    )
    assert resultado.returncode == 0, resultado.stdout + resultado.stderr
