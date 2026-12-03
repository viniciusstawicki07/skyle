// SPDX-License-Identifier: AGPL-3.0-or-later
import { act, renderHook } from '@testing-library/react'
import { useModoEstatisticas } from './useModoEstatisticas.ts'

it('preserva o hash da aba quando a rota principal troca o escopo', () => {
  window.history.replaceState(null, '', '/estatisticas#analise/tempo')
  const { result, rerender } = renderHook((escopo: string) => useModoEstatisticas(escopo), { initialProps: 'workspace' })
  window.history.pushState(null, '', '/estatisticas?escopo=todos')
  rerender('todos')
  expect(window.location.hash).toBe('#analise/tempo')
  act(() => result.current.escolher('resumo'))
  expect(window.location.search).toBe('?escopo=todos')
  expect(window.location.hash).toBe('#resumo')
})
