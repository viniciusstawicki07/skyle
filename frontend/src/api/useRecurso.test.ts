// SPDX-License-Identifier: AGPL-3.0-or-later
import { act, renderHook } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { useRecurso } from './useRecurso.ts'

function definirVisibilidade(estado: DocumentVisibilityState, notificar = true) {
  Object.defineProperty(document, 'visibilityState', { configurable: true, value: estado })
  if (notificar) document.dispatchEvent(new Event('visibilitychange'))
}

describe('useRecurso', () => {
  afterEach(() => {
    definirVisibilidade('visible', false)
    vi.useRealTimers()
    vi.restoreAllMocks()
  })

  it('recupera uma leitura falha com backoff sem precisar de outro evento', async () => {
    vi.useFakeTimers()
    const buscar = vi.fn()
      .mockRejectedValueOnce(new Error('servidor indisponível'))
      .mockResolvedValueOnce('atualizado')
    const { result } = renderHook(() => useRecurso('skyle', buscar))

    await act(async () => {
      await Promise.resolve()
      await Promise.resolve()
    })
    expect(result.current[0].estado).toBe('erro')
    expect(buscar).toHaveBeenCalledTimes(1)

    await act(async () => {
      await vi.advanceTimersByTimeAsync(8_000)
    })
    expect(result.current[0]).toEqual({ estado: 'pronto', dados: 'atualizado' })
    expect(buscar).toHaveBeenCalledTimes(2)
  })

  it('inicia a leitura quando monta oculta e volta a ficar visível', async () => {
    definirVisibilidade('hidden', false)
    const buscar = vi.fn().mockResolvedValue('pronto')
    const { result } = renderHook(() => useRecurso('skyle', buscar))
    expect(buscar).not.toHaveBeenCalled()

    definirVisibilidade('visible')
    await act(async () => {
      await Promise.resolve()
      await Promise.resolve()
    })

    expect(buscar).toHaveBeenCalledTimes(1)
    expect(result.current[0]).toEqual({ estado: 'pronto', dados: 'pronto' })
  })

  it('mantém o último conteúdo ao falhar uma atualização e retoma a leitura ao voltar', async () => {
    vi.useFakeTimers()
    const buscar = vi.fn()
      .mockResolvedValueOnce('versão anterior')
      .mockRejectedValueOnce(new Error('sem conexão'))
      .mockResolvedValueOnce('versão nova')
    const { result } = renderHook(() => useRecurso('skyle', buscar))
    await act(async () => {
      await Promise.resolve()
      await Promise.resolve()
    })
    expect(result.current[0]).toEqual({ estado: 'pronto', dados: 'versão anterior' })
    definirVisibilidade('hidden')
    definirVisibilidade('visible')
    expect(buscar).toHaveBeenCalledTimes(1)

    act(() => result.current[1]())
    await act(async () => {
      await Promise.resolve()
      await Promise.resolve()
    })
    expect(result.current[0]).toEqual({ estado: 'pronto', dados: 'versão anterior' })

    definirVisibilidade('hidden')
    await act(async () => {
      await vi.advanceTimersByTimeAsync(20_000)
    })
    expect(buscar).toHaveBeenCalledTimes(2)

    definirVisibilidade('visible')
    await act(async () => {
      await Promise.resolve()
      await Promise.resolve()
    })
    expect(result.current[0]).toEqual({ estado: 'pronto', dados: 'versão nova' })
    expect(buscar).toHaveBeenCalledTimes(3)
  })
})
