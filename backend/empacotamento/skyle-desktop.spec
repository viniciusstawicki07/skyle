# PyInstaller: Skyle desktop em modo pasta (onedir); no macOS, também o Skyle.app.
#
# Por que pasta e não arquivo único: o --onefile extrai tudo para uma pasta temporária a
# cada abertura, o que dispara mais falsos positivos de antivírus e deixa a abertura lenta.
# Gere com `python scripts/empacotar_desktop.py` (ele compila a interface e o ícone antes).
# pylint: skip-file
# ruff: noqa

import os
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_submodules, copy_metadata

RAIZ = Path(SPECPATH).resolve().parents[1]
BACKEND = RAIZ / "backend"
ICONE = Path(os.environ["SKYLE_ICONE"]) if os.environ.get("SKYLE_ICONE") else None
VERSAO = os.environ.get("SKYLE_VERSAO", "0.0.0")

dados = [
    (str(RAIZ / "frontend" / "dist"), "static"),
    (str(RAIZ / "README.md"), "."),
    # Licença, marca e avisos de terceiros vão junto (a AGPL pede o texto da licença).
    (str(RAIZ / "LICENSE"), "."),
    (str(RAIZ / "TRADEMARKS.md"), "."),
    (str(RAIZ / "THIRD-PARTY-NOTICES.md"), "."),
    (str(RAIZ / "docs" / "marca" / "skyle-mark.svg"), "marca"),
]
# As migrações do Alembic são lidas como arquivos (env.py e versions/*.py).
dados += collect_data_files("skyle", includes=["migrations/**/*"], include_py_files=True)
dados += copy_metadata("skyle")

# Backend da bandeja de cada sistema (o pystray escolhe na hora de abrir).
BANDEJA = {"win32": ["pystray._win32"], "darwin": ["pystray._darwin"]}.get(
    sys.platform, ["pystray._appindicator", "pystray._gtk", "pystray._xorg"]
)
# Avisos nativos (fase 24): toast do Windows pelo WinRT e Central de Notificações no macOS.
AVISOS = []
if sys.platform == "win32":
    AVISOS = collect_submodules("winrt")
elif sys.platform == "darwin":
    AVISOS = ["Foundation", "objc"]
ocultos = (
    collect_submodules("skyle")
    + collect_submodules("uvicorn")
    + collect_submodules("webview")
    + BANDEJA
    + AVISOS
    + ["multipart", "python_multipart"]
)

analise = Analysis(
    [str(BACKEND / "skyle" / "desktop" / "__main__.py")],
    pathex=[str(BACKEND)],
    datas=dados,
    hiddenimports=ocultos,
    excludes=["tkinter", "pytest", "pylint", "bandit"],
    # LGPL-3.0: o pystray vai como arquivos .py soltos em _internal/pystray/, que quem usa
    # pode trocar por outra versão (THIRD-PARTY-NOTICES.md, notas de compatibilidade).
    module_collection_mode={"pystray": "py"},
    noarchive=False,
)
if sys.platform.startswith("linux"):
    # GTK, WebKitGTK e a pilha do GLib vêm do sistema, não do pacote: misturar as
    # bibliotecas do runner com as da distribuição de quem instala quebra a janela. Se
    # faltarem, o Skyle explica como instalar (plataforma.Linux.dependencia_faltando).
    DO_SISTEMA = (
        "libgtk-3", "libgdk-3", "libgdk_pixbuf", "libwebkit2gtk", "libjavascriptcoregtk",
        "libsoup", "libglib-2.0", "libgobject-2.0", "libgio-2.0", "libgmodule-2.0",
        "libgirepository", "libpango", "libcairo", "libharfbuzz", "libatk", "libepoxy",
        "libfontconfig", "libfreetype", "libX", "libxcb", "libwayland", "libstdc++",
        "libgcc_s",
    )
    analise.binaries = [
        item for item in analise.binaries
        if not Path(item[0]).name.startswith(DO_SISTEMA)
    ]
    analise.datas = [
        item for item in analise.datas
        if not item[0].startswith(("gi_typelibs", "share/glib-2.0", "share/icons", "share/themes"))
    ]

pacote = PYZ(analise.pure)
executavel = EXE(
    pacote,
    analise.scripts,
    [],
    exclude_binaries=True,
    name="Skyle",
    console=False,
    icon=str(ICONE) if ICONE else None,
    # UPX comprime os binários e também costuma assustar antivírus: fica desligado.
    upx=False,
)
pasta = COLLECT(executavel, analise.binaries, analise.datas, name="Skyle", upx=False)

if sys.platform == "darwin":
    ICNS = os.environ.get("SKYLE_ICNS")
    app = BUNDLE(
        pasta,
        name="Skyle.app",
        icon=ICNS or None,
        bundle_identifier="io.skyle.desktop",
        version=VERSAO,
        info_plist={
            "CFBundleName": "Skyle",
            "CFBundleDisplayName": "Skyle",
            "CFBundleShortVersionString": VERSAO,
            "NSHighResolutionCapable": True,
            "LSMinimumSystemVersion": "12.0",
        },
    )
