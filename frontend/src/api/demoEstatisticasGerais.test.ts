// SPDX-License-Identifier: AGPL-3.0-or-later
import { api } from './cliente.ts'
import { atenderDemo, encerrarModoDemo, iniciarModoDemo } from './demo.ts'
import { criarSessoesDemo, estatisticasGeraisDemo } from './demoEstatisticasGerais.ts'
import type { Card } from './tipos.ts'

function lerLinhaCsv(linha: string): string[] {
  return [...linha.matchAll(/"((?:[^"]|"")*)"/g)].map(([, valor]) => valor.replace(/""/g, '"'))
}

describe('estatísticas gerais da demonstração', () => {
  afterEach(() => {
    encerrarModoDemo()
    vi.useRealTimers()
    vi.unstubAllGlobals()
  })

  it('gera valores repetíveis e agrega os workspaces a partir dos mesmos projetos', async () => {
    const ancora = new Date('2026-10-29T12:00:00.000Z')
    vi.useFakeTimers()
    vi.setSystemTime(ancora)
    const fetchReal = vi.fn()
    vi.stubGlobal('fetch', fetchReal)
    iniciarModoDemo(ancora)

    const primeira = await api.estatisticasGerais('dias=7')
    const segunda = await api.estatisticasGerais('dias=7')
    expect(primeira).toEqual(segunda)
    expect(primeira.visual?.semanas).toHaveLength(8)
    expect(primeira.visual!.diario.reduce((s, d) => s + d.tokens.entrada, 0)).toBe(primeira.totais.tokens.entrada)
    expect(primeira.visual!.diario.reduce((s, d) => s + d.cards_concluidos, 0)).toBe(primeira.totais.cards_concluidos)
    expect(primeira.escopo).toBe('skyle')
    expect(primeira.workspaces).toHaveLength(2)
    expect(primeira.projetos.map((item) => item.slug)).toEqual([
      'horizonte-studio',
      'rota-clara',
      'jardim-de-ideias',
    ])
    expect(primeira.totais.tokens.entrada).toBe(
      primeira.workspaces.reduce((soma, item) => soma + item.metricas.tokens.entrada, 0) +
        (primeira.saude.uso_fora_dos_projetos?.entrada ?? 0),
    )
    expect(primeira.totais.cards_concluidos).toBe(
      primeira.workspaces.reduce((soma, item) => soma + item.metricas.cards_concluidos, 0),
    )

    const [workspace] = await api.workspaces()
    const apenasWorkspace = await api.estatisticasGerais('workspace_id=' + workspace.id + '&dias=7')
    expect(apenasWorkspace.escopo).toBe('workspace')
    expect(apenasWorkspace.projetos.every((item) => item.workspace_id === workspace.id)).toBe(true)
    expect(apenasWorkspace.projetos.map((item) => item.slug)).toEqual([
      'horizonte-studio',
      'jardim-de-ideias',
    ])

    const outroWorkspace = await api.estatisticasGerais('workspace_id=7002&dias=7')
    expect(outroWorkspace.projetos.map((item) => item.slug)).toEqual(['rota-clara'])
    expect(outroWorkspace.totais.tokens.mensagens).toBeGreaterThan(0)
    expect(outroWorkspace.saude.uso_fora_dos_projetos).toBeNull()
    expect(outroWorkspace.saude.motivo_uso_fora_nulo).toBe('uso_sem_projeto_nao_pode_ser_atribuido_a_workspace')
    expect(primeira.saude.uso_fora_dos_projetos?.mensagens).toBeGreaterThan(0)
    expect(primeira.benchmarks.agentes.some((item) => item.sessoes > 0)).toBe(true)
    expect(primeira.benchmarks.agentes[0].links.sessoes.length).toBeGreaterThan(12)
    const projetosDemo = (await Promise.all((await api.workspaces()).map((item) => api.projetos(item.id)))).flat()
    const cardsDemo = (await Promise.all(projetosDemo.map((item) => api.cards(item.slug)))).flat()
    const sessoesDemo = criarSessoesDemo(projetosDemo, cardsDemo, ancora).filter((sessao) => {
      const inicio = new Date(sessao.inicio_em).getTime()
      return inicio >= new Date(primeira.periodo.desde).getTime() && inicio < new Date(primeira.periodo.ate).getTime()
    })
    for (const agente of primeira.benchmarks.agentes) {
      const sessoes = sessoesDemo.filter((sessao) => sessao.agente === agente.agente)
      const chamadas = sessoes.flatMap((sessao) => sessao.linha)
      const entrada = chamadas.reduce((soma, chamada) => soma + chamada.entrada, 0)
      const cacheLido = chamadas.reduce((soma, chamada) => soma + chamada.cache_lido, 0)
      const cacheCriado = chamadas.reduce((soma, chamada) => soma + chamada.cache_criado, 0)
      const chamadasComTokens = chamadas.filter((chamada) => chamada.contexto + chamada.saida > 0).length
      const baseCache = entrada + cacheLido + cacheCriado
      if (baseCache > 0) expect(agente.taxa_cache).toBeCloseTo(cacheLido / baseCache, 6)
      else expect(agente.taxa_cache).toBeNull()
      if (chamadasComTokens > 0) {
        expect(agente.contexto_medio_tokens).toBeCloseTo(
          (entrada + cacheLido + cacheCriado) / chamadasComTokens,
          1,
        )
      } else expect(agente.contexto_medio_tokens).toBeNull()
    }
    const coorteMediana = primeira.projetos.find((item) => item.slug === 'rota-clara')!.eficiencia
    expect(coorteMediana.n_tokens).toBeGreaterThanOrEqual(5)
    expect(coorteMediana.mediana_entrada).not.toBeNull()
    expect(coorteMediana.n_tempo).toBeGreaterThanOrEqual(5)
    expect(coorteMediana.mediana_tempo_ativo_segundos).not.toBeNull()
    expect(primeira.projetos.find((item) => item.slug === 'horizonte-studio')!.eficiencia.aviso_amostra_tokens).toBe(true)
    expect(primeira.entrega.cycle_time.n).toBeGreaterThanOrEqual(5)
    expect(primeira.entrega.cycle_time.aviso_amostra).toBe(false)
    expect(primeira.entrega.espera_em_testes.n).toBeGreaterThanOrEqual(5)
    expect(primeira.entrega.espera_em_testes.aviso_amostra).toBe(false)

    const quinzena = await api.estatisticasGerais('dias=14')
    const mes = await api.estatisticasGerais('dias=30')
    expect(quinzena.periodo.dias).toBe(14)
    expect(mes.periodo.dias).toBe(30)
    expect(quinzena.totais.tokens.saida).toBeGreaterThan(primeira.totais.tokens.saida)
    expect(mes.totais.tokens.saida).toBeGreaterThan(quinzena.totais.tokens.saida)
    expect(fetchReal).not.toHaveBeenCalled()
  })

  it('recorta o tempo em testes no período para cards concluídos e atuais', async () => {
    const ancora = new Date('2026-10-29T12:00:00.000Z')
    vi.useFakeTimers()
    vi.setSystemTime(ancora)
    iniciarModoDemo(ancora)

    const workspace = (await api.workspaces()).find((item) => item.id === 7002)!
    const projeto = (await api.projetos(workspace.id)).find((item) => item.slug === 'rota-clara')!
    const template = (await api.cards(projeto.slug))[0]
    const amostras: Array<Pick<Card, 'coluna' | 'em_testes_em' | 'concluido_em'>> = [
      { coluna: 'done', em_testes_em: '2026-10-02T12:00:00.000Z', concluido_em: '2026-10-04T12:00:00.000Z' },
      { coluna: 'done', em_testes_em: '2026-09-30T12:00:00.000Z', concluido_em: '2026-10-03T00:00:00.000Z' },
      { coluna: 'testing', em_testes_em: '2026-09-30T12:00:00.000Z', concluido_em: null },
      { coluna: 'testing', em_testes_em: '2026-10-05T00:00:00.000Z', concluido_em: null },
      { coluna: 'done', em_testes_em: '2026-10-07T00:00:00.000Z', concluido_em: '2026-10-09T00:00:00.000Z' },
      { coluna: 'done', em_testes_em: '2026-10-02T00:00:00.000Z', concluido_em: '2026-09-30T00:00:00.000Z' },
    ]
    const cards: Card[] = amostras.map((amostra, indice) => ({
      ...template!,
      id: 8100 + indice,
      numero: 40 + indice,
      criado_em: '2026-09-25T00:00:00.000Z',
      iniciado_em: '2026-09-26T00:00:00.000Z',
      ...amostra,
    }))
    const dados = estatisticasGeraisDemo({
      workspaces: [workspace],
      projetos: [projeto],
      cards,
      bugs: [],
      sessoes: [],
      insights: [],
      consulta: new URLSearchParams('desde=2026-10-01T00%3A00%3A00.000Z&ate=2026-10-08T00%3A00%3A00.000Z'),
      ancora,
    })

    expect(dados.entrega.espera_em_testes.n).toBe(5)
    expect(dados.entrega.espera_em_testes.mediana_segundos).toBe(2 * 24 * 60 * 60)
    expect(dados.entrega.espera_em_testes.base).toBe('trechos_em_testes_atual_recortados_ao_periodo')
    expect(dados.entrega.espera_em_testes.links.cards).toHaveLength(5)
  })

  it('respeita datas personalizadas e aponta somente para detalhes disponíveis', async () => {
    const ancora = new Date('2026-10-29T12:00:00.000Z')
    vi.useFakeTimers()
    vi.setSystemTime(ancora)
    iniciarModoDemo(ancora)

    const dados = await api.estatisticasGerais(
      'desde=2026-10-15T03%3A00%3A00.000Z&ate=2026-10-29T03%3A00%3A00.000Z',
    )
    expect(dados.periodo.dias).toBe(14)
    expect(dados.totais.links.projetos.length).toBeGreaterThan(0)
    for (const link of dados.totais.links.projetos) {
      expect(link.aba_estatisticas).toMatch(/^\/projetos\/[^/]+\/estatisticas$/)
    }
    for (const link of dados.totais.links.cards) {
      await expect(api.cards(link.url.split('/')[2])).resolves.toEqual(expect.any(Array))
    }
    const sessaoLink = dados.totais.links.sessoes[0]
    expect(sessaoLink.hash).toMatch(/^[a-f0-9]{64}$/)
    await expect(api.sessao(sessaoLink.hash)).resolves.toMatchObject({
      sessao_hash: sessaoLink.hash,
      linha: expect.any(Array),
      tempo: expect.any(Object),
    })
  })

  it('exporta CSV e ZIP fictícios sem buscar dados externos', async () => {
    vi.useFakeTimers()
    vi.setSystemTime(new Date('2026-10-29T12:00:00.000Z'))
    const fetchReal = vi.fn()
    vi.stubGlobal('fetch', fetchReal)
    iniciarModoDemo(new Date('2026-10-29T12:00:00.000Z'))

    const consulta = 'workspace_id=7002&dias=7'
    const dados = await api.estatisticasGerais(consulta)
    const csvResposta = await api.exportarEstatisticasGerais(consulta, 'csv', 'totais')
    expect(csvResposta.headers.get('content-type')).toContain('text/csv')
    const csvTotais = await csvResposta.text()
    const linhasTotais = csvTotais.replace(/^\uFEFF/, '').trim().split(/\r?\n/).map(lerLinhaCsv)
    const colunasTotais = linhasTotais[0]
    expect(colunasTotais).toEqual(expect.arrayContaining([
      'categoria',
      'tokens_entrada',
      'tokens_saida',
      'tokens_raciocinio',
      'tokens_cache_lido',
      'tokens_cache_criado',
    ]))
    expect(csvTotais).not.toContain('anterior_tokens_entrada')
    expect(csvTotais).not.toContain('aba_estatisticas')
    expect(csvTotais).not.toContain('entrada=')
    expect(csvTotais).not.toContain('http')
    const indices = Object.fromEntries(colunasTotais.map((coluna, indice) => [coluna, indice]))
    const linhaAnterior = linhasTotais.find((linha) => linha[indices.categoria] === 'anterior')!
    const linhaAtual = linhasTotais.find((linha) => linha[indices.categoria] === 'atual')!
    expect(linhaAtual[indices.desde]).toBe(dados.periodo.desde)
    expect(linhaAtual[indices.ate]).toBe(dados.periodo.ate)
    expect(linhaAnterior[indices.desde]).toBe(dados.periodo_anterior.desde)
    expect(linhaAnterior[indices.ate]).toBe(dados.periodo_anterior.ate)
    for (const campo of ['tokens_entrada', 'tokens_saida', 'tokens_raciocinio', 'tokens_cache_lido', 'tokens_cache_criado']) {
      expect(linhaAtual[indices[campo]]).toMatch(/^\d+(?:\.\d+)?$/)
      expect(linhaAnterior[indices[campo]]).toMatch(/^\d+(?:\.\d+)?$/)
    }
    const csvProjetosResposta = await api.exportarEstatisticasGerais(consulta, 'csv', 'projetos')
    expect(await csvProjetosResposta.text()).toContain('anterior_tokens_entrada')

    const zipResposta = await api.exportarEstatisticasGerais('workspace_id=7002&dias=7', 'zip')
    expect(zipResposta.headers.get('content-type')).toBe('application/zip')
    const zip = new Uint8Array(await zipResposta.arrayBuffer())
    expect([...zip.slice(0, 4)]).toEqual([0x50, 0x4b, 0x03, 0x04])
    const nomes = new TextDecoder().decode(zip)
    for (const nome of ['totais.csv', 'projetos.csv', 'workspaces.csv', 'benchmarks.csv', 'entrega.csv', 'saude.csv']) {
      expect(nomes).toContain(nome)
    }
    await expect(atenderDemo('GET', '/api/estatisticas-gerais/exportar?formato=zip&secao=totais')).resolves.toMatchObject({ status: 422 })
    expect(fetchReal).not.toHaveBeenCalled()
  })
})
