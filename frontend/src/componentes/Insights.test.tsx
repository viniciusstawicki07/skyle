// SPDX-License-Identifier: AGPL-3.0-or-later
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { App } from '../App.tsx'
import { caminhoDe, lerRota } from '../rotas.ts'
import {
  HASH_SESSAO,
  entrarEm,
  instalarApiFalsa,
  umCard,
  umInsight,
  umProjeto,
  umResumo,
  umaSessao,
} from '../test/apiFalsa.ts'

const ALERTA_LOOP = umInsight({
  id: 2,
  tipo: 'loop',
  severidade: 'alerta',
  titulo: 'Possível loop numa sessão',
  valor: 'apply_patch em app.py 12 vezes em 10 min',
  link: { tipo: 'sessao', sessao: HASH_SESSAO },
  sessao_hash: HASH_SESSAO,
  agente: 'codex',
})
const CARD_CARO = umInsight({
  id: 3,
  tipo: 'card_caro',
  titulo: 'Card #7 caro',
  valor: '5,0× a mediana',
  link: { tipo: 'card', projeto: 'skyle', card: 7 },
  card_id: 7,
  card_numero: 7,
})
const FORA = umInsight({
  id: 4,
  tipo: 'fora_dos_projetos',
  severidade: 'info',
  titulo: 'Pasta “rascunhos” fora dos projetos',
  valor: '34% dos tokens',
  link: { tipo: 'adicionar_projeto' },
  projeto_id: null,
  projeto_slug: null,
  projeto_nome: null,
})

function abrir(caminho: string, extras: Parameters<typeof instalarApiFalsa>[0] = {}) {
  const projeto = umProjeto()
  const falsa = instalarApiFalsa({
    projetos: [projeto],
    resumos: [umResumo(projeto)],
    cards: [umCard({ id: 7, numero: 7, titulo: 'Card caro', coluna: 'doing' })],
    insights: [ALERTA_LOOP, umInsight(), CARD_CARO, FORA],
    sessoes: { [HASH_SESSAO]: umaSessao() },
    ...extras,
  })
  entrarEm(caminho)
  render(<App />)
  return falsa
}

