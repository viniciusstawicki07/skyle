// SPDX-License-Identifier: AGPL-3.0-or-later
import { api } from '../api/cliente.ts'
import { encerrarModoDemo, iniciarModoDemo } from '../api/demo.ts'
import { calcularVariacao, frasesResumo, recomendacaoTempo } from './estatisticasResumo.ts'

describe('regras do resumo', () => {
  afterEach(() => encerrarModoDemo())
  it.each([
    [12, 10, true, true, 'bom', '↑ 20%'],
    [8, 10, true, false, 'bom', '↓ 20%'],
    [12, 10, true, false, 'ruim', '↑ 20%'],
    [10, 10, true, true, 'neutro', '= 0%'],
    [12, 0, true, true, 'neutro', 'sem base'],
    [12, 10, false, true, 'neutro', 'sem base'],
    [null, 10, true, false, 'neutro', 'sem base'],
  ] as const)('calcula variação e sentido: %s / %s', (atual, anterior, coberto, bom, tom, texto) => {
    expect(calcularVariacao(atual, anterior, coberto, bom)).toMatchObject({ texto, tom })
  })
  it('só recomenda esforço menor quando o modelo ultrapassa 55%', async () => {
    iniciarModoDemo(new Date('2026-10-29T12:00:00Z'))
    const dados = await api.estatisticasGerais('dias=7')
    const tempo = { ...dados.totais.tempo, ativo: 100, modelo: 55, ferramenta: 30, usuario: 15 }
    expect(recomendacaoTempo('Codex', tempo)).toBeNull()
    expect(recomendacaoTempo('Codex', { ...tempo, modelo: 56 })).toContain('esforço menor')
  })
  it('não inventa comparação, etapa ou recomendação sem amostra', async () => {
    iniciarModoDemo(new Date('2026-10-29T12:00:00Z'))
    const dados = await api.estatisticasGerais('dias=7')
    dados.benchmarks.agentes = []
    dados.entrega.cycle_time.mediana_segundos = null
    dados.entrega.espera_em_testes.mediana_segundos = null
    const frases = frasesResumo(dados)
    expect(frases).toHaveLength(3)
    expect(frases.every((f) => /[Ss]em/.test(f.texto))).toBe(true)
  })
  it('compara medianas observadas e destaca a espera pelo teste', async () => {
    iniciarModoDemo(new Date('2026-10-29T12:00:00Z'))
    const dados = await api.estatisticasGerais('dias=7')
    dados.benchmarks.agentes.forEach((a, i) => {
      a.cards_concluidos = i === 0 ? 10 : 5
      a.medianas.aviso_amostra_tempo = false
      a.medianas.mediana_tempo_ativo_segundos = i === 0 ? 50 : 100
    })
    dados.entrega.cycle_time.mediana_segundos = 20
    dados.entrega.espera_em_testes.mediana_segundos = 200
    dados.visual!.fila_mediana_segundos = 30
    expect(frasesResumo(dados)[0].texto).toContain('50% menor')
    expect(frasesResumo(dados)[2].texto).toContain('A espera pelo seu teste')
  })
})
