# SPDX-License-Identifier: AGPL-3.0-or-later
"""Detecção do que já existe numa pasta de projeto.

Usada pela interface (pasta raiz montada) e pelo `skyle init` (pasta atual):
remoto do git, stack (define o tipo da ilha), versão do manifesto, última tag,
CHANGELOG, AGENTS.md, CLAUDE.md, `.ai-memory.toml` e `.skyle.toml`.

Multirepo (fase 15): numa pasta que não é repositório, procura repositórios git em até
dois níveis abaixo, para sugerir cadastrá-los como componentes. Só lista nomes de pastas
e lê o git, o CHANGELOG, os manifestos e o `.skyle.toml` de cada um: nenhum outro
arquivo é aberto.
"""

from __future__ import annotations

import json
import re
import tomllib
import unicodedata
from pathlib import Path

from pydantic import BaseModel

from skyle import git
from skyle.changelog import secao_aberta
from skyle.arquivos import (
    Arquivo,
    importa_agents,
    ler_texto,
    planejar_todos,
    slug_no_agents,
)
from skyle.models import TipoProjeto

# Prioridade quando a pasta mistura stacks: o tipo mais específico vence.
_PRIORIDADE = [
    TipoProjeto.REVERSE,
    TipoProjeto.JOGO,
    TipoProjeto.MOBILE,
    TipoProjeto.DESKTOP,
    TipoProjeto.INFRA,
    TipoProjeto.WEB,
]

# Pacote → (nome exibido, tipo de ilha ou None quando não define o tipo)
_PYTHON = {
    "fastapi": ("FastAPI", TipoProjeto.WEB),
    "django": ("Django", TipoProjeto.WEB),
    "flask": ("Flask", TipoProjeto.WEB),
    "streamlit": ("Streamlit", TipoProjeto.WEB),
    "pyside6": ("PySide6", TipoProjeto.DESKTOP),
    "pyqt6": ("PyQt6", TipoProjeto.DESKTOP),
    "pyqt5": ("PyQt5", TipoProjeto.DESKTOP),
    "customtkinter": ("CustomTkinter", TipoProjeto.DESKTOP),
    "kivy": ("Kivy", TipoProjeto.MOBILE),
    "frida": ("Frida", TipoProjeto.REVERSE),
    "capstone": ("Capstone", TipoProjeto.REVERSE),
    "angr": ("angr", TipoProjeto.REVERSE),
    "pwntools": ("pwntools", TipoProjeto.REVERSE),
    "lief": ("LIEF", TipoProjeto.REVERSE),
    "r2pipe": ("radare2", TipoProjeto.REVERSE),
    "pygame": ("pygame", TipoProjeto.JOGO),
    "arcade": ("Arcade", TipoProjeto.JOGO),
    "ansible": ("Ansible", TipoProjeto.INFRA),
}
_NODE = {
    "react-native": ("React Native", TipoProjeto.MOBILE),
    "expo": ("Expo", TipoProjeto.MOBILE),
    "electron": ("Electron", TipoProjeto.DESKTOP),
    "@tauri-apps/api": ("Tauri", TipoProjeto.DESKTOP),
    "next": ("Next.js", TipoProjeto.WEB),
    "react": ("React", TipoProjeto.WEB),
    "vue": ("Vue", TipoProjeto.WEB),
    "svelte": ("Svelte", TipoProjeto.WEB),
    "@angular/core": ("Angular", TipoProjeto.WEB),
    "express": ("Express", TipoProjeto.WEB),
    "phaser": ("Phaser", TipoProjeto.JOGO),
    "aws-cdk-lib": ("AWS CDK", TipoProjeto.INFRA),
    "@pulumi/pulumi": ("Pulumi", TipoProjeto.INFRA),
}
# Arquivos de ferramentas de engenharia reversa (Ghidra, IDA, Binary Ninja).
_EXTENSOES_REVERSE = {".gpr", ".i64", ".idb", ".bndb"}
_NOMES_CHANGELOG = ("CHANGELOG.md", "changelog.md", "Changelog.md")
_VERSAO_PUBSPEC = re.compile(r"^version:\s*([^\s+#]+)", re.MULTILINE)
_VERSAO_CSPROJ = re.compile(r"<Version>\s*([^<\s]+)\s*</Version>")
# Arquivo VERSION: texto puro com a versão (X.Y.Z, com `v` e sufixo opcionais) na 1ª linha.
_VERSAO_PURA = re.compile(r"^\s*v?(\d+\.\d+\.\d+(?:[-+][0-9A-Za-z.-]+)?)\s*$")
# Pastas que nunca têm manifestos nem repositórios de componentes e podem ser enormes ou
# ter dados (`media/` guarda os arquivos enviados pelos usuários de um projeto Django).
_IGNORAR_NA_BUSCA = {"node_modules", "media", "venv", "dist", "build", "__pycache__"}
_PRIMEIRA_VERSAO = re.compile(r"^##\s+\[?(\d[^\]\s]*)\]?", re.MULTILINE)
_SECAO_ENTRE_COLCHETES = re.compile(r"^##\s+\[([^\]]+)\]", re.MULTILINE)


