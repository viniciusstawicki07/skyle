# SPDX-License-Identifier: AGPL-3.0-or-later
"""Licenças de tudo o que vai no instalador e na imagem Docker do Skyle.

Rode com o Python do backend (onde o Skyle está instalado com o extra `desktop`):

    python scripts/licencas_terceiros.py            # confere e falha com licença desconhecida
    python scripts/licencas_terceiros.py --gerar    # regrava THIRD-PARTY-NOTICES.md

A conferência falha quando uma dependência que vai junto não tem licença conhecida, tem
uma licença incompatível com a AGPL-3.0-or-later ou não aparece no THIRD-PARTY-NOTICES.md.
"""

# pylint: disable=line-too-long  # tabelas de componentes e textos dos avisos

from __future__ import annotations

import argparse
from dataclasses import dataclass, field
import importlib.metadata as md
import json
from pathlib import Path
import re
import sys

RAIZ = Path(__file__).resolve().parent.parent
AVISOS = RAIZ / "THIRD-PARTY-NOTICES.md"
LOCK = RAIZ / "frontend" / "package-lock.json"
MODULOS_NPM = RAIZ / "frontend" / "node_modules"

# Licenças compatíveis com a AGPL-3.0-or-later quando o Skyle as leva junto (SPDX).
COMPATIVEIS = frozenset({
    "0BSD", "Apache-2.0", "BSD-2-Clause", "BSD-3-Clause", "CC0-1.0", "HPND", "ISC",
    "LGPL-2.1-only", "LGPL-2.1-or-later", "LGPL-3.0-only", "LGPL-3.0-or-later",
    "MIT", "MIT-0", "MIT-CMU", "MPL-1.1", "MPL-2.0", "OFL-1.1", "PSF-2.0", "Python-2.0",
    "Unlicense", "Zlib", "blessing", "GPL-2.0-or-later WITH Bootloader-exception",
    "LicenseRef-Microsoft-WebView2-SDK", "LicenseRef-Microsoft-VC-Runtime",
    "LicenseRef-Inno-Setup",
})

# Pacotes cujo metadado não traz um identificador SPDX: a licença foi conferida no
# arquivo de licença do pacote. Se o metadado mudar, a conferência pede revisão.
CONFERIDAS = {
    "clr-loader": ("", "MIT"),
    "colorama": ("classificador: BSD License", "BSD-3-Clause"),
    "markdown-it-py": ("classificador: MIT License", "MIT"),
    "mdurl": ("classificador: MIT License", "MIT"),
    "pystray": ("LGPLv3", "LGPL-3.0-only"),
    "pywebview": ("classificador: BSD License", "BSD-3-Clause"),
    "pywin32": ("PSF", "PSF-2.0"),
    "shellingham": ("ISC License", "ISC"),
}



@dataclass
class Componente:
    """Uma dependência que vai junto, com a licença em SPDX e os textos de licença."""

    nome: str
    versao: str
    licenca: str
    onde: str
    url: str = ""
    textos: list[tuple[str, str]] = field(default_factory=list)
    nota: str = ""


