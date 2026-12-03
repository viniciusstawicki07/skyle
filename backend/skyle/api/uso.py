# SPDX-License-Identifier: AGPL-3.0-or-later
"""Fontes de uso (Configurações do Skyle), totais de tokens e tabela de preços por modelo."""

from __future__ import annotations

import threading
from datetime import date, datetime, timedelta

from fastapi import APIRouter, HTTPException, Query, Request, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlmodel import Session, col, select

from skyle.api.dependencias import SessaoDep
from skyle.api.estatisticas import Tokens
from skyle.custos import Resumo, TabelaPrecos, resumir
from skyle.estatisticas_diarias import reconstruir_diarios
from skyle.models import PrecoFaixa, PrecoModelo, Projeto, UsoArquivo, UsoFonte, UsoMensagem, agora
from skyle.preferencias import memoria_global
from skyle.uso import FONTES, NOME_FONTE, VARIAVEL_FONTE, ColetorUso

router = APIRouter(tags=["uso"])


class TotalAgente(BaseModel):
    """Tokens de um agente no período, sempre por tipo (nunca um total misturado).

    O raciocínio já está dentro da saída. `custo` só soma modelos com preço.
    """

    agente: str
    mensagens: int
    entrada: int
    saida: int
    cache_lido: int
    cache_criado: int
    raciocinio: int
    tokens_disponiveis: bool
    custo: float | None
    tokens_sem_preco: int
    modelos_sem_preco: list[str]


class TotalProjeto(BaseModel):
    """Tokens de um projeto no período; `projeto_id` None é "fora dos projetos"."""

    projeto_id: int | None
    slug: str | None
    nome: str
    tokens: Tokens
    sem_card: Tokens
    chamadas_sem_tokens: int


class Totais(BaseModel):
    """Totais do período por agente e por projeto."""

    dias: int
    desde: datetime
    por_agente: list[TotalAgente]
    por_projeto: list[TotalProjeto]


class FonteLeitura(BaseModel):
    """Situação de uma fonte nas Configurações."""

    fonte: str
    nome: str
    ligada: bool
    motivo: str | None
    lido_em: datetime | None
    ultimo_arquivo: str | None
    arquivos: int
    sessoes: int
    mensagens: int
    erro: str | None
    tokens_disponiveis: bool


class FontesLeitura(BaseModel):
    """Seção "Fontes de uso": as fontes e o total dos últimos 7 dias por agente."""

    coletando: bool
    fontes: list[FonteLeitura]
    dias: int
    por_agente: list[TotalAgente]


Preco = float | None
Dinheiro = Field(default=None, ge=0, le=10_000)


class FaixaPreco(BaseModel):
    """Preços para requisições com mais de `acima_de` tokens de entrada (US$ por milhão)."""

    acima_de: int = Field(ge=1)
    entrada: Preco = Dinheiro
    saida: Preco = Dinheiro
    cache_lido: Preco = Dinheiro
    cache_criado: Preco = Dinheiro
    cache_criado_1h: Preco = Dinheiro


class PrecoEditar(BaseModel):
    """Preços de um modelo (US$ por milhão de tokens); `None` apaga o valor.

    `cache_criado` é a gravação de 5 min, a usada no custo; `cache_criado_1h` fica guardado.
    """

    entrada: Preco = Dinheiro
    saida: Preco = Dinheiro
    cache_lido: Preco = Dinheiro
    cache_criado: Preco = Dinheiro
    cache_criado_1h: Preco = Dinheiro
    raciocinio_como_saida: bool = True
    sem_preco_publico: bool = False
    fonte: str | None = Field(default=None, max_length=500, pattern=r"^https://")
    consultado_em: date | None = None
    faixas: list[FaixaPreco] = Field(default_factory=list, max_length=5)


class PrecoLeitura(PrecoEditar):
    """Preço salvo de um modelo; `em_uso` diz se o modelo aparece no uso coletado."""

    modelo: str
    em_uso: bool = False


class ConsultaPrecos(BaseModel):
    """Última consulta da tabela de preços e as páginas oficiais usadas."""

    consultado_em: date | None
    fontes: list[str]


def _coletor(request: Request) -> ColetorUso:
    return request.app.state.coletor_uso


def _total_agente(agente: str, resumo: Resumo) -> TotalAgente:
    return TotalAgente(
        agente=agente,
        mensagens=resumo.mensagens,
        entrada=resumo.entrada,
        saida=resumo.saida,
        cache_lido=resumo.cache_lido,
        cache_criado=resumo.cache_criado,
        raciocinio=resumo.raciocinio,
        tokens_disponiveis=resumo.chamadas_sem_tokens < resumo.mensagens,
        custo=resumo.custo,
        tokens_sem_preco=resumo.tokens_sem_preco,
        modelos_sem_preco=sorted(resumo.modelos_sem_preco),
    )


