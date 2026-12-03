// SPDX-License-Identifier: AGPL-3.0-or-later
import { fireEvent, render, screen } from '@testing-library/react'
import { vi } from 'vitest'
import { App } from '../../App.tsx'
import { entrarEm, instalarApiFalsa, umProjeto, umResumo, umWorkspace } from '../../test/apiFalsa.ts'

function abrirConfiguracoes() {
  const projeto = umProjeto({ repo_url: 'https://github.com/stawix/skyle' })
  const api = instalarApiFalsa({
    workspaces: [umWorkspace(), umWorkspace({ id: 2, nome: 'Trabalho', ordem: 1 })],
    projetos: [projeto],
    resumos: [umResumo(projeto)],
  })
  entrarEm('/projetos/skyle/configuracoes')
  render(<App />)
  return api
}

describe('Configurações do projeto', () => {
  it('mostra os campos atuais e o slug só para leitura', async () => {
    abrirConfiguracoes()

    expect(await screen.findByLabelText('Nome')).toHaveValue('Skyle')
    expect(screen.getByLabelText(/^Slug/)).toHaveValue('skyle')
    expect(screen.getByLabelText(/^Slug/)).toHaveAttribute('readonly')
    expect(screen.getByLabelText('Repositório')).toHaveValue('https://github.com/stawix/skyle')
    expect(screen.getByLabelText('Limite em "Em andamento"')).toHaveValue(3)
    expect(screen.getByLabelText('Cards visíveis em "Concluído"')).toHaveValue(5)
  })

  it('envia só o que mudou, com texto vazio virando null', async () => {
    const { chamadas } = abrirConfiguracoes()

    fireEvent.change(await screen.findByLabelText('Nome'), { target: { value: 'Skyle Painel' } })
    fireEvent.change(screen.getByLabelText('Limite em "Em andamento"'), { target: { value: '5' } })
    fireEvent.change(screen.getByLabelText('Cards visíveis em "Concluído"'), { target: { value: '8' } })
    fireEvent.change(screen.getByLabelText('Tipo'), { target: { value: 'desktop' } })
    fireEvent.change(screen.getByLabelText('Workspace'), { target: { value: '2' } })
    fireEvent.change(screen.getByLabelText('Repositório'), { target: { value: '' } })
    fireEvent.click(screen.getByRole('button', { name: 'Salvar alterações' }))

    expect(await screen.findByText('Alterações salvas.')).toBeInTheDocument()
    expect(chamadas).toEqual([
      {
        metodo: 'PATCH',
        caminho: '/api/projetos/skyle',
        corpo: {
          nome: 'Skyle Painel',
          workspace_id: 2,
          tipo: 'desktop',
          repo_url: null,
          limite_em_andamento: 5,
          visiveis_concluido: 8,
        },
      },
    ])
  })

  it('mostra o erro do servidor em uma linha', async () => {
    const { fetch } = abrirConfiguracoes()
    await screen.findByLabelText('Nome')
    const original = fetch.getMockImplementation()!
    fetch.mockImplementation(async (entrada, init) =>
      init?.method === 'PATCH'
        ? Response.json({ detail: 'projeto tem cards; o modo ideia não tem kanban' }, { status: 409 })
        : original(entrada, init),
    )

    fireEvent.change(screen.getByLabelText('Modo'), { target: { value: 'ideia' } })
    fireEvent.click(screen.getByRole('button', { name: 'Salvar alterações' }))

    expect(await screen.findByRole('alert')).toHaveTextContent('projeto tem cards; o modo ideia não tem kanban')
    vi.restoreAllMocks()
  })
})
