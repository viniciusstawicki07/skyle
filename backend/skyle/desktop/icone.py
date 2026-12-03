# SPDX-License-Identifier: AGPL-3.0-or-later
"""Ícone da bandeja e do executável, desenhado a partir de `docs/marca/skyle-mark.svg`.

O símbolo é feito só de polígonos com cor e opacidade, então o Pillow desenha sem
precisar de um renderizador de SVG. Assim a bandeja usa exatamente a marca oficial.
"""

from __future__ import annotations

import io
import re
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from skyle.config_desktop import pasta_do_pacote

_POLIGONO = re.compile(r"<polygon\s+([^>]*?)/?>")
_ATRIBUTO = re.compile(r'(\w[\w-]*)="([^"]*)"')
_LADO_SVG = 100


def caminho_da_marca() -> Path:
    """O SVG da marca: junto do executável empacotado ou em docs/marca no repositório."""
    empacotado = pasta_do_pacote() / "marca" / "skyle-mark.svg"
    if empacotado.is_file():
        return empacotado
    return Path(__file__).resolve().parents[3] / "docs" / "marca" / "skyle-mark.svg"


def desenhar(lado: int = 64, svg: Path | None = None) -> Image.Image:
    """Imagem RGBA quadrada com o símbolo."""
    texto = (svg or caminho_da_marca()).read_text(encoding="utf-8")
    escala = lado / _LADO_SVG
    imagem = Image.new("RGBA", (lado, lado), (0, 0, 0, 0))
    for achado in _POLIGONO.finditer(texto):
        atributos = dict(_ATRIBUTO.findall(achado.group(1)))
        numeros = [float(n) for n in re.split(r"[\s,]+", atributos.get("points", "").strip()) if n]
        pontos = [(x * escala, y * escala) for x, y in zip(numeros[::2], numeros[1::2])]
        cor = atributos.get("fill", "#000000").lstrip("#")
        alfa = round(255 * float(atributos.get("opacity", "1")))
        rgba = (int(cor[0:2], 16), int(cor[2:4], 16), int(cor[4:6], 16), alfa)
        camada = Image.new("RGBA", imagem.size, (0, 0, 0, 0))
        ImageDraw.Draw(camada).polygon(pontos, fill=rgba)
        imagem = Image.alpha_composite(imagem, camada)
    return imagem


def com_contagem(imagem: Image.Image, contagem: int) -> Image.Image:  # pylint: disable=too-many-locals
    """Símbolo com a contagem de cards em testes num selo vermelho no canto (99+ no máximo)."""
    if contagem <= 0:
        return imagem
    lado = imagem.width
    texto = "99+" if contagem > 99 else str(contagem)
    resultado = imagem.copy()
    desenho = ImageDraw.Draw(resultado)
    altura = round(lado * 0.5)
    largura = max(altura, round(altura * (0.5 + 0.32 * len(texto))))
    caixa = (lado - largura, 0, lado - 1, altura - 1)
    # Vermelho de bug dos tokens da marca (--sk-bug), com borda branca para destacar.
    desenho.rounded_rectangle(
        caixa,
        radius=altura // 2,
        fill=(229, 72, 77, 255),
        outline=(255, 255, 255, 255),
        width=max(1, lado // 32),
    )
    fonte = ImageFont.load_default(size=round(altura * 0.72))
    esquerda, topo, direita, base = desenho.textbbox((0, 0), texto, font=fonte)
    x = caixa[0] + (largura - (direita - esquerda)) / 2 - esquerda
    y = (altura - (base - topo)) / 2 - topo
    desenho.text((x, y), texto, font=fonte, fill=(255, 255, 255, 255))
    return resultado


def gravar_png(destino: Path, lado: int = 256, svg: Path | None = None) -> Path:
    """PNG do símbolo (ícone dos avisos nativos). Só regrava o arquivo quando ele mudou."""
    destino.parent.mkdir(parents=True, exist_ok=True)
    memoria = io.BytesIO()
    desenhar(lado, svg).save(memoria, format="PNG")
    conteudo = memoria.getvalue()
    try:
        if destino.read_bytes() == conteudo:
            return destino
    except OSError:
        pass
    destino.write_bytes(conteudo)
    return destino


def gravar_ico(destino: Path, svg: Path | None = None) -> Path:
    """`.ico` com vários tamanhos, para o executável do Windows."""
    destino.parent.mkdir(parents=True, exist_ok=True)
    tamanhos = [(lado, lado) for lado in (16, 24, 32, 48, 64, 256)]
    desenhar(256, svg).save(destino, sizes=tamanhos)
    return destino
