# SPDX-License-Identifier: AGPL-3.0-or-later
"""Preferências globais das integrações opcionais."""

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict

from skyle.api.dependencias import SessaoDep
from skyle.models import Config
from skyle.preferencias import memoria_global
from skyle.erros import LIMITE_TEXTO

router = APIRouter(prefix="/opcionais", tags=["integrações opcionais"])


class Opcionais(BaseModel):
    """O controle global limita as escolhas por projeto."""

    model_config = ConfigDict(extra="forbid", str_max_length=LIMITE_TEXTO)
    ai_memory: bool


@router.get("", response_model=Opcionais)
def ler(sessao: SessaoDep):
    """Estado global; não exige ai-memory instalado."""
    return Opcionais(ai_memory=memoria_global(sessao))


@router.put("", response_model=Opcionais)
def salvar(dados: Opcionais, sessao: SessaoDep):
    """Desligar não apaga histórico nem preferências dos projetos."""
    sessao.merge(Config(chave="integracao.ai_memory", valor=str(dados.ai_memory).lower()))
    sessao.commit()
    return dados