# O que entra no executável sem passar pelo pip, e o que só existe em outro sistema.
EXTRAS = [
    Componente("CPython", "3.12+", "PSF-2.0", "instalador e Docker",
               "https://docs.python.org/3/license.html",
               nota="O interpretador e a biblioteca padrão; o texto vem do LICENSE.txt do Python."),
    Componente("PyInstaller (bootloader e hooks de execução)", "6.x",
               "GPL-2.0-or-later WITH Bootloader-exception", "instalador",
               "https://github.com/pyinstaller/pyinstaller/blob/develop/COPYING.txt",
               nota="A exceção do bootloader permite distribuir o executável gerado sob a licença "
                    "do próprio programa."),
    Componente("OpenSSL (libssl e libcrypto)", "3.x", "Apache-2.0", "instalador e Docker",
               "https://www.openssl.org/source/license.html"),
    Componente("SQLite", "3.x", "blessing", "instalador e Docker",
               "https://www.sqlite.org/copyright.html", nota="Domínio público."),
    Componente("libffi", "3.x", "MIT", "instalador e Docker",
               "https://github.com/libffi/libffi/blob/master/LICENSE"),
    Componente("Microsoft Visual C++ Runtime (vcruntime140)", "14.x",
               "LicenseRef-Microsoft-VC-Runtime", "instalador (Windows)",
               "https://learn.microsoft.com/cpp/windows/redistributing-visual-cpp-files",
               nota="Biblioteca de sistema redistribuível que acompanha o Python para Windows."),
    Componente("Microsoft WebView2 SDK (Core, WinForms e Loader)", "1.x",
               "LicenseRef-Microsoft-WebView2-SDK", "instalador (Windows)",
               "https://www.nuget.org/packages/Microsoft.Web.WebView2/",
               nota="DLLs do SDK que acompanham o pywebview; licença da Microsoft no estilo BSD "
                    "de 3 cláusulas. O runtime do WebView2 vem do Windows e não vai no instalador."),
    Componente("Inno Setup (código do instalador)", "6.x", "LicenseRef-Inno-Setup",
               "instalador (Windows)", "https://jrsoftware.org/files/is/license.txt",
               nota="Licença permissiva do Inno Setup para o programa de instalação gerado."),
    Componente("pyobjc", "10+", "MIT", "instalador (macOS)", "https://github.com/ronaldoussoren/pyobjc"),
    Componente("PyGObject", "3.x", "LGPL-2.1-or-later", "instalador (Linux)",
               "https://gitlab.gnome.org/GNOME/pygobject"),
    Componente("pycairo", "1.x", "LGPL-2.1-only OR MPL-1.1", "instalador (Linux)",
               "https://github.com/pygobject/pycairo"),
    Componente("GTK, WebKitGTK e GLib", "do sistema", "LGPL-2.1-or-later", "sistema (Linux)",
               "https://www.gtk.org/", nota="Vêm da distribuição e não vão no AppImage."),
    Componente("uvloop", "0.x", "MIT OR Apache-2.0", "imagem Docker (Linux)",
               "https://github.com/MagicStack/uvloop",
               nota="Laço de eventos do uvicorn[standard], instalado só no Linux; não vai no "
                    "instalador do Windows."),
    Componente("git", "do sistema", "GPL-2.0-only", "imagem Docker",
               "https://git-scm.com/about/free-and-open-source",
               nota="Programa separado da imagem (agregação), chamado por processo; não é ligado "
                    "ao Skyle."),
]
# Componentes de sistema só aparecem nos avisos; não entram na conferência de compatibilidade.
DE_SISTEMA = {"git", "GTK, WebKitGTK e GLib"}
# Levados pelos hooks do PyInstaller, além das dependências do Skyle.
DO_EMPACOTAMENTO = ["setuptools"]
# Só existem no Windows; a imagem Docker (Linux) não os leva.
SO_WINDOWS = ("winrt-", "pywin32", "pythonnet", "clr-loader", "proxy-tools")


def _norm(nome: str) -> str:
    return re.sub(r"[-_.]+", "-", nome).lower()


def _ids(expressao: str) -> list[list[str]]:
    """`A OR (B AND C)` vira [[A], [B, C]]; basta um grupo inteiro compatível."""
    expressao = expressao.replace("(", " ").replace(")", " ")
    grupos = []
    for parte in re.split(r"\s+OR\s+", expressao.strip()):
        grupos.append([item.strip() for item in re.split(r"\s+AND\s+", parte) if item.strip()])
    return grupos


def compativel(expressao: str) -> bool:
    """Alguma alternativa da expressão só tem licenças compatíveis."""
    if expressao in COMPATIVEIS:
        return True
    return any(grupo and all(item in COMPATIVEIS for item in grupo) for grupo in _ids(expressao))


def _licenca_do_metadado(dist: md.Distribution) -> str:
    meta = dist.metadata
    expressao = (meta.get("License-Expression") or "").strip()
    if expressao:
        return expressao
    bruta = (meta.get("License") or "").strip()
    if bruta and "\n" not in bruta and len(bruta) < 60:
        return bruta
    for classificador in meta.get_all("Classifier") or []:
        if classificador.startswith("License ::"):
            # Classificador não é SPDX: só vale com o pacote em CONFERIDAS.
            return "classificador: " + classificador.split("::")[-1].strip()
    return bruta.splitlines()[0] if bruta else ""


def _textos_python(dist: md.Distribution) -> list[tuple[str, str]]:
    textos = []
    for arquivo in dist.files or []:
        nome = str(arquivo)
        if "_vendor" in nome or not re.search(r"(LICEN[CS]E|COPYING|NOTICE)", Path(nome).name, re.I):
            continue
        try:
            texto = Path(arquivo.locate()).read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        textos.append((Path(nome).name, texto.strip()))
    return textos


