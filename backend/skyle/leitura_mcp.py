# SPDX-License-Identifier: AGPL-3.0-or-later
"""Leitura de cards pelos agentes no MCP: texto compacto e anexos como imagem.

Nada aqui grava no banco nem gera evento; o servidor MCP só formata o que o
agente precisa para trabalhar sem abrir a interface ou a API.
"""

from __future__ import annotations

import base64
import io
from pathlib import Path

from mcp.types import ImageContent
from PIL import Image, UnidentifiedImageError
from sqlmodel import Session, col, select

from skyle import referencias
from skyle.models import Anexo, Bug, Card, Componente, Marco, Projeto
from skyle.servicos import NOME_COLUNA, passos_de_teste

LIMITE_DESCRICAO = 1500
# Lado e tamanho que os agentes aceitam sem reduzir de novo do lado deles.
LADO_MAXIMO = 1568
BYTES_MAXIMO = 3_750_000
_ASSINATURAS = (
    (b"\x89PNG\r\n\x1a\n", "image/png"),
    (b"\xff\xd8\xff", "image/jpeg"),
    (b"GIF87a", "image/gif"),
    (b"GIF89a", "image/gif"),
)


class AnexoRecusado(Exception):
    """Anexo que não pode ir ao agente; a mensagem cabe em uma linha."""


def anexos_do_card(sessao: Session, card: Card) -> list[Anexo]:
    """Anexos na ordem em que foram colados; o número do agente é a posição + 1."""
    return list(
        sessao.exec(select(Anexo).where(Anexo.card_id == card.id).order_by(col(Anexo.id)))
    )


def _checklist(card: Card) -> list[str]:
    if not card.passos:
        return []
    feitos = sum(passo.concluido for passo in card.passos)
    linhas = [f"checklist {feitos}/{len(card.passos)}:"]
    for numero, passo in enumerate(card.passos, start=1):
        linhas.append(f"[{'x' if passo.concluido else ' '}] {numero}. {passo.texto}")
    return linhas


def _cabecalho(card: Card) -> str:
    return f"#{card.numero} · {card.tipo} · {card.titulo}"


def citacao_do_card(sessao: Session, card: Card) -> str | None:
    """Como o agente cita o card nos commits e no CHANGELOG, só quando o projeto tem
    prefixo (sem prefixo vale o `(#N)` de sempre e a resposta não cresce)."""
    projeto = sessao.get(Projeto, card.projeto_id)
    if projeto is None or not projeto.prefixo_cards:
        return None
    citacao = referencias.referencia(projeto.prefixo_cards, card.numero)
    return f"cite nos commits e no CHANGELOG como ({citacao})"


def resumo_ao_iniciar(sessao: Session, card: Card) -> str:
    """Resposta do `skyle_start` num card existente: o essencial para começar."""
    linhas = [f"ok {_cabecalho(card)}"]
    if citacao := citacao_do_card(sessao, card):
        linhas.append(citacao)
    if card.motivo_reabertura:
        linhas.append(f"reaberto pelo usuário: {card.motivo_reabertura.strip()}")
    descricao = card.descricao.strip()
    if len(descricao) > LIMITE_DESCRICAO:
        descricao = descricao[:LIMITE_DESCRICAO].rstrip() + "… (continua: skyle_card)"
    if descricao:
        linhas.append(descricao)
    bug = sessao.get(Bug, card.id)
    if bug is not None and any((bug.passos, bug.esperado, bug.obtido, bug.causa)):
        linhas.append(f"bug {bug.severidade}: passos, esperado e obtido em skyle_card")
    linhas.extend(_checklist(card))
    if quantidade := len(anexos_do_card(sessao, card)):
        linhas.append(f"anexos: {quantidade} (skyle_anexo)")
    return "\n".join(linhas)


def _tamanho(caminho: Path) -> str:
    if not caminho.is_file():
        return "arquivo ausente"
    tamanho = caminho.stat().st_size
    return f"{tamanho / 1024:.0f} KB" if tamanho >= 1024 else f"{tamanho} B"


def _bloco(rotulo: str, texto: str | None) -> list[str]:
    texto = (texto or "").strip()
    if not texto:
        return []
    return [f"{rotulo}: {texto}"] if "\n" not in texto else [f"{rotulo}:", texto]