class ArquivoPrevisto(BaseModel):
    """Arquivo que pode ser criado ou completado, com a ação prevista."""

    arquivo: Arquivo
    acao: str
    motivo: str


class RepositorioDetectado(BaseModel):
    """Repositório git encontrado dentro de uma pasta que não é repositório."""

    caminho: str
    nome_sugerido: str
    tipo: TipoProjeto
    stack: str | None
    versao: str | None
    manifesto: str | None
    remoto: str | None
    changelog: bool
    componente_no_skyle: str | None = None


class Deteccao(BaseModel):
    """O que foi encontrado na pasta."""

    pasta: str
    nome_sugerido: str
    slug_sugerido: str
    git: bool
    remoto: str | None
    stack: str | None
    tipo: TipoProjeto
    versao: str | None
    manifesto: str | None
    tag: str | None
    changelog: bool
    changelog_keep: bool
    changelog_versao: str | None
    agents: bool
    agents_slug: str | None
    claude: bool
    claude_importa: bool
    ai_memory: bool
    ai_memory_workspace: str | None
    ai_memory_projeto: str | None
    skyle_slug: str | None
    arquivos: list[ArquivoPrevisto]
    repositorios: list[RepositorioDetectado] = []


def slugificar(texto: str) -> str:
    """`Bot Exemplo (v2)` → `bot-exemplo-v2`."""
    ascii_ = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_.lower()).strip("-")
    return slug[:64].strip("-") or "projeto"


def nome_de_pasta(pasta: str) -> str:
    """`bot-exemplo` → `Bot Exemplo`; nomes com maiúsculas ficam como estão."""
    nome = re.sub(r"[-_]+", " ", pasta).strip() or pasta
    return nome.title() if nome == nome.lower() else nome


def _toml(caminho: Path) -> dict:
    texto = ler_texto(caminho)
    if texto is None:
        return {}
    try:
        return tomllib.loads(texto)
    except tomllib.TOMLDecodeError:
        return {}


def _json(caminho: Path) -> dict:
    texto = ler_texto(caminho)
    if texto is None:
        return {}
    try:
        dados = json.loads(texto)
    except ValueError:
        return {}
    return dados if isinstance(dados, dict) else {}


def _pastas_de_manifesto(pasta: Path) -> list[Path]:
    """A própria pasta e as subpastas do primeiro nível (backend/, frontend/...)."""
    try:
        filhas = sorted(
            p for p in pasta.iterdir()
            if p.is_dir() and not p.name.startswith(".") and p.name.lower() not in _IGNORAR_NA_BUSCA
        )
    except OSError:
        filhas = []
    return [pasta, *filhas]


class _Coleta:
    """Acumula stacks, tipos e a primeira versão encontrada."""

    def __init__(self, raiz: Path) -> None:
        self.raiz = raiz
        self.stacks: list[str] = []
        self.tipos: set[TipoProjeto] = set()
        self.versao: str | None = None
        self.manifesto: str | None = None
        # Todos os manifestos com versão, na ordem da detecção: (caminho, versão).
        self.manifestos: dict[str, str] = {}

    def stack(self, nome: str, tipo: TipoProjeto | None = None) -> None:
        """Registra uma stack (sem repetir) e o tipo de ilha que ela indica."""
        if nome not in self.stacks:
            self.stacks.append(nome)
        if tipo is not None:
            self.tipos.add(tipo)

    def versao_de(self, valor: object, caminho: Path) -> None:
        """Guarda a versão do primeiro manifesto que tiver uma (e a de todos)."""
        if not isinstance(valor, str) or not valor.strip():
            return
        relativo = caminho.relative_to(self.raiz).as_posix()
        self.manifestos.setdefault(relativo, valor.strip())
        if self.versao is None:
            self.versao = valor.strip()
            self.manifesto = relativo

    def frameworks(self, linguagem: str, texto: str, tabela: dict) -> None:
        """Procura cada pacote da tabela como palavra inteira no texto das dependências."""
        achados = []
        for pacote, (nome, tipo) in tabela.items():
            if re.search(rf"(?<![\w-]){re.escape(pacote)}(?![\w-])", texto):
                achados.append(nome)
                self.tipos.add(tipo)
        self.stack(f"{linguagem} · {', '.join(achados)}" if achados else linguagem)


