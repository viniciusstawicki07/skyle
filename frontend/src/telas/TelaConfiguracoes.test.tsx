// SPDX-License-Identifier: AGPL-3.0-or-later
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { App } from '../App.tsx'
import { lerRota } from '../rotas.ts'
import { entrarEm, instalarApiFalsa, umProjeto, umResumo, umWorkspace } from '../test/apiFalsa.ts'

function abrir(caminho = '/configuracoes') {
  const projeto = umProjeto()
  const falsa = instalarApiFalsa({
    workspaces: [umWorkspace(), umWorkspace({ id: 2, nome: 'Trabalho', cor: '#86CF6E', ordem: 1 })],
    projetos: [projeto],
    resumos: [umResumo(projeto)],
  })
  entrarEm(caminho)
  render(<App />)
  return falsa
}

const navegacao = () => screen.getByRole('navigation', { name: 'Navegação principal' })

describe('Rotas das configurações', () => {
  it('lê a página e a seção pela URL', () => {
    expect(lerRota('/configuracoes')).toEqual({ tela: 'configuracoes', secao: 'aparencia' })
    expect(lerRota('/configuracoes/agentes')).toEqual({ tela: 'configuracoes', secao: 'agentes' })
    expect(lerRota('/configuracoes/integracoes')).toEqual({ tela: 'configuracoes', secao: 'github' })
    expect(lerRota('/configuracoes/nao-existe')).toEqual({ tela: 'configuracoes', secao: 'aparencia' })
  })
})

