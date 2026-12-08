# SPDX-License-Identifier: AGPL-3.0-or-later
"""Rotas de projetos, resumo da ilha e eventos."""

from __future__ import annotations

import json

from fastapi import APIRouter, Query, Request, Response, status
from sqlmodel import Session, col, select

from skyle import componentes as comp
from skyle import git, referencias
from skyle.api.anexos import finalizar_exclusao
from skyle.api.dependencias import (
    ProjetoDep,
    SessaoDep,
    conflito,
    invalido,
    nao_encontrado,
    registrar_acao,
)
from skyle.api.esquemas import (
    ChangelogLeitura,
    ComponenteCriar,
    ComponenteLeitura,
    EventoLeitura,
    MarcoLeitura,
    ProjetoComIlha,
    ProjetoCriar,
    ProjetoEditar,
    ProjetoLeitura,
    ResumoProjeto,
    VersaoComponente,
)
from skyle.api.marcos import marco_leitura
from skyle.estatisticas_diarias import reconstruir_diarios
from skyle.caminhos import RaizMontada, completar_pastas
from skyle.changelog import ler_changelog
from skyle.commits import pasta_do_projeto
from skyle.uso import religar
from skyle.models import (
    Anexo,
    Ator,
    Card,
    Coluna,
    Componente,
    Evento,
    Marco,
    ModoProjeto,
    Projeto,
    TipoCard,
    Workspace,
    agora,
)
from skyle.arquivos import ler_texto
from skyle.preferencias import memoria_do_projeto, memoria_global, pipeline_do_projeto
from skyle.regras import EstadoIlha, estado_ilha
from skyle.sugestao_marco import sugestao_de_fechar

_NOMES_CHANGELOG = ("CHANGELOG.md", "changelog.md", "Changelog.md")

router = APIRouter(prefix="/projetos", tags=["projetos"])


def _cards(sessao: Session, projeto: Projeto) -> list:
    """Só tipo, coluna e marco de cada card: é o que a ilha usa (fase 27).

    Carregar os cards inteiros, com a checklist, levava 36 ms por projeto com 200 cards.
    """
    return list(sessao.exec(
        select(Card.tipo, Card.coluna, Card.marco_id).where(Card.projeto_id == projeto.id)
    ))


def _marcos(sessao: Session, projeto: Projeto) -> list[Marco]:
    return list(sessao.exec(select(Marco).where(Marco.projeto_id == projeto.id)))


def _ilha(projeto: Projeto, marcos: list[Marco], cards: list) -> EstadoIlha:
    ultima = projeto.ultima_atividade_em or projeto.criado_em
    return estado_ilha(ultima, marcos, cards, agora())


def leitura_do_projeto(sessao: Session, projeto: Projeto) -> ProjetoLeitura:
    """Projeto com a lista de componentes."""
    return ProjetoLeitura.model_validate(projeto).model_copy(
        update={
            "ai_memory": projeto.ai_memory if projeto.ai_memory is not None else (
                memoria_do_projeto(projeto) if memoria_global(sessao) else False
            ),
            "modelo_pipeline": pipeline_do_projeto(projeto),
            "componentes": [
                ComponenteLeitura.model_validate(item) for item in comp.listar(sessao, projeto.id)
            ]
        }
    )


def _com_ilha(sessao: Session, projeto: Projeto, request: Request) -> ProjetoComIlha:
    ilha = _ilha(projeto, _marcos(sessao, projeto), _cards(sessao, projeto))
    verificado = request.app.state.verificador.ultimo(projeto.id)
    return ProjetoComIlha(
        **leitura_do_projeto(sessao, projeto).model_dump(),
        ilha=ilha,
        selo_changelog=verificado.selo if verificado else None,
    )


def criar_componentes(
    sessao: Session, projeto: Projeto, pedidos: list[ComponenteCriar], raiz: RaizMontada | None
) -> list[Componente]:
    """Cria os componentes de um projeto multirepo, na ordem dada (nomes sem repetir)."""
    nomes = [pedido.nome.lower() for pedido in pedidos]
    if len(set(nomes)) != len(nomes):
        raise invalido("os componentes precisam ter nomes diferentes")
    criados = []
    for ordem, pedido in enumerate(pedidos):
        componente = Componente(
            projeto_id=projeto.id,
            ordem=ordem,
            **pedido.model_dump(exclude={"tipo"}),
            tipo=pedido.tipo or projeto.tipo,
        )
        completar_pastas(componente, raiz)
        sessao.add(componente)
        criados.append(componente)
    sessao.flush()
    return criados


def _raiz(request: Request) -> RaizMontada | None:
    return request.app.state.ambiente.raiz


