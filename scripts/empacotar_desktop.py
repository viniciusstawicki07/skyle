# SPDX-License-Identifier: AGPL-3.0-or-later
"""Gera o Skyle desktop em modo pasta (PyInstaller onedir) e, opcionalmente, o instalador.

Uso, a partir da raiz do repositório, com o ambiente do backend ativo:

    python -m pip install -e "backend[desktop,empacotar]"
    python scripts/empacotar_desktop.py                      # só a pasta
    python scripts/empacotar_desktop.py --instalador --versao 1.3.0

O resultado fica em `dist/desktop/Skyle/` (no macOS, também `dist/desktop/Skyle.app`).
Com `--instalador`, o instalador do sistema vai para `dist/instaladores/`:

- Windows: `Skyle-<versao>-windows-x64-setup.exe` (Inno Setup 6; ISCC no PATH ou em ISCC);
- macOS: `Skyle-<versao>-macos-arm64.dmg` (hdiutil);
- Linux: `Skyle-<versao>-linux-x86_64.AppImage` (appimagetool no PATH ou em APPIMAGETOOL).

Nada é publicado nem assinado aqui: a publicação é do workflow `desktop.yml`, e a
assinatura fica para a etapa de Publicação.
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess  # nosec B404
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
BACKEND = RAIZ / "backend"
FRONTEND = RAIZ / "frontend"
SAIDA = RAIZ / "dist" / "desktop"
INSTALADORES = RAIZ / "dist" / "instaladores"
TRABALHO = RAIZ / "build" / "desktop"
EMPACOTAMENTO = BACKEND / "empacotamento"


def _rodar(comando: list[str], pasta: Path) -> None:
    print("+", " ".join(comando), flush=True)
    subprocess.run(comando, cwd=pasta, check=True)  # nosec B603


def main() -> int:
    """Compila a interface (opcional), gera o ícone e chama o PyInstaller."""
    leitor = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    leitor.add_argument(
        "--sem-interface", action="store_true", help="usa o frontend/dist que já existe"
    )
    leitor.add_argument("--instalador", action="store_true", help="gera também o instalador")
    leitor.add_argument("--versao", default=None, help="versão no nome do instalador")
    leitor.add_argument(
        "--so-instalador",
        action="store_true",
        help="só gera o instalador a partir do dist/desktop que já existe "
        "(ex.: depois de assinar o executável)",
    )
    opcoes = leitor.parse_args()
    versao = opcoes.versao or _versao_do_projeto()
    if opcoes.so_instalador:
        return _so_instalador(versao)

    if not opcoes.sem_interface:
        npm = shutil.which("npm") or shutil.which("npm.cmd")
        if npm is None:
            print("erro: npm não encontrado; rode com --sem-interface", file=sys.stderr)
            return 1
        _rodar([npm, "run", "build"], FRONTEND)
    if not (FRONTEND / "dist" / "index.html").is_file():
        print("erro: frontend/dist/index.html não existe", file=sys.stderr)
        return 1

    # Atualiza os metadados do pacote (a versão do pyproject.toml vai para o executável).
    _rodar([sys.executable, "-m", "pip", "install", "--no-deps", "-q", "-e", str(BACKEND)], RAIZ)

    sys.path.insert(0, str(BACKEND))
    from skyle.desktop.icone import gravar_ico  # pylint: disable=import-outside-toplevel

    from skyle.desktop.icone import desenhar  # pylint: disable=import-outside-toplevel

    icone = gravar_ico(TRABALHO / "skyle.ico")
    icns = TRABALHO / "skyle.icns"
    desenhar(512).save(icns)
    ambiente = os.environ | {
        "SKYLE_ICONE": str(icone),
        "SKYLE_ICNS": str(icns),
        "SKYLE_VERSAO": versao,
    }
    comando = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--distpath",
        str(SAIDA),
        "--workpath",
        str(TRABALHO),
        str(BACKEND / "empacotamento" / "skyle-desktop.spec"),
    ]
    print("+", " ".join(comando), flush=True)
    subprocess.run(comando, cwd=RAIZ, check=True, env=ambiente)  # nosec B603
    executavel = SAIDA / "Skyle" / ("Skyle.exe" if sys.platform == "win32" else "Skyle")
    print(f"ok {executavel}")
    if opcoes.instalador:
        INSTALADORES.mkdir(parents=True, exist_ok=True)
        if sys.platform == "win32":
            final = _instalador_windows(versao, icone)
        elif sys.platform == "darwin":
            final = _dmg(versao)
        else:
            final = _appimage(versao)
        print(f"ok {final}")
    return 0


def _so_instalador(versao: str) -> int:
    """Instalador a partir do executável já gerado (assinado no CI antes de empacotar)."""
    if not (SAIDA / "Skyle").is_dir():
        print("erro: dist/desktop/Skyle não existe; rode antes sem --so-instalador",
              file=sys.stderr)
        return 1
    sys.path.insert(0, str(BACKEND))
    from skyle.desktop.icone import gravar_ico  # pylint: disable=import-outside-toplevel

    icone = gravar_ico(TRABALHO / "skyle.ico")
    INSTALADORES.mkdir(parents=True, exist_ok=True)
    if sys.platform == "win32":
        final = _instalador_windows(versao, icone)
    elif sys.platform == "darwin":
        final = _dmg(versao)
    else:
        final = _appimage(versao)
    print(f"ok {final}")
    return 0


def _versao_do_projeto() -> str:
    import tomllib  # pylint: disable=import-outside-toplevel

    with (BACKEND / "pyproject.toml").open("rb") as arquivo:
        return tomllib.load(arquivo)["project"]["version"]


def _programa(nome: str, variavel: str, candidatos: tuple[Path, ...] = ()) -> str:
    definido = os.environ.get(variavel)
    if definido:
        return definido
    achado = shutil.which(nome)
    if achado:
        return achado
    for caminho in candidatos:
        if caminho.is_file():
            return str(caminho)
    raise SystemExit(f"erro: {nome} não encontrado (instale ou defina {variavel})")


def _instalador_windows(versao: str, icone: Path) -> Path:
    locais = [
        Path(os.environ.get(base, "")) / "Inno Setup 6" / "ISCC.exe"
        for base in ("ProgramFiles(x86)", "ProgramFiles")
    ]
    por_usuario = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Inno Setup 6"
    locais.append(por_usuario / "ISCC.exe")
    iscc = _programa("ISCC", "ISCC", tuple(locais))
    _rodar(
        [
            iscc,
            f"/DVersao={versao}",
            f"/DVersaoInfo={versao.split('-', 1)[0].split('+', 1)[0]}",
            f"/DOrigem={SAIDA / 'Skyle'}",
            f"/DIcone={icone}",
            f"/DSaida={INSTALADORES}",
            str(EMPACOTAMENTO / "skyle.iss"),
        ],
        RAIZ,
    )
    return INSTALADORES / f"Skyle-{versao}-windows-x64-setup.exe"


def _dmg(versao: str) -> Path:
    palco = TRABALHO / "dmg"
    shutil.rmtree(palco, ignore_errors=True)
    palco.mkdir(parents=True)
    shutil.copytree(SAIDA / "Skyle.app", palco / "Skyle.app", symlinks=True)
    (palco / "Applications").symlink_to("/Applications")
    final = INSTALADORES / f"Skyle-{versao}-macos-arm64.dmg"
    final.unlink(missing_ok=True)
    _rodar(
        ["hdiutil", "create", "-volname", "Skyle", "-srcfolder", str(palco), "-ov",
         "-format", "UDZO", str(final)],
        RAIZ,
    )
    return final


def _appimage(versao: str) -> Path:
    from skyle.desktop.icone import desenhar  # pylint: disable=import-outside-toplevel

    appdir = TRABALHO / "Skyle.AppDir"
    shutil.rmtree(appdir, ignore_errors=True)
    shutil.copytree(SAIDA / "Skyle", appdir / "usr" / "lib" / "skyle", symlinks=True)
    desenhar(256).save(appdir / "skyle.png")
    (appdir / "skyle.desktop").write_text(
        "[Desktop Entry]\nType=Application\nName=Skyle\nExec=skyle\nIcon=skyle\n"
        "Categories=Development;\nTerminal=false\n",
        encoding="utf-8",
        newline="\n",
    )
    apprun = appdir / "AppRun"
    apprun.write_text(
        '#!/bin/sh\nAQUI="$(dirname "$(readlink -f "$0")")"\n'
        'exec "$AQUI/usr/lib/skyle/Skyle" "$@"\n',
        encoding="utf-8",
        newline="\n",
    )
    apprun.chmod(0o755)
    final = INSTALADORES / f"Skyle-{versao}-linux-x86_64.AppImage"
    final.unlink(missing_ok=True)
    ferramenta = _programa("appimagetool", "APPIMAGETOOL")
    subprocess.run(  # nosec B603
        [ferramenta, str(appdir), str(final)],
        cwd=RAIZ,
        check=True,
        env=os.environ | {"ARCH": "x86_64"},
    )
    return final


if __name__ == "__main__":
    sys.exit(main())