def _python(coleta: _Coleta, pasta: Path) -> None:
    pyproject = pasta / "pyproject.toml"
    nomes = ("pyproject.toml", "requirements.txt", "setup.py")
    textos = [ler_texto(pasta / nome) for nome in nomes]
    if not any(texto is not None for texto in textos):
        return
    dados = _toml(pyproject)
    coleta.versao_de(dados.get("project", {}).get("version"), pyproject)
    coleta.versao_de(dados.get("tool", {}).get("poetry", {}).get("version"), pyproject)
    texto = "\n".join(t for t in textos if t).lower()
    coleta.frameworks("Python", texto, _PYTHON)


def _node(coleta: _Coleta, pasta: Path) -> None:
    package = pasta / "package.json"
    dados = _json(package)
    if not dados and not package.is_file():
        return
    coleta.versao_de(dados.get("version"), package)
    dependencias: set[str] = set()
    for chave in ("dependencies", "devDependencies"):
        if isinstance(dados.get(chave), dict):
            dependencias |= set(dados[chave])
    achados = []
    for pacote, (nome, tipo) in _NODE.items():
        if pacote in dependencias:
            achados.append(nome)
            coleta.tipos.add(tipo)
    if "React Native" in achados and "React" in achados:
        achados.remove("React")
    coleta.stack(f"Node · {', '.join(achados)}" if achados else "Node")


def versao_pura(texto: str | None) -> str | None:
    """Versão de um arquivo VERSION: só a primeira linha, se for X.Y.Z."""
    if not texto:
        return None
    achado = _VERSAO_PURA.match(texto.splitlines()[0] if texto.splitlines() else "")
    return achado[1] if achado else None


def _outras(coleta: _Coleta, pasta: Path) -> None:
    arquivo_versao = pasta / "VERSION"
    if arquivo_versao.is_file():
        coleta.versao_de(versao_pura(ler_texto(arquivo_versao)), arquivo_versao)
    pubspec = pasta / "pubspec.yaml"
    texto = ler_texto(pubspec)
    if texto is not None:
        coleta.stack("Flutter" if "flutter" in texto else "Dart", TipoProjeto.MOBILE)
        achado = _VERSAO_PUBSPEC.search(texto)
        coleta.versao_de(achado[1] if achado else None, pubspec)
    cargo = pasta / "Cargo.toml"
    if cargo.is_file():
        dados = _toml(cargo)
        tauri = "tauri" in dados.get("dependencies", {})
        coleta.stack("Rust · Tauri" if tauri else "Rust", TipoProjeto.DESKTOP if tauri else None)
        coleta.versao_de(dados.get("package", {}).get("version"), cargo)
    if (pasta / "go.mod").is_file():
        coleta.stack("Go", TipoProjeto.WEB)
    for csproj in sorted(pasta.glob("*.csproj")):
        texto = ler_texto(csproj) or ""
        if "UseMaui" in texto:
            coleta.stack(".NET · MAUI", TipoProjeto.MOBILE)
        elif "UseWPF" in texto or "UseWindowsForms" in texto:
            coleta.stack(".NET · Windows", TipoProjeto.DESKTOP)
        else:
            coleta.stack(".NET", TipoProjeto.WEB if "Sdk.Web" in texto else None)
        achado = _VERSAO_CSPROJ.search(texto)
        coleta.versao_de(achado[1] if achado else None, csproj)
    gradle = "".join(ler_texto(pasta / nome) or "" for nome in ("build.gradle", "build.gradle.kts"))
    if "com.android" in gradle:
        coleta.stack("Android", TipoProjeto.MOBILE)
    if any(p.suffix.lower() in _EXTENSOES_REVERSE for p in pasta.glob("*.*")):
        coleta.stack("Engenharia reversa", TipoProjeto.REVERSE)
    _jogo_e_infra(coleta, pasta)


