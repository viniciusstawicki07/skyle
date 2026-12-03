// SPDX-License-Identifier: AGPL-3.0-or-later
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { App } from '../../App.tsx'
import { entrarEm, instalarApiFalsa } from '../../test/apiFalsa.ts'

const TOKEN_GITHUB = 'ghp_tokenDeTesteSecreto1234'

function abrir(dados: Parameters<typeof instalarApiFalsa>[0] = {}) {
  const falsa = instalarApiFalsa(dados)
  entrarEm('/configuracoes/github')
  render(<App />)
  return falsa
}

const cartao = async (nome: string) => screen.findByRole('group', { name: nome })

describe('Integrações git', () => {
  it('recomenda token só de leitura e começa sem tokens', async () => {
    abrir()

    const github = await cartao('GitHub')
    expect(within(github).getByText(/Nenhum token salvo/)).toBeInTheDocument()
    expect(within(github).getByText('conexão não testada nesta tela')).toBeInTheDocument()
    expect(github).toHaveTextContent('só de leitura')
    expect(within(github).getByRole('button', { name: 'Testar conexão' })).toBeDisabled()
    expect(within(github).getByRole('button', { name: 'Remover token' })).toBeDisabled()
    expect(screen.queryByRole('group', { name: 'GitLab' })).not.toBeInTheDocument()
    fireEvent.click(screen.getByRole('link', { name: 'GitLab' }))
    expect(window.location.pathname).toBe('/configuracoes/gitlab')
    expect(await cartao('GitLab')).toHaveTextContent('read_api')
  })

  it('salva o token, limpa o campo e mostra só os 4 últimos caracteres', async () => {
    const { chamadas } = abrir()
    const github = await cartao('GitHub')

    fireEvent.change(within(github).getByLabelText('Token do GitHub'), { target: { value: TOKEN_GITHUB } })
    fireEvent.click(screen.getByRole('button', { name: 'Salvar alterações' }))

    expect(await within(github).findByText(/Token salvo · final 1234/)).toBeInTheDocument()
    expect(within(github).getByLabelText('Trocar o token do GitHub')).toHaveValue('')
    expect(screen.queryByDisplayValue(TOKEN_GITHUB)).not.toBeInTheDocument()
    expect(chamadas).toContainEqual({ metodo: 'PUT', caminho: '/api/integracoes/github', corpo: { token: TOKEN_GITHUB } })
  })

  it('no GitLab envia o endereço da instância', async () => {
    const { chamadas } = abrir()
    await cartao('GitHub')
    fireEvent.click(screen.getByRole('link', { name: 'GitLab' }))
    const gitlab = await cartao('GitLab')

    fireEvent.change(within(gitlab).getByLabelText('Endereço da instância'), { target: { value: 'https://git.exemplo.com' } })
    fireEvent.change(within(gitlab).getByLabelText('Token do GitLab'), { target: { value: 'glpat-abcdefgh' } })
    fireEvent.click(screen.getByRole('button', { name: 'Salvar alterações' }))

    await waitFor(() =>
      expect(chamadas).toContainEqual({
        metodo: 'PUT',
        caminho: '/api/integracoes/gitlab',
        corpo: { token: 'glpat-abcdefgh', url: 'https://git.exemplo.com' },
      }),
    )
  })

  it('testa a conexão e remove o token', async () => {
    const { chamadas } = abrir({
      integracoes: {
        github: { configurado: true, final: 'abcd', url: null },
        gitlab: { configurado: false, final: null, url: 'https://gitlab.com' },
      },
    })
    const github = await cartao('GitHub')

    fireEvent.click(within(github).getByRole('button', { name: 'Testar conexão' }))
    expect(await within(github).findByRole('status')).toHaveTextContent('Conexão ok: conectado como fulano.')

    fireEvent.click(within(github).getByRole('button', { name: 'Remover token' }))
    expect(within(github).getByRole('alertdialog', { name: 'Confirmar remoção do token do GitHub' })).toBeInTheDocument()
    expect(chamadas.some((c) => c.metodo === 'DELETE')).toBe(false)
    fireEvent.click(within(github).getByRole('button', { name: 'Confirmar remoção' }))
    expect(await within(github).findByText(/Nenhum token salvo/)).toBeInTheDocument()
    expect(chamadas.map((c) => `${c.metodo} ${c.caminho}`)).toEqual([
      'POST /api/integracoes/github/testar',
      'DELETE /api/integracoes/github',
    ])
  })

  it('mostra a recusa do provedor em uma linha', async () => {
    abrir({
      integracoes: {
        github: { configurado: true, final: 'abcd', url: null },
        gitlab: { configurado: false, final: null, url: 'https://gitlab.com' },
      },
      testeIntegracao: { ok: false, mensagem: 'o GitHub recusou o token; confira em Configurações › Integrações git' },
    })
    const github = await cartao('GitHub')

    fireEvent.click(within(github).getByRole('button', { name: 'Testar conexão' }))

    expect(await within(github).findByRole('alert')).toHaveTextContent('o GitHub recusou o token')
  })
})
