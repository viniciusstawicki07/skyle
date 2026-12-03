// SPDX-License-Identifier: AGPL-3.0-or-later
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { App } from '../App.tsx'
import {
  aoPedirAtualizacao,
  pedirAtualizacao,
  registrarFalha,
  registrarSucesso,
} from '../api/atualizacao.ts'
import { entrarEm, instalarApiFalsa, umProjeto, umResumo } from '../test/apiFalsa.ts'
import { textoAtualizacao } from '../util/tempo.ts'

describe('Texto do chip de atualização', () => {
  it('mostra segundos no primeiro minuto e tempo relativo depois', () => {
    const agora = Date.now()
    expect(textoAtualizacao(null, agora)).toBe('Atualizando…')
    expect(textoAtualizacao(agora - 3_000, agora)).toBe('Atualizado agora')
    expect(textoAtualizacao(agora - 25_000, agora)).toBe('Atualizado há 25 s')
    expect(textoAtualizacao(agora - 5 * 60_000, agora)).toBe('Atualizado há 5 min')
  })
})

describe('Pedido de atualização', () => {
  it('refaz as leituras inscritas e termina na próxima resposta', async () => {
    const refazer = vi.fn()
    const sair = aoPedirAtualizacao(refazer)
    let terminou = false
    const pedido = pedirAtualizacao().then(() => {
      terminou = true
    })
    expect(refazer).toHaveBeenCalledTimes(1)
    await Promise.resolve()
    expect(terminou).toBe(false)
    registrarSucesso()
    await pedido
    expect(terminou).toBe(true)
    sair()
  })
})

/** Espera as leituras que a tela já disparou chegarem (cada resposta chama registrarSucesso). */
async function esperarLeiturasPendentes(fetch: { mock: { results: { value: unknown }[] } }) {
  await act(async () => {
    await Promise.allSettled(fetch.mock.results.map((resultado) => resultado.value))
    await new Promise((resolver) => setTimeout(resolver, 0))
  })
}

describe('Chip "Atualizado há X"', () => {
  function abrirProjeto() {
    const projeto = umProjeto()
    const api = instalarApiFalsa({ projetos: [projeto], resumos: [umResumo(projeto)] })
    entrarEm(`/projetos/${projeto.slug}`)
    render(<App />)
    return api
  }

  it('aparece na tela de projeto e o botão pede a varredura e relê a tela', async () => {
    const { fetch, chamadas } = abrirProjeto()
    expect(await screen.findByText('Atualizado agora')).toBeInTheDocument()
    const resumosAntes = fetch.mock.calls.filter(([url]) => String(url).endsWith('/resumo')).length

    fireEvent.click(screen.getByRole('button', { name: 'Atualizar agora' }))

    await waitFor(() => expect(chamadas.some((c) => c.caminho.endsWith('/varredura'))).toBe(true))
    await waitFor(() =>
      expect(fetch.mock.calls.filter(([url]) => String(url).endsWith('/resumo')).length).toBeGreaterThan(resumosAntes),
    )
    expect(await screen.findByRole('button', { name: 'Atualizar agora' })).toBeEnabled()
  })

  it('mostra "sem conexão" quando a última leitura falhou e volta ao horário depois', async () => {
    const { fetch } = abrirProjeto()
    await screen.findByText('Atualizado agora')
    // "Atualizado agora" aparece na primeira resposta, com outras leituras da tela ainda no
    // caminho: uma delas chegando depois da falha simulada apagava o "sem conexão".
    await esperarLeiturasPendentes(fetch)
    act(() => registrarFalha())
    expect(screen.getByText('sem conexão · tentando de novo')).toBeInTheDocument()
    act(() => registrarSucesso())
    expect(screen.getByText('Atualizado agora')).toBeInTheDocument()
  })

  it('aparece também na home e nas configurações', async () => {
    instalarApiFalsa({ projetos: [umProjeto()] })
    entrarEm('/')
    const { unmount } = render(<App />)
    expect(await screen.findByRole('button', { name: 'Atualizar agora' })).toBeInTheDocument()
    unmount()
    entrarEm('/configuracoes')
    render(<App />)
    expect(await screen.findByRole('button', { name: 'Atualizar agora' })).toBeInTheDocument()
  })
})
