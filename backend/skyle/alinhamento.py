# SPDX-License-Identifier: AGPL-3.0-or-later
"""Pastas dos projetos e componentes cadastrados, acertadas para o modo atual."""

from __future__ import annotations

from sqlmodel import Session, select

from skyle.caminhos import alinhar_pastas
from skyle.config import Ambiente
from skyle.models import Componente, Projeto


def alinhar_pastas_cadastradas(sessao: Session, ambiente: Ambiente) -> None:
    """Preenche o caminho que falta e acerta pastas vindas do outro modo (Docker/desktop).

    Roda na inicialização e depois de uma restauração ou importação, porque um backup do
    Docker traz `/projetos/...` e um do desktop traz caminhos nativos.
    """
    mudou = False
    for item in [*sessao.exec(select(Projeto)), *sessao.exec(select(Componente))]:
        if alinhar_pastas(item, ambiente.raiz, ambiente.desktop):
            sessao.add(item)
            mudou = True
    if mudou:
        sessao.commit()
