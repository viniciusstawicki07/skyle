// SPDX-License-Identifier: AGPL-3.0-or-later
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { App } from '../../App.tsx'
import type { EstatisticasProjeto } from '../../api/tipos.ts'
import { consultaDoPeriodo } from '../../util/uso.ts'
import {
  entrarEm,
  instalarApiFalsa,
  tokensUso,
  umCard,
  umPeriodo,
  umProjeto,
  umResumo,
  umasEstatisticas,
} from '../../test/apiFalsa.ts'

const COM_USO = umasEstatisticas({
  anterior: umPeriodo(7, new Date('2026-10-06T12:00:00Z')),
  resumo: tokensUso({
    mensagens: 40,
    entrada: 1_200,
    saida: 34_000,
    raciocinio: 9_000,
    cache_lido: 2_000_000,
    cache_criado: 50_000,
    custo: 12.5,
    tokens_sem_preco: 7_000,
    modelos_sem_preco: ['codex-auto-review'],
  }),
  resumo_anterior: tokensUso({ mensagens: 30, entrada: 1_000, saida: 40_000, cache_lido: 2_000_000, cache_criado: 50_000, custo: 10 }),
  taxa_cache: 0.97,
  taxa_cache_anterior: 0.95,
  cards_caros: [
    { id: 7, numero: 7, titulo: 'Card caro', tipo: 'feature', coluna: 'done', agentes: ['claude'], tokens: tokensUso({ mensagens: 3, saida: 9_000, custo: 9 }) },
  ],
  modelos: [{ agente: 'claude', modelo: 'claude-opus-5', tokens: tokensUso({ mensagens: 40, entrada: 1_200, custo: 12.5 }) }],
  ai_memory: { chamadas: 3, chamadas_anterior: 1, modelos: ['gpt-6-luna'], tokens_disponiveis: false },
})

function abrir(estatisticas: EstatisticasProjeto = COM_USO) {
  const projeto = umProjeto()
  const falsa = instalarApiFalsa({
    projetos: [projeto],
    resumos: [umResumo(projeto)],
    cards: [umCard({ id: 7, numero: 7, titulo: 'Card caro', coluna: 'done' })],
    estatisticas: { skyle: estatisticas },
  })
  entrarEm('/projetos/skyle/estatisticas')
  render(<App />)
  return falsa
}

const urlsDeEstatisticas = (fetch: ReturnType<typeof instalarApiFalsa>['fetch']) =>
  fetch.mock.calls.map(([url]) => String(url)).filter((url) => url.includes('/estatisticas'))

