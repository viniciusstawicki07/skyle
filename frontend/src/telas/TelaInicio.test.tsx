// SPDX-License-Identifier: AGPL-3.0-or-later
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { vi } from 'vitest'
import { App } from '../App.tsx'
import {
  instalarApiFalsa,
  simularReduzirMovimento,
  TOKEN,
  umCard,
  umEvento,
  umProjeto,
  umResumo,
  umWorkspace,
} from '../test/apiFalsa.ts'

const DIA = 24 * 60 * 60_000

function montarHome() {
  const skyle = umProjeto({
    onde_parei_proximo: 'Começar a fase 4.',
    onde_parei_autor: 'claude',
    onde_parei_em: new Date().toISOString(),
  })
  const parado = umProjeto({
    id: 2,
    slug: 'hiverise',
    nome: 'HiveRise',
    tipo: 'reverse',
    ultima_atividade_em: new Date(Date.now() - 40 * DIA).toISOString(),
    ilha: { atividade: 'parado', estagio: 1, progresso: 0.1, farol_bug: true, aguardando_voce: false, marco_atual_id: null },
  })
  const trabalho = umProjeto({ id: 3, slug: 'notas', nome: 'Notas', workspace_id: 2 })
  instalarApiFalsa({
    workspaces: [umWorkspace(), umWorkspace({ id: 2, nome: 'Trabalho', cor: '#1FA38F', ordem: 1 })],
    projetos: [skyle, parado, trabalho],
    resumos: [
      umResumo(skyle),
      umResumo(parado, { bugs_abertos: 1, colunas: { todo: 0, doing: 0, testing: 0, done: 1 } }),
      umResumo(trabalho),
    ],
  })
  localStorage.setItem('skyle.token', TOKEN)
  render(<App />)
}

const mapa = () => screen.findByRole('region', { name: 'Mapa de projetos' })

