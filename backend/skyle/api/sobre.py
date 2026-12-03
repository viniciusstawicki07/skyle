# SPDX-License-Identifier: AGPL-3.0-or-later
"""Dados da seção "Sobre" das configurações do Skyle."""

from __future__ import annotations

from fastapi import APIRouter, Request
from pydantic import BaseModel

from skyle import __version__, atualizacao, licenca
from skyle.api.dependencias import SessaoDep

router = APIRouter(tags=["sobre"])


class Sobre(BaseModel):
    """Versão, modo, pastas e a última verificação de atualização."""

    versao: str
    raiz_container: str | None
    raiz_host: str | None
    banco: str
    readme: str
    modo: str
    pasta_dados: str
    verificado_em: str | None = None
    estado_atualizacao: str | None = None
    url_release: str | None = None
    licenca: str = licenca.LICENCA
    url_licenca: str = "/LICENSE"
    url_marca: str = "/TRADEMARKS.md"
    url_avisos_terceiros: str = "/THIRD-PARTY-NOTICES.md"
    url_codigo_fonte: str | None = None


@router.get("/sobre", response_model=Sobre)
def sobre(request: Request, sessao: SessaoDep) -> Sobre:
    """Informações da instalação; nada aqui é segredo."""
    ambiente = request.app.state.ambiente
    situacao = atualizacao.situacao(sessao, ambiente.modo, None)
    return Sobre(
        versao=__version__,
        raiz_container=ambiente.raiz_projetos.as_posix() if ambiente.raiz_projetos else None,
        raiz_host=ambiente.raiz_host,
        banco=ambiente.db_path.as_posix(),
        readme="/README.md",
        modo=ambiente.modo,
        pasta_dados=str(ambiente.data_dir.resolve()),
        verificado_em=situacao.verificado_em,
        estado_atualizacao=situacao.estado,
        url_release=situacao.url_release,
        url_codigo_fonte=licenca.url_codigo_fonte(atualizacao.REPOSITORIO_OFICIAL, __version__),
    )