def _exigir_workspace(sessao: Session, workspace_id: int) -> None:
    if sessao.get(Workspace, workspace_id) is None:
        raise invalido(f"workspace {workspace_id} não existe")


@router.get("", response_model=list[ProjetoComIlha])
def listar_projetos(sessao: SessaoDep, request: Request, workspace_id: int | None = None):
    """Projetos com o estado da ilha e o selo do CHANGELOG; filtra por workspace se pedido."""
    consulta = select(Projeto).order_by(col(Projeto.nome))
    if workspace_id is not None:
        consulta = consulta.where(Projeto.workspace_id == workspace_id)
    return [_com_ilha(sessao, projeto, request) for projeto in sessao.exec(consulta)]


@router.post("", response_model=ProjetoComIlha, status_code=status.HTTP_201_CREATED)
def criar_projeto(dados: ProjetoCriar, sessao: SessaoDep, request: Request):
    """Cadastra um projeto."""
    _exigir_workspace(sessao, dados.workspace_id)
    if sessao.exec(select(Projeto.id).where(Projeto.slug == dados.slug)).first():
        raise conflito(f"já existe projeto com o slug {dados.slug}")
    projeto = Projeto(**dados.model_dump(exclude={"componentes"}))
    completar_pastas(projeto, _raiz(request))
    sessao.add(projeto)
    sessao.flush()
    if dados.componentes:
        criar_componentes(sessao, projeto, dados.componentes, _raiz(request))
        comp.sincronizar_projeto(sessao, projeto)
    else:
        comp.garantir(sessao, projeto)
    registrar_acao(sessao, "projeto_criado", f"Projeto {projeto.nome} criado", projeto)
    sessao.commit()
    sessao.refresh(projeto)
    return _com_ilha(sessao, projeto, request)


@router.get("/{slug}", response_model=ProjetoComIlha)
def obter_projeto(projeto: ProjetoDep, sessao: SessaoDep, request: Request):
    """Um projeto com o estado da ilha."""
    return _com_ilha(sessao, projeto, request)


@router.patch("/{slug}", response_model=ProjetoComIlha)
def editar_projeto(
    projeto: ProjetoDep, dados: ProjetoEditar, sessao: SessaoDep, request: Request
):
    """Edita campos do projeto, inclusive "Onde parei"."""
    alteracoes = dados.alteracoes()
    if "workspace_id" in alteracoes:
        _exigir_workspace(sessao, alteracoes["workspace_id"])
    if alteracoes.get("modo") == ModoProjeto.IDEIA and _cards(sessao, projeto):
        raise conflito("projeto tem cards; o modo ideia não tem kanban")
    if "prefixo_cards" in alteracoes:
        alteracoes["prefixo_cards"] = referencias.normalizar(alteracoes["prefixo_cards"])
        # Os cards criados antes do prefixo continuam valendo como `#N` na verificação.
        if alteracoes["prefixo_cards"] is None:
            projeto.prefixo_cards_desde = None
        elif alteracoes["prefixo_cards"] != projeto.prefixo_cards:
            projeto.prefixo_cards_desde = agora()
        # As citações do CHANGELOG mudam de formato: a verificação lê de novo.
        request.app.state.verificador.esquecer(projeto.id)
    if "manifestos_ignorados" in alteracoes:
        alteracoes["manifestos_ignorados"] = json.dumps(
            sorted(set(alteracoes["manifestos_ignorados"] or [])), ensure_ascii=False
        )
        request.app.state.verificador.esquecer(projeto.id)
    for campo, valor in alteracoes.items():
        setattr(projeto, campo, valor)
    completar_pastas(projeto, _raiz(request))
    if {"onde_parei_resumo", "onde_parei_proximo"} & alteracoes.keys():
        projeto.onde_parei_autor = Ator.VOCE
        projeto.onde_parei_em = agora()
    # Projeto de um componente só: o componente continua espelhando a pasta do projeto.
    componentes = comp.garantir(sessao, projeto)
    if len(componentes) == 1 and (set(comp.CAMPOS_ESPELHADOS) | {"tipo"}) & alteracoes.keys():
        comp.espelhar(projeto, componentes[0])
        sessao.add(componentes[0])
        request.app.state.verificador.esquecer(projeto.id)
    sessao.add(projeto)
    registrar_acao(sessao, "projeto_editado", f"Projeto {projeto.nome} editado", projeto)
    if {"modo", "pasta_container", "pasta_host"} & alteracoes.keys():
        sessao.flush()
        if religar(sessao, confirmar_lotes=False):
            reconstruir_diarios(sessao)
    sessao.commit()
    sessao.refresh(projeto)
    return _com_ilha(sessao, projeto, request)


