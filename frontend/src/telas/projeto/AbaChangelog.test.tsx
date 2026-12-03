// SPDX-License-Identifier: AGPL-3.0-or-later
import { fireEvent, render, screen, within } from '@testing-library/react'
import { App } from '../../App.tsx'
import type { Changelog } from '../../api/tipos.ts'
import { instalarApiFalsa, TOKEN, umCard, umProjeto, umResumo } from '../../test/apiFalsa.ts'

const CHANGELOG: Changelog = {
  disponivel: true,
  motivo: null,
  arquivo: 'CHANGELOG.md',
  versoes: [
    {
      nome: 'Unreleased',
      versao: null,
      data: null,
      tag: false,
      grupos: [
        { nome: 'Added', itens: [{ texto: 'Exportação em `PDF`', cards: [24] }] },
        { nome: 'Fixed', itens: [{ texto: 'Upload de XML grande', cards: [25, 99] }] },
      ],
    },
    {
      nome: '1.4.2',
      versao: '1.4.2',
      data: '2026-10-05',
      tag: true,
      grupos: [{ nome: 'Changed', itens: [{ texto: 'Banco no PostgreSQL 17', cards: [] }] }],
    },
  ],
}

function abrir(changelog: Changelog, campos = {}) {
  const projeto = umProjeto({ repo_url: 'https://github.com/stawix/skyle', ...campos })
  instalarApiFalsa({
    projetos: [projeto],
    resumos: [umResumo(projeto)],
    changelogs: { skyle: changelog },
    cards: [
      umCard({ id: 24, titulo: 'Exportar PDF', tipo: 'feature' }),
      umCard({ id: 25, titulo: 'XML acima de 5 MB', tipo: 'bug' }),
    ],
  })
  localStorage.setItem('skyle.token', TOKEN)
  window.history.replaceState(null, '', '/projetos/skyle/changelog')
  render(<App />)
}

describe('Aba Changelog', () => {
  it('mostra a linha do tempo com versões, categorias e tag', async () => {
    abrir(CHANGELOG)

    const aberta = await screen.findByRole('article', { name: 'Unreleased' })
    expect(within(aberta).getByRole('heading', { name: '[Unreleased]' })).toBeInTheDocument()
    expect(aberta).toHaveTextContent('em andamento')
    expect(within(aberta).getByText('PDF', { selector: 'code' })).toBeInTheDocument()
    expect(aberta).toHaveTextContent('Fixed')

    const lancada = screen.getByRole('article', { name: '1.4.2' })
    expect(lancada).toHaveTextContent('05/10/2026')
    expect(lancada).toHaveTextContent('tag ✓')
    expect(screen.getByRole('link', { name: 'Abrir no repositório →' })).toHaveAttribute(
      'href',
      'https://github.com/stawix/skyle/blob/HEAD/CHANGELOG.md',
    )
  })

  it('liga as entradas aos cards pelo (#N)', async () => {
    abrir(CHANGELOG)

    const bug = await screen.findByRole('button', { name: 'Card #25: XML acima de 5 MB' })
    expect(screen.getByText('#99')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /#99/ })).not.toBeInTheDocument()

    fireEvent.click(bug)
    expect(window.location.pathname).toBe('/projetos/skyle/bugs')

    fireEvent.click(screen.getByRole('tab', { name: 'Changelog' }))
    fireEvent.click(await screen.findByRole('button', { name: 'Card #24: Exportar PDF' }))
    expect(window.location.pathname).toBe('/projetos/skyle/kanban')
  })

  it('explica quando não há CHANGELOG', async () => {
    abrir({ disponivel: false, motivo: 'a pasta não tem CHANGELOG.md', arquivo: null, versoes: [] })

    expect(await screen.findByText(/Sem CHANGELOG para mostrar: a pasta não tem CHANGELOG\.md/)).toBeInTheDocument()
  })
})

describe('Projeto em modo ideia', () => {
  it('mostra só Visão geral e Configurações, com o botão Promover', async () => {
    abrir(CHANGELOG, { modo: 'ideia' })

    expect(await screen.findByRole('button', { name: 'Promover' })).toBeInTheDocument()
    expect(screen.getAllByRole('tab').map((aba) => aba.textContent)).toEqual(['Visão geral', 'Configurações'])
    // A URL pedia o Changelog, que uma ideia não tem: fica a Visão geral.
    expect(screen.getByRole('tab', { name: 'Visão geral' })).toHaveAttribute('aria-selected', 'true')

    fireEvent.click(screen.getByRole('button', { name: 'Promover' }))
    expect(screen.getByRole('dialog', { name: 'Promover Skyle' })).toBeInTheDocument()
  })
})
