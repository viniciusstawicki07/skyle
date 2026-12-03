// SPDX-License-Identifier: AGPL-3.0-or-later
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { App } from './App.tsx'
import { entrarEm, instalarApiFalsa } from './test/apiFalsa.ts'

describe('atalhos globais do painel', () => {
  it.each([
    ['Ctrl+K', { ctrlKey: true }],
    ['Cmd+K', { metaKey: true }],
  ])('abre a paleta com %s em uma tela autenticada', async (_nome, modificadores) => {
    instalarApiFalsa()
    entrarEm('/')
    render(<App />)

    fireEvent.keyDown(window, { key: 'k', ...modificadores })

    expect(await screen.findByRole('dialog', { name: 'O que você quer fazer?' })).toBeInTheDocument()
    // A paleta carrega sob demanda e põe o foco no campo no quadro de animação seguinte.
    const campo = await screen.findByRole('combobox', { name: /Buscar projetos/ })
    await waitFor(() => expect(campo).toHaveFocus())
  })

  it('abre Estatísticas pela navegação lateral e marca a página ativa', async () => {
    instalarApiFalsa()
    entrarEm('/')
    render(<App />)

    fireEvent.click(screen.getByRole('button', { name: 'Estatísticas' }))

    expect(await screen.findByRole('heading', { name: 'Estatísticas' })).toBeInTheDocument()
    expect(window.location.pathname).toBe('/estatisticas')
    expect(screen.getByRole('navigation', { name: 'Navegação principal' }).querySelector('[aria-current="page"]'))
      .toHaveTextContent('Estatísticas')
  })

  it('abre as estatísticas de todos os workspaces pelo Ctrl+K', async () => {
    instalarApiFalsa()
    entrarEm('/')
    render(<App />)

    fireEvent.keyDown(window, { key: 'k', ctrlKey: true })
    const campo = await screen.findByRole('combobox', { name: /Buscar projetos/ })
    fireEvent.change(campo, { target: { value: 'Estatísticas do Skyle inteiro' } })
    fireEvent.click(await screen.findByRole('option', { name: /Estatísticas do Skyle inteiro/ }))

    expect(await screen.findByRole('heading', { name: 'Estatísticas' })).toBeInTheDocument()
    expect(window.location.pathname + window.location.search).toBe('/estatisticas?escopo=todos')
    expect(screen.getByRole('navigation', { name: 'Navegação principal' }).querySelector('[aria-current="page"]'))
      .toHaveTextContent('Estatísticas')
  })
})