def _jogo_e_infra(coleta: _Coleta, pasta: Path) -> None:
    """Motores de jogo e infraestrutura como código, só pela existência dos arquivos."""
    if (pasta / "project.godot").is_file():
        coleta.stack("Godot", TipoProjeto.JOGO)
    if (pasta / "ProjectSettings" / "ProjectVersion.txt").is_file():
        coleta.stack("Unity", TipoProjeto.JOGO)
    if any(pasta.glob("*.uproject")):
        coleta.stack("Unreal", TipoProjeto.JOGO)
    if any(pasta.glob("*.tf")):
        coleta.stack("Terraform", TipoProjeto.INFRA)
    if (pasta / "Pulumi.yaml").is_file():
        coleta.stack("Pulumi", TipoProjeto.INFRA)
    if (pasta / "ansible.cfg").is_file():
        coleta.stack("Ansible", TipoProjeto.INFRA)


def _texto_ou_none(valor: object) -> str | None:
    return valor if isinstance(valor, str) and valor else None


def _changelog(pasta: Path) -> tuple[bool, bool, str | None]:
    for nome in _NOMES_CHANGELOG:
        texto = ler_texto(pasta / nome)
        if texto is not None:
            keep = "keepachangelog" in texto.lower() or any(
                secao_aberta(nome) for nome in _SECAO_ENTRE_COLCHETES.findall(texto)
            )
            achado = _PRIMEIRA_VERSAO.search(texto)
            return True, keep, achado[1] if achado else None
    return False, False, None


def _coletar(pasta: Path) -> _Coleta:
    coleta = _Coleta(pasta)
    for alvo in _pastas_de_manifesto(pasta):
        _python(coleta, alvo)
        _node(coleta, alvo)
        _outras(coleta, alvo)
    return coleta


def versao_do_manifesto(pasta: Path) -> tuple[str | None, str | None]:
    """Versão do primeiro manifesto encontrado e o caminho dele, relativo à pasta."""
    coleta = _coletar(pasta)
    return coleta.versao, coleta.manifesto


def manifestos(pasta: Path) -> dict[str, str]:
    """Todos os manifestos com versão (caminho relativo → versão); o primeiro é a sugestão."""
    return _coletar(pasta).manifestos


def versao_no_texto(arquivo: str, texto: str) -> str | None:
    """Versão de um manifesto a partir do conteúdo (para arquivos lidos pela API)."""
    nome = arquivo.rsplit("/", 1)[-1].lower()
    valor: object = None
    if nome in ("pyproject.toml", "cargo.toml"):
        try:
            dados = tomllib.loads(texto)
        except tomllib.TOMLDecodeError:
            return None
        secao = dados.get("project") or dados.get("package") or {}
        valor = secao.get("version") or dados.get("tool", {}).get("poetry", {}).get("version")
    elif nome == "package.json":
        try:
            dados = json.loads(texto)
        except ValueError:
            return None
        valor = dados.get("version") if isinstance(dados, dict) else None
    elif nome == "pubspec.yaml":
        achado = _VERSAO_PUBSPEC.search(texto)
        valor = achado[1] if achado else None
    elif nome.endswith(".csproj"):
        achado = _VERSAO_CSPROJ.search(texto)
        valor = achado[1] if achado else None
    elif nome == "version":
        valor = versao_pura(texto)
    return valor.strip() if isinstance(valor, str) and valor.strip() else None


_NOME_COMPONENTE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")


def _subpastas(pasta: Path) -> list[Path]:
    try:
        return sorted(
            p for p in pasta.iterdir()
            if p.is_dir() and not p.name.startswith(".") and p.name.lower() not in _IGNORAR_NA_BUSCA
        )
    except OSError:
        return []


def _eh_repositorio(pasta: Path) -> bool:
    return (pasta / ".git").exists()


def pastas_de_repositorios(pasta: Path, niveis: int = 2) -> list[Path]:
    """Repositórios git dentro da pasta, em até `niveis` níveis (sem descer num repositório)."""
    achados = []
    for filha in _subpastas(pasta):
        if _eh_repositorio(filha):
            achados.append(filha)
        elif niveis > 1:
            achados.extend(pastas_de_repositorios(filha, niveis - 1))
    return achados