describe('Página de configurações do Skyle', () => {
  it('abre pela entrada fixa na seção Aparência e mostra a navegação agrupada', async () => {
    abrir('/')
    await screen.findByRole('heading', { name: 'Onde parei' })

    fireEvent.click(within(navegacao()).getByRole('button', { name: 'Configurações' }))

    expect(window.location.pathname).toBe('/configuracoes')
    expect(await screen.findByRole('heading', { name: 'Configurações', level: 1 })).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Aparência', level: 2 })).toBeInTheDocument()
    expect(within(navegacao()).getByRole('button', { name: 'Configurações' })).toHaveAttribute('aria-current', 'page')
    expect(screen.getByRole('navigation', { name: 'Navegação das configurações' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'GitHub' })).toHaveAttribute('href', '/configuracoes/github')
    expect(screen.getByRole('link', { name: 'GitLab' })).toHaveAttribute('href', '/configuracoes/gitlab')
    expect(screen.queryByRole('heading', { name: 'Token de acesso' })).not.toBeInTheDocument()
    expect(screen.queryByRole('heading', { name: 'Workspaces' })).not.toBeInTheDocument()
    expect(document.title).toBe('Configurações · skyle')
  })

  it('o bloco "Agentes via MCP" da barra lateral leva à seção Agentes', async () => {
    abrir('/')
    await screen.findByRole('heading', { name: 'Onde parei' })

    fireEvent.click(within(navegacao()).getByRole('button', { name: 'Agentes via MCP' }))

    expect(window.location.pathname).toBe('/configuracoes/agentes')
    expect(await screen.findByRole('heading', { name: 'Conectar Claude Code, Codex e Antigravity' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Agentes' })).toHaveAttribute('aria-current', 'page')
    expect(screen.getByRole('heading', { name: 'Conectar o Antigravity (Google)' })).toBeInTheDocument()
    const trecho = screen.getByLabelText('Trecho do MCP para o Antigravity') as HTMLTextAreaElement
    expect(JSON.parse(trecho.value)).toEqual({
      mcpServers: { skyle: { serverUrl: 'http://127.0.0.1:8420/mcp', headers: { Authorization: 'Bearer <valor de SKYLE_TOKEN>' } } },
    })
  })

  it('a navegação troca a seção na URL e só deixa o conteúdo ativo montado', async () => {
    abrir()
    fireEvent.click(await screen.findByRole('link', { name: 'Sobre' }))
    expect(window.location.pathname).toBe('/configuracoes/sobre')
    expect(await screen.findByRole('heading', { name: 'Sobre', level: 2 })).toBeInTheDocument()
    expect(screen.queryByRole('radio', { name: 'Escuro' })).not.toBeInTheDocument()
  })

  it('aplica Aparência na hora e permite sair sem confirmação ou formulário pendente', async () => {
    abrir('/')
    await screen.findByRole('heading', { name: 'Onde parei' })
    fireEvent.click(within(navegacao()).getByRole('button', { name: 'Configurações' }))
    await screen.findByRole('heading', { name: 'Aparência', level: 2 })
    const confirmar = vi.spyOn(window, 'confirm').mockReturnValue(false)
    fireEvent.click(screen.getByRole('radio', { name: 'Escuro' }))
    expect(localStorage.getItem('skyle.tema')).toBe('escuro')
    expect(screen.queryByRole('button', { name: 'Salvar alterações' })).not.toBeInTheDocument()
    const antesDeSair = new Event('beforeunload', { cancelable: true })
    window.dispatchEvent(antesDeSair)
    expect(antesDeSair.defaultPrevented).toBe(false)
    fireEvent.click(screen.getByRole('link', { name: 'GitHub' }))
    expect(confirmar).not.toHaveBeenCalled()
    expect(window.location.pathname).toBe('/configuracoes/github')
  })

  it('preserva Aparência ao usar Voltar e Avançar', async () => {
    abrir('/configuracoes/aparencia')
    await screen.findByRole('heading', { name: 'Aparência', level: 2 })
    const confirmar = vi.spyOn(window, 'confirm').mockReturnValue(true)
    fireEvent.click(screen.getByRole('radio', { name: 'Escuro' }))
    expect(localStorage.getItem('skyle.tema')).toBe('escuro')
    fireEvent.click(screen.getByRole('link', { name: 'Sobre' }))
    expect(confirmar).not.toHaveBeenCalled()
    expect(window.location.pathname).toBe('/configuracoes/sobre')
    window.history.back()
    await screen.findByRole('heading', { name: 'Aparência', level: 2 })
    expect(screen.getByRole('radio', { name: 'Escuro' })).toBeChecked()
    expect(localStorage.getItem('skyle.tema')).toBe('escuro')
    window.history.forward()
    await screen.findByRole('heading', { name: 'Sobre', level: 2 })
    expect(window.location.pathname).toBe('/configuracoes/sobre')
  })

  it('protege rascunhos das demais seções ao sair', async () => {
    abrir('/configuracoes/workspaces')
    const linha = await screen.findByRole('group', { name: 'Workspace Pessoal' })
    const confirmar = vi.spyOn(window, 'confirm').mockReturnValue(false)
    fireEvent.change(within(linha).getByLabelText('Nome de Pessoal'), { target: { value: 'Casa' } })
    fireEvent.click(screen.getByRole('link', { name: 'Sobre' }))
    expect(confirmar).toHaveBeenCalledOnce()
    expect(window.location.pathname).toBe('/configuracoes/workspaces')
    const evento = new Event('beforeunload', { cancelable: true })
    window.dispatchEvent(evento)
    expect(evento.defaultPrevented).toBe(true)
  })

  it('mantém status e hooks na seção Agentes e deixa o token na seção Segurança', async () => {
    abrir('/configuracoes/agentes')

    expect(await screen.findByRole('heading', { name: 'Agentes', level: 2 })).toBeInTheDocument()
    expect(screen.getAllByRole('list', { name: 'Conexão dos agentes' })).toHaveLength(2)
    expect(screen.getByLabelText(/Caminho absoluto do script versionado/)).toBeInTheDocument()
    expect(screen.getByLabelText('Comando para instalar os hooks')).toHaveValue('.\\scripts\\instalar-hooks-presenca.ps1')
    expect(screen.getByRole('link', { name: 'Token de acesso' })).toHaveAttribute('href', '/configuracoes/token')
    expect(screen.queryByRole('button', { name: 'Gerar novo token' })).not.toBeInTheDocument()
  })

  it('a aba Configurações do projeto fica só com os campos do projeto', async () => {
    abrir('/projetos/skyle/configuracoes')

    expect(await screen.findByLabelText('Nome')).toHaveValue('Skyle')
    expect(screen.getByLabelText('Pasta no container')).toBeInTheDocument()
    expect(screen.getByLabelText('Wiki (opcional)')).toBeInTheDocument()
    expect(screen.queryByRole('heading', { name: 'Token de acesso' })).not.toBeInTheDocument()
    expect(screen.queryByRole('heading', { name: 'Conectar Claude Code, Codex e Antigravity' })).not.toBeInTheDocument()
  })

  it('mostra a versão, a pasta raiz, o banco e o link do README', async () => {
    abrir('/configuracoes/sobre')

    expect(await screen.findByText('v0.4.0')).toBeInTheDocument()
    expect(screen.getByText('C:/Projetos')).toBeInTheDocument()
    expect(screen.getByText('/projetos')).toBeInTheDocument()
    expect(screen.getByText('/data/skyle.db')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /README/ })).toHaveAttribute('href', '/README.md')
  })

  it('mostra a licença AGPL, a marca, as licenças de terceiros e o código-fonte', async () => {
    abrir('/configuracoes/sobre')

    const licenca = await screen.findByRole('link', { name: /GNU Affero General Public License/ })
    expect(licenca).toHaveAttribute('href', '/LICENSE')
    expect(screen.getByText(/AGPL-3\.0-or-later/)).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Nome e logo' })).toHaveAttribute('href', '/TRADEMARKS.md')
    expect(screen.getByRole('link', { name: 'Licenças de terceiros' })).toHaveAttribute('href', '/THIRD-PARTY-NOTICES.md')
    expect(screen.getByText(/ainda não tem repositório público/)).toBeInTheDocument()
  })
})

describe('Workspaces nas configurações', () => {
  it('renomeia e troca a cor de um workspace', async () => {
    const { chamadas } = abrir('/configuracoes/workspaces')
    const linha = await screen.findByRole('group', { name: 'Workspace Pessoal' })

    fireEvent.change(within(linha).getByLabelText('Nome de Pessoal'), { target: { value: 'Casa' } })
    fireEvent.click(within(linha).getByRole('radio', { name: 'Verde' }))
    fireEvent.click(screen.getByRole('button', { name: 'Salvar alterações' }))

    await waitFor(() =>
      expect(chamadas).toContainEqual({ metodo: 'PATCH', caminho: '/api/workspaces/1', corpo: { nome: 'Casa', cor: '#86CF6E' } }),
    )
    expect(await screen.findByRole('group', { name: 'Workspace Casa' })).toBeInTheDocument()
  })

  it('mantém visível o erro parcial e deixa pendente só o formulário que falhou', async () => {
    const falsa = abrir('/configuracoes/workspaces')
    const pessoal = await screen.findByRole('group', { name: 'Workspace Pessoal' })
    const trabalho = screen.getByRole('group', { name: 'Workspace Trabalho' })
    fireEvent.change(within(pessoal).getByLabelText('Nome de Pessoal'), { target: { value: 'Casa' } })
    fireEvent.change(within(trabalho).getByLabelText('Nome de Trabalho'), { target: { value: 'Escritório' } })

    const fetchOriginal = falsa.fetch.getMockImplementation()
    falsa.fetch.mockImplementation(async (entrada, init) => {
      const url = new URL(String(entrada), 'http://localhost')
      if (url.pathname === '/api/workspaces/1' && init?.method === 'PATCH') {
        return Response.json({ detail: 'falha simulada' }, { status: 500 })
      }
      return fetchOriginal!(entrada, init)
    })
    fireEvent.click(screen.getByRole('button', { name: 'Salvar alterações' }))

    expect(await screen.findByText('Algumas alterações não foram salvas. Confira os erros desta seção.')).toBeInTheDocument()
    expect(screen.getByText('1 alteração pendente')).toBeInTheDocument()
    expect(screen.getByText('falha simulada')).toBeInTheDocument()
    expect(falsa.chamadas).toContainEqual({ metodo: 'PATCH', caminho: '/api/workspaces/2', corpo: { nome: 'Escritório' } })

    falsa.fetch.mockImplementation((entrada, init) => fetchOriginal!(entrada, init))
    fireEvent.click(screen.getByRole('button', { name: 'Salvar alterações' }))
    expect(await screen.findByText('Alterações salvas.')).toBeInTheDocument()
  })

  it('impede sair enquanto o salvamento está em andamento', async () => {
    const falsa = abrir('/configuracoes/workspaces')
    const linha = await screen.findByRole('group', { name: 'Workspace Pessoal' })
    fireEvent.change(within(linha).getByLabelText('Nome de Pessoal'), { target: { value: 'Casa' } })
    const fetchOriginal = falsa.fetch.getMockImplementation()
    let concluir!: () => void
    const espera = new Promise<void>((resolve) => { concluir = resolve })
    falsa.fetch.mockImplementation(async (entrada, init) => {
      const url = new URL(String(entrada), 'http://localhost')
      if (url.pathname === '/api/workspaces/1' && init?.method === 'PATCH') await espera
      return fetchOriginal!(entrada, init)
    })
    const alerta = vi.spyOn(window, 'alert').mockImplementation(() => undefined)
    const confirmar = vi.spyOn(window, 'confirm').mockReturnValue(true)

    fireEvent.click(screen.getByRole('button', { name: 'Salvar alterações' }))
    expect(await screen.findByRole('button', { name: 'Salvando…' })).toBeDisabled()
    fireEvent.click(screen.getByRole('link', { name: 'Sobre' }))
    expect(alerta).toHaveBeenCalledOnce()
    expect(confirmar).not.toHaveBeenCalled()
    expect(window.location.pathname).toBe('/configuracoes/workspaces')

    concluir()
    expect(await screen.findByText('Alterações salvas.')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('link', { name: 'Sobre' }))
    expect(window.location.pathname).toBe('/configuracoes/sobre')
  })

  it('reordena trocando a ordem com o vizinho', async () => {
    const { chamadas } = abrir('/configuracoes/workspaces')

    fireEvent.click(await screen.findByRole('button', { name: 'Descer Pessoal' }))

    await waitFor(() => expect(chamadas.filter((c) => c.metodo === 'PATCH')).toHaveLength(2))
    expect(chamadas).toContainEqual({ metodo: 'PATCH', caminho: '/api/workspaces/1', corpo: { ordem: 1 } })
    expect(chamadas).toContainEqual({ metodo: 'PATCH', caminho: '/api/workspaces/2', corpo: { ordem: 0 } })
  })

  it('cria um workspace novo com a cor escolhida', async () => {
    const { chamadas } = abrir('/configuracoes/workspaces')
    const formulario = await screen.findByRole('form', { name: 'Novo workspace' })

    fireEvent.change(within(formulario).getByLabelText('Novo workspace'), { target: { value: 'Cooperativa' } })
    fireEvent.click(within(formulario).getByRole('radio', { name: 'Pedra' }))
    fireEvent.click(within(formulario).getByRole('button', { name: 'Criar workspace' }))

    await waitFor(() =>
      expect(chamadas).toContainEqual({ metodo: 'POST', caminho: '/api/workspaces', corpo: { nome: 'Cooperativa', cor: '#8E99A7' } }),
    )
    expect(await screen.findByRole('group', { name: 'Workspace Cooperativa' })).toBeInTheDocument()
  })
})
