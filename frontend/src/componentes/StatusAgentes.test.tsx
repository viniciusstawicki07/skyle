// SPDX-License-Identifier: AGPL-3.0-or-later
import { act, render, screen, within } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { App } from '../App.tsx'
import { atualizarStatusAgentes, INTERVALO_STATUS } from '../api/useStatusAgentes.ts'
import { entrarEm, instalarApiFalsa, umProjeto, umResumo } from '../test/apiFalsa.ts'

// Um único instante de referência: com dois Date.now() seguidos, a virada de um
// milissegundo entre eles transformava "há 3 min" em "há 2 min" (passado = 2:59.999).
const minutosAntes = (agora: number, n: number) => new Date(agora - n * 60_000).toISOString()

function chamadasDeStatus(fetch: ReturnType<typeof instalarApiFalsa>['fetch']) {
  return fetch.mock.calls.filter(([url]) => String(url).includes('/api/agentes/status')).length
}

describe('Bolinhas de conexão dos agentes', () => {
  it('mostra o estado real de cada agente na barra lateral', async () => {
    const agora = Date.now()
    instalarApiFalsa({
      projetos: [umProjeto()],
      statusAgentes: {
        agora: new Date(agora).toISOString(),
        agentes: [
          { agente: 'claude', mcp_em: minutosAntes(agora, 3), hooks_em: minutosAntes(agora, 1) },
          { agente: 'codex', mcp_em: minutosAntes(agora, 45), hooks_em: null },
        ],
      },
    })
    entrarEm('/')
    render(<App />)

    const lista = await screen.findByRole('list', { name: 'Conexão dos agentes' })
    expect(await within(lista).findByText('MCP há 3 min · hooks há 1 min')).toBeInTheDocument()
    expect(within(lista).getByText('MCP há 45 min · hooks nunca conectados')).toBeInTheDocument()
    expect(within(lista).getByRole('img', { name: 'conectado' })).toHaveClass('status-agentes__ponto--recente')
    expect(within(lista).getByRole('img', { name: 'sem sinal recente' })).toHaveClass('status-agentes__ponto--antigo')
  })

  it('marca como erro uma leitura falha sem apresentar o último status como atual', async () => {
    const agora = Date.now()
    const { fetch } = instalarApiFalsa({
      statusAgentes: {
        agora: new Date(agora).toISOString(),
        agentes: [
          { agente: 'claude', mcp_em: minutosAntes(agora, 3), hooks_em: minutosAntes(agora, 1) },
          { agente: 'codex', mcp_em: null, hooks_em: null },
        ],
      },
    })
    entrarEm('/')
    render(<App />)
    const lista = await screen.findByRole('list', { name: 'Conexão dos agentes' })
    expect(await within(lista).findByText('MCP há 3 min · hooks há 1 min')).toBeInTheDocument()

    const fetchOriginal = fetch.getMockImplementation()
    fetch.mockImplementation(async (entrada, init) => {
      if (String(entrada).includes('/api/agentes/status')) return Response.json({ detail: 'indisponível' }, { status: 503 })
      return fetchOriginal!(entrada, init)
    })
    await act(async () => atualizarStatusAgentes(true))

    expect(within(lista).getAllByRole('img', { name: 'erro ao atualizar status' })).toHaveLength(2)
    expect(within(lista).getByText(/A atualização falhou; último resultado: MCP há 3 min/)).toBeInTheDocument()
    expect(within(lista).getByText(/A atualização falhou; último resultado: MCP e hooks nunca conectados/)).toBeInTheDocument()
  })

  it('mostra contorno vazio quando nenhum agente se conectou', async () => {
    instalarApiFalsa({ projetos: [umProjeto()] })
    entrarEm('/')
    render(<App />)

    const lista = await screen.findByRole('list', { name: 'Conexão dos agentes' })
    expect(await within(lista).findAllByText('MCP e hooks nunca conectados')).toHaveLength(3)
    expect(within(lista).getAllByRole('img', { name: 'nunca conectado' })).toHaveLength(3)
    expect(within(lista).getByText('Antigravity')).toBeInTheDocument()
  })

  it('aparece também em Conectar Claude Code, Codex e Antigravity, nas configurações do Skyle', async () => {
    const projeto = umProjeto()
    instalarApiFalsa({ projetos: [projeto], resumos: [umResumo(projeto)] })
    entrarEm('/configuracoes/agentes')
    render(<App />)

    expect(await screen.findByRole('heading', { name: 'Conectar Claude Code, Codex e Antigravity' })).toBeInTheDocument()
    expect(screen.getAllByRole('list', { name: 'Conexão dos agentes' })).toHaveLength(2)
  })

  it('consulta junto com o polling, no máximo a cada 30 s', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    const { fetch } = instalarApiFalsa({ projetos: [umProjeto()] })
    entrarEm('/')
    render(<App />)
    await screen.findByRole('list', { name: 'Conexão dos agentes' })
    await act(async () => {
      await vi.advanceTimersByTimeAsync(1_000)
    })
    const inicio = chamadasDeStatus(fetch)
    expect(inicio).toBe(1)

    await act(async () => {
      await vi.advanceTimersByTimeAsync(12_000)
    })
    expect(chamadasDeStatus(fetch)).toBe(1)

    await act(async () => {
      await vi.advanceTimersByTimeAsync(INTERVALO_STATUS)
    })
    expect(chamadasDeStatus(fetch)).toBe(2)
  })

  it('não repete a consulta enquanto outra está em andamento', async () => {
    const { fetch } = instalarApiFalsa()
    entrarEm('/')
    await Promise.all([atualizarStatusAgentes(true), atualizarStatusAgentes(true)])
    expect(chamadasDeStatus(fetch)).toBe(1)
  })
})