def totais_por_agente(sessao: Session, desde: datetime) -> list[TotalAgente]:
    """Tokens por tipo e custo equivalente por agente desde `desde`."""
    resumos = resumir(sessao, [UsoMensagem.em >= desde], [UsoMensagem.agente])
    return [_total_agente(agente, resumo) for (agente,), resumo in sorted(resumos.items())]


def totais_por_projeto(sessao: Session, desde: datetime) -> list[TotalProjeto]:
    """Tokens por tipo de cada projeto desde `desde`, com a parte "sem card" e as chamadas
    sem tokens (ai-memory)."""
    tabela = TabelaPrecos.carregar(sessao)
    por_projeto = resumir(sessao, [UsoMensagem.em >= desde], [UsoMensagem.projeto_id], tabela)
    sem_card = resumir(
        sessao,
        [UsoMensagem.em >= desde, col(UsoMensagem.card_id).is_(None)],
        [UsoMensagem.projeto_id],
        tabela,
    )
    projetos = {projeto.id: projeto for projeto in sessao.exec(select(Projeto))}
    resultado = []
    for (projeto_id,), resumo in por_projeto.items():
        projeto = projetos.get(projeto_id)
        resultado.append(
            TotalProjeto(
                projeto_id=projeto_id,
                slug=projeto.slug if projeto else None,
                nome=projeto.nome if projeto else "fora dos projetos",
                tokens=Tokens.de(resumo),
                sem_card=Tokens.de(sem_card.get((projeto_id,))),
                chamadas_sem_tokens=resumo.chamadas_sem_tokens,
            )
        )
    return sorted(
        resultado,
        key=lambda item: por_projeto[(item.projeto_id,)].tokens_cobrados,
        reverse=True,
    )


def _fonte(sessao: Session, coletor: ColetorUso, fonte: str) -> FonteLeitura:
    pasta = coletor.pasta(fonte)
    situacao = sessao.get(UsoFonte, fonte)
    contagem = sessao.exec(
        select(func.count(), func.count(func.distinct(UsoMensagem.sessao_hash))).where(
            UsoMensagem.fonte == fonte
        )
    ).one()
    arquivos = sessao.exec(
        select(func.count()).select_from(UsoArquivo).where(UsoArquivo.fonte == fonte)
    ).one()
    return FonteLeitura(
        fonte=fonte,
        nome=NOME_FONTE[fonte],
        ligada=pasta is not None,
        motivo=None if pasta is not None else (
            "integração opcional desligada" if fonte == "ai-memory" and not memoria_global(sessao)
            else f"defina {VARIAVEL_FONTE[fonte]} no .env"
        ),
        lido_em=situacao.lido_em if situacao else None,
        ultimo_arquivo=situacao.ultimo_arquivo if situacao else None,
        arquivos=arquivos,
        sessoes=contagem[1],
        mensagens=contagem[0],
        erro=situacao.erro if situacao and pasta is not None else None,
        # O ai-memory 2.6.0 só registra a chamada de consolidação, sem tokens.
        tokens_disponiveis=fonte != "ai-memory",
    )


@router.get("/uso/fontes", response_model=FontesLeitura)
def fontes_de_uso(sessao: SessaoDep, request: Request):
    """Estado de cada fonte e o total de tokens dos últimos 7 dias por agente."""
    coletor = _coletor(request)
    return FontesLeitura(
        coletando=coletor.coletando,
        fontes=[_fonte(sessao, coletor, fonte) for fonte in FONTES],
        dias=7,
        por_agente=totais_por_agente(sessao, agora() - timedelta(days=7)),
    )


@router.post(
    "/uso/fontes/{fonte}/reimportar",
    status_code=status.HTTP_202_ACCEPTED,
    response_class=Response,
)
def reimportar_fonte(fonte: str, request: Request):
    """Relê a fonte do começo, em segundo plano; a chave de cada mensagem evita duplicar."""
    coletor = _coletor(request)
    if fonte not in FONTES:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "fonte desconhecida")
    if coletor.pasta(fonte) is None:
        raise HTTPException(status.HTTP_409_CONFLICT, f"defina {VARIAVEL_FONTE[fonte]} no .env")
    coletor.reimportar(fonte)
    threading.Thread(target=coletor.coletar, args=((fonte,),), daemon=True).start()
    return Response(status_code=status.HTTP_202_ACCEPTED)


