# SPDX-License-Identifier: AGPL-3.0-or-later
"""Configuração do servidor, lida de variáveis de ambiente."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from skyle import config_desktop
from skyle.caminhos import RaizMontada

PORTA_PADRAO = 8420
# Como o Skyle foi iniciado: "servidor" (Docker ou `python -m skyle`, tudo pelas
# variáveis SKYLE_*) ou "desktop" (pastas nativas, configuradas na interface).
MODO_SERVIDOR = "servidor"
MODO_DESKTOP = "desktop"
_RAIZ_REPOSITORIO = Path(__file__).resolve().parents[2]


# Um campo por variável SKYLE_*; agrupar só esconderia a configuração.
@dataclass(frozen=True)
class Ambiente:  # pylint: disable=too-many-instance-attributes
    """Caminhos e endereço do servidor.

    Por padrão escuta só em 127.0.0.1. No container, o Dockerfile usa
    0.0.0.0 e o docker-compose publica a porta apenas em 127.0.0.1.
    """

    data_dir: Path
    static_dir: Path
    host: str = "127.0.0.1"
    port: int = PORTA_PADRAO
    # Pasta raiz dos projetos no container (ex.: /projetos) e o caminho
    # correspondente no host (ex.: C:/Projetos), para converter um no outro.
    raiz_projetos: Path | None = None
    raiz_host: str | None = None
    # README.md servido em /README.md (link da seção "Sobre").
    readme: Path | None = None
    # Segundos entre as varreduras do git dos projetos com pasta; 0 desliga.
    intervalo_git: int = 60
    # Pastas das fontes de uso montadas no container (somente leitura); None = desligada.
    fonte_claude: Path | None = None
    fonte_codex: Path | None = None
    fonte_ai_memory: Path | None = None
    # Segundos entre as coletas de tokens; 0 desliga.
    intervalo_uso: int = 60
    # Pasta dos pacotes de backup (no container, a pasta do host montada) e o caminho
    # dela no host, só para mostrar. Sem ela, `backups/` dentro da pasta de dados.
    backup_dir: Path | None = None
    backup_host: str | None = None
    # Backup diário e na inicialização; desligado por padrão para os testes.
    backup_automatico: bool = False
    # Verificação diária de atualização pelas releases; desligada por padrão para os testes.
    verificar_atualizacao: bool = False
    modo: str = MODO_SERVIDOR
    # Portas pelas quais o navegador chega ao Skyle (cabeçalho Host). No Docker, a porta
    # publicada no computador pode ser outra (SKYLE_PORTA_PUBLICA); vazio = só `port`.
    portas_publicas: tuple[int, ...] = ()

    @property
    def hosts_aceitos(self) -> frozenset[str]:
        """`127.0.0.1:<porta>` e `localhost:<porta>`: o resto é recusado (DNS rebinding)."""
        portas = {self.port, *self.portas_publicas}
        return frozenset(
            f"{nome}:{porta}" for nome in ("127.0.0.1", "localhost") for porta in portas
        )

    @property
    def desktop(self) -> bool:
        """Se é a versão desktop (caminhos nativos, sem conversão de container)."""
        return self.modo == MODO_DESKTOP

    @property
    def pasta_logs(self) -> Path:
        """Logs do desktop; no Docker o log é a saída do container."""
        return self.data_dir / "logs"

    @property
    def raiz(self) -> RaizMontada | None:
        """Pasta raiz montada; None quando não configurada."""
        if self.raiz_projetos is None:
            return None
        return RaizMontada(container=self.raiz_projetos, host=self.raiz_host)

    @property
    def db_path(self) -> Path:
        """Arquivo do banco SQLite."""
        return self.data_dir / "skyle.db"

    @property
    def db_url(self) -> str:
        """URL do banco para o SQLAlchemy."""
        return f"sqlite:///{self.db_path.as_posix()}"

    @classmethod
    def carregar(cls, modo: str = MODO_SERVIDOR) -> Ambiente:
        """Monta o ambiente: o único ponto em que o desktop e o Docker diferem.

        No modo servidor (Docker), tudo vem das variáveis SKYLE_*. No desktop, a pasta de
        dados é a do usuário do sistema e as demais pastas vêm de `desktop.json`, como
        caminhos nativos: a pasta raiz é a mesma para ler e para abrir no editor.
        """
        if modo == MODO_DESKTOP:
            return cls._carregar_desktop()
        return cls(
            data_dir=Path(os.environ.get("SKYLE_DATA_DIR", "data")),
            static_dir=Path(
                os.environ.get(
                    "SKYLE_STATIC_DIR", _RAIZ_REPOSITORIO / "frontend" / "dist"
                )
            ),
            host=os.environ.get("SKYLE_HOST", "127.0.0.1"),
            port=int(os.environ.get("SKYLE_PORT", str(PORTA_PADRAO))),
            raiz_projetos=Path(raiz) if (raiz := os.environ.get("SKYLE_RAIZ_PROJETOS")) else None,
            raiz_host=os.environ.get("SKYLE_RAIZ_HOST") or None,
            readme=Path(os.environ.get("SKYLE_README", _RAIZ_REPOSITORIO / "README.md")),
            intervalo_git=int(os.environ.get("SKYLE_INTERVALO_GIT", "60")),
            fonte_claude=_pasta_opcional("SKYLE_USO_CLAUDE"),
            fonte_codex=_pasta_opcional("SKYLE_USO_CODEX"),
            fonte_ai_memory=_pasta_opcional("SKYLE_USO_AI_MEMORY"),
            intervalo_uso=int(os.environ.get("SKYLE_INTERVALO_USO", "60")),
            backup_dir=_pasta_opcional("SKYLE_BACKUP_DIR"),
            backup_host=os.environ.get("SKYLE_BACKUP_HOST", "").strip() or None,
            backup_automatico=os.environ.get("SKYLE_BACKUP_AUTOMATICO", "1").strip() != "0",
            verificar_atualizacao=_ligada("SKYLE_VERIFICAR_ATUALIZACAO"),
            portas_publicas=_portas("SKYLE_PORTA_PUBLICA"),
        )

    @classmethod
    def _carregar_desktop(cls) -> Ambiente:
        data_dir = config_desktop.pasta_de_dados()
        pastas = config_desktop.ler_pastas(data_dir)
        pacote = config_desktop.pasta_do_pacote()
        static = pacote / "static"
        if not (static / "index.html").is_file():
            static = pacote / "frontend" / "dist"
        return cls(
            data_dir=data_dir,
            static_dir=static,
            raiz_projetos=Path(pastas.raiz_projetos) if pastas.raiz_projetos else None,
            # Caminho nativo: o "host" é a própria pasta, então não há conversão.
            raiz_host=pastas.raiz_projetos or None,
            readme=pacote / "README.md",
            intervalo_git=int(os.environ.get("SKYLE_INTERVALO_GIT", "60")),
            fonte_claude=Path(pastas.fonte_claude) if pastas.fonte_claude else None,
            fonte_codex=Path(pastas.fonte_codex) if pastas.fonte_codex else None,
            fonte_ai_memory=Path(pastas.fonte_ai_memory) if pastas.fonte_ai_memory else None,
            intervalo_uso=int(os.environ.get("SKYLE_INTERVALO_USO", "60")),
            backup_dir=Path(pastas.pasta_backup) if pastas.pasta_backup else None,
            backup_host=pastas.pasta_backup or None,
            backup_automatico=os.environ.get("SKYLE_BACKUP_AUTOMATICO", "1").strip() != "0",
            verificar_atualizacao=_ligada("SKYLE_VERIFICAR_ATUALIZACAO"),
            # A mesma porta em que o aplicativo sobe o servidor (SKYLE_PORT só nos testes).
            port=int(os.environ.get("SKYLE_PORT", str(PORTA_PADRAO))),
            modo=MODO_DESKTOP,
        )

    @property
    def fontes_de_uso(self) -> dict[str, Path | None]:
        """Pasta de cada fonte de uso; None quando a variável não foi definida."""
        return {
            "claude": self.fonte_claude,
            "codex": self.fonte_codex,
            "ai-memory": self.fonte_ai_memory,
        }


def _pasta_opcional(variavel: str) -> Path | None:
    valor = os.environ.get(variavel, "").strip()
    return Path(valor) if valor else None


def _ligada(variavel: str) -> bool:
    """Ligada por padrão; "0" desliga."""
    return os.environ.get(variavel, "1").strip() != "0"


def _portas(variavel: str) -> tuple[int, ...]:
    """Lista de portas separadas por vírgula; valores inválidos são ignorados."""
    portas = []
    for parte in os.environ.get(variavel, "").split(","):
        parte = parte.strip()
        if parte.isdigit() and 0 < int(parte) < 65536:
            portas.append(int(parte))
    return tuple(portas)
