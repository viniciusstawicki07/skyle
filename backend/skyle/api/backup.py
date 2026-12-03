# SPDX-License-Identifier: AGPL-3.0-or-later
"""Backup local (Configurações › Backup): situação, "Fazer agora", download e restauração.

A senha do modo criptografado entra por aqui e nunca volta: a leitura diz só se há uma.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Annotated, Literal

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from sqlalchemy.exc import SQLAlchemyError
from sqlmodel import Session

from skyle.alinhamento import alinhar_pastas_cadastradas
from skyle.api.dependencias import SessaoDep, conflito, invalido, nao_encontrado
from skyle.backup import restaurar as restauracao
from skyle.backup import desenvolvimento as backups_antigos
from skyle.backup.destino import listar
from skyle.config_desktop import pastas_para_confirmar
from skyle.backup.pacote import (
    Conteudo,
    ErroPacote,
    ModoSegredos,
    abrir_bytes,
    abrir_pacote,
    ler_manifesto,
    nome_valido,
)
from skyle.backup.servico import (
    BackupOcupado,
    Registro,
    ler_config,
    precisa_de_alerta,
    salvar_config,
    ultimo,
    ultimo_ok,
)
from skyle.models import Ator
from skyle.presenca import Presencas
from skyle.provedores import CacheProvedores
from skyle.seguranca import definir_token, garantir_token
from skyle.servicos import registrar_evento
from skyle.tarefas import iniciar_tarefas, parar_tarefas
from skyle.uso import ColetorUso
from skyle.verificador import Verificador
from skyle.erros import LIMITE_TEXTO

router = APIRouter(prefix="/backup", tags=["backup"])
logger = logging.getLogger("skyle")

TAMANHO_MAXIMO_ENVIO = 1024 * 1024 * 1024
Senha = Annotated[str, StringConstraints(min_length=8, max_length=256)]


class PacoteLeitura(BaseModel):
    """Um pacote na pasta de destino."""

    nome: str
    criado_em: str
    motivo: str
    tamanho: int
    segredos: str | None
    valido: bool


class BackupAntigoLeitura(BaseModel):
    """Uma cópia antiga de migração e os metadados para confirmação segura."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    nome: Annotated[
        str, StringConstraints(pattern=r"^(?:fase[^/\\]*|antes-[^/\\]*)\.sqlite$")
    ]
    tamanho: int = Field(ge=0)
    modificado_em: str
    # Strings preservam a precisão de timestamps e identificadores em JavaScript.
    modificado_ns: Annotated[str, StringConstraints(pattern=r"^\d{1,20}$")]
    identidade: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]+:[0-9a-f]+$")]


class EstadoBackup(BaseModel):
    """Tudo o que a seção Backup mostra."""

    modo: ModoSegredos
    horario: str
    fuso: str
    tem_senha: bool
    automatico: bool
    destino: str
    mesmo_lugar_dos_dados: bool
    ultimo: Registro | None
    ultimo_ok: Registro | None
    alerta: str | None
    pacotes: list[PacoteLeitura]
    backups_antigos: list[BackupAntigoLeitura]
    backups_antigos_erro: str | None


class ConfirmarRemocaoBackupsAntigos(BaseModel):
    """Confirmação explícita da lista exata exibida na interface."""

    model_config = ConfigDict(extra="forbid", str_max_length=LIMITE_TEXTO)
    confirmar: Literal[True]
    arquivos: list[BackupAntigoLeitura] = Field(min_length=1)


class FalhaRemocaoBackupAntigo(BaseModel):
    """Falha individual ao tentar remover uma cópia SQLite antiga."""

    nome: str
    erro: str


class RemocaoBackupsAntigos(BaseModel):
    """Resultado da remoção confirmada de cópias SQLite antigas."""

    removidos: list[str]
    falhas: list[FalhaRemocaoBackupAntigo]
    bytes_removidos: int


class ConfigSalvar(BaseModel):
    """Preferências; a senha só muda quando vem preenchida."""

    model_config = ConfigDict(extra="forbid", str_max_length=LIMITE_TEXTO)
    modo: ModoSegredos
    horario: str = Field(pattern=r"^\d{2}:\d{2}$")
    fuso: Annotated[str, StringConstraints(max_length=64)] = "UTC"
    deslocamento: int = Field(default=0, ge=-900, le=900)
    senha: Senha | None = None


class RestaurarDaLista(BaseModel):
    """Restaurar um pacote da pasta de destino."""

    model_config = ConfigDict(extra="forbid", str_max_length=LIMITE_TEXTO)
    nome: str
    senha: str | None = None


class Restaurado(BaseModel):
    """Resultado da restauração."""

    nome: str
    contagens: dict[str, int]
    schema_do_pacote: str
    migrado: bool
    segredos: str
    copia_anterior: str | None
    token_trocado: bool
    # Pastas do pacote que existem neste computador; a interface pergunta antes de usar.
    pastas_sugeridas: dict[str, str] = {}


