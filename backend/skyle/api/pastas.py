# SPDX-License-Identifier: AGPL-3.0-or-later
"""Navegação na pasta raiz montada, detecção e gravação dos arquivos do projeto.

Tudo fica restrito à raiz (`SKYLE_RAIZ_PROJETOS`): caminhos com "..",
absolutos ou links simbólicos e junctions que saiam dela são recusados.
"""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from sqlmodel import Session, select

from skyle import arquivos
from skyle.api.dependencias import SessaoDep, conflito, invalido, nao_encontrado, registrar_acao
from skyle.api.esquemas import (
    ArquivoGravado,
    DeteccaoPasta,
    ListagemPastas,
    PastaLeitura,
    PedidoDeteccao,
    PedidoGravacao,
    ResultadoGravacao,
    TrechoDaTrilha,
)
from skyle.caminhos import CaminhoRecusado, RaizMontada
from skyle.deteccao import detectar
from skyle.models import Projeto
from skyle.preferencias import memoria_do_projeto, memoria_global

router = APIRouter(prefix="/pastas", tags=["pastas"])


def obter_raiz(request: Request) -> RaizMontada:
    """Pasta raiz montada; erro 409 se não houver."""
    raiz: RaizMontada | None = request.app.state.ambiente.raiz
    if raiz is None or not raiz.disponivel():
        if request.app.state.ambiente.desktop:
            raise conflito("pasta raiz não configurada: escolha-a em Configurações › Pastas")
        raise conflito(
            "pasta raiz não montada: configure SKYLE_RAIZ_PROJETOS (veja o docker-compose.yml)"
        )
    return raiz


RaizDep = Annotated[RaizMontada, Depends(obter_raiz)]


def _pasta(raiz: RaizMontada, caminho: str) -> Path:
    try:
        pasta = raiz.resolver(caminho)
    except CaminhoRecusado as erro:
        raise invalido(str(erro)) from erro
    if not pasta.is_dir():
        raise nao_encontrado(f"pasta {caminho} não existe")
    return pasta


def projetos_por_pasta(sessao: Session, raiz: RaizMontada) -> dict[Path, str]:
    """Pasta real (no container) → slug do projeto cadastrado nela."""
    mapa: dict[Path, str] = {}
    for projeto in sessao.exec(select(Projeto)):
        container = projeto.pasta_container or raiz.para_container(projeto.pasta_host)
        if not container:
            continue
        try:
            mapa[raiz.resolver_absoluto(container)] = projeto.slug
        except (CaminhoRecusado, OSError):
            continue
    return mapa


def _trilha(raiz: RaizMontada, caminho: str) -> list[TrechoDaTrilha]:
    trilha = [TrechoDaTrilha(nome=raiz.host or str(raiz.container), caminho="")]
    partes = [parte for parte in caminho.split("/") if parte]
    for indice, parte in enumerate(partes, start=1):
        trilha.append(TrechoDaTrilha(nome=parte, caminho="/".join(partes[:indice])))
    return trilha


@router.get("", response_model=ListagemPastas)
def listar_pastas(raiz: RaizDep, sessao: SessaoDep, caminho: str = ""):
    """Subpastas de `caminho` (relativo à raiz), com as já cadastradas marcadas."""
    pasta = _pasta(raiz, caminho)
    relativo = raiz.relativo(pasta)
    cadastradas = projetos_por_pasta(sessao, raiz)
    try:
        itens = raiz.listar(pasta)
    except OSError as erro:
        raise conflito(f"não foi possível ler a pasta: {erro.strerror}") from erro
    return ListagemPastas(
        caminho=relativo,
        caminho_host=raiz.para_host(str(pasta)),
        trilha=_trilha(raiz, relativo),
        pastas=[
            PastaLeitura(
                nome=item.nome,
                caminho=item.caminho,
                git=item.git,
                projeto=cadastradas.get(raiz.base.joinpath(*item.caminho.split("/"))),
            )
            for item in itens
        ],
        somente_leitura=raiz.somente_leitura(),
    )


