// SPDX-License-Identifier: AGPL-3.0-or-later
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { App } from '../../App.tsx'
import type { FontesUso, PrecoModelo } from '../../api/tipos.ts'
import { entrarEm, instalarApiFalsa, tokensUso, umPeriodo } from '../../test/apiFalsa.ts'

const FONTES: FontesUso = {
  coletando: false,
  dias: 7,
  fontes: [
    {
      fonte: 'claude',
      nome: 'Claude Code',
      ligada: true,
      motivo: null,
      lido_em: new Date().toISOString(),
      ultimo_arquivo: 'C--Projetos-app · sessão 1a2b3c4d',
      arquivos: 3,
      sessoes: 2,
      mensagens: 40,
      erro: null,
      tokens_disponiveis: true,
    },
    {
      fonte: 'codex',
      nome: 'Codex',
      ligada: false,
      motivo: 'defina SKYLE_FONTE_CODEX no .env',
      lido_em: null,
      ultimo_arquivo: null,
      arquivos: 0,
      sessoes: 0,
      mensagens: 0,
      erro: null,
      tokens_disponiveis: true,
    },
    {
      fonte: 'ai-memory',
      nome: 'ai-memory',
      ligada: true,
      motivo: null,
      lido_em: new Date().toISOString(),
      ultimo_arquivo: 'ai-memory.log.2026-10-13',
      arquivos: 1,
      sessoes: 4,
      mensagens: 4,
      erro: null,
      tokens_disponiveis: false,
    },
  ],
  por_agente: [
    {
      agente: 'ai-memory',
      mensagens: 4,
      entrada: 0,
      saida: 0,
      cache_lido: 0,
      cache_criado: 0,
      raciocinio: 0,
      tokens_disponiveis: false,
      custo: null,
      tokens_sem_preco: 0,
      modelos_sem_preco: [],
    },
    {
      agente: 'claude',
      mensagens: 40,
      entrada: 1200,
      saida: 3400,
      cache_lido: 2_000_000,
      cache_criado: 50_000,
      raciocinio: 100,
      tokens_disponiveis: true,
      custo: null,
      tokens_sem_preco: 2_054_600,
      modelos_sem_preco: ['claude-teste-1'],
    },
  ],
}

const PRECO_VAZIO: PrecoModelo = {
  modelo: 'claude-teste-1',
  entrada: null,
  saida: null,
  cache_lido: null,
  cache_criado: null,
  cache_criado_1h: null,
  raciocinio_como_saida: true,
  sem_preco_publico: false,
  fonte: null,
  consultado_em: null,
  faixas: [],
  em_uso: true,
}

function abrir(caminho = '/configuracoes/uso') {
  const api = instalarApiFalsa({
    fontesDeUso: FONTES,
    precos: [
      PRECO_VAZIO,
      {
        ...PRECO_VAZIO,
        modelo: 'gpt-teste-1',
        entrada: 2,
        saida: 10,
        cache_lido: 0.2,
        cache_criado: 2.5,
        fonte: 'https://developers.openai.com/api/docs/pricing',
        consultado_em: '2026-10-13',
        faixas: [
          { acima_de: 272_000, entrada: 4, saida: 15, cache_lido: 0.4, cache_criado: 5, cache_criado_1h: null },
        ],
      },
      { ...PRECO_VAZIO, modelo: 'so-assinatura', sem_preco_publico: true, consultado_em: '2026-10-13' },
    ],
    consultaPrecos: { consultado_em: '2026-10-13', fontes: ['https://developers.openai.com/api/docs/pricing'] },
  })
  entrarEm(caminho)
  render(<App />)
  return api
}