def _fechamento(nome: str, extras: tuple[str, ...] = ()) -> dict[str, md.Distribution]:  # pylint: disable=too-many-locals
    """Dependências de um pacote neste sistema, com os extras pedidos."""
    from packaging.requirements import Requirement  # pylint: disable=import-outside-toplevel
    from packaging.markers import default_environment  # pylint: disable=import-outside-toplevel

    instaladas = {_norm(d.metadata["Name"]): d for d in md.distributions()}
    achadas: dict[str, md.Distribution] = {}
    pendentes = [(nome, extras)]
    vistos: set[tuple[str, tuple[str, ...]]] = set()
    while pendentes:
        atual, extras_atuais = pendentes.pop()
        chave = (_norm(atual), tuple(sorted(extras_atuais)))
        if chave in vistos:
            continue
        vistos.add(chave)
        dist = instaladas.get(_norm(atual))
        if dist is None:
            continue
        achadas[_norm(atual)] = dist
        for texto in dist.requires or []:
            requisito = Requirement(texto)
            for extra in ("", *extras_atuais):
                ambiente = default_environment()
                ambiente["extra"] = extra
                if requisito.marker is None or requisito.marker.evaluate(ambiente):
                    pendentes.append((requisito.name, tuple(requisito.extras)))
                    break
    achadas.pop("skyle", None)
    return achadas


def componentes_python() -> tuple[list[Componente], list[str]]:
    """Pacotes Python do instalador (extra desktop) e da imagem Docker, com problemas."""
    problemas = []
    base = _fechamento("skyle")
    desktop = _fechamento("skyle", ("desktop",))
    for nome in DO_EMPACOTAMENTO:
        try:
            desktop[_norm(nome)] = md.distribution(nome)
        except md.PackageNotFoundError:
            pass
    if not desktop:
        problemas.append("O Skyle não está instalado neste Python; use o Python do backend.")
    componentes = []
    # Pacotes de outro sistema descritos em EXTRAS não se repetem aqui.
    em_extras = {_norm(item.nome) for item in EXTRAS}
    for chave in sorted(desktop):
        if chave in em_extras:
            continue
        dist = desktop[chave]
        bruta = _licenca_do_metadado(dist)
        licenca = bruta
        if chave in CONFERIDAS:
            esperada, licenca = CONFERIDAS[chave]
            if esperada and bruta != esperada:
                problemas.append(
                    f"{dist.metadata['Name']}: o metadado da licença mudou ({bruta!r}); revise."
                )
        if not licenca or licenca.startswith("classificador: "):
            problemas.append(f"{dist.metadata['Name']}: sem licença SPDX conhecida ({bruta!r}).")
        elif not compativel(licenca):
            problemas.append(f"{dist.metadata['Name']}: licença {licenca!r} não está na lista de compatíveis.")
        onde = "instalador e Docker" if chave in base else "instalador"
        if chave.startswith(SO_WINDOWS):
            onde = "instalador (Windows)"
        if chave in DO_EMPACOTAMENTO:
            onde = "instalador (levado pelo PyInstaller)"
        componentes.append(Componente(
            dist.metadata["Name"], dist.version, licenca, onde,
            (dist.metadata.get("Home-page") or ""), _textos_python(dist),
        ))
    return componentes, problemas


def componentes_npm() -> tuple[list[Componente], list[str]]:
    """Pacotes de produção da interface (os que entram no build do Vite)."""
    problemas = []
    lock = json.loads(LOCK.read_text(encoding="utf-8"))
    componentes = []
    for caminho, dados in sorted(lock["packages"].items()):
        if not caminho or dados.get("dev") or dados.get("devOptional"):
            continue
        nome = caminho.split("node_modules/")[-1]
        licenca = dados.get("license") or ""
        if not licenca:
            problemas.append(f"npm {nome}: sem licença conhecida.")
        elif not compativel(licenca):
            problemas.append(f"npm {nome}: licença {licenca!r} não está na lista de compatíveis.")
        textos = []
        pasta = MODULOS_NPM / nome
        if pasta.is_dir():
            for arquivo in sorted(pasta.iterdir()):
                if arquivo.is_file() and re.match(r"(LICEN[CS]E|COPYING|NOTICE)", arquivo.name, re.I):
                    textos.append((arquivo.name, arquivo.read_text(encoding="utf-8", errors="replace").strip()))
        onde = "interface (instalador e Docker)"
        if nome.startswith("@fontsource/"):
            onde = "fontes da interface (instalador e Docker)"
        componentes.append(Componente(nome, dados.get("version", ""), licenca, onde,
                                      f"https://www.npmjs.com/package/{nome}", textos))
    return componentes, problemas


def componentes_extras() -> tuple[list[Componente], list[str]]:
    """Runtime, bibliotecas nativas e pacotes de outros sistemas."""
    problemas = []
    extras = [Componente(**vars(item)) for item in EXTRAS]
    for item in extras:
        if item.nome not in DE_SISTEMA and not compativel(item.licenca):
            problemas.append(f"{item.nome}: licença {item.licenca!r} não está na lista de compatíveis.")
        if item.nome == "CPython":
            arquivo = Path(sys.base_prefix) / "LICENSE.txt"
            if arquivo.is_file():
                item.textos = [("LICENSE.txt", arquivo.read_text(encoding="utf-8", errors="replace").strip())]
    return extras, problemas


