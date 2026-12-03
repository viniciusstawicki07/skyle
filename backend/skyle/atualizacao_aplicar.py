# SPDX-License-Identifier: AGPL-3.0-or-later
"""O clique em "Atualizar": baixar, conferir, fazer backup e entregar ao instalador.

Roda numa thread e expõe o progresso para a interface consultar. Quem sabe instalar é o
aplicativo desktop (`app.state.instalar_atualizacao`), que conhece o sistema; aqui fica
só a ordem dos passos, que é a mesma em todos:

1. baixa o instalador da plataforma e o SHA256SUMS da mesma release;
2. confere o SHA-256 (se não conferir, apaga o arquivo e para);
3. faz um backup no formato atual;
4. entrega o instalador ao aplicativo, que fecha o servidor e a janela, roda o instalador
   em modo silencioso e reabre o Skyle (ou, no macOS, abre o `.dmg` com instruções).
"""

from __future__ import annotations

import logging
import shutil
import threading
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from pydantic import BaseModel

from skyle.atualizacao import ErroAtualizacao, Fonte, baixar_conferido
from skyle.backup.pacote import ErroPacote
from skyle.backup.servico import BackupOcupado

logger = logging.getLogger("skyle")

PARADO = "parado"
BAIXANDO = "baixando"
BACKUP = "backup"
INSTALANDO = "instalando"
INSTRUCOES = "instrucoes"
ERRO = "erro"
MOTIVO_BACKUP = "antes-de-atualizar"


class Progresso(BaseModel):
    """Fase atual e, no fim, o erro ou as instruções a mostrar."""

    fase: str = PARADO
    versao: str | None = None
    erro: str | None = None
    instrucoes: str | None = None
    arquivo: str | None = None


@dataclass(frozen=True)
class Entrega:
    """O que o aplicativo devolve depois de receber o instalador."""

    fechar: bool
    instrucoes: str | None = None


class Aplicador:
    """Uma atualização por vez."""

    def __init__(
        self,
        pasta: Path,
        fazer_backup: Callable[[str], object],
        instalar: Callable[[Path], Entrega],
        fonte: Fonte | None = None,
    ) -> None:
        self.pasta = pasta
        self._fazer_backup = fazer_backup
        self._instalar = instalar
        self._fonte = fonte
        self._trava = threading.Lock()
        self.progresso = Progresso()

    @property
    def ocupado(self) -> bool:
        """Se há uma atualização em andamento."""
        return self.progresso.fase in (BAIXANDO, BACKUP, INSTALANDO)

    def iniciar(self, release: dict, padrao: str) -> bool:
        """Começa numa thread; False se já houver uma em andamento."""
        with self._trava:
            if self.ocupado:
                return False
            self.progresso = Progresso(fase=BAIXANDO, versao=release.get("versao"))
        threading.Thread(
            target=self.executar, args=(release, padrao), name="skyle-atualizacao", daemon=True
        ).start()
        return True

    def executar(self, release: dict, padrao: str) -> Progresso:
        """Os quatro passos, em ordem; qualquer falha para tudo e não instala nada."""
        versao = release.get("versao")
        self.progresso = Progresso(fase=BAIXANDO, versao=versao)
        pasta = self.pasta / "atualizacoes"
        shutil.rmtree(pasta, ignore_errors=True)  # sobras de uma tentativa anterior
        try:
            arquivo = baixar_conferido(release, padrao, pasta, self._fonte)
        except ErroAtualizacao as erro:
            return self._falhar(versao, str(erro))
        self.progresso = Progresso(fase=BACKUP, versao=versao, arquivo=arquivo.name)
        try:
            self._fazer_backup(MOTIVO_BACKUP)
        except (BackupOcupado, ErroPacote, OSError) as erro:
            arquivo.unlink(missing_ok=True)
            return self._falhar(versao, f"backup antes de atualizar falhou: {erro}")
        self.progresso = Progresso(fase=INSTALANDO, versao=versao, arquivo=arquivo.name)
        try:
            entrega = self._instalar(arquivo)
        except OSError as erro:
            return self._falhar(versao, f"não foi possível abrir o instalador: {erro}")
        if entrega.instrucoes:
            self.progresso = Progresso(
                fase=INSTRUCOES, versao=versao, arquivo=str(arquivo), instrucoes=entrega.instrucoes
            )
        return self.progresso

    def _falhar(self, versao: str | None, mensagem: str) -> Progresso:
        logger.warning("Atualização para %s interrompida: %s", versao, mensagem)
        self.progresso = Progresso(fase=ERRO, versao=versao, erro=mensagem)
        return self.progresso