@router.get("/uso/totais", response_model=Totais)
def totais_de_uso(sessao: SessaoDep, dias: int = Query(default=7, ge=1, le=366)):
    """Tokens do período por agente e por projeto (as telas de estatística são da fase 12)."""
    desde = agora() - timedelta(days=dias)
    return Totais(
        dias=dias,
        desde=desde,
        por_agente=totais_por_agente(sessao, desde),
        por_projeto=totais_por_projeto(sessao, desde),
    )


def _leitura(preco: PrecoModelo, faixas: list[PrecoFaixa], em_uso: bool) -> PrecoLeitura:
    return PrecoLeitura(
        **preco.model_dump(),
        faixas=[FaixaPreco(**faixa.model_dump(exclude={"modelo"})) for faixa in faixas],
        em_uso=em_uso,
    )


@router.get("/uso/precos", response_model=list[PrecoLeitura])
def listar_precos(sessao: SessaoDep):
    """Preços salvos e os modelos já vistos no uso, ainda sem preço."""
    salvos = {preco.modelo: preco for preco in sessao.exec(select(PrecoModelo))}
    faixas: dict[str, list[PrecoFaixa]] = {}
    for faixa in sessao.exec(select(PrecoFaixa).order_by(col(PrecoFaixa.acima_de))):
        faixas.setdefault(faixa.modelo, []).append(faixa)
    em_uso = {modelo for modelo in sessao.exec(select(UsoMensagem.modelo).distinct()) if modelo}
    return [
        _leitura(
            salvos.get(modelo) or PrecoModelo(modelo=modelo),
            faixas.get(modelo, []),
            modelo in em_uso,
        )
        for modelo in sorted(set(salvos) | em_uso)
    ]


@router.get("/uso/precos/consulta", response_model=ConsultaPrecos)
def consulta_de_precos(sessao: SessaoDep):
    """Data da última consulta e as páginas oficiais de onde vieram os preços.

    A pesquisa é feita por um agente, que grava os preços pela API: o servidor não
    acessa a internet para isso.
    """
    linhas = sessao.exec(select(PrecoModelo.fonte, PrecoModelo.consultado_em)).all()
    datas = [consultado for _, consultado in linhas if consultado]
    return ConsultaPrecos(
        consultado_em=max(datas) if datas else None,
        fontes=sorted({fonte for fonte, _ in linhas if fonte}),
    )


@router.put("/uso/precos/{modelo:path}", response_model=PrecoLeitura)
def salvar_preco(modelo: str, dados: PrecoEditar, sessao: SessaoDep):
    """Grava os preços de um modelo (US$ por milhão de tokens), com fonte, data e faixas."""
    modelo = modelo.strip()
    if not modelo or len(modelo) > 120:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "nome de modelo inválido")
    if dados.sem_preco_publico and any(
        getattr(dados, campo) is not None
        for campo in ("entrada", "saida", "cache_lido", "cache_criado", "cache_criado_1h")
    ):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "modelo sem preço público não leva preços"
        )
    limites = [faixa.acima_de for faixa in dados.faixas]
    if len(set(limites)) != len(limites):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "faixas repetidas")
    preco = sessao.get(PrecoModelo, modelo) or PrecoModelo(modelo=modelo)
    for campo, valor in dados.model_dump(exclude={"faixas"}).items():
        setattr(preco, campo, valor)
    sessao.add(preco)
    for antiga in sessao.exec(select(PrecoFaixa).where(PrecoFaixa.modelo == modelo)):
        sessao.delete(antiga)
    sessao.flush()
    faixas = [PrecoFaixa(modelo=modelo, **faixa.model_dump()) for faixa in dados.faixas]
    sessao.add_all(faixas)
    sessao.flush()
    reconstruir_diarios(sessao, tokens=True, tempo=False)
    sessao.commit()
    sessao.refresh(preco)
    em_uso = sessao.exec(
        select(UsoMensagem.id).where(UsoMensagem.modelo == modelo).limit(1)
    ).first()
    return _leitura(preco, sorted(faixas, key=lambda f: f.acima_de), em_uso is not None)


@router.delete(
    "/uso/precos/{modelo:path}", status_code=status.HTTP_204_NO_CONTENT, response_class=Response
)
def apagar_preco(modelo: str, sessao: SessaoDep):
    """Apaga os preços de um modelo (e as faixas dele)."""
    for faixa in sessao.exec(select(PrecoFaixa).where(PrecoFaixa.modelo == modelo)):
        sessao.delete(faixa)
    preco = sessao.get(PrecoModelo, modelo)
    if preco:
        sessao.delete(preco)
    sessao.flush()
    reconstruir_diarios(sessao, tokens=True, tempo=False)
    sessao.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
