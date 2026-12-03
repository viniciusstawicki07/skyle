// SPDX-License-Identifier: AGPL-3.0-or-later
import { act, render, renderHook, screen } from '@testing-library/react'
import { createElement } from 'react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { PresencaAgente } from './tipos.ts'
import { iniciarModoDemo, encerrarModoDemo } from './demo.ts'
import { instalarApiFalsa, TOKEN, umCard } from '../test/apiFalsa.ts'
import { usePresencas } from './usePresencas.ts'
import { CartaoKanban } from '../componentes/CartaoKanban.tsx'

const presencaAtiva: PresencaAgente = {
  projeto_id: 1,
  projeto_slug: 'skyle',
  agente: 'claude',
  card_id: 2,
  evento: 'PostToolUse',
  ferramenta: 'Edit',
  arquivo: 'Tela.tsx',
  em: '2026-10-09T12:00:00.000Z',
  ativa: true,
}

function definirVisibilidade(estado: DocumentVisibilityState) {
  act(() => {
    Object.defineProperty(document, 'visibilityState', { configurable: true, value: estado })
    document.dispatchEvent(new Event('visibilitychange'))
  })
}

function CartaoDemonstrativo() {
  const presencas = usePresencas(7001)
  const card = umCard({ id: 7301, projeto_id: 7101, coluna: 'doing', agente_atual: 'claude' })
  return createElement(CartaoKanban, { card, presencas })
}

describe('usePresencas', () => {
  afterEach(() => {
    definirVisibilidade('visible')
    encerrarModoDemo()
    vi.useRealTimers()
    vi.restoreAllMocks()
  })

  it('usa a fixture em memória e não consulta a rede nem repete o polling em demonstração', async () => {
    vi.useFakeTimers()
    vi.setSystemTime(new Date('2026-10-09T12:00:00.000Z'))
    const rede = vi.fn()
    vi.stubGlobal('fetch', rede)
    iniciarModoDemo()
    render(createElement(CartaoDemonstrativo))

    await act(async () => {
      await Promise.resolve()
      await Promise.resolve()
    })
    expect(screen.getByText('trabalhando')).toBeInTheDocument()
    expect(screen.getByText(/há 1 s/)).toBeInTheDocument()

    await act(async () => {
      await vi.advanceTimersByTimeAsync(4_000)
    })
    expect(screen.getByText(/há 4 s/)).toBeInTheDocument()
    expect(screen.getByText('trabalhando')).toBeInTheDocument()

    await act(async () => {
      await vi.advanceTimersByTimeAsync(116_000)
    })
    expect(screen.getByText('parado')).toBeInTheDocument()
    expect(rede).not.toHaveBeenCalled()
  })

  it('pausa o relógio com a aba oculta e recalcula a expiração ao voltar sem consultar a rede demo', async () => {
    vi.useFakeTimers()
    vi.setSystemTime(new Date('2026-10-09T12:00:00.000Z'))
    const rede = vi.fn()
    vi.stubGlobal('fetch', rede)
    iniciarModoDemo()
    render(createElement(CartaoDemonstrativo))

    await act(async () => {
      await Promise.resolve()
      await Promise.resolve()
    })
    expect(screen.getByText('trabalhando')).toBeInTheDocument()

    definirVisibilidade('hidden')
    await act(async () => {
      await vi.advanceTimersByTimeAsync(121_000)
    })
    expect(screen.getByText('trabalhando')).toBeInTheDocument()

    definirVisibilidade('visible')
    expect(screen.getByText('parado')).toBeInTheDocument()
    expect(rede).not.toHaveBeenCalled()
  })

  it('marca um sinal como parado após 120 s mesmo com o servidor fora e polling em backoff', async () => {
    vi.useFakeTimers()
    vi.setSystemTime(new Date(presencaAtiva.em))
    localStorage.setItem('skyle.token', TOKEN)
    const { fetch } = instalarApiFalsa({ presencas: [presencaAtiva] })
    const { result } = renderHook(() => usePresencas(1))

    await act(async () => {
      await Promise.resolve()
      await Promise.resolve()
    })
    expect(result.current[0].ativa).toBe(true)
    fetch.mockImplementation(async () => Response.json({ detail: 'servidor indisponível' }, { status: 503 }))

    await act(async () => {
      await vi.advanceTimersByTimeAsync(4_000)
    })
    expect(fetch).toHaveBeenCalledTimes(2)
    const estadoAntesDoRelogio = result.current

    await act(async () => {
      await vi.advanceTimersByTimeAsync(4_000)
    })
    expect(result.current).not.toBe(estadoAntesDoRelogio)
    expect(result.current[0].ativa).toBe(true)
    expect(fetch).toHaveBeenCalledTimes(2)

    await act(async () => {
      await vi.advanceTimersByTimeAsync(112_000)
    })
    expect(result.current[0]).toMatchObject({ ativa: false, agente: 'claude' })
  })

  it('não consulta com a aba oculta e retoma imediatamente ao voltar', async () => {
    vi.useFakeTimers()
    vi.setSystemTime(new Date(presencaAtiva.em))
    localStorage.setItem('skyle.token', TOKEN)
    const { fetch } = instalarApiFalsa({ presencas: [presencaAtiva] })
    Object.defineProperty(document, 'visibilityState', { configurable: true, value: 'hidden' })
    const { result } = renderHook(() => usePresencas(1))
    expect(fetch).not.toHaveBeenCalled()

    definirVisibilidade('visible')
    await act(async () => {
      await Promise.resolve()
      await Promise.resolve()
    })
    expect(fetch).toHaveBeenCalledTimes(1)
    expect(result.current[0].ativa).toBe(true)
  })
})
