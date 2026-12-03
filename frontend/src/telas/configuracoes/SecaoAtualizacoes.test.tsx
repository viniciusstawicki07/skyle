// SPDX-License-Identifier: AGPL-3.0-or-later
import { fireEvent, render, screen } from '@testing-library/react'
import { instalarApiFalsa, TOKEN } from '../../test/apiFalsa.ts'
import { SecaoAtualizacoes } from './SecaoAtualizacoes.tsx'

describe('Configurações › Atualizações', () => {
  beforeEach(() => localStorage.setItem('skyle.token', TOKEN))

  it('sem repositório oficial, mostra "indisponível" sem erro', async () => {
    instalarApiFalsa({ versao: { estado: 'indisponivel', motivo: 'sem_repositorio' } })
    render(<SecaoAtualizacoes />)
    expect(await screen.findByText('Verificação de atualização indisponível.')).toBeInTheDocument()
    expect(screen.getByText(/O repositório oficial ainda não foi publicado/)).toBeInTheDocument()
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })

  it('desliga a verificação e escolhe pré-releases', async () => {
    instalarApiFalsa()
    render(<SecaoAtualizacoes />)
    const diaria = await screen.findByLabelText('Verificar atualizações uma vez por dia')
    expect(diaria).toBeChecked()
    fireEvent.click(screen.getByLabelText('Incluir pré-releases (versões de teste)'))
    fireEvent.click(diaria)
    fireEvent.click(screen.getByRole('button', { name: 'Salvar' }))
    expect(await screen.findByText('Salvo.')).toBeInTheDocument()
    expect(screen.getByText('Verificação de atualização desligada.')).toBeInTheDocument()
  })
})
