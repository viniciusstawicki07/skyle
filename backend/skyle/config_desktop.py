# SPDX-License-Identifier: AGPL-3.0-or-later
"""Pastas da versão desktop: dados do usuário do sistema e caminhos nativos.

No Docker, tudo vem das variáveis SKYLE_* (do `.env`) e a pasta raiz é convertida entre o
caminho do host e o do container. No desktop não há container: a pasta raiz, as fontes de
uso e a pasta de backup são caminhos nativos escolhidos em Configurações e gravados em
`desktop.json`, dentro da pasta de dados. O arquivo fica fora do banco de propósito: os
caminhos são desta máquina e não devem viajar num backup nem numa importação.
"""

from __future__ import annotations

import json
import os
import sys
from dataclasses import asdict, dataclass, fields
from pathlib import Path

NOME_APP = "Skyle"
ARQUIVO_CONFIG = "desktop.json"


@dataclass(frozen=True)
class PastasDesktop:
    """Caminhos configuráveis em Configurações; vazio = desligado."""

    raiz_projetos: str = ""
    fonte_claude: str = ""
    fonte_codex: str = ""
    fonte_ai_memory: str = ""
    pasta_backup: str = ""

    @classmethod
    def campos(cls) -> tuple[str, ...]:
        """Nomes dos campos, na ordem da tela."""
        return tuple(campo.name for campo in fields(cls))


class PastaInvalida(ValueError):
    """Caminho relativo ou que não é uma pasta existente; mensagem de uma linha."""


def pasta_de_dados() -> Path:
    """Pasta de dados do usuário do sistema (ou SKYLE_DATA_DIR, para testes).

    Windows: %LOCALAPPDATA%\\Skyle; macOS: ~/Library/Application Support/Skyle;
    Linux: ~/.local/share/Skyle (ou $XDG_DATA_HOME/Skyle).
    """
    definida = os.environ.get("SKYLE_DATA_DIR", "").strip()
    if definida:
        return Path(definida)
    # Importado aqui: só o desktop precisa do platformdirs.
    from platformdirs import user_data_dir  # pylint: disable=import-outside-toplevel

    return Path(user_data_dir(NOME_APP, appauthor=False, roaming=False))


def pasta_do_pacote() -> Path:
    """Onde ficam os arquivos que acompanham o executável (interface e README).

    PyInstaller: `sys._MEIPASS`; Nuitka standalone: a pasta do executável; no código:
    a raiz do repositório.
    """
    congelado = getattr(sys, "_MEIPASS", None)
    if congelado:
        return Path(congelado)
    if getattr(sys, "frozen", False) or "__compiled__" in globals():
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[2]


def ler_pastas(data_dir: Path) -> PastasDesktop:
    """Lê `desktop.json`; arquivo ausente ou ilegível = tudo desligado."""
    arquivo = data_dir / ARQUIVO_CONFIG
    try:
        bruto = json.loads(arquivo.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return PastasDesktop()
    if not isinstance(bruto, dict):
        return PastasDesktop()
    valores = {
        campo: str(bruto.get(campo) or "").strip()
        for campo in PastasDesktop.campos()
        if isinstance(bruto.get(campo, ""), str)
    }
    return PastasDesktop(**valores)


def pastas_sugeridas(ambiente) -> dict[str, str]:
    """Pastas deste Skyle que um backup leva como sugestão para outro computador (#124).

    No desktop, as de Configurações › Pastas; no Docker, só as que têm o caminho no
    computador (a pasta raiz e a dos backups), já que as fontes de uso ficam montadas
    em caminhos do container. Pastas vazias ficam de fora.
    """
    if ambiente.desktop:
        valores = asdict(ler_pastas(ambiente.data_dir))
    else:
        valores = {
            "raiz_projetos": ambiente.raiz_host or "",
            "pasta_backup": ambiente.backup_host or "",
        }
    campos = PastasDesktop.campos()
    return {campo: texto for campo, texto in valores.items() if campo in campos and texto}


def pastas_para_confirmar(manifesto: dict, data_dir: Path) -> dict[str, str]:
    """Das pastas sugeridas por um pacote, as que existem neste computador e mudariam algo.

    Pacotes sem a sugestão (os mais antigos) devolvem nada. Nada é gravado aqui: a
    interface pergunta antes de usar.
    """
    sugeridas = manifesto.get("pastas_sugeridas")
    if not isinstance(sugeridas, dict):
        return {}
    atuais = asdict(ler_pastas(data_dir))
    confirmar = {}

    def mesma(a: str, b: str) -> bool:
        # Nome curto (VINICI~1), barras e maiúsculas no Windows apontam para a mesma pasta.
        return bool(b) and os.path.normcase(os.path.realpath(a)) == os.path.normcase(
            os.path.realpath(b)
        )

    for campo in PastasDesktop.campos():
        texto = sugeridas.get(campo)
        if not isinstance(texto, str) or not texto.strip():
            continue
        caminho = Path(os.path.expanduser(texto.strip()))
        if caminho.is_absolute() and caminho.is_dir() and not mesma(str(caminho), atuais[campo]):
            confirmar[campo] = str(caminho)
    return confirmar


def validar_pastas(pastas: PastasDesktop) -> PastasDesktop:
    """Caminhos absolutos de pastas existentes; vazio continua vazio."""
    limpos: dict[str, str] = {}
    for campo in PastasDesktop.campos():
        texto = getattr(pastas, campo).strip()
        if texto:
            caminho = Path(os.path.expanduser(texto))
            if not caminho.is_absolute():
                raise PastaInvalida(f"{campo}: use um caminho completo")
            if not caminho.is_dir():
                raise PastaInvalida(f"{campo}: a pasta não existe")
            texto = str(caminho)
        limpos[campo] = texto
    return PastasDesktop(**limpos)


def gravar_pastas(data_dir: Path, pastas: PastasDesktop) -> None:
    """Grava `desktop.json` de uma vez (arquivo temporário e troca)."""
    data_dir.mkdir(parents=True, exist_ok=True)
    destino = data_dir / ARQUIVO_CONFIG
    temporario = destino.with_suffix(".tmp")
    temporario.write_text(
        json.dumps(asdict(pastas), ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    os.replace(temporario, destino)
