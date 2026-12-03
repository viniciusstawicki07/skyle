// SPDX-License-Identifier: AGPL-3.0-or-later
import { api } from './cliente.ts'
import { encerrarModoDemo, iniciarModoDemo } from './demo.ts'

describe('uso fictício da demonstração', () => {
  afterEach(() => encerrarModoDemo())

  it('a aba Estatísticas tem tokens, tempo, benchmark e insights, sempre com os mesmos números', async () => {
    vi.stubGlobal('fetch', vi.fn())
    iniciarModoDemo()
    const primeira = await api.estatisticas('horizonte-studio', 'dias=7')
    const segunda = await api.estatisticas('horizonte-studio', 'dias=7')
    expect(primeira.resumo.mensagens).toBeGreaterThan(0)
    expect(primeira.serie).toHaveLength(7)
    expect(primeira.serie.map((ponto) => ponto.saida)).toEqual(segunda.serie.map((ponto) => ponto.saida))
    expect(primeira.resumo).toEqual(segunda.resumo)
    expect(primeira.benchmark.lados.map((lado) => lado.agente)).toEqual(['claude', 'codex'])
    expect(primeira.tempo?.partes.ativo).toBeGreaterThan(0)
    expect(primeira.cards_caros[0]?.titulo).toBe('Convidar uma pessoa para a equipe')

    const mes = await api.estatisticas('horizonte-studio', 'dias=30')
    expect(mes.granularidade).toBe('semana')
    expect(mes.resumo.saida).toBeGreaterThan(primeira.resumo.saida)

    const ideia = await api.estatisticas('jardim-de-ideias', 'dias=7')
    expect(ideia.resumo.mensagens).toBe(0)
    expect(ideia.benchmark.lados).toEqual([])

    const insights = await api.insights({ projeto: 'horizonte-studio' })
    expect(insights.map((insight) => insight.tipo)).toEqual(['card_caro', 'uso_sem_card'])
    expect(await api.insights({ projeto: 'rota-clara' })).toEqual([])
    expect(fetch).not.toHaveBeenCalled()
  })
})
