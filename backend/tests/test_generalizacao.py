# SPDX-License-Identifier: AGPL-3.0-or-later
"""Preferências opcionais e compatibilidade sem alterações em arquivos existentes."""

from pathlib import Path

import pytest
from sqlmodel import Session

from skyle import arquivos
from skyle.deteccao import detectar
from skyle.models import Ator, Projeto
from skyle.preferencias import memoria_do_projeto, pipeline_do_projeto
from skyle.servidor_mcp import ErroFerramenta, identificar_agente


def test_opcionais_autenticados_e_persistentes(api):
    assert api.get('/api/opcionais').json() == {'ai_memory': False}
    assert api.put('/api/opcionais', json={'ai_memory': False}).json() == {'ai_memory': False}
    assert api.get('/api/opcionais').json() == {'ai_memory': False}
    assert api.put('/api/opcionais', json={'ai_memory': 'invalido'}).status_code == 422


def test_memoria_desligada_nao_coleta_nem_exige_fonte(api):
    api.put('/api/opcionais', json={'ai_memory': False})
    coletor = api.app.state.coletor_uso
    assert coletor.pasta('ai-memory') is None
    assert coletor.coletar(('ai-memory',)) == {}
    fontes = api.get('/api/uso/fontes').json()['fontes']
    memoria = next(fonte for fonte in fontes if fonte['fonte'] == 'ai-memory')
    assert not memoria['ligada'] and memoria['erro'] is None
    assert memoria['motivo'] == 'integração opcional desligada'


def test_projeto_sem_memoria_nao_exige_arquivos(api, projeto):
    resposta = api.patch(f"/api/projetos/{projeto['slug']}", json={
        'ai_memory': False, 'modelo_pipeline': 'generico',
    })
    assert resposta.status_code == 200
    assert resposta.json()['ai_memory'] is False
    assert api.get(f"/api/projetos/{projeto['slug']}").json()['modelo_pipeline'] == 'generico'


def test_legacy_mantem_memoria_e_stawix_sem_regravar(tmp_path: Path):
    (tmp_path / '.ai-memory.toml').write_text('project = "exemplo"', encoding='utf-8')
    texto = arquivos.aplicar_bloco(
        '# Regras\n', arquivos.bloco_agents('exemplo', modelo_pipeline='stawix-pipeline')
    )
    (tmp_path / 'AGENTS.md').write_text(texto, encoding='utf-8')
    legado = Projeto(pasta_container=str(tmp_path))
    assert memoria_do_projeto(legado)
    assert pipeline_do_projeto(legado) == 'stawix-pipeline'
    plano = arquivos.planejar(tmp_path, arquivos.Arquivo.AGENTS, 'exemplo', 'Exemplo')
    assert plano.acao == arquivos.Acao.NADA
    assert plano.conteudo == arquivos.ler_texto(tmp_path / 'AGENTS.md')
    legado.ai_memory = False
    legado.modelo_pipeline = 'generico'
    assert not memoria_do_projeto(legado)
    assert pipeline_do_projeto(legado) == 'generico'


def test_deteccao_desligada_nao_le_marcador(tmp_path: Path, monkeypatch):
    from skyle import deteccao  # pylint: disable=import-outside-toplevel
    original = deteccao._toml  # pylint: disable=protected-access

    def ler(caminho):
        assert caminho.name != '.ai-memory.toml'
        return original(caminho)

    monkeypatch.setattr(deteccao, '_toml', ler)
    assert not detectar(tmp_path, ai_memory=False).ai_memory


def test_modelos_independentes_e_preservacao_de_conteudo(tmp_path: Path):
    (tmp_path / 'AGENTS.md').write_text('# Regras locais\n', encoding='utf-8')
    planos = arquivos.gravar(
        tmp_path, [arquivos.Arquivo.AGENTS], 'exemplo', 'Exemplo',
        modelo_pipeline='stawix-pipeline',
    )
    assert 'stawix-pipeline' in planos[0].conteudo
    planos = arquivos.gravar(
        tmp_path, [arquivos.Arquivo.AGENTS], 'exemplo', 'Exemplo', modelo_pipeline='generico'
    )
    assert planos[0].conteudo.splitlines()[0] == '# Regras locais'
    assert 'stawix-pipeline' not in planos[0].conteudo


def test_cadastro_mcp_sem_promessa_de_presenca_ou_uso(api):
    resposta = api.post('/api/agentes', json={'nome': 'Assistente Exemplo'})
    assert resposta.status_code == 201
    assert resposta.json() == {
        'id': 'assistente-exemplo', 'nome': 'Assistente Exemplo', 'presenca': False, 'uso': False
    }
    agentes = api.get('/api/agentes').json()
    assert len(agentes) == 4
    assert {'id': 'antigravity', 'nome': 'Antigravity', 'presenca': True, 'uso': False} in agentes
    assert api.post('/api/agentes', json={'nome': 'Antigravity'}).status_code == 409
    assert api.post('/api/agentes', json={'nome': 'Assistente Exemplo'}).status_code == 409
    for nome in ('voce', 'sistema', '   '):
        assert api.post('/api/agentes', json={'nome': nome}).status_code == 422
    with Session(api.app.state.engine) as sessao:
        assert identificar_agente('assistente-exemplo', '', sessao) == Ator('assistente-exemplo')
        with pytest.raises(ErroFerramenta):
            identificar_agente(None, 'sistema', sessao)
    # Antigravity é agente pronto: pelo clientInfo ou pelo parâmetro, sem cadastro.
    assert identificar_agente('Antigravity MCP Client', None) == Ator.ANTIGRAVITY
    assert identificar_agente(None, 'antigravity') == Ator.ANTIGRAVITY
