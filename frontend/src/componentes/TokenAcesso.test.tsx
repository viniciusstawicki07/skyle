// SPDX-License-Identifier: AGPL-3.0-or-later
import { fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { App } from '../App.tsx'
import { api, lerToken } from '../api/cliente.ts'
import { comandoVariavelToken } from '../util/token.ts'
import { entrarEm, instalarApiFalsa, TOKEN_NOVO, umProjeto, umResumo } from '../test/apiFalsa.ts'

function abrirConfiguracoes() {
  const projeto = umProjeto()
  const falsa = instalarApiFalsa({ projetos: [projeto], resumos: [umResumo(projeto)] })
  entrarEm('/configuracoes/token')
  render(<App />)
  return falsa
}

describe('Token de acesso', () => {
  it('pede confirmação antes de trocar e explica que o atual para na hora', async () => {
    const { chamadas } = abrirConfiguracoes()

    fireEvent.click(await screen.findByRole('button', { name: 'Gerar novo token' }))

    expect(screen.getByRole('alertdialog')).toHaveTextContent(
      'O token atual deixa de funcionar na hora para a API, o MCP e os hooks.',
    )
    fireEvent.click(screen.getByRole('button', { name: 'Cancelar' }))
    expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument()
    expect(chamadas.filter((c) => c.caminho === '/api/token/rotacionar')).toHaveLength(0)
  })

  it('mostra o token novo uma vez, com o comando e o lembrete, e o navegador segue conectado', async () => {
    const { chamadas } = abrirConfiguracoes()

    fireEvent.click(await screen.findByRole('button', { name: 'Gerar novo token' }))
    fireEvent.click(screen.getByRole('button', { name: 'Gerar e invalidar o atual' }))

    expect(await screen.findByLabelText('Token novo')).toHaveValue(TOKEN_NOVO)
    expect(screen.getByLabelText('Comando para atualizar a variável (PowerShell)')).toHaveValue(
      `[Environment]::SetEnvironmentVariable('SKYLE_TOKEN', '${TOKEN_NOVO}', 'User')`,
    )
    expect(screen.getByText(/Depois de rodar o comando, reinicie Claude Code e Codex/)).toBeInTheDocument()
    expect(chamadas.filter((c) => c.caminho === '/api/token/rotacionar')).toHaveLength(1)

    // O próximo pedido já sai com o token novo (a API falsa recusa o antigo).
    expect(lerToken()).toBe(TOKEN_NOVO)
    await expect(api.workspaces()).resolves.toHaveLength(1)
    expect(screen.getByRole('heading', { name: 'Token de acesso' })).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: 'Já copiei, esconder' }))
    expect(screen.queryByLabelText('Token novo')).not.toBeInTheDocument()
    expect(screen.queryByDisplayValue(TOKEN_NOVO)).not.toBeInTheDocument()
  })

  it('escapa aspas simples no comando do PowerShell', () => {
    expect(comandoVariavelToken("a'b")).toBe("[Environment]::SetEnvironmentVariable('SKYLE_TOKEN', 'a''b', 'User')")
  })
})
