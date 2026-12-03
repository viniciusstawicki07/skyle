// SPDX-License-Identifier: AGPL-3.0-or-later
import { render, screen } from '@testing-library/react'
import { instalarApiFalsa, TOKEN } from '../../test/apiFalsa.ts'
import { SecaoPastas } from './SecaoPastas.tsx'

describe('Configurações › Pastas', () => {
  beforeEach(() => localStorage.setItem('skyle.token', TOKEN))

  it('no Docker, explica que as pastas vêm do .env', async () => {
    instalarApiFalsa()
    render(<SecaoPastas />)
    expect(await screen.findByText(/as pastas vêm do arquivo \.env/)).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Salvar pastas' })).not.toBeInTheDocument()
  })

  it('no desktop, mostra os campos das pastas nativas', async () => {
    instalarApiFalsa({ modo: 'desktop' })
    render(<SecaoPastas />)
    expect(await screen.findByLabelText('Pasta raiz dos projetos')).toBeInTheDocument()
    expect(screen.getByLabelText('Sessões do Codex')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Salvar pastas' })).toBeInTheDocument()
  })
})