describe('Insights de uso', () => {
  it('reconhece a rota da sessão só com um hash válido', () => {
    expect(lerRota(`/sessoes/${HASH_SESSAO}`)).toEqual({ tela: 'sessao', hash: HASH_SESSAO })
    expect(lerRota('/sessoes/nao-e-hash')).toEqual({ tela: 'inicio' })
    expect(caminhoDe({ tela: 'sessao', hash: HASH_SESSAO })).toBe(`/sessoes/${HASH_SESSAO}`)
  })

  it('mostra o painel no topo da aba Estatísticas, com entendi, ignorar e o resumo para análise', async () => {
    const escrever = vi.fn().mockResolvedValue(undefined)
    Object.defineProperty(navigator, 'clipboard', { value: { writeText: escrever }, configurable: true })
    const { chamadas, fetch } = abrir('/projetos/skyle/estatisticas')

    const painel = await screen.findByRole('region', { name: 'Insights' })
    // Recolhido por padrão: só o resumo das severidades aparece até você abrir.
    const alternar = within(painel).getByRole('button', { name: 'Insights' })
    expect(alternar).toHaveAttribute('aria-expanded', 'false')
    expect(await within(painel).findByText(/3 insights nos últimos 7 dias: 1 alerta e 2 atenções/)).toBeInTheDocument()
    expect(within(painel).queryByRole('listitem')).not.toBeInTheDocument()
    fireEvent.click(alternar)
    expect(alternar).toHaveAttribute('aria-expanded', 'true')
    // Só os do projeto: a pasta fora dos projetos fica na home.
    const itens = await within(painel).findAllByRole('listitem')
    expect(itens.map((item) => within(item).getByText(/Alerta|Atenção|Info/).textContent)).toEqual(['Alerta', 'Atenção', 'Atenção'])
    expect(within(itens[0]).getByText('apply_patch em app.py 12 vezes em 10 min')).toBeInTheDocument()
    expect(within(itens[1]).getByText(/As chamadas levaram em média/)).toBeInTheDocument()

    fireEvent.click(within(itens[1]).getByRole('button', { name: 'Entendi' }))
    await waitFor(() => expect(chamadas).toContainEqual({ metodo: 'POST', caminho: '/api/insights/1/entendi', corpo: null }))
    await waitFor(() => expect(within(painel).queryByText('Contexto alto no Claude Code')).not.toBeInTheDocument())

    fireEvent.click(within(painel).getAllByRole('button', { name: 'Ignorar este tipo' })[0])
    await waitFor(() => expect(chamadas).toContainEqual({ metodo: 'POST', caminho: '/api/insights/2/ignorar', corpo: null }))

    fireEvent.click(within(painel).getByRole('button', { name: 'Copiar resumo para análise' }))
    await waitFor(() => expect(escrever).toHaveBeenCalledWith(expect.stringContaining('Uso de tokens do projeto skyle')))
    expect(fetch.mock.calls.map(([url]) => String(url)).find((url) => url.includes('/insights/resumo'))).toContain('dias=7')
    expect(await within(painel).findByText(/Resumo do período copiado/)).toBeInTheDocument()
  })

  it('leva a home aos 3 mais importantes e abre a sessão pelo link', async () => {
    abrir('/')
    const cartao = await screen.findByRole('region', { name: 'Insights da semana' })
    expect(await within(cartao).findByText('Possível loop numa sessão')).toBeInTheDocument()
    expect(within(cartao).getAllByText('Skyle').length).toBeGreaterThan(0)
    expect(within(cartao).queryByRole('button', { name: 'Entendi' })).not.toBeInTheDocument()

    fireEvent.click(within(cartao).getByRole('button', { name: 'Abrir sessão' }))
    expect(await screen.findByRole('heading', { name: 'Linha do tempo' })).toBeInTheDocument()
    expect(window.location.pathname).toBe(`/sessoes/${HASH_SESSAO}`)
    expect(screen.getByRole('img', { name: '3 chamadas; contexto máximo de 120.000 tokens; 1 compactação' })).toBeInTheDocument()
    expect(screen.getByText('compactação', { exact: false, selector: '.sessao__marca' })).toBeInTheDocument()
    expect(screen.getByText('apply_patch')).toBeInTheDocument()
    expect(screen.getByText('5 h')).toBeInTheDocument()
    expect(screen.getByText('2,3 h')).toBeInTheDocument()
  })

  it('pasta fora dos projetos abre o Adicionar projeto', async () => {
    abrir('/', { insights: [FORA] })
    const cartao = await screen.findByRole('region', { name: 'Insights da semana' })
    expect(await within(cartao).findByText('Fora dos projetos')).toBeInTheDocument()
    fireEvent.click(within(cartao).getByRole('button', { name: 'Adicionar projeto' }))
    expect(await screen.findByRole('dialog', { name: 'Adicionar projeto' })).toBeInTheDocument()
  })

  it('home sem insights diz que o uso está normal', async () => {
    abrir('/', { insights: [] })
    const cartao = await screen.findByRole('region', { name: 'Insights da semana' })
    expect(await within(cartao).findByText('Nada fora do normal no uso desta semana.')).toBeInTheDocument()
  })

  it('mostra o selo no detalhe do card que disparou um insight', async () => {
    abrir('/projetos/skyle/kanban?card_id=7')
    const selo = await screen.findByRole('region', { name: 'Insights do card' })
    expect(within(selo).getByText('Card #7 caro')).toBeInTheDocument()
    expect(within(selo).getByText('5,0× a mediana')).toBeInTheDocument()
  })

  it('ajusta os limiares e desfaz um tipo ignorado nas Configurações', async () => {
    const { chamadas } = abrir('/configuracoes/insights', {
      insightsIgnorados: [{ id: 5, tipo: 'sem_card', nome_tipo: 'Uso sem card', projeto_slug: 'skyle', projeto_nome: 'Skyle' }],
    })
    const campo = await screen.findByLabelText(/Contexto médio por chamada/)
    fireEvent.change(campo, { target: { value: '-1' } })
    expect(campo).toHaveAttribute('aria-invalid', 'true')
    expect(screen.getByRole('button', { name: 'Salvar alterações' })).toBeDisabled()
    expect(chamadas.some((chamada) => chamada.metodo === 'PUT')).toBe(false)

    fireEvent.change(campo, { target: { value: '150000' } })
    fireEvent.click(screen.getByRole('button', { name: 'Salvar alterações' }))
    await waitFor(() =>
      expect(chamadas).toContainEqual({
        metodo: 'PUT',
        caminho: '/api/insights/limiares',
        corpo: { valores: { contexto_medio: 150_000, sessao_horas: 4 } },
      }),
    )
    expect(await screen.findByText('Limiares salvos e insights recalculados.')).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: 'Voltar a mostrar' }))
    await waitFor(() => expect(chamadas).toContainEqual({ metodo: 'DELETE', caminho: '/api/insights/ignorados/5', corpo: null }))
    expect(await screen.findByText(/Nenhum\. "Ignorar este tipo"/)).toBeInTheDocument()
  })
})