@router.post("/detectar", response_model=DeteccaoPasta)
def detectar_pasta(pedido: PedidoDeteccao, raiz: RaizDep, sessao: SessaoDep):
    """Remoto, stack, versão, tag, CHANGELOG, AGENTS.md e ai-memory da pasta."""
    pasta = _pasta(raiz, pedido.caminho)
    slug = projetos_por_pasta(sessao, raiz).get(pasta)
    projeto = sessao.exec(select(Projeto).where(Projeto.slug == slug)).first() if slug else None
    ativa = memoria_global(sessao) and (projeto is None or memoria_do_projeto(projeto))
    deteccao = detectar(pasta, ai_memory=ativa)
    return DeteccaoPasta(
        **deteccao.model_dump(),
        caminho=raiz.relativo(pasta),
        pasta_container=str(pasta),
        pasta_host=raiz.para_host(str(pasta)),
        projeto=projetos_por_pasta(sessao, raiz).get(pasta),
        somente_leitura=raiz.somente_leitura(),
    )


def _destino(raiz: RaizMontada, pedido: PedidoGravacao) -> Path:
    """Pasta onde gravar; com `nova_pasta`, a nova pasta dentro de `caminho`."""
    pasta = _pasta(raiz, pedido.caminho)
    if pedido.nova_pasta is None:
        return pasta
    nova = pasta / pedido.nova_pasta
    if nova.exists() or nova.is_symlink():
        raise conflito(f"a pasta {pedido.nova_pasta} já existe")
    return nova


def _resultado(
    raiz: RaizMontada,
    destino: Path,
    planos: list[arquivos.Plano],
    git_iniciado: bool,
    simular: bool,
) -> ResultadoGravacao:
    return ResultadoGravacao(
        caminho=raiz.relativo(destino),
        pasta_container=str(destino),
        pasta_host=raiz.para_host(str(destino)),
        git_iniciado=git_iniciado,
        arquivos=[
            ArquivoGravado(
                arquivo=p.arquivo,
                acao=p.acao,
                motivo=p.motivo,
                conteudo=p.conteudo if simular else None,
            )
            for p in planos
        ],
    )


@router.post("/gravar", response_model=ResultadoGravacao)
def gravar_arquivos(pedido: PedidoGravacao, raiz: RaizDep, sessao: SessaoDep):
    """Grava `.skyle.toml`, o bloco no AGENTS.md, o import no CLAUDE.md e o
    CHANGELOG.md, conforme marcado. Nenhum commit é feito."""
    destino = _destino(raiz, pedido)
    if pedido.modelo_pipeline is None:
        projeto = sessao.exec(select(Projeto).where(Projeto.slug == pedido.slug)).first()
        if projeto is not None:
            pedido.modelo_pipeline = projeto.modelo_pipeline
    if pedido.simular:
        planos = [
            arquivos.planejar(
                destino, arquivo, pedido.slug, pedido.nome,
                pedido.componente, pedido.modelo_pipeline
            )
            for arquivo in dict.fromkeys(pedido.arquivos)
        ]
        return _resultado(raiz, destino, planos, git_iniciado=False, simular=True)
    if raiz.somente_leitura():
        raise conflito("pasta raiz montada só para leitura; crie os arquivos à mão")
    try:
        git_iniciado = (
            arquivos.criar_pasta(destino, pedido.git_init) if pedido.nova_pasta else False
        )
        planos = arquivos.gravar(
            destino, pedido.arquivos, pedido.slug, pedido.nome,
            raiz.base, pedido.componente, pedido.modelo_pipeline
        )
    except CaminhoRecusado as erro:
        raise invalido(str(erro)) from erro
    except OSError as erro:
        raise conflito(f"não foi possível gravar: {erro.strerror or erro}") from erro
    alterados = [str(p.arquivo) for p in planos if p.acao != arquivos.Acao.NADA]
    if pedido.nova_pasta or alterados:
        projeto = sessao.exec(select(Projeto).where(Projeto.slug == pedido.slug)).first()
        texto = f"Pasta {destino.name} criada" if pedido.nova_pasta else f"Pasta {destino.name}"
        if alterados:
            texto += f"; arquivos gravados: {', '.join(alterados)}"
        registrar_acao(sessao, "arquivos_gravados", texto, projeto)
        sessao.commit()
    return _resultado(raiz, destino, planos, git_iniciado, simular=False)