describe('Início', () => {
  it('mostra o arquipélago com rótulos, etiquetas e o estado de cada ilha', async () => {
    montarHome()

    const regiao = await mapa()
    expect(await within(regiao).findByText('3 tarefas ativas')).toBeInTheDocument()
    expect(within(regiao).getByText('Skyle')).toBeInTheDocument()
    expect(within(regiao).getByText('1 aguardando você')).toBeInTheDocument()
    expect(within(regiao).getByText('Parado há 1 mês')).toBeInTheDocument()
    expect(within(regiao).getByText('1 bug')).toBeInTheDocument()

    const ilhas = regiao.querySelectorAll('.ilha')
    expect([...ilhas].map((ilha) => ilha.getAttribute('data-heat'))).toEqual(['hot', 'cold'])
    expect([...ilhas].map((ilha) => ilha.getAttribute('data-kind'))).toEqual(['web', 'reverse'])
  })

  it('mostra o próximo passo e não repete os projetos em cartões abaixo do mapa', async () => {
    montarHome()

    expect(await screen.findByText('Começar a fase 4.')).toBeInTheDocument()
    expect(screen.getByText('Próximo passo · Skyle')).toBeInTheDocument()
    await mapa()
    expect(screen.queryByRole('region', { name: 'Seus projetos' })).not.toBeInTheDocument()
    expect(document.querySelector('.cartao-projeto')).not.toBeInTheDocument()
  })

  it('alterna entre Mapa e Lista e lembra a escolha no navegador', async () => {
    montarHome()
    await mapa()
    const mapaBotao = screen.getByRole('button', { name: 'Mapa' })
    expect(mapaBotao).toHaveAttribute('aria-pressed', 'true')

    fireEvent.click(screen.getByRole('button', { name: 'Lista' }))

    expect(screen.queryByRole('region', { name: 'Mapa de projetos' })).not.toBeInTheDocument()
    const linhas = document.querySelectorAll('.lista-projetos__linha')
    expect(linhas).toHaveLength(2)
    expect(within(linhas[0] as HTMLElement).getByText('Skyle')).toBeInTheDocument()
    expect(localStorage.getItem('skyle.inicio.exibicao')).toBe('lista')

    fireEvent.click(linhas[0])
    await waitFor(() => expect(window.location.pathname).toBe('/projetos/skyle'))
  })

  it('abre já na Lista quando ela foi a última escolha', async () => {
    localStorage.setItem('skyle.inicio.exibicao', 'lista')
    montarHome()
    expect(await screen.findByRole('button', { name: 'Lista' })).toHaveAttribute('aria-pressed', 'true')
    await waitFor(() => expect(document.querySelectorAll('.lista-projetos__linha')).toHaveLength(2))
  })

  it('mostra Esta semana com a variação e as versões publicadas', async () => {
    const projeto = umProjeto()
    instalarApiFalsa({
      projetos: [projeto],
      resumos: [umResumo(projeto)],
      semana: { cards: 6, anterior: 8, segundos: 5_400, custo: 12.5 },
      versoesRecentes: [
        { projeto_slug: 'skyle', projeto_nome: 'Skyle', versao: '1.3.0', em: new Date().toISOString() },
        { projeto_slug: 'skyle', projeto_nome: 'Skyle', versao: '1.3.1', em: new Date().toISOString() },
      ],
    })
    localStorage.setItem('skyle.token', TOKEN)
    render(<App />)

    const semana = await screen.findByRole('region', { name: 'Esta semana' })
    expect(await within(semana).findByText('6')).toBeInTheDocument()
    expect(within(semana).getByText('cards concluídos, 25% menos que na anterior')).toBeInTheDocument()
    expect(within(semana).getByText('1 h 30 min')).toBeInTheDocument()
    expect(within(semana).getByText('US$ 12,50')).toBeInTheDocument()
    expect(await within(semana).findByText('Skyle 1.3.0 e 1.3.1')).toBeInTheDocument()
  })

  it('troca de workspace pelas abas e lembra a escolha', async () => {
    montarHome()
    const regiao = await mapa()
    await within(regiao).findByText('Skyle')

    fireEvent.click(screen.getByRole('tab', { name: 'Trabalho' }))

    expect(await within(regiao).findByText('Notas')).toBeInTheDocument()
    expect(within(regiao).queryByText('Skyle')).not.toBeInTheDocument()
    expect(screen.getByRole('tab', { name: 'Trabalho' })).toHaveAttribute('aria-selected', 'true')
    expect(localStorage.getItem('skyle.workspace')).toBe('2')
  })

  it('abre o projeto com a animação da ilha e da tela', async () => {
    montarHome()
    const rotulo = await within(await mapa()).findByText('Skyle')
    vi.useFakeTimers()

    fireEvent.click(rotulo)

    expect(rotulo.closest('.mapa__ilha')).toHaveClass('mapa__ilha--abrindo')
    expect(document.querySelector('.tela--saindo-inicio')).toBeInTheDocument()
    expect(window.location.pathname).toBe('/')

    await act(async () => {
      vi.advanceTimersByTime(380)
    })
    vi.useRealTimers()

    expect(window.location.pathname).toBe('/projetos/skyle')
    expect(await screen.findByRole('heading', { name: 'Skyle', level: 1 })).toBeInTheDocument()
  })

  it('mostra a atividade do workspace e o que aguarda você', async () => {
    const projeto = umProjeto()
    instalarApiFalsa({
      projetos: [projeto],
      resumos: [umResumo(projeto)],
      eventos: [
        umEvento({ id: 2, ator: 'claude', texto: '#18 em testes: fila offline pronta' }),
        umEvento({ id: 1, ator: 'codex', texto: '#9 pego para correção' }),
      ],
      aguardando: [
        {
          card: umCard({ id: 18, numero: 18, titulo: 'Fila offline', coluna: 'testing', em_testes_em: new Date().toISOString(), agente_atual: 'claude' }),
          projeto_slug: 'skyle',
          projeto_nome: 'Skyle',
        },
        {
          card: umCard({ id: 22, numero: 22, titulo: 'Foto some', tipo: 'bug', coluna: 'testing' }),
          projeto_slug: 'skyle',
          projeto_nome: 'Skyle',
        },
      ],
    })
    simularReduzirMovimento(true)
    localStorage.setItem('skyle.token', TOKEN)
    render(<App />)

    const atividade = await screen.findByRole('region', { name: 'Atividade' })
    expect(await within(atividade).findByText(/#18 em testes: fila offline pronta/)).toBeInTheDocument()
    expect(within(atividade).getByText('Claude')).toBeInTheDocument()
    expect(within(atividade).getByText('Codex')).toBeInTheDocument()
    expect(within(atividade).getAllByText('· Skyle')).toHaveLength(2)

    const aguardando = screen.getByRole('region', { name: 'Aguardando você' })
    const grupo = await within(aguardando).findByRole('button', { name: /Skyle/ })
    expect(within(grupo).getByText('2')).toBeInTheDocument()
    expect(within(grupo).queryByText(/há \d+ dias/)).not.toBeInTheDocument()

    const ordem = ['Aguardando você', 'Esta semana', 'Atividade', 'Insights da semana']
      .map((nome) => screen.getByRole('region', { name: nome }))
    ordem.slice(1).forEach((painel, indice) => {
      expect(ordem[indice].compareDocumentPosition(painel) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    })

    fireEvent.click(within(aguardando).getByRole('button', { name: 'Revisar os 2 cards' }))
    expect(window.location.pathname).toBe('/revisar')
  })

  it('marca "há N dias" no projeto cujo card espera há mais de 7 dias', async () => {
    const projeto = umProjeto()
    instalarApiFalsa({
      projetos: [projeto],
      resumos: [umResumo(projeto)],
      aguardando: [
        {
          card: umCard({ id: 30, numero: 30, coluna: 'testing', em_testes_em: new Date(Date.now() - 9 * DIA).toISOString() }),
          projeto_slug: 'skyle',
          projeto_nome: 'Skyle',
        },
      ],
    })
    localStorage.setItem('skyle.token', TOKEN)
    render(<App />)

    const aguardando = await screen.findByRole('region', { name: 'Aguardando você' })
    expect(await within(aguardando).findByText('há 9 dias')).toBeInTheDocument()
    expect(within(aguardando).getByRole('button', { name: 'Revisar o card' })).toBeInTheDocument()
  })

  it('com reduzir movimento, abre o projeto na hora', async () => {
    simularReduzirMovimento(true)
    montarHome()

    fireEvent.click(await within(await mapa()).findByText('Skyle'))

    expect(window.location.pathname).toBe('/projetos/skyle')
    expect(document.querySelector('.tela--saindo-inicio')).not.toBeInTheDocument()
  })
})
