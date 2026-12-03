# SPDX-License-Identifier: AGPL-3.0-or-later
"""Rotas de anexos: prints colados nos cards.

Só imagens PNG, JPEG, GIF e WebP, identificadas pelo conteúdo do arquivo
(o tipo informado pelo navegador é ignorado). SVG fica de fora por poder
carregar script.
"""

from __future__ import annotations

import io
import uuid
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request, UploadFile, status
from fastapi.responses import FileResponse
from PIL import Image
from sqlmodel import Session

from skyle.api.dependencias import CardDep, SessaoDep, nao_encontrado, registrar_acao
from skyle.api.esquemas import AnexoLeitura
from skyle.estatisticas_diarias import reconstruir_diarios
from skyle.models import Anexo, Projeto

router = APIRouter(tags=["anexos"])

TAMANHO_MAXIMO = 10 * 1024 * 1024
_EXTENSAO = {"image/png": ".png", "image/jpeg": ".jpg", "image/gif": ".gif", "image/webp": ".webp"}


def pasta_anexos(request: Request) -> Path:
    """Pasta dos arquivos, dentro da pasta de dados."""
    return request.app.state.ambiente.data_dir / "anexos"


def tipo_da_imagem(inicio: bytes) -> str | None:
    """Tipo MIME pela assinatura do arquivo, ou None se não for imagem aceita."""
    if inicio.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if inicio.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if inicio.startswith((b"GIF87a", b"GIF89a")):
        return "image/gif"
    if inicio[:4] == b"RIFF" and inicio[8:12] == b"WEBP":
        return "image/webp"
    return None


_FORMATO_PIL = {"image/png": "PNG", "image/jpeg": "JPEG", "image/gif": "GIF", "image/webp": "WEBP"}


def imagem_confere(conteudo: bytes, mime: str) -> bool:
    """O Pillow abre o arquivo inteiro como o tipo da assinatura (e não é uma bomba)."""
    try:
        with Image.open(io.BytesIO(conteudo)) as imagem:
            formato = imagem.format
            imagem.verify()
    except Exception:  # pylint: disable=broad-exception-caught  # qualquer falha é recusa
        return False
    return formato == _FORMATO_PIL[mime]


def apagar_arquivos(request: Request, arquivos: list[str]) -> None:
    """Remove arquivos de anexos já apagados do banco."""
    pasta = pasta_anexos(request)
    for nome in arquivos:
        (pasta / nome).unlink(missing_ok=True)


def finalizar_exclusao(sessao: Session, request: Request, arquivos: list[str]) -> None:
    """Persiste a exclusão, reconstrói os agregados e remove seus anexos."""
    sessao.flush()
    reconstruir_diarios(sessao)
    sessao.commit()
    apagar_arquivos(request, arquivos)


@router.post(
    "/cards/{card_id}/anexos", response_model=AnexoLeitura, status_code=status.HTTP_201_CREATED
)
def anexar(card: CardDep, arquivo: UploadFile, sessao: SessaoDep, request: Request):
    """Anexa uma imagem ao card (campo `arquivo`, multipart). Até 10 MB."""
    conteudo = arquivo.file.read(TAMANHO_MAXIMO + 1)
    if len(conteudo) > TAMANHO_MAXIMO:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE, detail="anexo maior que 10 MB"
        )
    mime = tipo_da_imagem(conteudo[:16])
    if mime is None or not imagem_confere(conteudo, mime):
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="anexo precisa ser imagem PNG, JPEG, GIF ou WebP",
        )
    pasta = pasta_anexos(request)
    pasta.mkdir(parents=True, exist_ok=True)
    nome = f"{uuid.uuid4().hex}{_EXTENSAO[mime]}"
    (pasta / nome).write_bytes(conteudo)

    anexo = Anexo(card_id=card.id, arquivo=nome, mime=mime)
    sessao.add(anexo)
    projeto = sessao.get(Projeto, card.projeto_id)
    registrar_acao(sessao, "anexo_adicionado", f"Imagem anexada ao #{card.numero}", projeto, card)
    try:
        sessao.commit()
    except Exception:
        (pasta / nome).unlink(missing_ok=True)
        raise
    sessao.refresh(anexo)
    return anexo


@router.get("/anexos/{anexo_id}", response_class=FileResponse)
def baixar_anexo(anexo_id: int, sessao: SessaoDep, request: Request):
    """Devolve a imagem do anexo."""
    anexo = sessao.get(Anexo, anexo_id)
    caminho = pasta_anexos(request) / anexo.arquivo if anexo else None
    if anexo is None or caminho is None or not caminho.is_file():
        raise nao_encontrado(f"anexo {anexo_id} não existe")
    return FileResponse(
        caminho, media_type=anexo.mime, headers={"X-Content-Type-Options": "nosniff"}
    )
