// SPDX-License-Identifier: AGPL-3.0-or-later
import { fireEvent, render, screen, within } from '@testing-library/react'
import { App } from '../App.tsx'
import { api } from '../api/cliente.ts'
import { instalarApiFalsa, TOKEN, umProjeto, umResumo, umWorkspace } from '../test/apiFalsa.ts'

describe('Token de acesso', () => {
  it('pede o token quando não há um guardado', async () => {
    instalarApiFalsa()
    render(<App />)

    expect(await screen.findByLabelText('Token de acesso')).toBeInTheDocument()
  })

  it('recusa token errado', async () => {
    instalarApiFalsa()
    render(<App />)

    fireEvent.change(await screen.findByLabelText('Token de acesso'), { target: { value: 'errado' } })
    fireEvent.click(screen.getByRole('button', { name: 'Entrar' }))

    expect(await screen.findByRole('alert')).toHaveTextContent('Token recusado pelo servidor.')
    expect(localStorage.getItem('skyle.token')).toBeNull()
  })

  it('guarda o token certo e abre o painel', async () => {
    instalarApiFalsa()
    render(<App />)

    fireEvent.change(await screen.findByLabelText('Token de acesso'), { target: { value: ` ${TOKEN} ` } })
    fireEvent.click(screen.getByRole('button', { name: 'Entrar' }))

    expect(await screen.findByRole('heading', { name: 'Onde parei' })).toBeInTheDocument()
    expect(localStorage.getItem('skyle.token')).toBe(TOKEN)
  })

  it('volta a pedir o token quando o servidor o recusa', async () => {
    instalarApiFalsa()
    localStorage.setItem('skyle.token', 'antigo')
    render(<App />)

    expect(await screen.findByLabelText('Token de acesso')).toBeInTheDocument()
    expect(localStorage.getItem('skyle.token')).toBeNull()
  })

  it('sai deste navegador pela barra lateral', async () => {
    instalarApiFalsa()
    localStorage.setItem('skyle.token', TOKEN)
    render(<App />)

    fireEvent.click(await screen.findByRole('button', { name: 'Sair deste navegador' }))

    expect(screen.getByLabelText('Token de acesso')).toBeInTheDocument()
    expect(localStorage.getItem('skyle.token')).toBeNull()
  })

  it('só mostra a configuração inicial depois de autenticar e criar um workspace', async () => {
    instalarApiFalsa({ workspaces: [] })
    render(<App />)

    fireEvent.change(await screen.findByLabelText('Token de acesso'), { target: { value: TOKEN } })
    expect(screen.queryByLabelText('Token autenticado')).not.toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Entrar' }))

    expect(await screen.findByRole('heading', { name: 'Crie seu primeiro workspace' })).toBeInTheDocument()
    fireEvent.change(screen.getByLabelText('Nome do workspace'), { target: { value: 'Pessoal' } })
    fireEvent.click(screen.getByRole('button', { name: 'Criar workspace' }))

    expect(await screen.findByRole('heading', { name: 'Conecte Claude Code e Codex' })).toBeInTheDocument()
    const token = screen.getByLabelText('Token autenticado') as HTMLInputElement
    expect(token.type).toBe('password')
    expect(token.value).toBe(TOKEN)
    fireEvent.click(screen.getByRole('button', { name: 'Mostrar' }))
    expect(token.type).toBe('text')
    expect(screen.getByText(/claude mcp add --transport http/)).toBeInTheDocument()
    expect(screen.getByText(/bearer_token_env_var = "SKYLE_TOKEN"/)).toBeInTheDocument()
    expect(localStorage.getItem('skyle.token')).toBe(TOKEN)

    fireEvent.click(screen.getByRole('button', { name: 'Ir para o painel' }))
    expect(await screen.findByRole('heading', { name: 'Onde parei' })).toBeInTheDocument()
  })

  it('alterna entre dados fictícios e reais sem perder token ou workspace', async () => {
    const workspace = umWorkspace({ id: 44, nome: 'Dados reais' })
    const projeto = umProjeto({ id: 45, workspace_id: workspace.id, slug: 'projeto-real', nome: 'Meu projeto real' })
    const servidor = instalarApiFalsa({ workspaces: [workspace], projetos: [projeto], resumos: [umResumo(projeto)] })
    localStorage.setItem('skyle.token', TOKEN)
    localStorage.setItem('skyle.workspace', String(workspace.id))
    window.history.replaceState(null, '', '/projetos/projeto-real/kanban')
    render(<App />)

    expect(await screen.findByRole('heading', { name: 'Meu projeto real' })).toBeInTheDocument()
    expect(window.location.pathname).toBe('/projetos/projeto-real/kanban')
    const chamadasAntesDaDemo = servidor.fetch.mock.calls.length
    fireEvent.click(screen.getByRole('button', { name: 'Explorar demonstração' }))
    expect(await screen.findByText('Demonstração · dados fictícios')).toBeInTheDocument()
    const mapaDemo = await screen.findByRole('region', { name: 'Mapa de projetos' })
    const ilhaDemo = await within(mapaDemo).findByText('Horizonte Studio')
    expect(window.location.pathname).toBe('/')

    fireEvent.click(ilhaDemo)
    expect(await screen.findByRole('heading', { name: 'Horizonte Studio' })).toBeInTheDocument()
    expect(window.location.pathname).toBe('/projetos/horizonte-studio')

    await api.criarCard('horizonte-studio', { titulo: 'Card só da demonstração' })
    expect(servidor.fetch).toHaveBeenCalledTimes(chamadasAntesDaDemo)
    expect(localStorage.getItem('skyle.token')).toBe(TOKEN)
    expect(localStorage.getItem('skyle.workspace')).toBe(String(workspace.id))

    fireEvent.click(screen.getByRole('button', { name: 'Voltar aos meus dados' }))
    expect(await screen.findByRole('heading', { name: 'Meu projeto real' })).toBeInTheDocument()
    expect(window.location.pathname).toBe('/projetos/projeto-real/kanban')
    expect(servidor.fetch.mock.calls.length).toBeGreaterThan(chamadasAntesDaDemo)
    expect(localStorage.getItem('skyle.token')).toBe(TOKEN)
    expect(localStorage.getItem('skyle.workspace')).toBe(String(workspace.id))
  })
})

describe('Token no aplicativo desktop', () => {
  afterEach(() => {
    delete window.pywebview
  })

  it('entra direto com o token entregue pelo aplicativo', async () => {
    instalarApiFalsa({ modo: 'desktop' })
    window.pywebview = {
      api: { token: async () => TOKEN, escolher_pasta: async () => null, abrir_pasta_de_dados: async () => true },
    }
    render(<App />)

    expect(await screen.findByRole('heading', { name: 'Onde parei' })).toBeInTheDocument()
    expect(localStorage.getItem('skyle.token')).toBe(TOKEN)
  })
})