def _pacotes(request: Request) -> list[PacoteLeitura]:
    backup = request.app.state.backup
    lista = []
    for info in listar(backup.destino):
        try:
            segredos, valido = ler_manifesto(backup.destino.pasta / info.nome).get("segredos"), True
        except ErroPacote:
            segredos, valido = None, False
        lista.append(
            PacoteLeitura(
                nome=info.nome,
                criado_em=info.criado_em.isoformat(timespec="seconds"),
                motivo=info.motivo,
                tamanho=info.tamanho,
                segredos=segredos,
                valido=valido,
            )
        )
    return lista


def _estado(request: Request, sessao: Session) -> EstadoBackup:
    config = ler_config(sessao)
    backup = request.app.state.backup
    tentativa, certo = ultimo(sessao), ultimo_ok(sessao)
    try:
        lista_antigos = [
            BackupAntigoLeitura(
                nome=arquivo.nome,
                tamanho=arquivo.tamanho,
                modificado_em=arquivo.modificado_em,
                modificado_ns=str(arquivo.modificado_ns),
                identidade=arquivo.identidade,
            )
            for arquivo in backups_antigos.listar(backup.data_dir)
        ]
        erro_antigos = None
    except backups_antigos.ErroBackupsAntigos as erro:
        lista_antigos = []
        erro_antigos = str(erro)
    return EstadoBackup(
        modo=config.modo,
        horario=config.horario,
        fuso=config.fuso,
        tem_senha=config.tem_senha,
        automatico=request.app.state.ambiente.backup_automatico,
        destino=backup.destino.exibido,
        mesmo_lugar_dos_dados=backup.destino.mesmo_lugar_dos_dados,
        ultimo=tentativa,
        ultimo_ok=certo,
        alerta=precisa_de_alerta(sessao),
        pacotes=_pacotes(request),
        backups_antigos=lista_antigos,
        backups_antigos_erro=erro_antigos,
    )


@router.get("", response_model=EstadoBackup)
def estado(request: Request, sessao: SessaoDep) -> EstadoBackup:
    """Situação do backup, configuração e pacotes."""
    return _estado(request, sessao)


@router.put("/config", response_model=EstadoBackup)
def configurar(corpo: ConfigSalvar, request: Request, sessao: SessaoDep) -> EstadoBackup:
    """Modo de segredos, horário e senha."""
    try:
        salvar_config(
            sessao,
            modo=corpo.modo,
            horario=corpo.horario,
            fuso=corpo.fuso,
            deslocamento=corpo.deslocamento,
            senha=corpo.senha,
        )
    except ValueError as erro:
        raise invalido(str(erro)) from erro
    sessao.commit()
    return _estado(request, sessao)


@router.post("/agora", response_model=EstadoBackup)
async def fazer_agora(request: Request) -> EstadoBackup:
    """Faz um pacote agora (pode levar alguns segundos com um banco grande)."""
    try:
        await asyncio.to_thread(request.app.state.backup.fazer, "manual")
    except BackupOcupado as erro:
        raise conflito(str(erro)) from erro
    except ErroPacote as erro:
        raise conflito(f"backup falhou: {erro}") from erro
    with Session(request.app.state.engine) as sessao:
        return _estado(request, sessao)


@router.post("/desenvolvimento/remover", response_model=RemocaoBackupsAntigos)
def remover_backups_antigos(
    corpo: ConfirmarRemocaoBackupsAntigos, request: Request
) -> RemocaoBackupsAntigos:
    """Remove só os arquivos SQLite antigos apresentados e confirmados pelo usuário."""
    backup = request.app.state.backup
    if not backup.trava.acquire(blocking=False):
        raise conflito(str(BackupOcupado("já há um backup ou uma restauração em andamento")))
    try:
        confirmados = [
            backups_antigos.BackupAntigo(
                nome=arquivo.nome,
                tamanho=arquivo.tamanho,
                modificado_em=arquivo.modificado_em,
                modificado_ns=int(arquivo.modificado_ns),
                identidade=arquivo.identidade,
            )
            for arquivo in corpo.arquivos
        ]
        try:
            resultado = backups_antigos.remover(backup.data_dir, confirmados)
        except backups_antigos.ErroBackupsAntigos as erro:
            raise conflito(str(erro)) from erro
        if resultado.removidos:
            try:
                with Session(backup.engine) as sessao:
                    registrar_evento(
                        sessao,
                        Ator.VOCE,
                        "backup_antigo_removido",
                        f"{len(resultado.removidos)} backups antigos removidos; "
                        f"{resultado.bytes_removidos} bytes liberados",
                    )
                    sessao.commit()
            except SQLAlchemyError:
                logger.exception("não foi possível registrar a remoção de backups antigos")
    finally:
        backup.trava.release()
    return RemocaoBackupsAntigos(
        removidos=list(resultado.removidos),
        falhas=[
            FalhaRemocaoBackupAntigo(nome=falha.nome, erro=falha.erro)
            for falha in resultado.falhas
        ],
        bytes_removidos=resultado.bytes_removidos,
    )


