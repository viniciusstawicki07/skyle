// SPDX-License-Identifier: AGPL-3.0-or-later
import { act, renderHook } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { encerrarModoDemo, iniciarModoDemo } from './demo.ts'
import { api } from './cliente.ts'
import { useAtualizacaoTempoReal } from './useAtualizacaoTempoReal.ts'
import type { EventoDoWorkspace } from './tipos.ts'
import { instalarApiFalsa, TOKEN, umEvento } from '../test/apiFalsa.ts'

function mudarVisibilidade(estado: DocumentVisibilityState) {
  Object.defineProperty(document, 'visibilityState', { configurable: true, value: estado })
  document.dispatchEvent(new Event('visibilitychange'))
}

async function esvaziarFila() {
  await act(async () => {
    await Promise.resolve()
    await Promise.resolve()
  })
}

describe('useAtualizacaoTempoReal', () => {
  afterEach(() => {
    encerrarModoDemo()
    mudarVisibilidade('visible')
    vi.restoreAllMocks()
    vi.useRealTimers()
  })

  it('semeia o cursor e entrega somente eventos incrementais a cada quatro segundos', async () => {
    vi.useFakeTimers()
    const novo = { ...umEvento({ id: 11, tipo: 'card_movido' }), url: null }
    const semear = vi.spyOn(api, 'semearCursorAtividade').mockResolvedValue({ eventos: [], proximo_cursor: '10' })
    const desde = vi.spyOn(api, 'atividadeDesde').mockResolvedValue({ eventos: [novo], proximo_cursor: '11' })
    const receber = vi.fn<(eventos: EventoDoWorkspace[]) => void>()

    renderHook(() => useAtualizacaoTempoReal(true, receber))
    await esvaziarFila()
    expect(semear).toHaveBeenCalledWith(expect.any(AbortSignal))

    await act(async () => {
      await vi.advanceTimersByTimeAsync(4_000)
    })

    expect(desde).toHaveBeenCalledWith(10, expect.any(AbortSignal))
    expect(receber).toHaveBeenCalledWith([novo])
  })

  it('drena eventos criados após abrir a atividade em lotes aceitos pela API', async () => {
    vi.useFakeTimers()
    localStorage.setItem('skyle.token', TOKEN)
    const servidor = instalarApiFalsa({ eventos: [umEvento({ id: 10 })] })
    const receber = vi.fn<(eventos: EventoDoWorkspace[]) => void>()

    renderHook(() => useAtualizacaoTempoReal(true, receber))
    await esvaziarFila()

    servidor.banco.eventos.push(...Array.from({ length: 101 }, (_, indice) =>
      umEvento({ id: indice + 11, tipo: 'card_movido', texto: `Card movido ${indice + 1}` }),
    ))
    await act(async () => {
      await vi.advanceTimersByTimeAsync(4_000)
    })

    expect(servidor.fetch).toHaveBeenCalledWith(
      '/api/atividade?apos_id=10&limite=100',
      expect.objectContaining({ method: 'GET' }),
    )
    expect(receber.mock.calls[0]?.[0].map((evento) => evento.id)).toEqual(
      Array.from({ length: 100 }, (_, indice) => indice + 11),
    )

    await act(async () => {
      await vi.advanceTimersByTimeAsync(4_000)
    })

    expect(servidor.fetch).toHaveBeenCalledWith(
      '/api/atividade?apos_id=110&limite=100',
      expect.objectContaining({ method: 'GET' }),
    )
    expect(receber.mock.calls[1]?.[0].map((evento) => evento.id)).toEqual([111])
  })

  it('pausa enquanto a aba está oculta e consulta imediatamente ao voltar', async () => {
    vi.useFakeTimers()
    vi.spyOn(api, 'semearCursorAtividade').mockResolvedValue({ eventos: [], proximo_cursor: '4' })
    const desde = vi.spyOn(api, 'atividadeDesde').mockResolvedValue({ eventos: [], proximo_cursor: '4' })
    renderHook(() => useAtualizacaoTempoReal(true, vi.fn()))
    await esvaziarFila()

    mudarVisibilidade('hidden')
    await act(async () => {
      await vi.advanceTimersByTimeAsync(20_000)
    })
    expect(desde).not.toHaveBeenCalled()

    mudarVisibilidade('visible')
    await esvaziarFila()
    expect(desde).toHaveBeenCalledTimes(1)
    expect(desde).toHaveBeenCalledWith(4, expect.any(AbortSignal))
  })

  it('aplica backoff exponencial quando o endpoint falha', async () => {
    vi.useFakeTimers()
    vi.spyOn(api, 'semearCursorAtividade').mockResolvedValue({ eventos: [], proximo_cursor: '4' })
    const desde = vi.spyOn(api, 'atividadeDesde').mockRejectedValue(new Error('indisponível'))
    renderHook(() => useAtualizacaoTempoReal(true, vi.fn()))
    await esvaziarFila()

    await act(async () => {
      await vi.advanceTimersByTimeAsync(4_000)
    })
    expect(desde).toHaveBeenCalledTimes(1)
    await act(async () => {
      await vi.advanceTimersByTimeAsync(7_999)
    })
    expect(desde).toHaveBeenCalledTimes(1)
    await act(async () => {
      await vi.advanceTimersByTimeAsync(1)
    })
    expect(desde).toHaveBeenCalledTimes(2)
  })

  it('não inicia polling durante a demonstração', async () => {
    vi.useFakeTimers()
    iniciarModoDemo()
    const semear = vi.spyOn(api, 'semearCursorAtividade')
    const desde = vi.spyOn(api, 'atividadeDesde')
    const fetch = vi.fn()
    vi.stubGlobal('fetch', fetch)
    const { unmount } = renderHook(() => useAtualizacaoTempoReal(false, vi.fn()))

    await act(async () => {
      await vi.advanceTimersByTimeAsync(60_000)
    })
    expect(semear).not.toHaveBeenCalled()
    expect(desde).not.toHaveBeenCalled()
    expect(fetch).not.toHaveBeenCalled()
    unmount()
  })
})
