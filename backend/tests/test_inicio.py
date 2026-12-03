# SPDX-License-Identifier: AGPL-3.0-or-later
"""Contrato da inicialização do servidor e do GC após o freeze inicial."""

import importlib
import subprocess
import sys
from types import SimpleNamespace


def test_main_congela_imports_antes_de_configuracao_e_app(monkeypatch) -> None:
    """O freeze ocorre uma vez, antes do app, sem mexer no GC do pytest."""
    modulo = importlib.import_module("skyle.__main__")
    etapas = []
    ambiente = SimpleNamespace(host="127.0.0.1", port=8123)
    aplicativo = object()

    monkeypatch.setattr(
        modulo,
        "logging",
        SimpleNamespace(
            INFO="INFO", basicConfig=lambda **_: etapas.append("logging")
        ),
    )
    monkeypatch.setattr(
        modulo,
        "gc",
        SimpleNamespace(
            collect=lambda: etapas.append("collect"),
            freeze=lambda: etapas.append("freeze"),
        ),
    )
    monkeypatch.setattr(
        modulo,
        "Ambiente",
        SimpleNamespace(carregar=lambda: etapas.append("ambiente") or ambiente),
    )
    monkeypatch.setattr(
        modulo,
        "criar_app",
        lambda recebido: etapas.append("app") or aplicativo,
    )
    monkeypatch.setattr(
        modulo,
        "uvicorn",
        SimpleNamespace(
            run=lambda recebido, **kwargs: etapas.append(("uvicorn", recebido, kwargs))
        ),
    )

    modulo.main()

    assert etapas == [
        "logging",
        "collect",
        "freeze",
        "ambiente",
        "app",
        ("uvicorn", aplicativo, {"host": ambiente.host, "port": ambiente.port}),
    ]


def test_gc_coleta_ciclo_criado_depois_do_freeze() -> None:
    """O freeze inicial deixa ciclos de objetos posteriores coletáveis."""
    codigo = """
import gc
import weakref

gc.collect()
gc.freeze()
assert gc.isenabled()

class Caixa:
    pass

caixa = Caixa()
caixa.ciclo = caixa
referencia = weakref.ref(caixa)
del caixa
gc.collect()
assert referencia() is None
assert gc.isenabled()
"""
    subprocess.run(
        [sys.executable, "-c", codigo],
        check=True,
        capture_output=True,
        text=True,
    )