@router.get("/pacotes/{nome}")
def baixar(nome: str, request: Request) -> FileResponse:
    """Download do pacote."""
    arquivo = request.app.state.backup.destino.pasta / nome
    if not nome_valido(nome) or not arquivo.is_file():
        raise nao_encontrado(f"pacote {nome} não existe")
    return FileResponse(arquivo, media_type="application/zip", filename=nome)


@router.post("/restaurar", response_model=Restaurado)
async def restaurar_da_lista(corpo: RestaurarDaLista, request: Request) -> Restaurado:
    """Restaura um pacote da pasta de destino."""
    arquivo = request.app.state.backup.destino.pasta / corpo.nome
    if not nome_valido(corpo.nome) or not arquivo.is_file():
        raise nao_encontrado(f"pacote {corpo.nome} não existe")
    conteudo = await _abrir(lambda: abrir_pacote(arquivo, corpo.senha))
    return await restaurar_no_app(request, conteudo, corpo.nome)


@router.post("/restaurar/envio", response_model=Restaurado)
async def restaurar_enviado(
    request: Request,
    arquivo: Annotated[UploadFile, File()],
    senha: Annotated[str | None, Form()] = None,
) -> Restaurado:
    """Restaura um .zip enviado pela tela."""
    dados = await arquivo.read(TAMANHO_MAXIMO_ENVIO + 1)
    if len(dados) > TAMANHO_MAXIMO_ENVIO:
        raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, "pacote maior que 1 GB")
    conteudo = await _abrir(lambda: abrir_bytes(dados, senha or None))
    return await restaurar_no_app(request, conteudo, arquivo.filename or "pacote enviado")


async def _abrir(abrir) -> Conteudo:
    try:
        return await asyncio.to_thread(abrir)
    except ErroPacote as erro:
        raise invalido(str(erro)) from erro


async def restaurar_no_app(
    request: Request,
    conteudo: Conteudo,
    nome: str,
    *,
    copiar_atual: bool = True,
    token: str | None = None,
) -> Restaurado:
    """Prepara, faz o backup do estado atual, para as tarefas, troca e retoma.

    `copiar_atual=False` é para a importação num Skyle vazio, em que não há o que guardar.
    `token` grava o token informado (o antigo, quando o pacote veio sem os segredos).
    """
    app = request.app
    backup = app.state.backup
    if not backup.trava.acquire(blocking=False):
        raise conflito(str(BackupOcupado("já há um backup ou uma restauração em andamento")))
    try:
        locais = restauracao.ler_config_local(backup.banco)
        try:
            preparado = await asyncio.to_thread(
                restauracao.preparar, backup.data_dir, conteudo, locais
            )
        except ErroPacote as erro:
            raise invalido(str(erro)) from erro
        anterior = None
        try:
            if copiar_atual:
                anterior, _ = await asyncio.to_thread(backup.fazer_sem_trava, "antes-de-restaurar")
        except ErroPacote as erro:
            restauracao.descartar(preparado)
            raise conflito(
                f"não deu para salvar o estado atual antes de restaurar: {erro}"
            ) from erro
        await parar_tarefas(app)
        try:
            app.state.engine.dispose()
            await asyncio.to_thread(restauracao.trocar, backup.data_dir, preparado)
        finally:
            _recomecar_estado(app)
            iniciar_tarefas(app)
        token_antes = app.state.token
        with Session(app.state.engine) as sessao:
            if token is not None:
                definir_token(sessao, token)
            app.state.token, _ = garantir_token(sessao)
            alinhar_pastas_cadastradas(sessao, app.state.ambiente)
            registrar_evento(sessao, Ator.VOCE, "backup_restaurado", f"Backup restaurado: {nome}")
            sessao.commit()
    finally:
        backup.trava.release()
    return Restaurado(
        nome=nome,
        contagens=conteudo.manifesto.get("contagens", {}),
        schema_do_pacote=preparado.schema_do_pacote,
        migrado=preparado.migrado,
        segredos=str(conteudo.manifesto.get("segredos")),
        copia_anterior=anterior.name if anterior is not None else None,
        token_trocado=app.state.token != token_antes,
        pastas_sugeridas=(
            pastas_para_confirmar(conteudo.manifesto, backup.data_dir)
            if app.state.ambiente.desktop
            else {}
        ),
    )


def _recomecar_estado(app) -> None:
    """Caches em memória começam do zero com o banco novo."""
    app.state.verificador = Verificador()
    app.state.presencas = Presencas()
    app.state.cache_provedores = CacheProvedores()
    app.state.coletor_uso = ColetorUso(app.state.engine, app.state.ambiente.fontes_de_uso)
