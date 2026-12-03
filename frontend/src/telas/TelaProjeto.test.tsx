// SPDX-License-Identifier: AGPL-3.0-or-later
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { App } from '../App.tsx'
import { instalarApiFalsa, simularReduzirMovimento, TOKEN, umMarco, umProjeto, umResumo } from '../test/apiFalsa.ts'

function abrirProjeto(caminho = '/projetos/skyle') {
  const projeto = umProjeto({
    onde_parei_resumo: 'MCP pronto.',
    onde_parei_proximo: 'Começar a interface.',
    onde_parei_autor: 'claude',
    onde_parei_em: new Date(Date.now() - 40 * 60_000).toISOString(),
  })
  instalarApiFalsa({ projetos: [projeto], resumos: [umResumo(projeto, { bugs_abertos: 2 })] })
  localStorage.setItem('skyle.token', TOKEN)
  window.history.replaceState(null, '', caminho)
  render(<App />)
}

const painel = () => screen.getByRole('tabpanel')

describe('Tela de projeto', () => {
  it('mostra a visão geral com Onde parei, marco e colunas', async () => {
    abrirProjeto()

    expect(await screen.findByRole('heading', { name: 'Skyle', level: 1 })).toBeInTheDocument()
    expect(screen.getByRole('tab', { name: 'Visão geral' })).toHaveAttribute('aria-selected', 'true')
    expect(within(painel()).getByText('MCP pronto.')).toBeInTheDocument()
    expect(within(painel()).getByText(/Começar a interface/)).toBeInTheDocument()
    expect(within(painel()).getByText(/Claude · há 40 min/)).toBeInTheDocument()
    expect(within(painel()).getByText('4 cards')).toBeInTheDocument()
    expect(within(painel()).getByText('2 concluídos')).toBeInTheDocument()
    expect(within(painel()).getByText('0 em testes')).toBeInTheDocument()
    expect(within(painel()).getByText('2 a fazer')).toBeInTheDocument()
    expect(screen.getByRole('tab', { name: /Bugs/ })).toHaveTextContent('Bugs2')
    // O selo do Kanban conta só os ativos: 2 a fazer + 1 em andamento + 1 em testes.
    expect(screen.getByRole('tab', { name: /Kanban/ })).toHaveTextContent('Kanban4')
  })

  it('conta os cards em testes como progresso parcial e leva o contador à Revisar', async () => {
    const projeto = umProjeto()
    instalarApiFalsa({
      projetos: [projeto],
      resumos: [umResumo(projeto, {
        marco_atual: umMarco({ projeto_id: projeto.id, cards_total: 13, cards_concluidos: 4, cards_em_testes: 8, progresso: 4 / 13 }),
        colunas: { todo: 1, doing: 0, testing: 8, done: 115 },
      })],
    })
    localStorage.setItem('skyle.token', TOKEN)
    window.history.replaceState(null, '', '/projetos/skyle')
    render(<App />)

    const barra = await screen.findByRole('img', { name: '4 concluídos, 8 em testes e 1 a fazer, de 13' })
    const partes = barra.querySelectorAll('.marco-atual__parte')
    expect((partes[1] as HTMLElement).style.width).toBe(`${(8 / 13) * 100}%`)
    expect(within(painel()).getByText('8 em testes')).toBeInTheDocument()

    const contadores = within(painel()).getByRole('group', { name: 'Cards por coluna' })
    const emTestes = within(contadores).getByRole('button', { name: '8 em testes' })
    expect(emTestes).toHaveClass('contador-linha--destaque')
    fireEvent.click(emTestes)
    expect(window.location.pathname).toBe('/revisar')
  })

  it('sugere fechar o marco quando a tag existe, e "Agora não" dispensa', async () => {
    const projeto = umProjeto()
    const api = instalarApiFalsa({
      projetos: [projeto],
      resumos: [umResumo(projeto, {
        marco_atual: umMarco({ id: 7, projeto_id: projeto.id, cards_em_testes: 2 }),
        sugestao_marco: { marco_id: 7, marco_nome: '1.3.0 Desktop', tag: 'v1.3.0' },
      })],
    })
    localStorage.setItem('skyle.token', TOKEN)
    window.history.replaceState(null, '', '/projetos/skyle')
    render(<App />)

    const sugestao = await screen.findByRole('region', { name: 'A tag v1.3.0 já existe. Fechar o marco 1.3.0 Desktop?' })
    expect(within(sugestao).getByText('Os 2 cards em testes continuam na fila de revisão.')).toBeInTheDocument()
    fireEvent.click(within(sugestao).getByRole('button', { name: 'Agora não' }))
    await waitFor(() => expect(api.chamadas).toContainEqual({ metodo: 'POST', caminho: '/api/marcos/7/dispensar-sugestao', corpo: null }))

    fireEvent.click(within(sugestao).getByRole('button', { name: 'Fechar o marco' }))
    await waitFor(() => expect(api.chamadas).toContainEqual({ metodo: 'PATCH', caminho: '/api/marcos/7', corpo: { concluido: true } }))
  })

  it('troca de aba pelo clique, atualiza a URL e entra pelo lado certo', async () => {
    abrirProjeto()
    await screen.findByRole('heading', { name: 'Skyle', level: 1 })

    fireEvent.click(screen.getByRole('tab', { name: /Kanban/ }))

    expect(screen.getByRole('tab', { name: /Kanban/ })).toHaveAttribute('aria-selected', 'true')
    expect(screen.getByRole('tab', { name: 'Visão geral' })).toHaveAttribute('aria-selected', 'false')
    expect(window.location.pathname).toBe('/projetos/skyle/kanban')
    expect(await within(painel()).findByRole('region', { name: 'A fazer' })).toBeInTheDocument()
    expect(painel()).toHaveClass('painel-aba--da-direita')
    expect(painel()).toHaveAttribute('aria-labelledby', 'aba-kanban')

    fireEvent.click(screen.getByRole('tab', { name: 'Visão geral' }))

    expect(window.location.pathname).toBe('/projetos/skyle')
    expect(painel()).toHaveClass('painel-aba--da-esquerda')
  })

  it('navega entre abas pelo teclado', async () => {
    abrirProjeto()
    await screen.findByRole('heading', { name: 'Skyle', level: 1 })
    const abas = screen.getByRole('tablist', { name: 'Seções do projeto' })

    fireEvent.keyDown(abas, { key: 'ArrowRight' })
    expect(screen.getByRole('tab', { name: /Kanban/ })).toHaveAttribute('aria-selected', 'true')
    expect(screen.getByRole('tab', { name: /Kanban/ })).toHaveFocus()

    fireEvent.keyDown(abas, { key: 'End' })
    expect(screen.getByRole('tab', { name: 'Configurações' })).toHaveAttribute('aria-selected', 'true')

    fireEvent.keyDown(abas, { key: 'ArrowRight' })
    expect(screen.getByRole('tab', { name: 'Visão geral' })).toHaveAttribute('aria-selected', 'true')
  })

  it('abre direto numa aba pela URL', async () => {
    abrirProjeto('/projetos/skyle/commits')

    expect(await screen.findByRole('tab', { name: 'Commits' })).toHaveAttribute('aria-selected', 'true')
    expect(await within(painel()).findByRole('heading', { name: 'Commits' })).toBeInTheDocument()
  })

  it('volta ao início com o botão de voltar', async () => {
    simularReduzirMovimento(true)
    abrirProjeto()
    await screen.findByRole('heading', { name: 'Skyle', level: 1 })

    fireEvent.click(screen.getByRole('button', { name: 'Voltar ao início' }))

    expect(window.location.pathname).toBe('/')
    expect(await screen.findByRole('heading', { name: 'Onde parei' })).toBeInTheDocument()
  })

  it('avisa quando o projeto não existe', async () => {
    abrirProjeto('/projetos/nao-existe')

    expect(await screen.findByText('Projeto nao-existe não encontrado.')).toBeInTheDocument()
  })
})
