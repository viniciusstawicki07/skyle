// SPDX-License-Identifier: AGPL-3.0-or-later
import { caminhoDe, lerRota } from '../rotas.ts'
import { propsDaIlha, porcentagem } from './ilha.ts'
import {
  alturaDoMapa,
  esquerdaDaIlha,
  MARGEM_SUPERIOR,
  posicaoDaIlha,
  ritmoDaIlha,
} from './mapa.ts'
import { tempoRelativo } from './tempo.ts'

const AGORA = new Date('2026-10-09T12:00:00Z')
const antes = (ms: number) => new Date(AGORA.getTime() - ms).toISOString()
const MIN = 60_000
const DIA = 24 * 60 * MIN

describe('tempoRelativo', () => {
  it.each([
    [30_000, 'agora'],
    [40 * MIN, 'há 40 min'],
    [3 * 60 * MIN, 'há 3 h'],
    [DIA, 'ontem'],
    [5 * DIA, 'há 5 dias'],
    [40 * DIA, 'há 1 mês'],
    [90 * DIA, 'há 3 meses'],
    [800 * DIA, 'há 2 anos'],
  ])('%i ms atrás → %s', (ms, esperado) => {
    expect(tempoRelativo(antes(ms), AGORA)).toBe(esperado)
  })
})

describe('propsDaIlha', () => {
  it.each([
    ['ativo', 'hot'],
    ['pouco_movimento', 'warm'],
    ['parado', 'cold'],
  ] as const)('atividade %s vira calor %s', (atividade, calor) => {
    const ilha = { atividade, estagio: 3, progresso: 0.8, farol_bug: true, aguardando_voce: false, marco_atual_id: 1 } as const

    expect(propsDaIlha(ilha, 'mobile')).toEqual({ stage: 3, heat: calor, bug: true, kind: 'mobile', variante: 0, agente: null })
    expect(propsDaIlha(ilha, 'jogo', { variante: 2, agente: 'codex' })).toMatchObject({ kind: 'jogo', variante: 2, agente: 'codex' })
  })

  it('arredonda a porcentagem e trata marco ausente', () => {
    expect(porcentagem(0.666)).toBe(67)
    expect(porcentagem(null)).toBe(0)
  })
})

describe('mapa', () => {
  it('usa as vagas do mockup e repete o padrão abaixo', () => {
    expect(posicaoDaIlha(0, 4)).toEqual({ esquerda: 2, topo: 48 })
    expect(posicaoDaIlha(1, 2)).toEqual({ esquerda: 53, topo: 28 })
    expect(posicaoDaIlha(3, 4)).toEqual({ esquerda: 65, topo: 338 })
    expect(posicaoDaIlha(4, 5)).toEqual({ esquerda: 2, topo: 668 })
    expect(posicaoDaIlha(0, 1)).toEqual({ esquerda: 36, topo: 120 })
    expect(alturaDoMapa(4)).toBe(758)
    expect(alturaDoMapa(5)).toBe(1378)
  })

  it('deixa folga para a flutuação e o hover acima da primeira fileira', () => {
    for (const total of [1, 2, 5, 10]) {
      for (let indice = 0; indice < total; indice += 1) {
        expect(posicaoDaIlha(indice, total).topo).toBeGreaterThanOrEqual(MARGEM_SUPERIOR)
      }
    }
    expect(MARGEM_SUPERIOR).toBeGreaterThanOrEqual(9 + 4)
  })

  it('limita a posição horizontal para a ilha caber na largura do mapa', () => {
    expect(esquerdaDaIlha(65)).toBe('clamp(12px, 65%, calc(100% - 232px))')
  })

  it('em mapa estreito, empilha as ilhas numa coluna centralizada', () => {
    expect(posicaoDaIlha(0, 2, true)).toEqual({ esquerda: 50, topo: MARGEM_SUPERIOR })
    expect(posicaoDaIlha(1, 2, true)).toEqual({ esquerda: 50, topo: MARGEM_SUPERIOR + 330 })
    expect(esquerdaDaIlha(50, true)).toBe('calc(50% - 110px)')
    expect(alturaDoMapa(2, true)).toBe(MARGEM_SUPERIOR + 660 + 110)
  })

  it('cada ilha flutua entre 6 e 9 s, defasada', () => {
    const ritmos = [0, 1, 2, 3, 4].map(ritmoDaIlha)

    for (const { duracao } of ritmos) {
      expect(duracao).toBeGreaterThanOrEqual(6)
      expect(duracao).toBeLessThan(9)
    }
    expect(new Set(ritmos.map((r) => r.atraso)).size).toBe(5)
  })
})

describe('rotas', () => {
  it.each([
    ['/', { tela: 'inicio' }],
    ['/projetos/skyle', { tela: 'projeto', slug: 'skyle', aba: 'visao-geral' }],
    ['/projetos/skyle/bugs', { tela: 'projeto', slug: 'skyle', aba: 'bugs' }],
    ['/projetos/skyle/inexistente', { tela: 'projeto', slug: 'skyle', aba: 'visao-geral' }],
    ['/qualquer', { tela: 'inicio' }],
  ] as const)('%s', (caminho, rota) => {
    expect(lerRota(caminho)).toEqual(rota)
  })

  it('monta o caminho de volta', () => {
    expect(caminhoDe({ tela: 'projeto', slug: 'skyle', aba: 'visao-geral' })).toBe('/projetos/skyle')
    expect(caminhoDe({ tela: 'projeto', slug: 'skyle', aba: 'kanban' })).toBe('/projetos/skyle/kanban')
    expect(caminhoDe({ tela: 'inicio' })).toBe('/')
  })
})
