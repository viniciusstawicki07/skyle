# SPDX-License-Identifier: AGPL-3.0-or-later
"""Versão desktop: pastas nativas, reinício do servidor e importação de um backup do Docker.

As rotas de leitura respondem nos dois modos (a tela decide o que mostrar pelo `modo`);
as que mudam algo só existem no desktop.
"""

from __future__ import annotations

import asyncio
import io
import json
import sqlite3
import zipfile
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile, status
from pydantic import BaseModel
from sqlmodel import Session, func, select

from skyle import config_desktop
from skyle.api.backup import TAMANHO_MAXIMO_ENVIO, restaurar_no_app
from skyle.api.dependencias import conflito, invalido, nao_encontrado
from skyle.backup.pacote import MANIFESTO, ErroPacote, ModoSegredos, abrir_bytes
from skyle.config import Ambiente
from skyle.models import Workspace
from skyle.seguranca import token_aceitavel

router = APIRouter(prefix="/desktop", tags=["desktop"])

# Código fixo para a tela pedir o token antigo, sem depender do texto da mensagem.
TOKEN_NECESSARIO = "token_necessario"  # nosec B105
SENHA_NECESSARIA = "senha_necessaria"


class EstadoDesktop(BaseModel):
    """Modo, pastas de dados e o que foi configurado."""

    modo: str
    pasta_dados: str
    pasta_logs: str | None
    pastas: config_desktop.PastasDesktop | None
    # As pastas gravadas diferem das que o servidor está usando: falta reiniciar.
    reiniciar_necessario: bool
    pode_reiniciar: bool
    sem_dados: bool


class ResumoImportacao(BaseModel):
    """O que entrou com a importação."""

    nome: str
    workspaces: int
    projetos: int
    cards: int
    anexos: int
    schema_do_pacote: str
    migrado: bool
    segredos: str
    token_preservado: bool
    # Pastas do pacote que existem neste computador; a interface pergunta antes de usar.
    pastas_sugeridas: dict[str, str] = {}


def _ambiente(request: Request) -> Ambiente:
    return request.app.state.ambiente


def _exigir_desktop(request: Request) -> Ambiente:
    ambiente = _ambiente(request)
    if not ambiente.desktop:
        raise nao_encontrado("disponível só na versão desktop; no Docker, use o .env")
    return ambiente


def _pastas_em_uso(ambiente: Ambiente) -> config_desktop.PastasDesktop:
    def texto(caminho: Path | None) -> str:
        return str(caminho) if caminho is not None else ""

    return config_desktop.PastasDesktop(
        raiz_projetos=texto(ambiente.raiz_projetos),
        fonte_claude=texto(ambiente.fonte_claude),
        fonte_codex=texto(ambiente.fonte_codex),
        fonte_ai_memory=texto(ambiente.fonte_ai_memory),
        pasta_backup=texto(ambiente.backup_dir),
    )


def _sem_dados(request: Request) -> bool:
    with Session(request.app.state.engine) as sessao:
        return not sessao.exec(select(func.count()).select_from(Workspace)).one()


def _estado(request: Request) -> EstadoDesktop:
    ambiente = _ambiente(request)
    pastas = None
    pendente = False
    if ambiente.desktop:
        pastas = config_desktop.ler_pastas(ambiente.data_dir)
        pendente = pastas != _pastas_em_uso(ambiente)
    return EstadoDesktop(
        modo=ambiente.modo,
        pasta_dados=str(ambiente.data_dir.resolve()),
        pasta_logs=str(ambiente.pasta_logs.resolve()) if ambiente.desktop else None,
        pastas=pastas,
        reiniciar_necessario=pendente,
        pode_reiniciar=callable(getattr(request.app.state, "reiniciar", None)),
        sem_dados=_sem_dados(request),
    )


@router.get("", response_model=EstadoDesktop)
def estado(request: Request) -> EstadoDesktop:
    """Modo de execução e pastas; nada aqui é segredo."""
    return _estado(request)


@router.put("/pastas", response_model=EstadoDesktop)
def salvar_pastas(corpo: config_desktop.PastasDesktop, request: Request) -> EstadoDesktop:
    """Grava as pastas nativas; passam a valer depois de reiniciar o servidor."""
    ambiente = _exigir_desktop(request)
    try:
        pastas = config_desktop.validar_pastas(corpo)
    except config_desktop.PastaInvalida as erro:
        raise invalido(str(erro)) from erro
    config_desktop.gravar_pastas(ambiente.data_dir, pastas)
    return _estado(request)


