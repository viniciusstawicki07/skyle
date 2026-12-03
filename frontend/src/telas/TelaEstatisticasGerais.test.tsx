// SPDX-License-Identifier: AGPL-3.0-or-later
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import tokensJson from '../../../docs/marca/tokens.json?raw'
import { api } from '../api/cliente.ts'
import type { EstatisticasGerais, IndicadoresPeriodoEstatisticas, LinksDrilldownEstatisticas, Workspace } from '../api/tipos.ts'
import { contraste } from '../util/contraste.ts'
import { TelaEstatisticasGerais } from './TelaEstatisticasGerais.tsx'

const tokensMarca = JSON.parse(tokensJson) as { tema: { cores: Record<string, { claro: string; escuro: string }> } }

describe('contraste da barra de entrega', () => {
  // O fill `.estatisticas-gerais__barra > span` usa --sk-foco sobre --sk-superficie-3.
  it.each(['claro', 'escuro'] as const)('mantém contraste de componente no tema %s', (tema) => {
    const fill = tokensMarca.tema.cores.foco[tema]
    const trilho = tokensMarca.tema.cores['superficie-3'][tema]
    expect(contraste(fill, trilho)).toBeGreaterThanOrEqual(3)
  })
  it.each(['claro', 'escuro'] as const)('mantém contraste AA nas legendas e avisos do tema %s', (tema) => {
    for (const [texto, fundo] of [['texto-2', 'superficie'], ['aviso-texto', 'aviso-suave'], ['ok-texto', 'ok-fundo'], ['bug-texto', 'bug-fundo']]) {
      expect(contraste(tokensMarca.tema.cores[texto][tema], tokensMarca.tema.cores[fundo][tema])).toBeGreaterThanOrEqual(4.5)
    }
  })
})

const HASH_SESSAO = 'a'.repeat(64)
const WORKSPACE: Workspace = { id: 1, nome: 'Workspace Aurora', cor: '#2BB7A8', ordem: 0 }
const LINKS: LinksDrilldownEstatisticas = {
  projeto_id: 31,
  projeto_slug: 'skyle',
  projeto: '/projetos/skyle',
  aba_estatisticas: '/projetos/skyle/estatisticas',
  projetos: [{ id: 31, slug: 'skyle', nome: 'Skyle', projeto: '/projetos/skyle', aba_estatisticas: '/projetos/skyle/estatisticas' }],
  cards: [{ id: 44, numero: 12, titulo: 'Revisar painel', url: '/projetos/skyle/kanban?card_id=44' }],
  sessoes: [{ hash: HASH_SESSAO, agente: 'codex', modelo: 'gpt-6-luna', url: `/sessoes/${HASH_SESSAO}` }],
}
const TOKENS = {
  mensagens: 12,
  entrada: 1_200,
  saida: 800,
  raciocinio: 200,
  cache_lido: 400,
  cache_criado: 100,
  custo: 0.12,
  tokens_sem_preco: 25,
  modelos_sem_preco: ['modelo-exemplo'],
}
const TEMPO = { modelo: 60, ferramenta: 40, usuario: 20, pausa: 10, aprovacao: 2, pergunta: 4, resposta: 14, ativo: 120 }
const EFICIENCIA = {
  n_cards: 5,
  minimo_amostra: 5,
  aviso_amostra: false,
  n_tokens: 5,
  aviso_amostra_tokens: false,
  n_tempo: 5,
  aviso_amostra_tempo: false,
  mediana_entrada: 600,
  mediana_saida: 400,
  mediana_raciocinio: 100,
  mediana_cache_lido: 200,
  mediana_cache_criado: 50,
  mediana_tempo_ativo_segundos: 240,
  n_bugs_corrigidos: 1,
  tokens_por_bug_corrigido: { entrada: 600, saida: 400 },
  taxa_reabertura: 0.1,
  base: 'cards_concluidos_no_periodo_e_uso_no_periodo',
}

function metricas(links = LINKS): IndicadoresPeriodoEstatisticas {
  return {
    tokens: TOKENS,
    tempo: TEMPO,
    tempo_ativo_segundos: 120,
    cards_concluidos: 3,
    bugs_abertos_atual: 2,
    bugs_corrigidos: 1,
    versoes_fechadas: 1,
    commits_ligados: 4,
    links,
  }
}

