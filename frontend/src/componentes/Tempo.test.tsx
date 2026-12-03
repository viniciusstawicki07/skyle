// SPDX-License-Identifier: AGPL-3.0-or-later
import { fireEvent, render, screen, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { App } from '../App.tsx'
import type { TempoPartes, TrechoTempo } from '../api/tipos.ts'
import { entrarEm, instalarApiFalsa, tokensUso, umCard, umProjeto, umResumo, umaSessao, umasEstatisticas } from '../test/apiFalsa.ts'
import { blocosDaFaixa, duracao, motivosDaEspera, nomeDaFerramenta } from '../util/tempoTarefas.ts'

const HASH = 'b'.repeat(64)

function partes(campos: Partial<TempoPartes> = {}): TempoPartes {
  const base = { modelo: 0, ferramenta: 0, usuario: 0, pausa: 0, aprovacao: 0, pergunta: 0, resposta: 0, ...campos }
  return { ...base, ativo: base.modelo + base.ferramenta + base.usuario }
}

function trecho(parte: TrechoTempo['parte'], segundos: number, campos: Partial<TrechoTempo> = {}): TrechoTempo {
  return {
    inicio: '2026-10-14T12:00:00Z',
    fim: '2026-10-14T12:00:00Z',
    segundos,
    parte,
    motivo: null,
    ferramenta: null,
    executavel: null,
    modelo: 'claude-teste',
    esforco: 'high',
    ...campos,
  }
}

describe('Formatação do tempo das tarefas', () => {
  it('formata durações curtas e longas', () => {
    expect(duracao(42)).toBe('42 s')
    expect(duracao(600)).toBe('10 min')
    expect(duracao(3_900)).toBe('1 h 05 min')
    expect(duracao(3 * 86_400 + 7_200)).toBe('3 d 2 h')
    expect(duracao(null)).toBe('—')
  })

  it('mostra o executável e encurta o nome das ferramentas MCP', () => {
    expect(nomeDaFerramenta('Bash', 'pytest')).toBe('pytest (Bash)')
    expect(nomeDaFerramenta('mcp__skyle__skyle_done', null)).toBe('skyle › skyle_done')
  })

  it('abre a espera por motivo e junta trechos seguidos da mesma parte', () => {
    expect(motivosDaEspera(partes({ usuario: 90, aprovacao: 30, resposta: 60 }))).toBe('aprovação 30 s · próximo pedido 1 min')
    const blocos = blocosDaFaixa([
      trecho('modelo', 5),
      trecho('modelo', 10),
      trecho('ferramenta', 20, { ferramenta: 'Bash', executavel: 'npm' }),
      trecho('pausa', 4_000),
      trecho('usuario', 30, { motivo: 'pergunta' }),
    ])
    expect(blocos.map((bloco) => bloco.titulo)).toEqual([
      'Modelo pensando: 15 s',
      'npm (Bash): 20 s',
      'Pausa: 1 h 07 min',
      'Esperando você (pergunta): 30 s',
    ])
  })
})

describe('Tempo nas telas', () => {
  it('o detalhe do card mostra a barra das quatro partes ao lado dos tokens', async () => {
    const projeto = umProjeto()
    instalarApiFalsa({
      projetos: [projeto],
      resumos: [umResumo(projeto)],
      cards: [umCard({ id: 4, numero: 4, titulo: 'Card com tempo' })],
      usoDosCards: {
        4: {
          total: tokensUso({ mensagens: 2, saida: 300 }),
          por_agente: { claude: tokensUso({ mensagens: 2, saida: 300 }) },
          tempo: {
            relogio: 7_200,
            partes: partes({ modelo: 1_200, ferramenta: 600, usuario: 200, aprovacao: 200, pausa: 3_600 }),
            por_agente: { claude: partes({ modelo: 1_200, ferramenta: 600, usuario: 200, aprovacao: 200 }) },
            ferramentas: [{ ferramenta: 'Bash', executavel: 'pytest', segundos: 480, vezes: 6 }],
          },
        },
      },
    })
    entrarEm('/projetos/skyle/kanban')
    render(<App />)
    fireEvent.click(await screen.findByRole('button', { name: 'Abrir detalhes do card #4' }))
    const secao = await screen.findByRole('region', { name: 'Tempo do card' })
    expect(within(secao).getByRole('img', { name: /Tempo do card: Modelo pensando 20 min \(60%\), Ferramentas 10 min \(30%\)/ })).toBeInTheDocument()
    expect(within(secao).getByText('2 h 00 min')).toBeInTheDocument()
    expect(within(secao).getByText('33 min')).toBeInTheDocument()
    expect(within(secao).getByText(/pausas 1 h 00 min \(fora do ativo\)/)).toBeInTheDocument()
    expect(within(secao).getByText('Esperando você: aprovação 3 min')).toBeInTheDocument()
    expect(within(secao).getByLabelText('Ferramentas do card por tempo')).toHaveTextContent('pytest (Bash)8 min · 6×')
    expect(screen.getByRole('region', { name: 'Tokens do card' })).toBeInTheDocument()
  })

  it('a aba Estatísticas mostra medianas, tokens por minuto, modelos, ferramentas e o benchmark', async () => {
    const projeto = umProjeto()
    const base = umasEstatisticas()
    instalarApiFalsa({
      projetos: [projeto],
      resumos: [umResumo(projeto)],
      estatisticas: {
        skyle: umasEstatisticas({
          benchmark: {
            minimo: 5,
            lados: base.benchmark.lados.map((lado) => ({
              ...lado,
              n: 5,
              mediana_minutos_ativos: lado.agente === 'claude' ? 40 : 25,
              fracao_modelo: 0.5,
              fracao_ferramenta: 0.3,
              fracao_usuario: 0.2,
            })),
          },
          tempo: {
            partes: partes({ modelo: 3_000, ferramenta: 1_200, usuario: 600, resposta: 600 }),
            n_cards: 4,
            mediana_ativo_card: 1_800,
            agentes: [
              { agente: 'claude', n: 3, mediana_ativo: 2_400, partes: partes({ modelo: 2_000 }), por_minuto: null },
              { agente: 'codex', n: 1, mediana_ativo: 900, partes: partes({ modelo: 1_000 }), por_minuto: null },
            ],
            por_minuto: { entrada: 120, saida: 1_500, cache_lido: 250_000, cache_criado: 8_000 },
            modelos: [{ agente: 'claude', modelo: 'claude-teste', esforco: 'xhigh', partes: partes({ modelo: 3_000, ferramenta: 1_000 }) }],
            ferramentas: [{ ferramenta: 'shell', executavel: 'npm', segundos: 900, vezes: 4 }],
          },
        }),
      },
    })
    entrarEm('/projetos/skyle/estatisticas')
    render(<App />)
    const tempo = await screen.findByRole('region', { name: 'Tempo das tarefas' })
    expect(within(tempo).getByText('Tempo ativo mediano por card').nextSibling).toHaveTextContent('30 min')
    expect(within(tempo).getByText('Claude por card').nextSibling).toHaveTextContent('40 min')
    expect(within(tempo).getByText(/saída 1,5 mil · cache lido 250 mil/)).toBeInTheDocument()
    const modelos = screen.getByRole('region', { name: 'Tempo por modelo e ferramenta' })
    expect(within(modelos).getByLabelText('Tempo ativo por modelo e esforço')).toHaveTextContent('esforço xhigh')
    expect(within(modelos).getByLabelText('Ferramentas por tempo no período')).toHaveTextContent('npm (shell)15 min · 4×')
    const benchmark = screen.getByRole('region', { name: 'Claude × Codex' })
    expect(within(benchmark).getByText('Tempo ativo por card')).toBeInTheDocument()
    expect(within(benchmark).getByRole('img', { name: 'Codex: Modelo pensando 50%, Ferramentas 30%, Esperando você 20%' })).toBeInTheDocument()
  })

  it('a página de sessão mostra as quatro partes na linha do tempo', async () => {
    instalarApiFalsa({
      sessoes: {
        [HASH]: umaSessao({
          sessao_hash: HASH,
          tempo: partes({ modelo: 60, ferramenta: 30, usuario: 10, pergunta: 10, pausa: 3_600 }),
          trechos: [
            trecho('modelo', 60),
            trecho('ferramenta', 30, { ferramenta: 'Bash', executavel: 'pytest' }),
            trecho('pausa', 3_600),
            trecho('usuario', 10, { motivo: 'pergunta' }),
          ],
        }),
      },
    })
    entrarEm(`/sessoes/${HASH}`)
    render(<App />)
    const secao = await screen.findByRole('region', { name: 'Onde o tempo foi gasto' })
    expect(within(secao).getByRole('img', { name: 'Linha do tempo em 4 blocos: 2 min ativos e 1 pausas de mais de 30 min' })).toBeInTheDocument()
    expect(within(secao).getByTitle('pytest (Bash): 30 s')).toBeInTheDocument()
    expect(within(secao).getByTitle('Esperando você (pergunta): 10 s')).toBeInTheDocument()
  })
})
