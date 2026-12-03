// SPDX-License-Identifier: AGPL-3.0-or-later
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { ConfirmarPastas } from './ConfirmarPastas.tsx'
import { instalarApiFalsa, TOKEN } from '../test/apiFalsa.ts'

describe('Pastas do backup (#124)', () => {
  beforeEach(() => localStorage.setItem('skyle.token', TOKEN))

  it('mostra só as pastas sugeridas e, ao confirmar, grava junto com as atuais', async () => {
    const api = instalarApiFalsa()
    const aoTerminar = vi.fn()
    render(<ConfirmarPastas sugeridas={{ raiz_projetos: 'C:/Projetos' }} aoTerminar={aoTerminar} />)

    expect(screen.getByRole('heading', { name: 'Pastas do backup' })).toBeInTheDocument()
    expect(screen.getByText('C:/Projetos')).toBeInTheDocument()
    expect(screen.queryByText('Fontes de uso do Codex')).not.toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: 'Usar esta pasta' }))
    await waitFor(() => expect(aoTerminar).toHaveBeenCalledWith(true))
    const gravacao = api.chamadas.find((chamada) => chamada.metodo === 'PUT' && chamada.caminho === '/api/desktop/pastas')
    expect(gravacao?.corpo).toMatchObject({ raiz_projetos: 'C:/Projetos' })
  })

  it('"Agora não" não grava nada', () => {
    const api = instalarApiFalsa()
    const aoTerminar = vi.fn()
    render(<ConfirmarPastas sugeridas={{ raiz_projetos: 'C:/Projetos', pasta_backup: 'D:/Backups' }} aoTerminar={aoTerminar} />)

    fireEvent.click(screen.getByRole('button', { name: 'Agora não' }))
    expect(aoTerminar).toHaveBeenCalledWith(false)
    expect(api.chamadas.some((chamada) => chamada.metodo === 'PUT')).toBe(false)
  })
})