const PROJETO: EstatisticasGerais['projetos'][number] = {
  id: 31,
  slug: 'skyle',
  nome: 'Skyle',
  workspace_id: 1,
  workspace: 'Workspace Aurora',
  metricas: metricas(),
  eficiencia: EFICIENCIA,
  parado: false,
  ultima_atividade_em: '2026-10-28T12:00:00Z',
  fonte_atividade: 'evento',
  anterior: metricas(),
}

const DADOS: EstatisticasGerais = {
  escopo: 'workspace',
  workspace_id: 1,
  workspace_nome: 'Workspace Aurora',
  periodo: { desde: '2026-10-22T00:00:00Z', ate: '2026-10-29T00:00:00Z', dias: 7 },
  periodo_anterior: { desde: '2026-10-15T00:00:00Z', ate: '2026-10-22T00:00:00Z', dias: 7 },
  cobertura_anterior: { uso_tokens: true, tempo: true, cards: true, commits: true, versoes: true },
  totais: metricas(),
  totais_anterior: metricas(),
  variacoes: {},
  projetos: [PROJETO],
  rankings: {
    por_tokens: { entrada: [{ projeto_id: 31, slug: 'skyle', nome: 'Skyle', posicao: 1, valor: 1_200, unidade: 'tokens' }] },
    por_custo: [{ projeto_id: 31, slug: 'skyle', nome: 'Skyle', posicao: 1, valor: 0.12, unidade: 'USD' }],
    por_tempo_ativo: [{ projeto_id: 31, slug: 'skyle', nome: 'Skyle', posicao: 1, valor: 120, unidade: 'segundos' }],
    por_cards_concluidos: [{ projeto_id: 31, slug: 'skyle', nome: 'Skyle', posicao: 1, valor: 3, unidade: 'cards' }],
    parados: [],
  },
  workspaces: [{ id: 1, nome: 'Workspace Aurora', metricas: metricas(), anterior: metricas() }],
  benchmarks: {
    minimo_amostra: 5,
    agentes: [{ agente: 'codex', tipo_card: null, tokens: TOKENS, tempo: TEMPO, taxa_cache: 0.35, contexto_medio_tokens: 850, chamadas: 7, sessoes: 2, cards_concluidos: 3, medianas: EFICIENCIA, links: LINKS }],
    por_tipo_card: [{ agente: 'codex', tipo_card: 'bug', tokens: TOKENS, tempo: TEMPO, taxa_cache: 0.35, contexto_medio_tokens: 850, chamadas: 2, sessoes: 1, cards_concluidos: 1, medianas: EFICIENCIA, links: LINKS }],
    por_modelo: [{ agente: 'codex', modelo: 'gpt-6-luna', tokens: TOKENS, tempo: TEMPO, sessoes: 2, links: LINKS }],
    por_esforco: [{ agente: 'codex', modelo: 'gpt-6-luna', esforco: 'xhigh', tempo: TEMPO, trechos: 4, sessoes: 1, links: LINKS }],
    semanal: [{ inicio: '2026-10-22T00:00:00Z', fim: '2026-10-29T00:00:00Z', tokens: TOKENS, por_agente: { codex: TOKENS }, tempo: TEMPO, cards_concluidos: 3, links: LINKS }],
  },
  entrega: {
    concluidos_por_semana: [{ inicio: '2026-10-22T00:00:00Z', fim: '2026-10-29T00:00:00Z', cards_concluidos: 3, links: LINKS }],
    lead_time: { n: 5, minimo_amostra: 5, aviso_amostra: false, mediana_segundos: 300, base: 'cards', links: LINKS },
    cycle_time: { n: 5, minimo_amostra: 5, aviso_amostra: false, mediana_segundos: 240, base: 'cards', links: LINKS },
    espera_em_testes: { n: 5, minimo_amostra: 5, aviso_amostra: false, mediana_segundos: 180, base: 'cards', links: LINKS },
  },
  saude: {
    base: 'estado_atual',
    changelog: [{ projeto_id: 31, projeto_slug: 'skyle', projeto: 'Skyle', selo: 'verde', verificado_em: '2026-10-29T00:00:00Z', verificacao_disponivel: true, url: '/projetos/skyle/changelog' }],
    insights_abertos: [{ severidade: 'atencao', quantidade: 1, links: LINKS }],
    backup: { ultimo_em: '2026-10-29T00:00:00Z', ultimo_ok: true, ultimo_nome: 'backup.sqlite', ultimo_sucesso_em: '2026-10-29T00:00:00Z', ultimo_sucesso_nome: 'backup.sqlite' },
    uso_fora_dos_projetos: null,
    motivo_uso_fora_nulo: 'Sem registros',
  },
}

