# SPDX-License-Identifier: AGPL-3.0-or-later
"""Inicia o servidor: python -m skyle."""

import gc
import logging

import uvicorn

from skyle.app import criar_app
from skyle.config import Ambiente


def main() -> None:
    """Sobe o Uvicorn com a configuração das variáveis SKYLE_*."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s:     %(message)s")
    # Congela só o grafo rastreado dos imports antes de carregar configuração, app,
    # engine ou dados. O GC continua ativo e coleta normalmente objetos criados depois.
    gc.collect()
    gc.freeze()
    ambiente = Ambiente.carregar()
    uvicorn.run(criar_app(ambiente), host=ambiente.host, port=ambiente.port)


if __name__ == "__main__":
    main()