@router.delete("/{slug}", status_code=status.HTTP_204_NO_CONTENT)
def excluir_projeto(projeto: ProjetoDep, sessao: SessaoDep, request: Request) -> Response:
    """Exclui o projeto com cards, marcos, bugs, anexos e eventos."""
    arquivos = list(
        sessao.exec(
            select(Anexo.arquivo).join(Card, col(Card.id) == col(Anexo.card_id))
            .where(Card.projeto_id == projeto.id)
        )
    )
    request.app.state.verificador.esquecer(projeto.id)
    sessao.delete(projeto)
    registrar_acao(sessao, "projeto_excluido", f"Projeto {projeto.nome} excluído")
    finalizar_exclusao(sessao, request, arquivos)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{slug}/resumo", response_model=ResumoProjeto)
def resumo_projeto(projeto: ProjetoDep, sessao: SessaoDep, request: Request):
    """Dados da Visão geral e da ilha."""
    cards = _cards(sessao, projeto)
    marcos = _marcos(sessao, projeto)
    ilha = _ilha(projeto, marcos, cards)
    marco: MarcoLeitura | None = None
    if ilha.marco_atual_id is not None:
        atual = next(m for m in marcos if m.id == ilha.marco_atual_id)
        marco = marco_leitura(atual, cards)
    return ResumoProjeto(
        projeto=leitura_do_projeto(sessao, projeto),
        ilha=ilha,
        marco_atual=marco,
        colunas={coluna: sum(1 for c in cards if c.coluna == coluna) for coluna in Coluna},
        bugs_abertos=sum(
            1 for c in cards if c.tipo == TipoCard.BUG and c.coluna != Coluna.DONE
        ),
        versoes=_versoes_dos_componentes(sessao, projeto, request),
        sugestao_marco=sugestao_de_fechar(sessao, projeto, marcos),
    )


def _versoes_dos_componentes(
    sessao: Session, projeto: Projeto, request: Request
) -> list[VersaoComponente]:
    """Versão e selo de cada componente, da última verificação (lado a lado na Visão geral)."""
    verificado = request.app.state.verificador.ultimo(projeto.id)
    por_componente = {
        item.componente_id: item for item in (verificado.componentes if verificado else [])
    }
    componentes = comp.listar(sessao, projeto.id)
    versoes = []
    for item in componentes:
        lido = por_componente.get(item.id)
        if lido is None and verificado is not None and len(componentes) == 1:
            lido = verificado
        versao = item.versao
        if lido is not None:
            versao = lido.versoes.manifesto or lido.versoes.changelog or versao
        versoes.append(
            VersaoComponente(
                componente_id=item.id,
                nome=item.nome,
                versao=versao,
                selo_changelog=lido.selo if lido else None,
            )
        )
    return versoes


@router.get("/{slug}/eventos", response_model=list[EventoLeitura])
def listar_eventos(
    projeto: ProjetoDep,
    sessao: SessaoDep,
    limite: int = Query(default=50, ge=1, le=500),
    card_id: int | None = None,
):
    """Eventos do projeto, do mais recente para o mais antigo; `card_id` filtra um card."""
    consulta = select(Evento).where(Evento.projeto_id == projeto.id)
    if card_id is not None:
        consulta = consulta.where(Evento.card_id == card_id)
    return sessao.exec(
        consulta.order_by(col(Evento.em).desc(), col(Evento.id).desc()).limit(limite)
    ).all()


@router.get("/{slug}/changelog", response_model=ChangelogLeitura)
def changelog_projeto(
    projeto: ProjetoDep,
    sessao: SessaoDep,
    request: Request,
    componente: int | None = Query(default=None, description="componente (padrão: o primeiro)"),
):
    """CHANGELOG.md lido da pasta local do componente, como linha do tempo."""
    componentes = comp.garantir(sessao, projeto)
    escolhido = componentes[0]
    if componente is not None:
        escolhido = next((c for c in componentes if c.id == componente), None)
        if escolhido is None:
            raise nao_encontrado(f"componente {componente} não existe neste projeto")
    pasta = pasta_do_projeto(comp.visao(projeto, escolhido), _raiz(request))
    if isinstance(pasta, str):
        return ChangelogLeitura(disponivel=False, motivo=pasta)
    for nome in _NOMES_CHANGELOG:
        texto = ler_texto(pasta / nome)
        if texto is not None:
            tags = git.tags(pasta) if (pasta / ".git").exists() else set()
            return ChangelogLeitura(
                disponivel=True,
                arquivo=nome,
                versoes=ler_changelog(texto, tags, projeto.prefixo_cards),
            )
    return ChangelogLeitura(disponivel=False, motivo="a pasta não tem CHANGELOG.md")
