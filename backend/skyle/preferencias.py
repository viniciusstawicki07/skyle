# SPDX-License-Identifier: AGPL-3.0-or-later
"""Integrações opcionais e compatibilidade com projetos já cadastrados."""

from pathlib import Path

from sqlmodel import Session, select

from skyle.arquivos import ler_texto
from skyle.models import Config, Projeto

AI_MEMORY_URL = "https://github.com/akitaonrails/ai-memory"


def memoria_global(sessao: Session) -> bool:
    """O padrão preserva fontes e marcadores de instalações existentes."""
    config = sessao.get(Config, "integracao.ai_memory")
    return config is None or config.valor == "true"


def memoria_do_projeto(projeto: Projeto) -> bool:
    """NULL é legado: reconhecer marcador sem exigir nenhum arquivo novo."""
    if projeto.ai_memory is not None:
        return projeto.ai_memory
    pasta = projeto.pasta_container or projeto.pasta_host
    return bool(pasta and (Path(pasta) / ".ai-memory.toml").is_file())


def pipeline_do_projeto(projeto: Projeto) -> str:
    """Blocos Stawix existentes mantêm seu modelo sem regravar arquivos."""
    if projeto.modelo_pipeline is not None:
        return projeto.modelo_pipeline
    pasta = projeto.pasta_container or projeto.pasta_host
    if pasta:
        for nome in ("AGENTS.md", "CLAUDE.md"):
            if "stawix-pipeline" in (ler_texto(Path(pasta) / nome) or ""):
                return "stawix-pipeline"
    return "generico"


def preservar_legado(sessao: Session, fonte_memoria: bool = False) -> None:
    """Registra a detecção anterior uma vez, sem regravar arquivos dos projetos."""
    projetos = list(sessao.exec(select(Projeto)))
    if sessao.get(Config, "integracao.ai_memory") is None:
        ligada = fonte_memoria or any(memoria_do_projeto(projeto) for projeto in projetos)
        sessao.add(Config(chave="integracao.ai_memory", valor=str(ligada).lower()))
        sessao.flush()
    for projeto in projetos:
        if projeto.ai_memory is None and memoria_global(sessao):
            projeto.ai_memory = memoria_do_projeto(projeto)
        if projeto.modelo_pipeline is None:
            projeto.modelo_pipeline = pipeline_do_projeto(projeto)
        sessao.add(projeto)
    sessao.commit()
