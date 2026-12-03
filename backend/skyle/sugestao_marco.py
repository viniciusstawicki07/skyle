# SPDX-License-Identifier: AGPL-3.0-or-later
"""Sugestão "A tag vX já existe. Fechar o marco?" da Visão geral (fase 23, #129).

As tags vêm do snapshot de atividade, gravado pela verificação de 60 s, então a
Visão geral não chama o git. Em projetos multirepo o snapshot guarda
`<componente> <tag>`; aqui vale só a tag.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable

from sqlmodel import Session

from skyle.api.esquemas import SugestaoMarco
from skyle.models import Marco, Projeto, SnapshotAtividade
from skyle.verificacao import sem_prefixo, ultima_tag_semver

_VERSAO_NO_NOME = re.compile(r"\bv?(\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?)\b")


def tags_do_projeto(sessao: Session, projeto: Projeto | None) -> list[str]:
    """Tags observadas na última verificação, sem o nome do componente."""
    if projeto is None:
        return []
    snapshot = sessao.get(SnapshotAtividade, projeto.id)
    if snapshot is None:
        return []
    try:
        estado = json.loads(snapshot.estado)
    except (TypeError, ValueError):
        return []
    tags = estado.get("tags", []) if isinstance(estado, dict) else []
    return [str(tag).rsplit(" ", maxsplit=1)[-1] for tag in tags if str(tag).strip()]


def _marca_das_tags(tags: list[str]) -> str:
    """Identifica o conjunto de tags: a maior SemVer ou, sem SemVer, a quantidade."""
    return ultima_tag_semver(tags) or (f"{len(tags)} tags" if tags else "")


def ultima_tag_do_projeto(sessao: Session, projeto: Projeto | None) -> str:
    """Marca gravada ao dispensar; a sugestão volta quando ela mudar (outra tag)."""
    return _marca_das_tags(tags_do_projeto(sessao, projeto))


def versao_do_marco(marco: Marco) -> str | None:
    """Versão-alvo do marco ou, sem ela, a versão escrita no nome ("1.3.0 Desktop")."""
    if marco.versao_alvo and marco.versao_alvo.strip():
        return sem_prefixo(marco.versao_alvo)
    achado = _VERSAO_NO_NOME.search(marco.nome or "")
    return achado.group(1) if achado else None


def _nome_com_versao(marco: Marco, versao: str) -> str:
    """"1.3.0 Desktop": a versão na frente quando o nome do marco não a traz."""
    return marco.nome if versao in marco.nome else f"{versao} {marco.nome}"


def sugestao_de_fechar(
    sessao: Session, projeto: Projeto, marcos: Iterable[Marco]
) -> SugestaoMarco | None:
    """Primeiro marco aberto (o atual antes) cuja tag de versão já existe."""
    tags = tags_do_projeto(sessao, projeto)
    if not tags:
        return None
    marca = _marca_das_tags(tags)
    por_versao = {sem_prefixo(tag): tag for tag in tags}
    abertos = sorted(
        (marco for marco in marcos if marco.concluido_em is None),
        key=lambda marco: (not marco.atual, marco.ordem, marco.id or 0),
    )
    for marco in abertos:
        versao = versao_do_marco(marco)
        tag = por_versao.get(versao) if versao else None
        if tag is None:
            continue
        if marco.sugestao_dispensada is not None and marco.sugestao_dispensada == marca:
            continue
        return SugestaoMarco(marco_id=marco.id, marco_nome=_nome_com_versao(marco, versao), tag=tag)
    return None