const abrirProps = (escopo: 'workspace' | 'todos' = 'workspace', hash = '#analise/tokens') => {
  window.history.replaceState(null, '', `/estatisticas${hash}`)
  const aoNavegar = vi.fn()
  render(
    <TelaEstatisticasGerais
      escopo={escopo}
      workspaces={[WORKSPACE]}
      workspaceAtual={escopo === 'todos' ? null : WORKSPACE}
      aoTrocarWorkspace={vi.fn()}
      aoMudarEscopo={vi.fn()}
      aoNavegar={aoNavegar}
    />,
  )
  return { aoNavegar }
}

describe('TelaEstatisticasGerais', () => {
  beforeEach(() => {
    localStorage.clear()
    vi.spyOn(api, 'estatisticasGerais').mockResolvedValue(DADOS)
  })

  afterEach(() => vi.restoreAllMocks())

  it('lembra a análise ao reabrir e mantém o resumo vazio sem comparações inventadas', async () => {
    localStorage.setItem('skyle.estatisticas.modo', 'analise')
    const vazio = structuredClone(DADOS)
    vazio.projetos = []
    vazio.benchmarks.agentes = []
    vazio.benchmarks.por_modelo = []
    vazio.totais.cards_concluidos = 0
    vazio.entrega.cycle_time.mediana_segundos = null
    vazio.entrega.espera_em_testes.mediana_segundos = null
    vi.spyOn(api, 'estatisticasGerais').mockResolvedValue(vazio)
    abrirProps('workspace', '')
    expect(await screen.findByRole('heading', { name: 'Composição dos tokens' })).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Resumo visual' }))
    expect(screen.getByText('Sem dados suficientes para comparar as entregas dos agentes.')).toBeInTheDocument()
    expect(screen.getByText('Nenhum projeto neste escopo.')).toBeInTheDocument()
    expect(screen.queryByText(/^Melhor:/)).not.toBeInTheDocument()
  })

  it('no resumo, amostra pequena vira uma frase, linhas sem dado somem e modelos sem preço ganham aviso', async () => {
    const dados = structuredClone(DADOS)
    dados.benchmarks.agentes.push({ ...dados.benchmarks.agentes[0], agente: 'claude', cards_concluidos: 2, medianas: { ...EFICIENCIA, n_cards: 2, aviso_amostra: true } })
    dados.benchmarks.por_modelo = [
      { ...dados.benchmarks.por_modelo[0], modelo: 'modelo-com-dado', medianas: { ...EFICIENCIA, mediana_custo: 0.4 } },
      { ...dados.benchmarks.por_modelo[0], modelo: 'modelo-pequeno', medianas: { ...EFICIENCIA, n_cards: 1, aviso_amostra: true } },
    ]
    dados.projetos.push({ ...PROJETO, id: 32, slug: 'parado', nome: 'Projeto sem dado', metricas: { ...metricas(), tokens: { ...TOKENS, custo: null }, cards_concluidos: 0, tempo_ativo_segundos: 0 } })
    vi.spyOn(api, 'estatisticasGerais').mockResolvedValue(dados)
    abrirProps('workspace', '')

    const duelo = await screen.findByRole('region', { name: 'Claude Code × Codex' })
    expect(within(duelo).getByText('Poucos cards para comparar no período. Claude Code tem 2 cards e Codex tem 3 cards, e o mínimo é 5 por agente.')).toBeInTheDocument()
    expect(within(duelo).queryByText('—')).not.toBeInTheDocument()

    const modelos = screen.getByRole('region', { name: 'Modelos' })
    expect(within(modelos).getByText('modelo-com-dado')).toBeInTheDocument()
    expect(within(modelos).queryByText('modelo-pequeno')).not.toBeInTheDocument()
    expect(within(modelos).getByText('1 modelo com amostra pequena demais para a mediana: modelo-pequeno.')).toBeInTheDocument()
    expect(within(modelos).getByRole('note')).toHaveTextContent('1 modelo sem preço ficou fora do custo (modelo-exemplo). Cadastrar preços')
    expect(within(modelos).getByRole('link', { name: 'Cadastrar preços' })).toHaveAttribute('href', '/configuracoes/precos')

    const esforco = screen.getByRole('region', { name: 'Para onde foi o esforço' })
    expect(within(esforco).getByText('Skyle')).toBeInTheDocument()
    expect(within(esforco).queryByText('Projeto sem dado')).not.toBeInTheDocument()
  })

  it('alterna abas por teclado com hash e mantém o filtro de texto', async () => {
    abrirProps()
    await screen.findByRole('tab', { name: /^Tokens e custo/ })
    const filtro = screen.getByRole('searchbox')
    fireEvent.change(filtro, { target: { value: 'codex' } })
    const tokens = screen.getByRole('tab', { name: /^Tokens e custo/ })
    fireEvent.keyDown(tokens, { key: 'ArrowRight' })
    expect(window.location.hash).toBe('#analise/tempo')
    expect(screen.getByRole('tab', { name: /^Tempo/ })).toHaveFocus()
    expect(screen.getByRole('tabpanel')).toHaveAccessibleName(/^Tempo/)
    expect(filtro).toHaveValue('codex')
    fireEvent.click(screen.getByRole('tab', { name: /^Saúde/ }))
    expect(window.location.hash).toBe('#analise/saude')
    expect(screen.queryByRole('heading', { name: 'Tempo por tipo de card' })).not.toBeInTheDocument()
  })

  it('começa no resumo e compartilha o período ao alternar de modo', async () => {
    abrirProps('workspace', '')
    expect(screen.getByRole('button', { name: 'Resumo visual' })).toHaveAttribute('aria-pressed', 'true')
    await screen.findByRole('heading', { name: 'Em resumo' })
    fireEvent.click(screen.getByRole('button', { name: '14 dias' }))
    fireEvent.click(screen.getByRole('button', { name: 'Análise detalhada' }))
    expect(window.location.hash).toBe('#analise/tokens')
    expect(localStorage.getItem('skyle.estatisticas.modo')).toBe('analise')
    expect(screen.getByRole('button', { name: '14 dias' })).toHaveAttribute('aria-pressed', 'true')
    expect(await screen.findByRole('heading', { name: 'Por projeto' })).toBeInTheDocument()
    expect(api.estatisticasGerais).toHaveBeenLastCalledWith('dias=14&workspace_id=1', expect.any(AbortSignal))
  })

  it('um hash explícito prevalece sobre o modo lembrado e responde ao voltar', async () => {
    localStorage.setItem('skyle.estatisticas.modo', 'analise')
    abrirProps('workspace', '#resumo')
    await screen.findByRole('heading', { name: 'Em resumo' })
    expect(screen.queryByRole('heading', { name: 'Projetos e eficiência' })).not.toBeInTheDocument()
    window.history.replaceState(null, '', '#analise/tempo')
    fireEvent(window, new PopStateEvent('popstate'))
    expect(await screen.findByRole('heading', { name: 'Tempo por tipo de card' })).toBeInTheDocument()
  })

  it('carrega o workspace, abre links de detalhe e restaura o foco ao fechar', async () => {
    const { aoNavegar } = abrirProps()
    expect(await screen.findByRole('heading', { name: 'Composição dos tokens' })).toBeInTheDocument()
    expect(api.estatisticasGerais).toHaveBeenCalledWith('dias=7&workspace_id=1', expect.any(AbortSignal))

    const totais = screen.getByRole('region', { name: 'Composição dos tokens' })
    const entrada = within(totais).getByRole('button', { name: /Entrada nova/ })
    entrada.focus()
    fireEvent.click(entrada)
    expect(await screen.findByRole('heading', { name: 'Entrada nova' })).toHaveFocus()
    const card = screen.getByRole('link', { name: /#12 · Revisar painel/ })
    fireEvent.click(card)
    expect(aoNavegar).toHaveBeenCalledWith('/projetos/skyle/kanban?card_id=44', 1)

    fireEvent.click(screen.getByRole('button', { name: 'Fechar' }))
    await waitFor(() => expect(entrada).toHaveFocus())
  })

  it('mostra a comparação de workspaces só no escopo global e filtra com acentos normalizados', async () => {
    abrirProps('todos')
    fireEvent.click(await screen.findByText('Rankings, workspaces e benchmarks completos'))
    expect(await screen.findByRole('heading', { name: 'Workspaces lado a lado' })).toBeInTheDocument()
    expect(api.estatisticasGerais).toHaveBeenCalledWith('dias=7', expect.any(AbortSignal))

    const grupo = screen.getByRole('group', { name: 'Ordenar projetos por' })
    fireEvent.click(within(grupo).getByRole('button', { name: 'Custo equivalente' }))
    const filtro = screen.getByRole('searchbox', { name: 'Filtrar projetos, workspaces e modelos' })
    fireEvent.change(filtro, { target: { value: 'skyle' } })
    expect(screen.getAllByRole('link', { name: 'Skyle' }).length).toBeGreaterThan(0)
    fireEvent.change(filtro, { target: { value: 'nao existe' } })
    expect(screen.getAllByText('Nenhum projeto corresponde ao filtro.').length).toBeGreaterThan(0)
  })

  it('oferece CSV por seção e um único ZIP com todas as seções', async () => {
    abrirProps('todos')
    fireEvent.click(await screen.findByText('Outras exportações (CSV e ZIP)'))
    expect(await screen.findByRole('heading', { name: 'Exportar' })).toBeInTheDocument()
    expect(screen.getAllByRole('button', { name: 'CSV' })).toHaveLength(6)
    expect(screen.getAllByRole('button', { name: 'Baixar ZIP' })).toHaveLength(1)
  })

  it('usa singular para amostra única e traduz as severidades para a interface', async () => {
    const umaAmostra: EstatisticasGerais = {
      ...DADOS,
      projetos: [{ ...PROJETO, eficiencia: { ...EFICIENCIA, n_tokens: 1, aviso_amostra_tokens: true } }],
      entrega: {
        ...DADOS.entrega,
        lead_time: { ...DADOS.entrega.lead_time, n: 1, aviso_amostra: true },
      },
    }
    vi.spyOn(api, 'estatisticasGerais').mockResolvedValue(umaAmostra)
    abrirProps()
    fireEvent.click(await screen.findByText('Rankings, workspaces e benchmarks completos'))

    expect(await screen.findAllByText('Amostra pequena: 1 registro; mínimo de 5.')).toHaveLength(2)
    fireEvent.click(screen.getByRole('tab', { name: /^Entrega/ }))
    expect(screen.getByText('1 registro observado')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('tab', { name: /^Saúde/ }))
    expect(screen.getByRole('button', { name: /Atenção/ })).toBeInTheDocument()
    expect(screen.queryByText('atencao')).not.toBeInTheDocument()
  })

  it('mantém medianas compactas até expandir detalhes nativos e clicáveis', async () => {
    abrirProps('todos')
    fireEvent.click(await screen.findByText('Rankings, workspaces e benchmarks completos'))
    expect(await screen.findByRole('heading', { name: 'Benchmarks' })).toBeInTheDocument()
    const tabelaAgentes = screen.getByRole('region', { name: 'Comparação entre Claude e Codex' })
    const tabelaCards = screen.getByRole('region', { name: 'Benchmarks por tipo de card' })
    const resumo = within(tabelaAgentes).getByText('Ver medianas e eficiência')
    const detalhes = resumo.closest('details') as HTMLDetailsElement
    const eficienciaCompleta = detalhes.querySelector('.estatisticas-gerais__eficiencia') as HTMLElement

    expect(resumo.tagName).toBe('SUMMARY')
    expect(detalhes).not.toHaveAttribute('open')
    expect(resumo.closest('.estatisticas-gerais__medianas-compactas')?.querySelectorAll('.estatisticas-gerais__medianas-resumo button')).toHaveLength(4)
    expect(within(tabelaCards).getByText('Ver medianas e eficiência').tagName).toBe('SUMMARY')

    resumo.focus()
    expect(resumo).toHaveFocus()
    fireEvent.click(resumo)

    expect(detalhes).toHaveAttribute('open')
    expect(within(eficienciaCompleta).getByRole('button', { name: /mediana de entrada/ })).toBeInTheDocument()
    expect(within(eficienciaCompleta).getAllByRole('button', { name: /tokens por bug corrigido/ })).toHaveLength(2)
    expect(within(eficienciaCompleta).getByRole('button', { name: /taxa de reabertura/ })).toBeInTheDocument()
  })
})
