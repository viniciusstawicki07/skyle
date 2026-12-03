# SPDX-License-Identifier: AGPL-3.0-or-later
"""Componentes de um projeto (fase 15): listar, adicionar, editar, remover e ordenar.

Remover tira o componente do cadastro e nunca apaga nada do disco. O projeto sempre fica
com ao menos um componente; o tipo da ilha é o do primeiro.
"""

from __future__ import annotations

from fastapi import APIRouter, Request, Response, status
from sqlmodel import Session

from skyle import componentes as comp
from skyle.api.dependencias import (
    ProjetoDep,
    SessaoDep,
    conflito,
    invalido,
    nao_encontrado,
    registrar_acao,
)
from skyle.api.esquemas import (
    ComponenteCriar,
    ComponenteEditar,
    ComponenteLeitura,
    OrdemComponentes,
)
from skyle.caminhos import completar_pastas
from skyle.estatisticas_diarias import reconstruir_diarios
from skyle.models import Componente, Projeto
from skyle.uso import religar

router = APIRouter(tags=["componentes"])


def _componente(sessao: Session, componente_id: int) -> tuple[Componente, Projeto]:
    componente = sessao.get(Componente, componente_id)
    if componente is None:
        raise nao_encontrado(f"componente {componente_id} não existe")
    return componente, sessao.get(Projeto, componente.projeto_id)


def _nome_livre(sessao: Session, projeto_id: int, nome: str, exceto: int | None = None) -> None:
    for item in comp.listar(sessao, projeto_id):
        if item.nome.lower() == nome.lower() and item.id != exceto:
            raise conflito(f"já existe o componente {nome} neste projeto")


@router.get("/projetos/{slug}/componentes", response_model=list[ComponenteLeitura])
def listar_componentes(projeto: ProjetoDep, sessao: SessaoDep):
    """Componentes do projeto, na ordem."""
    componentes = comp.garantir(sessao, projeto)
    sessao.commit()
    return componentes


@router.post(
    "/projetos/{slug}/componentes",
    response_model=ComponenteLeitura,
    status_code=status.HTTP_201_CREATED,
)
def criar_componente(
    projeto: ProjetoDep, dados: ComponenteCriar, sessao: SessaoDep, request: Request
):
    """Adiciona um componente no fim da lista."""
    existentes = comp.garantir(sessao, projeto)
    _nome_livre(sessao, projeto.id, dados.nome)
    componente = Componente(
        projeto_id=projeto.id,
        ordem=max((c.ordem for c in existentes), default=-1) + 1,
        **dados.model_dump(exclude={"tipo"}),
        tipo=dados.tipo or projeto.tipo,
    )
    completar_pastas(componente, request.app.state.ambiente.raiz)
    sessao.add(componente)
    sessao.flush()
    comp.sincronizar_projeto(sessao, projeto)
    registrar_acao(
        sessao, "componente_criado", f"Componente {componente.nome} adicionado", projeto
    )
    request.app.state.verificador.esquecer(projeto.id)
    if religar(sessao, confirmar_lotes=False):
        reconstruir_diarios(sessao)
    sessao.commit()
    sessao.refresh(componente)
    return componente


@router.patch("/componentes/{componente_id}", response_model=ComponenteLeitura)
def editar_componente(
    componente_id: int, dados: ComponenteEditar, sessao: SessaoDep, request: Request
):
    """Edita nome, tipo, pastas, repositório, manifesto ou versão do componente."""
    componente, projeto = _componente(sessao, componente_id)
    alteracoes = dados.alteracoes()
    if "nome" in alteracoes:
        _nome_livre(sessao, projeto.id, alteracoes["nome"], exceto=componente.id)
    for campo, valor in alteracoes.items():
        setattr(componente, campo, valor)
    completar_pastas(componente, request.app.state.ambiente.raiz)
    sessao.add(componente)
    comp.sincronizar_projeto(sessao, projeto)
    registrar_acao(
        sessao, "componente_editado", f"Componente {componente.nome} editado", projeto
    )
    request.app.state.verificador.esquecer(projeto.id)
    if {"pasta_container", "pasta_host"} & alteracoes.keys() and religar(
        sessao, confirmar_lotes=False
    ):
        reconstruir_diarios(sessao)
    sessao.commit()
    sessao.refresh(componente)
    return componente


@router.delete("/componentes/{componente_id}", status_code=status.HTTP_204_NO_CONTENT)
def remover_componente(componente_id: int, sessao: SessaoDep, request: Request) -> Response:
    """Tira o componente do projeto (nada é apagado do disco); cards perdem a etiqueta."""
    componente, projeto = _componente(sessao, componente_id)
    if len(comp.listar(sessao, projeto.id)) <= 1:
        raise conflito("o projeto precisa de ao menos um componente")
    nome = componente.nome
    comp.remover(sessao, projeto, componente)
    comp.sincronizar_projeto(sessao, projeto)
    registrar_acao(sessao, "componente_removido", f"Componente {nome} removido", projeto)
    request.app.state.verificador.esquecer(projeto.id)
    if religar(sessao, confirmar_lotes=False):
        reconstruir_diarios(sessao)
    sessao.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.put("/projetos/{slug}/componentes/ordem", response_model=list[ComponenteLeitura])
def ordenar_componentes(
    projeto: ProjetoDep, dados: OrdemComponentes, sessao: SessaoDep, request: Request
):
    """Nova ordem dos componentes; o primeiro define o tipo da ilha."""
    componentes = {c.id: c for c in comp.garantir(sessao, projeto)}
    if sorted(dados.ids) != sorted(componentes):
        raise invalido("informe todos os componentes do projeto, cada um uma vez")
    for ordem, componente_id in enumerate(dados.ids):
        componentes[componente_id].ordem = ordem
        sessao.add(componentes[componente_id])
    sessao.flush()
    comp.sincronizar_projeto(sessao, projeto)
    registrar_acao(sessao, "componentes_ordenados", "Componentes reordenados", projeto)
    request.app.state.verificador.esquecer(projeto.id)
    sessao.commit()
    return comp.listar(sessao, projeto.id)
