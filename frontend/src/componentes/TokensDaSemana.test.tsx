// SPDX-License-Identifier: AGPL-3.0-or-later
import { fireEvent, render, screen, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { App } from '../App.tsx'
import { entrarEm, instalarApiFalsa, tokensUso, umCard, umProjeto, umResumo } from '../test/apiFalsa.ts'

const SEMANA = tokensUso({ mensagens: 12, entrada: 1_500, saida: 42_000, raciocinio: 9_000, cache_lido: 3_200_000, cache_criado: 80_000, custo: 4.2 })

describe('Tokens na home e no card', () => {
  it('a home não mostra tokens, nem no topo nem nas ilhas (#83)', async () => {
    const projeto = umProjeto()
    instalarApiFalsa({
      projetos: [projeto],
      resumos: [umResumo(projeto)],
      usoDaSemana: { total: SEMANA, projetos: [{ slug: 'skyle', tokens: SEMANA }] },
    })
    entrarEm('/')
    render(<App />)
    const mapa = await screen.findByRole('region', { name: 'Mapa de projetos' })
    expect(await within(mapa).findByText('Skyle')).toBeInTheDocument()
    expect(screen.queryByRole('region', { name: 'Tokens do workspace nos últimos 7 dias' })).not.toBeInTheDocument()
    expect(screen.queryByText('Cache lido')).not.toBeInTheDocument()
    expect(within(mapa).queryByText(/7 d · entrada/)).not.toBeInTheDocument()
    expect(within(mapa).queryByText(/Tokens nos últimos 7 dias/)).not.toBeInTheDocument()
  })

  it('o detalhe do card mostra os tokens por tipo, por agente e o custo equivalente', async () => {
    const projeto = umProjeto()
    instalarApiFalsa({
      projetos: [projeto],
      resumos: [umResumo(projeto)],
      cards: [umCard({ id: 4, numero: 4, titulo: 'Card com uso' })],
      usoDosCards: {
        4: {
          total: tokensUso({ mensagens: 3, saida: 900, custo: 0.75, tokens_sem_preco: 120, modelos_sem_preco: ['codex-auto-review'] }),
          por_agente: {
            claude: tokensUso({ mensagens: 2, saida: 600, custo: 0.75 }),
            codex: tokensUso({ mensagens: 1, saida: 300, tokens_sem_preco: 120, modelos_sem_preco: ['codex-auto-review'] }),
          },
        },
      },
    })
    entrarEm('/projetos/skyle/kanban')
    render(<App />)
    fireEvent.click(await screen.findByRole('button', { name: 'Abrir detalhes do card #4' }))
    const secao = await screen.findByRole('region', { name: 'Tokens do card' })
    expect(within(secao).getByLabelText('Tokens do card, por tipo')).toHaveTextContent('US$ 0,75')
    expect(within(secao).getByLabelText('Tokens do card por Codex')).toHaveTextContent('sem preço')
    expect(within(secao).getAllByText(/120 tokens sem preço fora do custo \(codex-auto-review\)/)).toHaveLength(2)
    expect(within(secao).getByText(/em plano de assinatura não é o valor pago/)).toBeInTheDocument()
  })
})
