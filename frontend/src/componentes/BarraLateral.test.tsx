// SPDX-License-Identifier: AGPL-3.0-or-later
import { fireEvent, render, screen } from '@testing-library/react'
import { instalarApiFalsa } from '../test/apiFalsa.ts'
import { esquecerModo } from '../util/desktop.ts'
import { describe, expect, it, vi } from 'vitest'
import { BarraLateral } from './BarraLateral.tsx'

vi.mock('./StatusAgentes.tsx', () => ({ StatusAgentes: () => null }))

describe('agentes no topo da sidebar', () => {
  it('fica logo abaixo de Configurações e abre a seção Agentes', () => {
    const abrir = vi.fn()
    render(<BarraLateral noInicio naAtividade={false} nasEstatisticas={false} nasConfiguracoes={false}
      projetos={[]} projetoAberto={null} aoIrParaInicio={vi.fn()} aoAbrirAtividade={vi.fn()}
      aoAbrirEstatisticas={vi.fn()} aoAbrirProjeto={vi.fn()} aoAbrirConfiguracoes={abrir} aoSair={vi.fn()} />)
    const agentes = screen.getByRole('button', { name: 'Agentes via MCP' })
    const inicio = screen.getByRole('button', { name: 'Início' })
    const configuracoes = screen.getByRole('button', { name: 'Configurações' })
    expect(inicio.compareDocumentPosition(agentes) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    expect(configuracoes.compareDocumentPosition(agentes) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    expect(agentes.closest('.lateral__agentes')?.previousElementSibling)
      .toBe(configuracoes.closest('.lateral__itens'))
    fireEvent.click(agentes)
    expect(abrir).toHaveBeenCalledWith('agentes')
  })
})

describe('sair deste navegador', () => {
  const barra = () => render(<BarraLateral noInicio naAtividade={false} nasEstatisticas={false} nasConfiguracoes={false}
    projetos={[]} projetoAberto={null} aoIrParaInicio={vi.fn()} aoAbrirAtividade={vi.fn()}
    aoAbrirEstatisticas={vi.fn()} aoAbrirProjeto={vi.fn()} aoAbrirConfiguracoes={vi.fn()} aoSair={vi.fn()} />)

  beforeEach(() => esquecerModo())

  it('aparece no navegador', async () => {
    instalarApiFalsa()
    barra()
    expect(await screen.findByRole('button', { name: 'Sair deste navegador' })).toBeInTheDocument()
  })

  it('fica escondido na janela do desktop', async () => {
    instalarApiFalsa({ modo: 'desktop' })
    barra()
    await new Promise((resolver) => setTimeout(resolver, 50))
    expect(screen.queryByRole('button', { name: 'Sair deste navegador' })).not.toBeInTheDocument()
  })
})
