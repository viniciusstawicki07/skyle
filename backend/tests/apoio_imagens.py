# SPDX-License-Identifier: AGPL-3.0-or-later
"""Imagens pequenas e válidas para os testes de anexos (o Skyle confere o arquivo inteiro)."""

import io

from PIL import Image


def imagem(formato: str = "PNG", tamanho: tuple[int, int] = (4, 4)) -> bytes:
    """Bytes de uma imagem de verdade no formato pedido."""
    saida = io.BytesIO()
    Image.new("RGB", tamanho, (43, 183, 168)).save(saida, format=formato)
    return saida.getvalue()


PNG = imagem("PNG")
