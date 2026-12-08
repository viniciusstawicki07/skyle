# SPDX-License-Identifier: AGPL-3.0-or-later
"""Componentes de um projeto (fase 15): um ou mais repositórios no mesmo projeto.

Todo projeto tem ao menos um componente. Num projeto de um componente só, ele espelha a
pasta, o repositório, o manifesto, a versão e o tipo do projeto (nada muda na interface).
Num projeto multirepo, a pasta do projeto é a pasta de cima, e cada componente tem a
própria pasta (ou repositório remoto), manifesto de versão, CHANGELOG e varredura de git.

`VisaoComponente` apresenta um componente com os mesmos campos que a varredura do git e a
verificação do CHANGELOG já liam do projeto (modo, pastas, repositório, manifesto).
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime

from sqlmodel import Session, col, select

from skyle.models import Card, Componente, Marco, ModoProjeto, Projeto
from skyle.leitura import normalizar

CAMPOS_ESPELHADOS = ("pasta_container", "pasta_host", "repo_url", "manifesto_versao", "versao")


@dataclass
class VisaoComponente:  # pylint: disable=too-many-instance-attributes
    """Um componente visto como projeto pela varredura e pela verificação.

    `id` é o do projeto (cards, eventos e o cache de verificação são do projeto);
    `componente_id` identifica o componente.
    """

    id: int
    componente_id: int
    nome: str
    modo: ModoProjeto
    pasta_container: str | None
    pasta_host: str | None
    repo_url: str | None
    manifesto_versao: str | None
    criado_em: datetime
    # Prefixo das citações dos cards nos commits e no CHANGELOG (o do projeto).
    prefixo_cards: str | None = None
    prefixo_cards_desde: datetime | None = None
    # "Manifestos ignorados" do projeto (JSON), relativos à pasta do componente.
    manifestos_ignorados: str = "[]"


def listar(sessao: Session, projeto_id: int) -> list[Componente]:
    """Componentes do projeto, na ordem."""
    return list(
        sessao.exec(
            select(Componente)
            .where(Componente.projeto_id == projeto_id)
            .order_by(col(Componente.ordem), col(Componente.id))
        )
    )


def listar_sem_sessao(projeto: Projeto) -> list[Componente]:
    """Componentes de um projeto ligado a uma sessão (pela sessão do próprio objeto)."""
    sessao = Session.object_session(projeto)
    return listar(sessao, projeto.id) if sessao is not None else []


def modo_do(componente: Componente, projeto: Projeto) -> ModoProjeto:
    """Pasta quando há pasta; repositório quando só há remoto; senão, o do projeto."""
    if componente.pasta_container or componente.pasta_host:
        return ModoProjeto.PASTA
    if componente.repo_url:
        return ModoProjeto.REPO
    return projeto.modo


def visao(projeto: Projeto, componente: Componente) -> VisaoComponente:
    """O componente com os campos de projeto que a varredura e a verificação usam."""
    return VisaoComponente(
        id=projeto.id,
        componente_id=componente.id,
        nome=componente.nome,
        modo=modo_do(componente, projeto),
        pasta_container=componente.pasta_container,
        pasta_host=componente.pasta_host,
        repo_url=componente.repo_url,
        manifesto_versao=componente.manifesto_versao,
        criado_em=projeto.criado_em,
        prefixo_cards=projeto.prefixo_cards,
        prefixo_cards_desde=projeto.prefixo_cards_desde,
        manifestos_ignorados=projeto.manifestos_ignorados,
    )


def garantir(sessao: Session, projeto: Projeto) -> list[Componente]:
    """Componentes do projeto; cria o componente único, espelho do projeto, se não houver."""
    componentes = listar(sessao, projeto.id)
    if componentes:
        return componentes
    unico = Componente(projeto_id=projeto.id, nome=projeto.slug, ordem=0, tipo=projeto.tipo)
    espelhar(projeto, unico)
    sessao.add(unico)
    sessao.flush()
    return [unico]


def espelhar(projeto: Projeto, componente: Componente) -> None:
    """Copia pasta, repositório, manifesto e versão do projeto para o componente único."""
    for campo in CAMPOS_ESPELHADOS:
        setattr(componente, campo, getattr(projeto, campo))
    componente.tipo = projeto.tipo


def multirepo(sessao: Session, projeto_id: int) -> bool:
    """O projeto tem mais de um componente."""
    return len(listar(sessao, projeto_id)) > 1


def sincronizar_projeto(sessao: Session, projeto: Projeto) -> None:
    """Depois de mudar componentes: o tipo da ilha vem do primeiro; com um só, o projeto
    volta a espelhar a versão e o manifesto dele."""
    componentes = listar(sessao, projeto.id)
    if not componentes:
        return
    projeto.tipo = componentes[0].tipo
    if len(componentes) == 1:
        unico = componentes[0]
        projeto.manifesto_versao = unico.manifesto_versao
        projeto.versao = unico.versao
    sessao.add(projeto)


def por_nome(sessao: Session, projeto_id: int, nome: str) -> Componente | None:
    """Componente pelo nome (sem diferenciar maiúsculas) ou pelo nome da pasta."""
    alvo = nome.strip().lower()
    for componente in listar(sessao, projeto_id):
        pastas = [componente.pasta_host, componente.pasta_container]
        finais = {normalizar(p).rsplit("/", 1)[-1] for p in pastas if p}
        if componente.nome.lower() == alvo or alvo in finais:
            return componente
    return None


def pastas_dos_componentes(sessao: Session) -> list[tuple[str, int, int]]:
    """(pasta normalizada, projeto, componente) de todos os componentes, da mais longa."""
    pastas = []
    for componente in sessao.exec(select(Componente)):
        for pasta in (componente.pasta_host, componente.pasta_container):
            if pasta:
                pastas.append((normalizar(pasta), componente.projeto_id, componente.id))
    return sorted(pastas, key=lambda item: len(item[0]), reverse=True)


def componente_do_cwd(
    cwd: str | None, pastas: list[tuple[str, int, int]]
) -> tuple[int, int] | None:
    """(projeto, componente) cuja pasta contém o cwd; None fora de qualquer componente."""
    if not cwd:
        return None
    alvo = normalizar(cwd)
    for pasta, projeto_id, componente_id in pastas:
        if alvo == pasta or alvo.startswith(pasta + "/"):
            return projeto_id, componente_id
    return None


def versoes_do_marco(marco: Marco) -> dict[int, str]:
    """Versão-alvo por componente de um marco ({id do componente: versão})."""
    try:
        dados = json.loads(marco.versoes_componentes or "{}")
    except ValueError:
        return {}
    if not isinstance(dados, dict):
        return {}
    return {
        int(chave): str(valor)
        for chave, valor in dados.items()
        if str(chave).isdigit() and isinstance(valor, str) and valor
    }


def remover(sessao: Session, projeto: Projeto, componente: Componente) -> None:
    """Remove o componente do cadastro (nunca apaga nada do disco); cards perdem a etiqueta."""
    for card in sessao.exec(select(Card).where(Card.componente_id == componente.id)):
        card.componente_id = None
        sessao.add(card)
    for marco in sessao.exec(select(Marco).where(Marco.projeto_id == projeto.id)):
        versoes = versoes_do_marco(marco)
        if versoes.pop(componente.id, None) is not None:
            marco.versoes_componentes = json.dumps({str(k): v for k, v in versoes.items()})
            sessao.add(marco)
    sessao.delete(componente)
    sessao.flush()