describe('Fontes de uso', () => {
  it('mostra o estado de cada fonte e os tokens de 7 dias por agente, separados por tipo', async () => {
    abrir()
    const claude = await screen.findByRole('article', { name: 'Claude Code' })
    expect(within(claude).getByText('ligada')).toBeInTheDocument()
    expect(within(claude).getByText('C--Projetos-app · sessão 1a2b3c4d')).toBeInTheDocument()
    const codex = screen.getByRole('article', { name: 'Codex' })
    expect(within(codex).getByText('desligada')).toBeInTheDocument()
    expect(within(codex).getByText(/defina SKYLE_FONTE_CODEX no \.env/)).toBeInTheDocument()
    expect(within(codex).queryByRole('button', { name: 'Reimportar' })).not.toBeInTheDocument()
    const memoria = screen.getByRole('article', { name: 'ai-memory' })
    expect(within(memoria).getByText(/os tokens ficam indisponíveis/)).toBeInTheDocument()
    const antigravity = screen.getByRole('article', { name: 'Antigravity' })
    expect(within(antigravity).getByText('indisponível')).toBeInTheDocument()
    expect(within(antigravity).getByText(/não traz o modelo nem a pasta de trabalho/)).toBeInTheDocument()
    expect(within(antigravity).queryByRole('button', { name: 'Reimportar' })).not.toBeInTheDocument()

    const tabela = screen.getByRole('table', { name: 'Últimos 7 dias, por agente' })
    expect(within(tabela).getByText('4 chamadas · tokens indisponíveis')).toBeInTheDocument()
    expect(within(tabela).getByText(/sem preço: claude-teste-1/)).toBeInTheDocument()
    expect(within(tabela).queryByRole('columnheader', { name: 'Total' })).not.toBeInTheDocument()
    expect(within(tabela).getByRole('columnheader', { name: 'Raciocínio (já na saída)' })).toBeInTheDocument()
    expect(within(tabela).getByTitle('2.000.000')).toHaveTextContent('2 mi')
  })

  it('reimporta uma fonte ligada', async () => {
    const { fetch } = abrir()
    const claude = await screen.findByRole('article', { name: 'Claude Code' })
    fireEvent.click(within(claude).getByRole('button', { name: 'Reimportar' }))
    await waitFor(() =>
      expect(fetch.mock.calls.some(([url]) => String(url).endsWith('/api/uso/fontes/claude/reimportar'))).toBe(true),
    )
    expect(await screen.findByText(/Reimportando Claude Code/)).toBeInTheDocument()
  })

  it('salva o preço de um modelo, começando vazio', async () => {
    const { chamadas } = abrir('/configuracoes/precos')
    const entrada = await screen.findByLabelText('Entrada de claude-teste-1 (US$ por milhão)')
    expect(entrada).toHaveValue('')
    fireEvent.change(entrada, { target: { value: '3' } })
    fireEvent.change(screen.getByLabelText('Saída de claude-teste-1 (US$ por milhão)'), { target: { value: '15,5' } })
    fireEvent.click(screen.getByRole('button', { name: 'Salvar alterações' }))

    await waitFor(() =>
      expect(chamadas).toContainEqual({
        metodo: 'PUT',
        caminho: '/api/uso/precos/claude-teste-1',
        corpo: {
          entrada: 3,
          saida: 15.5,
          cache_lido: null,
          cache_criado: null,
          cache_criado_1h: null,
          raciocinio_como_saida: true,
          sem_preco_publico: false,
          fonte: null,
          consultado_em: null,
          faixas: [],
        },
      }),
    )
  })

  it('mostra a fonte, a data, a faixa e o modelo sem preço público', async () => {
    abrir('/configuracoes/precos')
    const gpt = await screen.findByRole('region', { name: 'Preços de gpt-teste-1' })
    expect(within(gpt).getByRole('link', { name: 'developers.openai.com/api/docs/pricing' })).toHaveAttribute(
      'href',
      'https://developers.openai.com/api/docs/pricing',
    )
    expect(within(gpt).getByText(/consultado em 13\/10\/2026/)).toBeInTheDocument()
    expect(within(gpt).getByText(/mais de 272\.000 tokens de entrada: entrada US\$ 4/)).toBeInTheDocument()
    expect(within(gpt).getByText(/Raciocínio cobrado como saída/)).toBeInTheDocument()
    const assinatura = screen.getByRole('region', { name: 'Preços de so-assinatura' })
    expect(within(assinatura).getByText('sem preço público')).toBeInTheDocument()
    expect(within(assinatura).queryByRole('textbox')).not.toBeInTheDocument()
  })

  it('"Atualizar preços" mostra a data da última consulta e as fontes', async () => {
    abrir('/configuracoes/precos')
    const botao = await screen.findByRole('button', { name: 'Atualizar preços' })
    expect(botao).toHaveAttribute('aria-expanded', 'false')
    fireEvent.click(botao)
    expect(botao).toHaveAttribute('aria-expanded', 'true')
    const lista = await screen.findByRole('list', { name: 'Páginas oficiais de preços' })
    expect(within(lista).getByRole('link')).toHaveAttribute('href', 'https://developers.openai.com/api/docs/pricing')
    expect(screen.getByText('13/10/2026')).toBeInTheDocument()
  })
})

describe('Uso por projeto', () => {
  it('lista os projetos e "fora dos projetos" por tipo, com a soma de cada tipo e o aviso', async () => {
    instalarApiFalsa({
      fontesDeUso: FONTES,
      usoPorProjeto: {
        periodo: umPeriodo(30),
        projetos: [
          { slug: 'skyle', nome: 'Skyle', workspace: 'Pessoal', tokens: tokensUso({ mensagens: 9, saida: 5_000, custo: 2 }), ai_memory_chamadas: 3 },
          { slug: null, nome: 'fora dos projetos', workspace: null, tokens: tokensUso({ mensagens: 2, saida: 1_200, custo: 0.5 }), ai_memory_chamadas: 0 },
        ],
        total: tokensUso({ mensagens: 11, saida: 6_200, custo: 2.5 }),
      },
    })
    entrarEm('/configuracoes/uso')
    render(<App />)
    const tabela = await screen.findByRole('table', { name: 'Tokens e custo equivalente por projeto' })
    expect(within(tabela).getByRole('rowheader', { name: /fora dos projetos/ })).toBeInTheDocument()
    expect(within(tabela).getByRole('rowheader', { name: 'Soma de cada tipo' })).toBeInTheDocument()
    expect(within(tabela).getByText('US$ 2,50')).toBeInTheDocument()
    expect(within(tabela).queryByRole('columnheader', { name: 'Total' })).not.toBeInTheDocument()
    expect(screen.getByText(/vieram de pastas que ainda não são projetos no Skyle/)).toBeInTheDocument()
  })
})