def nomes_de_componentes(nomes: list[str], slug: str = "") -> list[str]:
    """Nomes curtos para os componentes: tira o prefixo comum (`catalogo-demo-backend` →
    `backend`) ou o slug do projeto; sem prefixo útil, fica o nome da pasta."""
    partes = [re.split(r"[-_.]", nome.lower()) for nome in nomes]
    comum = 0
    if len(partes) > 1:
        while all(len(p) > comum + 1 and p[comum] == partes[0][comum] for p in partes):
            comum += 1
    sugeridos = []
    for nome, pedacos in zip(nomes, partes, strict=True):
        curto = "-".join(pedacos[comum:]) if comum else nome.lower()
        if not comum and slug and curto.startswith(slug + "-") and len(curto) > len(slug) + 1:
            curto = curto[len(slug) + 1 :]
        valido = _NOME_COMPONENTE.match(curto)
        sugeridos.append(curto if valido else slugificar(nome) or "componente")
    return sugeridos


def detectar_repositorios(pasta: Path, slug: str = "") -> list[RepositorioDetectado]:
    """Repositórios de uma pasta que não é repositório, prontos para virar componentes."""
    repositorios = pastas_de_repositorios(pasta)
    nomes = nomes_de_componentes([r.name for r in repositorios], slug)
    detectados = []
    for repositorio, nome in zip(repositorios, nomes, strict=True):
        coleta = _coletar(repositorio)
        changelog, _, _ = _changelog(repositorio)
        skyle = _toml(repositorio / Arquivo.SKYLE_TOML)
        detectados.append(
            RepositorioDetectado(
                caminho=repositorio.relative_to(pasta).as_posix(),
                nome_sugerido=nome,
                tipo=next((t for t in _PRIORIDADE if t in coleta.tipos), TipoProjeto.WEB),
                stack=" + ".join(coleta.stacks) or None,
                versao=coleta.versao,
                manifesto=coleta.manifesto,
                remoto=git.remoto(repositorio),
                changelog=changelog,
                componente_no_skyle=_texto_ou_none(skyle.get("componente")),
            )
        )
    return detectados


def detectar(  # pylint: disable=too-many-locals
    pasta: Path, ai_memory: bool = True
) -> Deteccao:
    """Lê a pasta (sem alterar nada) e devolve o que encontrou."""
    coleta = _coletar(pasta)
    tipo = next((t for t in _PRIORIDADE if t in coleta.tipos), TipoProjeto.WEB)
    tem_git = (pasta / ".git").exists()
    repositorios = [] if tem_git else detectar_repositorios(pasta, slugificar(pasta.name))
    if repositorios and not coleta.stacks:
        # A pasta de cima não tem manifesto: o tipo da ilha vem do primeiro componente.
        coleta.tipos.add(repositorios[0].tipo)
    changelog, keep, versao_changelog = _changelog(pasta)
    agents = ler_texto(pasta / Arquivo.AGENTS)
    claude = ler_texto(pasta / Arquivo.CLAUDE)
    memoria = _toml(pasta / ".ai-memory.toml") if ai_memory else {}
    skyle_slug = _texto_ou_none(_toml(pasta / Arquivo.SKYLE_TOML).get("projeto"))
    agents_slug = slug_no_agents(agents) if agents else None
    slug = slugificar(
        skyle_slug or agents_slug or _texto_ou_none(memoria.get("project")) or pasta.name
    )
    nome = nome_de_pasta(pasta.name)
    return Deteccao(
        pasta=pasta.name,
        nome_sugerido=nome,
        slug_sugerido=slug,
        git=tem_git,
        remoto=git.remoto(pasta) if tem_git else None,
        stack=" + ".join(coleta.stacks) or None,
        tipo=tipo,
        versao=coleta.versao,
        manifesto=coleta.manifesto,
        tag=git.ultima_tag(pasta) if tem_git else None,
        changelog=changelog,
        changelog_keep=keep,
        changelog_versao=versao_changelog,
        agents=agents is not None,
        agents_slug=agents_slug,
        claude=claude is not None,
        claude_importa=bool(claude and importa_agents(claude)),
        ai_memory=ai_memory and (pasta / ".ai-memory.toml").is_file(),
        ai_memory_workspace=_texto_ou_none(memoria.get("workspace")),
        ai_memory_projeto=_texto_ou_none(memoria.get("project")),
        skyle_slug=skyle_slug,
        arquivos=[
            ArquivoPrevisto(arquivo=p.arquivo, acao=p.acao, motivo=p.motivo)
            for p in planejar_todos(pasta, slug, nome)
        ],
        repositorios=repositorios,
    )
