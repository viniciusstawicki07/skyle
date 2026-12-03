// SPDX-License-Identifier: AGPL-3.0-or-later
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { api } from './cliente.ts'
import { encerrarModoDemo } from './demo.ts'

describe('exportação das estatísticas gerais', () => {
  beforeEach(() => {
    localStorage.clear()
    encerrarModoDemo()
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response('arquivo'))
  })

  afterEach(() => vi.restoreAllMocks())

  function parametrosDaRequisicao(): URLSearchParams {
    const chamada = vi.mocked(globalThis.fetch).mock.calls[0]
    return new URL(String(chamada?.[0]), window.location.origin).searchParams
  }

  it('envia a seção ao exportar CSV', async () => {
    await api.exportarEstatisticasGerais('dias=7&workspace_id=2', 'csv', 'totais')

    expect(parametrosDaRequisicao().get('dias')).toBe('7')
    expect(parametrosDaRequisicao().get('workspace_id')).toBe('2')
    expect(parametrosDaRequisicao().get('secao')).toBe('totais')
    expect(parametrosDaRequisicao().get('formato')).toBe('csv')
  })

  it('omite a seção ao exportar ZIP com todas as seções', async () => {
    await api.exportarEstatisticasGerais('dias=7&workspace_id=2', 'zip')

    expect(parametrosDaRequisicao().get('dias')).toBe('7')
    expect(parametrosDaRequisicao().get('workspace_id')).toBe('2')
    expect(parametrosDaRequisicao().has('secao')).toBe(false)
    expect(parametrosDaRequisicao().get('formato')).toBe('zip')
  })

  it('recusa combinação inválida de seção e formato antes da requisição', () => {
    expect(() => api.exportarEstatisticasGerais('dias=7', 'zip', 'totais')).toThrow(/não deve ser informada/)
    expect(globalThis.fetch).not.toHaveBeenCalled()
  })
})
