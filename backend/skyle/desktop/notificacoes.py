# SPDX-License-Identifier: AGPL-3.0-or-later
"""Avisos nativos e contagem da bandeja no desktop (fase 24, #135).

A cada passada (alguns segundos, ou logo depois de salvar as preferências), lê no banco
o que é novo pelas regras de `skyle.avisos`, transforma em texto no idioma do sistema e
entrega à plataforma (toast do Windows, Central de Notificações do macOS ou
`notify-send` no Linux). A contagem de cards em testes vai para o ícone da bandeja em
toda passada, com os avisos ligados ou não.
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

from sqlmodel import Session

from skyle import avisos
from skyle.desktop import plataforma, textos

logger = logging.getLogger("skyle.desktop")

INTERVALO = 20.0
_AGENTES = {
    "claude": "Claude", "codex": "Codex", "antigravity": "Antigravity", "voce": None, "sistema": None,
}


def _agente(nome: str | None) -> str | None:
    if not nome:
        return None
    return _AGENTES.get(nome, nome.capitalize())


def _corpo_do_card(aviso: avisos.Aviso) -> str:
    partes = [aviso.projeto, aviso.titulo, _agente(aviso.agente)]
    return " · ".join(parte for parte in partes if parte)


def _corpo_do_grupo(aviso: avisos.Aviso) -> str:
    partes = [", ".join(aviso.projetos), _agente(aviso.agente)]
    return " · ".join(parte for parte in partes if parte)


def formatar(  # pylint: disable=too-many-return-statements
    aviso: avisos.Aviso, lingua: str
) -> tuple[str, str]:
    """Título e texto do aviso. Só dados do Skyle: card, projeto, agente, versão."""

    def t(chave: str, **parametros: object) -> str:
        return textos.texto(chave, lingua, **parametros)

    varios = aviso.quantidade > 1
    sufixo = "_varios" if varios else ""
    corpo = _corpo_do_grupo(aviso) if varios else _corpo_do_card(aviso)
    if aviso.categoria == "testes":
        return t(f"aviso_testes{sufixo}", numero=aviso.numero, quantidade=aviso.quantidade), corpo
    if aviso.categoria == "bug":
        chave = "aviso_bug_corrigido" if aviso.motivo == "corrigido" else "aviso_bug_aberto"
        return t(chave + sufixo, numero=aviso.numero, quantidade=aviso.quantidade), corpo
    if aviso.categoria == "versao":
        return t(f"aviso_versao{sufixo}", versao=aviso.versao, quantidade=aviso.quantidade), corpo
    if aviso.categoria == "alertas":
        if aviso.motivo == "backup":
            return t("aviso_backup"), t("corpo_backup")
        chave = "aviso_insight" if aviso.motivo == "insight" else "aviso_changelog"
        return t(chave + sufixo, quantidade=aviso.quantidade), corpo
    if aviso.categoria == "semana":
        return t("aviso_semana"), t(
            "corpo_semana", concluidos=aviso.concluidos or 0, em_testes=aviso.em_testes or 0
        )
    return t("aviso_teste"), t("corpo_teste")


def acoes(aviso: avisos.Aviso, lingua: str) -> list[plataforma.Acao]:
    """Revisar (ou Abrir, nos alertas) e Dispensar."""
    principal = (
        plataforma.Acao("revisar", textos.texto("acao_revisar", lingua))
        if aviso.revisar
        else plataforma.Acao("abrir", textos.texto("acao_abrir", lingua))
    )
    return [principal, plataforma.Acao("dispensar", textos.texto("acao_dispensar", lingua))]


class Notificador:  # pylint: disable=too-many-instance-attributes
    """Laço dos avisos do aplicativo; o servidor o vê como `app.state.notificador`."""

    def __init__(
        self,
        engine: Callable[[], object | None],
        lingua: str,
        *,
        em_foco: Callable[[], bool],
        ao_agir: Callable[[str], None],
        ao_contar: Callable[[int], None],
        icone: Path | None = None,
    ) -> None:
        self._engine = engine
        self._lingua = lingua
        self._em_foco = em_foco
        self._ao_agir = ao_agir
        self._ao_contar = ao_contar
        self._icone = icone
        self._acordar = threading.Event()
        self._parar = threading.Event()
        self._trava = threading.Lock()
        self.sistema = plataforma.atual().nome

    # ----- Chamados pela API -----

    def preferencias_mudaram(self) -> None:
        """Roda a próxima passada já (a chave geral e a bandeja reagem na hora)."""
        self._acordar.set()

    def testar(self, aviso: avisos.Aviso) -> bool:
        """"Enviar um aviso de teste": mostra agora, sem passar pelos filtros."""
        return self.mostrar(aviso)

    # ----- Laço -----

    def mostrar(self, aviso: avisos.Aviso) -> bool:
        """Entrega um aviso à plataforma."""
        titulo, corpo = formatar(aviso, self._lingua)
        try:
            return plataforma.atual().notificar(
                titulo, corpo, acoes(aviso, self._lingua), self._ao_agir, self._icone
            )
        except Exception:  # pylint: disable=broad-exception-caught
            logger.exception("aviso nativo falhou")
            return False

    def passada(self, agora: datetime | None = None) -> avisos.Ciclo | None:
        """Uma passada de `skyle.avisos.ciclo`, com os avisos mostrados e a bandeja em dia."""
        engine = self._engine()
        if engine is None:
            return None
        with self._trava, Session(engine) as sessao:
            resultado = avisos.ciclo(
                sessao,
                agora or datetime.now(UTC),
                em_foco=self._em_foco(),
                fuso=datetime.now().astimezone().tzinfo,
            )
        for aviso in resultado.mostrar:
            # Só a categoria e a quantidade no log: o texto do aviso fica fora dele.
            logger.info("aviso: %s (%s)", aviso.categoria, aviso.quantidade)
            self.mostrar(aviso)
        if resultado.retidos:
            logger.info("avisos segurados pelo silêncio: %s", resultado.retidos)
        try:
            self._ao_contar(resultado.em_testes)
        except Exception:  # pylint: disable=broad-exception-caught
            logger.info("a bandeja não aceitou a contagem")
        return resultado

    def laco(self) -> None:
        """Roda até `parar()`; uma falha numa passada não derruba as seguintes."""
        while not self._parar.is_set():
            try:
                self.passada()
            except Exception:  # pylint: disable=broad-exception-caught
                logger.exception("passada dos avisos falhou")
            self._acordar.wait(INTERVALO)
            self._acordar.clear()

    def iniciar(self) -> None:
        """Laço numa thread de fundo."""
        threading.Thread(target=self.laco, name="skyle-avisos", daemon=True).start()

    def parar(self) -> None:
        """Encerra o laço."""
        self._parar.set()
        self._acordar.set()