def _bloco(texto: str) -> str:
    cerca = "````" if "```" in texto else "```"
    return f"{cerca}text\n{texto}\n{cerca}"


def gerar_markdown(python: list[Componente], npm: list[Componente], extras: list[Componente]) -> str:
    """Tabela de resumo e, depois, os textos de licença de cada componente."""
    linhas = [
        "# Avisos de terceiros / Third-party notices",
        "",
        "O Skyle é distribuído sob a AGPL-3.0-or-later (veja `LICENSE`). O instalador e a imagem "
        "Docker levam os componentes abaixo, cada um sob a própria licença, todas compatíveis "
        "com a AGPL-3.0-or-later. Gerado por `scripts/licencas_terceiros.py --gerar`; não edite à mão.",
        "",
        "Skyle is distributed under the AGPL-3.0-or-later (see `LICENSE`). The installer and the "
        "Docker image include the components below, each under its own license, all compatible "
        "with the AGPL-3.0-or-later. Generated by `scripts/licencas_terceiros.py --gerar`; do not edit.",
        "",
        "## Notas de compatibilidade / Compatibility notes",
        "",
        "- **pystray (LGPL-3.0).** A LGPL-3.0 permite combinar a biblioteca com um programa sob a "
        "AGPL-3.0. O instalador roda em modo pasta, e o pystray vai como arquivos `.py` soltos em "
        "`_internal/pystray/`, que quem usa pode trocar por outra versão; o código-fonte de todo o "
        "Skyle também está disponível, como pede a AGPL.",
        "- **PyGObject e pycairo (LGPL-2.1).** Só no AppImage do Linux; a LGPL-2.1 permite a "
        "combinação e o uso sob a GPL/AGPL versão 3.",
        "- **PyInstaller.** O bootloader é GPL-2.0-or-later com uma exceção que permite distribuir "
        "o executável gerado sob outra licença.",
        "- **Apache-2.0** (cryptography, python-multipart, OpenSSL, opentelemetry-api) é compatível "
        "com a GPL/AGPL versão 3.",
        "- **git** na imagem Docker é um programa separado (agregação), sob a GPL-2.0.",
        "",
        "## Resumo / Summary",
        "",
        "| Componente | Versão | Licença (SPDX) | Onde vai |",
        "| --- | --- | --- | --- |",
    ]
    todos = python + npm + extras
    for item in todos:
        linhas.append(f"| {item.nome} | {item.versao} | {item.licenca} | {item.onde} |")
    linhas += ["", "## Textos das licenças / License texts", ""]
    for item in todos:
        linhas += [f"### {item.nome} {item.versao}", "", f"Licença: `{item.licenca}`. Onde vai: {item.onde}."]
        if item.url:
            linhas.append(f"Fonte: <{item.url}>")
        if item.nota:
            linhas += ["", item.nota]
        for nome, texto in item.textos:
            linhas += ["", f"`{nome}`:", "", _bloco(texto)]
        linhas.append("")
    return "\n".join(linhas).rstrip() + "\n"


def conferir_avisos(texto: str, componentes: list[Componente]) -> list[str]:
    """Todo componente precisa aparecer na tabela do THIRD-PARTY-NOTICES.md."""
    presentes = set(re.findall(r"^\| (.+?) \| ", texto, re.MULTILINE))
    return [f"{item.nome}: não está no THIRD-PARTY-NOTICES.md; rode --gerar."
            for item in componentes if item.nome not in presentes]


def main() -> int:
    """Confere (padrão) ou regrava os avisos."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--gerar", action="store_true")
    args = parser.parse_args()
    python, p1 = componentes_python()
    npm, p2 = componentes_npm()
    extras, p3 = componentes_extras()
    problemas = p1 + p2 + p3
    if args.gerar and not problemas:
        AVISOS.write_text(gerar_markdown(python, npm, extras), encoding="utf-8", newline="\n")
        print(f"THIRD-PARTY-NOTICES.md: {len(python) + len(npm) + len(extras)} componentes.")
    elif not args.gerar:
        texto = AVISOS.read_text(encoding="utf-8") if AVISOS.is_file() else ""
        problemas += conferir_avisos(texto, python + npm)
    for problema in problemas:
        print(f"Licença: {problema}")
    if problemas:
        return 1
    if not args.gerar:
        print(f"Licenças: {len(python)} pacotes Python e {len(npm)} npm conferidos, todos compatíveis.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