def texto_do_card(sessao: Session, card: Card, pasta_anexos: Path | None) -> str:
    """Leitura completa do card para o `skyle_card`."""
    situacao = [f"coluna: {NOME_COLUNA[card.coluna]}"]
    if card.marco_id is not None and (marco := sessao.get(Marco, card.marco_id)):
        situacao.append(f"marco: {marco.nome}")
    if card.componente_id is not None and (comp := sessao.get(Componente, card.componente_id)):
        situacao.append(f"componente: {comp.nome}")
    linhas = [_cabecalho(card), " · ".join(situacao)]
    linhas.extend(_bloco("reaberto pelo usuário", card.motivo_reabertura))
    linhas.extend(_bloco("descrição", card.descricao))
    if (bug := sessao.get(Bug, card.id)) is not None:
        linhas.append(f"severidade: {bug.severidade}")
        for rotulo, valor in (
            ("passos", bug.passos),
            ("esperado", bug.esperado),
            ("obtido", bug.obtido),
            ("causa", bug.causa),
        ):
            linhas.extend(_bloco(rotulo, valor))
    linhas.extend(_checklist(card))
    if testar := passos_de_teste(card):
        linhas.append("como testar:")
        linhas.extend(f"{numero}. {passo}" for numero, passo in enumerate(testar, start=1))
    if anexos := anexos_do_card(sessao, card):
        linhas.append("anexos (skyle_anexo):")
        for numero, anexo in enumerate(anexos, start=1):
            caminho = pasta_anexos / anexo.arquivo if pasta_anexos else Path(anexo.arquivo)
            linhas.append(f"{numero}. {anexo.arquivo} · {_tamanho(caminho)}")
    return "\n".join(linhas)


def _tipo_da_imagem(conteudo: bytes) -> str | None:
    for assinatura, mime in _ASSINATURAS:
        if conteudo.startswith(assinatura):
            return mime
    if conteudo[:4] == b"RIFF" and conteudo[8:12] == b"WEBP":
        return "image/webp"
    return None


def _reduzir(conteudo: bytes) -> tuple[bytes, str]:
    """Reduz para caber em LADO_MAXIMO e BYTES_MAXIMO; PNG, ou JPEG se ainda for grande."""
    try:
        with Image.open(io.BytesIO(conteudo)) as original:
            imagem = original.convert("RGBA" if original.mode in ("RGBA", "LA", "P") else "RGB")
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as erro:
        raise AnexoRecusado("imagem ilegível") from erro
    imagem.thumbnail((LADO_MAXIMO, LADO_MAXIMO))
    saida = io.BytesIO()
    imagem.save(saida, format="PNG", optimize=True)
    if saida.tell() <= BYTES_MAXIMO:
        return saida.getvalue(), "image/png"
    saida = io.BytesIO()
    imagem.convert("RGB").save(saida, format="JPEG", quality=85)
    if saida.tell() > BYTES_MAXIMO:
        raise AnexoRecusado("imagem grande demais mesmo reduzida")
    return saida.getvalue(), "image/jpeg"


def _precisa_reduzir(conteudo: bytes) -> bool:
    if len(conteudo) > BYTES_MAXIMO:
        return True
    try:
        with Image.open(io.BytesIO(conteudo)) as imagem:
            return max(imagem.size) > LADO_MAXIMO
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as erro:
        raise AnexoRecusado("imagem ilegível") from erro


def imagem_do_anexo(anexo: Anexo, pasta_anexos: Path | None) -> ImageContent:
    """Anexo de imagem como conteúdo de imagem do MCP, reduzido se precisar."""
    if not anexo.mime.startswith("image/"):
        raise AnexoRecusado(f"anexo do tipo {anexo.mime} não é imagem")
    caminho = pasta_anexos / anexo.arquivo if pasta_anexos else None
    if caminho is None or not caminho.is_file():
        raise AnexoRecusado("arquivo do anexo ausente")
    conteudo = caminho.read_bytes()
    mime = _tipo_da_imagem(conteudo[:16])
    if mime is None:
        raise AnexoRecusado("arquivo do anexo não é imagem PNG, JPEG, GIF ou WebP")
    if _precisa_reduzir(conteudo):
        conteudo, mime = _reduzir(conteudo)
    return ImageContent(
        type="image", data=base64.b64encode(conteudo).decode("ascii"), mime_type=mime
    )
