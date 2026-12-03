// SPDX-License-Identifier: AGPL-3.0-or-later
import { act, renderHook, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { api } from './cliente.ts'
import { useResumosPorProjeto } from './useResumosPorProjeto.ts'
import { umEvento, umProjeto, umResumo } from '../test/apiFalsa.ts'

describe('useResumosPorProjeto', () => {
  afterEach(() => {
    Object.defineProperty(document, 'visibilityState', { configurable: true, value: 'visible' })
    vi.restoreAllMocks()
  })

  it('busca apenas o resumo do projeto que recebeu eventos', async () => {
    const primeiro = umProjeto({ slug: 'skyle' })
    const segundo = umProjeto({ id: 2, slug: 'hiverise', nome: 'HiveRise' })
    const resumo = vi.spyOn(api, 'resumo').mockImplementation(async (slug) =>
      umResumo(slug === primeiro.slug ? primeiro : segundo),
    )
    const { result, rerender } = renderHook(
      ({ eventos }) => useResumosPorProjeto([primeiro, segundo], eventos),
      { initialProps: { eventos: [] as ReturnType<typeof umEvento>[] } },
    )

    await waitFor(() => expect(resumo).toHaveBeenCalledTimes(2))
    await waitFor(() => expect(result.current.size).toBe(2))
    resumo.mockClear()

    rerender({ eventos: [umEvento({ projeto_slug: 'skyle' })] })

    await waitFor(() => expect(resumo).toHaveBeenCalledTimes(1))
    expect(resumo).toHaveBeenCalledWith('skyle', expect.any(AbortSignal))
    expect(result.current.has('hiverise')).toBe(true)
    expect(result.current.has('skyle')).toBe(true)
  })

  it('repete uma leitura falha sem depender de um novo evento', async () => {
    vi.useFakeTimers()
    const projeto = umProjeto()
    const resposta = vi.spyOn(api, 'resumo')
      .mockRejectedValueOnce(new Error('servidor indisponível'))
      .mockResolvedValueOnce(umResumo(projeto))
    const { result } = renderHook(() => useResumosPorProjeto([projeto], []))

    await act(async () => {
      await Promise.resolve()
    })
    expect(resposta).toHaveBeenCalledTimes(1)

    await act(async () => {
      await vi.advanceTimersByTimeAsync(8_000)
    })
    expect(resposta).toHaveBeenCalledTimes(2)
    expect(result.current.has(projeto.slug)).toBe(true)
  })

  it('espera a aba voltar a ficar visível para buscar os resumos iniciais', async () => {
    Object.defineProperty(document, 'visibilityState', { configurable: true, value: 'hidden' })
    const projeto = umProjeto()
    const resposta = vi.spyOn(api, 'resumo').mockResolvedValue(umResumo(projeto))
    const { result } = renderHook(() => useResumosPorProjeto([projeto], []))
    expect(resposta).not.toHaveBeenCalled()

    Object.defineProperty(document, 'visibilityState', { configurable: true, value: 'visible' })
    document.dispatchEvent(new Event('visibilitychange'))
    await waitFor(() => expect(result.current.has(projeto.slug)).toBe(true))
    expect(resposta).toHaveBeenCalledTimes(1)
  })
})
