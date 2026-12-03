// SPDX-License-Identifier: AGPL-3.0-or-later
import { describe, expect, it } from 'vitest'
import { caminhoDe, lerRota } from './rotas.ts'

describe('rotas de configurações', () => {
  it('mantém atalhos antigos e abre as seções próprias', () => {
    expect(lerRota('/configuracoes')).toEqual({ tela: 'configuracoes', secao: 'aparencia' })
    expect(lerRota('/configuracoes/integracoes')).toEqual({ tela: 'configuracoes', secao: 'github' })
    expect(lerRota('/configuracoes/gitlab')).toEqual({ tela: 'configuracoes', secao: 'gitlab' })
    expect(lerRota('/configuracoes/precos')).toEqual({ tela: 'configuracoes', secao: 'precos' })
    expect(caminhoDe({ tela: 'configuracoes', secao: 'backup' })).toBe('/configuracoes/backup')
  })
})

describe('rotas de atividade', () => {
  it('lê e preserva o filtro de projeto na URL', () => {
    const rota = lerRota('/atividade?projeto=skyle%20web')

    expect(rota).toEqual({ tela: 'atividade', projeto: 'skyle web' })
    expect(caminhoDe(rota)).toBe('/atividade?projeto=skyle+web')
  })

  it('mantém a atividade global sem query de projeto', () => {
    expect(lerRota('/atividade')).toEqual({ tela: 'atividade' })
    expect(caminhoDe({ tela: 'atividade' })).toBe('/atividade')
  })

  it('restaura o detalhe do card pelo id ao abrir ou voltar à rota', () => {
    const rota = lerRota('/projetos/skyle/kanban?card_id=42')

    expect(rota).toEqual({ tela: 'projeto', slug: 'skyle', aba: 'kanban', card_id: 42 })
    expect(caminhoDe(rota)).toBe('/projetos/skyle/kanban?card_id=42')
    expect(lerRota('/projetos/skyle/bugs?card_id=42')).toEqual({
      tela: 'projeto', slug: 'skyle', aba: 'bugs', card_id: 42,
    })
  })
})

describe('rotas de estatísticas gerais', () => {
  it('abre o workspace por padrão e preserva o escopo global', () => {
    expect(lerRota('/estatisticas')).toEqual({ tela: 'estatisticas', escopo: 'workspace' })
    expect(lerRota('/estatisticas?escopo=todos')).toEqual({ tela: 'estatisticas', escopo: 'todos' })
    expect(caminhoDe({ tela: 'estatisticas', escopo: 'workspace' })).toBe('/estatisticas')
    expect(caminhoDe({ tela: 'estatisticas', escopo: 'todos' })).toBe('/estatisticas?escopo=todos')
  })
})