describe('Aba Estatísticas', () => {
  it('mostra os tokens por tipo, nunca um total, com variação e o aviso de custo', async () => {
    abrir()
    expect(await screen.findByText('Saída (inclui raciocínio)')).toBeInTheDocument()
    expect(screen.queryByText(/^Total/)).not.toBeInTheDocument()
    expect(screen.getByText('−15% contra o período anterior')).toBeInTheDocument()
    expect(screen.getByText('+20% contra o período anterior')).toBeInTheDocument()
    expect(screen.getByText('2 p.p. contra o período anterior')).toBeInTheDocument()
    expect(screen.getByText('+25% contra o período anterior')).toBeInTheDocument()
    expect(screen.getAllByText(/em plano de assinatura não é o valor pago/).length).toBeGreaterThan(0)
    const aviso = document.querySelector('.aviso-sem-preco') as HTMLElement
    expect(aviso).toHaveTextContent('1 modelo sem preço ficou fora do custo (codex-auto-review). Cadastrar preços')
    expect(screen.getByText(/\(1 no período anterior\) · gpt-6-luna/)).toBeInTheDocument()
    expect(screen.getByText(/o ai-memory 2\.6\.0 registra só a chamada/)).toBeInTheDocument()
    fireEvent.click(within(aviso).getByRole('link', { name: 'Cadastrar preços' }))
    expect(window.location.pathname).toBe('/configuracoes/precos')
  })

  it('avisa quando não há histórico para comparar', async () => {
    abrir(umasEstatisticas())
    expect(await screen.findByText(/Sem histórico suficiente para comparar com os 7 dias anteriores/)).toBeInTheDocument()
  })

  it('troca o período e pede o intervalo personalizado', async () => {
    const { fetch } = abrir()
    await screen.findByText('Saída (inclui raciocínio)')
    expect(urlsDeEstatisticas(fetch).at(-1)).toContain('dias=7')
    fireEvent.click(screen.getByRole('button', { name: '30 dias' }))
    await waitFor(() => expect(urlsDeEstatisticas(fetch).at(-1)).toContain('dias=30'))
    expect(screen.getByRole('button', { name: '30 dias' })).toHaveAttribute('aria-pressed', 'true')
    fireEvent.click(screen.getByRole('button', { name: 'Personalizado' }))
    fireEvent.change(screen.getByLabelText('De'), { target: { value: '2026-10-01' } })
    fireEvent.change(screen.getByLabelText('até'), { target: { value: '2026-10-05' } })
    await waitFor(() => expect(urlsDeEstatisticas(fetch).at(-1)).toContain('desde='))
  })

  it('o gráfico tem legenda, rótulo acessível por barra e tabela', async () => {
    abrir()
    const grafico = await screen.findByRole('group', { name: 'Tokens por dia, por tipo' })
    const barras = within(grafico).getAllByRole('img')
    expect(barras).toHaveLength(7)
    expect(barras[0]).toHaveAccessibleName(/entrada nova 0, saída 0, cache criado 0, cache lido 0/)
    const legenda = screen.getByRole('list', { name: 'Legenda' })
    expect(within(legenda).getByText('Cache lido')).toBeInTheDocument()
    expect(screen.getByRole('table', { name: 'Tokens por dia' })).toBeInTheDocument()
    fireEvent.click(screen.getByRole('checkbox', { name: 'Incluir cache lido' }))
    expect(within(screen.getByRole('list', { name: 'Legenda' })).queryByText('Cache lido')).not.toBeInTheDocument()
    expect(within(grafico).getAllByRole('img')[0]).toHaveAccessibleName(/cache lido 0/)
  })

  it('o card mais caro abre o detalhe no kanban com URL restaurável', async () => {
    abrir()
    fireEvent.click(await screen.findByRole('button', { name: /Abrir card #7 Card caro/ }))
    expect(await screen.findByRole('dialog')).toHaveTextContent('Card caro')
    expect(window.location.pathname).toBe('/projetos/skyle/kanban')
    expect(window.location.search).toBe('?card_id=7')
  })

  it('com menos de 5 cards, o benchmark vira uma frase só, sem linhas com "—"', async () => {
    abrir()
    const benchmark = await screen.findByRole('region', { name: 'Claude × Codex' })
    expect(await within(benchmark).findByText(/Poucos cards para comparar/)).toBeInTheDocument()
    expect(within(benchmark).queryByText('—')).not.toBeInTheDocument()
    expect(within(benchmark).queryByText(/Claude n = 0/)).not.toBeInTheDocument()
  })
})

describe('consultaDoPeriodo', () => {
  it('usa dias ou o intervalo do início do primeiro dia ao fim do último', () => {
    expect(consultaDoPeriodo({ tipo: 'dias', dias: 14 })).toBe('dias=14')
    const consulta = new URLSearchParams(consultaDoPeriodo({ tipo: 'personalizado', de: '2026-10-05', ate: '2026-10-01' }) ?? '')
    const desde = new Date(consulta.get('desde') ?? '')
    const ate = new Date(consulta.get('ate') ?? '')
    expect(desde.getDate()).toBe(1)
    expect(ate.getDate()).toBe(6)
    expect(consultaDoPeriodo({ tipo: 'personalizado', de: '', ate: '2026-10-05' })).toBeNull()
  })
})
