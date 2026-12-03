// SPDX-License-Identifier: AGPL-3.0-or-later
import { fireEvent, render, screen } from '@testing-library/react'
import { instalarApiFalsa, TOKEN } from '../test/apiFalsa.ts'
import { ImportacaoDesktop } from './ImportacaoDesktop.tsx'

describe('Importação de um backup no desktop', () => {
  beforeEach(() => {
    localStorage.setItem('skyle.token', TOKEN)
    window.pywebview = {
      api: { token: async () => TOKEN, escolher_pasta: async () => null, abrir_pasta_de_dados: async () => true },
    }
  })
  afterEach(() => {
    delete window.pywebview
  })

  it('pede o token antigo quando o pacote veio sem os segredos e mostra o resumo', async () => {
    const api = instalarApiFalsa({ modo: 'desktop', workspaces: [] })
    render(<ImportacaoDesktop aoConcluir={() => {}} />)

    const pacote = new File(['zip'], 'skyle-20261118T120000Z-manual.zip', { type: 'application/zip' })
    fireEvent.change(screen.getByLabelText('Pacote de backup (.zip)'), { target: { files: [pacote] } })
    fireEvent.click(screen.getByRole('button', { name: 'Importar' }))

    expect(await screen.findByRole('alert')).toHaveTextContent('gerado sem os segredos')
    fireEvent.change(screen.getByLabelText(/Token de acesso antigo/), {
      target: { value: 'token-antigo-com-mais-de-vinte-caracteres' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Importar' }))

    expect(await screen.findByRole('heading', { name: 'Importação concluída' })).toBeInTheDocument()
    expect(screen.getByText('40')).toBeInTheDocument()
    expect(screen.getByText('docker compose down')).toBeInTheDocument()
    const envio = api.chamadas.filter((chamada) => chamada.caminho === '/api/desktop/importar')
    expect(envio).toHaveLength(2)
  })
})