@router.post("/reiniciar", status_code=status.HTTP_202_ACCEPTED)
def reiniciar(request: Request) -> dict[str, bool]:
    """Pede ao aplicativo para recriar o servidor com as pastas novas (mesma porta)."""
    _exigir_desktop(request)
    pedir = getattr(request.app.state, "reiniciar", None)
    if not callable(pedir):
        raise conflito("reinício indisponível: feche pelo ícone da bandeja (Sair) e abra de novo")
    pedir()
    return {"ok": True}


def _contar(banco: Path, anexos: Path) -> dict[str, int]:
    conexao = sqlite3.connect(f"file:{banco.as_posix()}?mode=ro", uri=True)
    try:
        resultado = {}
        for tabela in ("workspace", "projeto", "card"):
            # Nome da tabela vem da tupla fixa acima.
            resultado[tabela] = int(
                conexao.execute(f"SELECT COUNT(*) FROM {tabela}").fetchone()[0]  # nosec B608
            )
    finally:
        conexao.close()
    arquivos = anexos.rglob("*") if anexos.is_dir() else ()
    resultado["anexos"] = sum(1 for item in arquivos if item.is_file())
    return resultado


def _modo_segredos(dados: bytes) -> str | None:
    """Modo de segredos do manifesto visível; None se não der para ler (a abertura explica)."""
    try:
        with zipfile.ZipFile(io.BytesIO(dados)) as pacote:
            manifesto = json.loads(pacote.read(MANIFESTO))
    except (zipfile.BadZipFile, KeyError, ValueError):
        return None
    return manifesto.get("segredos") if isinstance(manifesto, dict) else None


@router.post("/importar", response_model=ResumoImportacao)
async def importar(
    request: Request,
    arquivo: Annotated[UploadFile, File()],
    senha: Annotated[str | None, Form()] = None,
    token_antigo: Annotated[str | None, Form()] = None,
) -> ResumoImportacao:
    """Importa um backup do Skyle (formato 1) num desktop ainda sem dados.

    O token de acesso é preservado: os hooks e o MCP dos agentes usam o mesmo SKYLE_TOKEN.
    Num pacote gerado sem os segredos, a importação pede o token antigo em vez de gerar outro.
    """
    ambiente = _exigir_desktop(request)
    if not _sem_dados(request):
        raise conflito("este Skyle já tem dados; para trocar tudo, use Configurações › Backup")
    dados = await arquivo.read(TAMANHO_MAXIMO_ENVIO + 1)
    if len(dados) > TAMANHO_MAXIMO_ENVIO:
        raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, "pacote maior que 1 GB")
    if not senha and _modo_segredos(dados) == ModoSegredos.CRIPTOGRAFAR.value:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, SENHA_NECESSARIA)
    try:
        conteudo = await asyncio.to_thread(abrir_bytes, dados, senha or None)
    except ErroPacote as erro:
        raise invalido(str(erro)) from erro
    token = (token_antigo or "").strip() or None
    sem_segredos = conteudo.manifesto.get("segredos") == ModoSegredos.EXCLUIR.value
    if sem_segredos and token is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, TOKEN_NECESSARIO)
    if token is not None and not token_aceitavel(token):
        raise invalido("token em formato inválido: copie o valor de SKYLE_TOKEN inteiro")
    resultado = await restaurar_no_app(
        request,
        conteudo,
        arquivo.filename or "pacote enviado",
        copiar_atual=False,
        token=token if sem_segredos else None,
    )
    contagens = _contar(ambiente.db_path, ambiente.data_dir / "anexos")
    return ResumoImportacao(
        nome=resultado.nome,
        workspaces=contagens["workspace"],
        projetos=contagens["projeto"],
        cards=contagens["card"],
        anexos=contagens["anexos"],
        schema_do_pacote=resultado.schema_do_pacote,
        migrado=resultado.migrado,
        segredos=resultado.segredos,
        token_preservado=True,
        pastas_sugeridas=resultado.pastas_sugeridas,
    )
