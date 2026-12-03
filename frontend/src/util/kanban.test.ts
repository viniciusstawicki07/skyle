// SPDX-License-Identifier: AGPL-3.0-or-later
import { umCard, umMarco } from '../test/apiFalsa.ts'
import {
  aplicarMovimento,
  destinoDoArraste,
  filtrarQuadro,
  FILTROS_PADRAO,
  limitarConcluidos,
  montarQuadro,
  passaNoFiltro,
  passouDoLimite,
  posicaoReal,
} from './kanban.ts'
import { reordenarMarcos } from './marcos.ts'

const AGORA = new Date('2026-10-09T12:00:00Z')
const DIA = 24 * 60 * 60_000
const ids = (cards: { id: number }[]) => cards.map((card) => card.id)

function quadroDeExemplo() {
  return montarQuadro([
    umCard({ id: 1, coluna: 'todo', posicao: 1 }),
    umCard({ id: 2, coluna: 'todo', posicao: 0 }),
    umCard({ id: 3, coluna: 'todo', posicao: 2, tipo: 'bug' }),
    umCard({ id: 4, coluna: 'doing', posicao: 0, autor: 'claude' }),
    umCard({ id: 5, coluna: 'done', posicao: 0 }),
  ])
}

describe('montarQuadro', () => {
  it('agrupa por coluna e ordena pela posição', () => {
    const quadro = quadroDeExemplo()

    expect(ids(quadro.todo)).toEqual([2, 1, 3])
    expect(ids(quadro.doing)).toEqual([4])
    expect(quadro.testing).toEqual([])
  })
})

describe('filtros', () => {
  it.each([
    [{ marco: 7 }, umCard({ marco_id: 7 }), true],
    [{ marco: 7 }, umCard({ marco_id: 8 }), false],
    [{ marco: 'sem' }, umCard({ marco_id: null }), true],
    [{ marco: 'sem' }, umCard({ marco_id: 7 }), false],
    [{ tipo: 'bug' }, umCard({ tipo: 'bug' }), true],
    [{ tipo: 'bug' }, umCard({ tipo: 'feature' }), false],
    [{ autor: 'codex' }, umCard({ autor: 'codex' }), true],
    [{ autor: 'codex' }, umCard({ autor: 'voce' }), false],
  ] as const)('%o com %o → %s', (filtro, card, passa) => {
    expect(passaNoFiltro(card, { ...FILTROS_PADRAO, ...filtro }, AGORA)).toBe(passa)
  })

  it('oculta concluídos há mais de 7 dias, se pedido', () => {
    const antigo = umCard({ coluna: 'done', concluido_em: new Date(AGORA.getTime() - 8 * DIA).toISOString() })
    const recente = umCard({ coluna: 'done', concluido_em: new Date(AGORA.getTime() - 6 * DIA).toISOString() })

    expect(passaNoFiltro(antigo, FILTROS_PADRAO, AGORA)).toBe(false)
    expect(passaNoFiltro(recente, FILTROS_PADRAO, AGORA)).toBe(true)
    expect(passaNoFiltro(antigo, { ...FILTROS_PADRAO, ocultarConcluidosAntigos: false }, AGORA)).toBe(true)
  })
})

describe('arrastar e soltar', () => {
  it('soltar sobre a coluna leva o card para o fim dela', () => {
    const quadro = quadroDeExemplo()

    expect(destinoDoArraste(quadro, 2, 'coluna-doing')).toEqual({ coluna: 'doing', indice: 1 })
    expect(destinoDoArraste(quadro, 2, 'coluna-todo')).toEqual({ coluna: 'todo', indice: 2 })
  })

  it('soltar sobre um card ocupa o lugar dele', () => {
    const quadro = quadroDeExemplo()

    expect(destinoDoArraste(quadro, 2, 3)).toEqual({ coluna: 'todo', indice: 2 })
    expect(destinoDoArraste(quadro, 2, 4)).toEqual({ coluna: 'doing', indice: 0 })
    expect(destinoDoArraste(quadro, 2, 999)).toBeNull()
  })

  it('em outra coluna, solto abaixo do meio do card entra depois dele', () => {
    const quadro = quadroDeExemplo()

    expect(destinoDoArraste(quadro, 2, 4, true)).toEqual({ coluna: 'doing', indice: 1 })
    // Na mesma coluna vale a ordem do sortable, sem o ajuste.
    expect(destinoDoArraste(quadro, 2, 3, true)).toEqual({ coluna: 'todo', indice: 2 })
  })

  it('converte a posição visível na posição real, com filtros escondendo cards', () => {
    const completo = quadroDeExemplo()
    const visivel = filtrarQuadro(completo, { ...FILTROS_PADRAO, tipo: 'bug' }, AGORA)

    expect(ids(visivel.todo)).toEqual([3])
    // Card 4 solto antes do bug 3, que na coluna completa está na posição 2.
    expect(posicaoReal(completo, visivel, 4, 'todo', 0)).toBe(2)
    // Depois do último visível.
    expect(posicaoReal(completo, visivel, 4, 'todo', 1)).toBe(3)
    // Coluna vazia na visão: vai para o fim da coluna completa.
    expect(posicaoReal(completo, visivel, 2, 'doing', 0)).toBe(1)
  })

  it('aplica o movimento e renumera as duas colunas', () => {
    const quadro = aplicarMovimento(quadroDeExemplo(), 2, 'doing', 0)

    expect(ids(quadro.todo)).toEqual([1, 3])
    expect(ids(quadro.doing)).toEqual([2, 4])
    expect(quadro.doing.map((card) => [card.coluna, card.posicao])).toEqual([
      ['doing', 0],
      ['doing', 1],
    ])
    expect(quadro.todo.map((card) => card.posicao)).toEqual([0, 1])
  })

  it('reordena dentro da mesma coluna', () => {
    expect(ids(aplicarMovimento(quadroDeExemplo(), 3, 'todo', 0).todo)).toEqual([3, 2, 1])
  })

  it('detecta o limite estourado em "Em andamento"', () => {
    const quadro = montarQuadro([1, 2, 3, 4].map((id) => umCard({ id, coluna: 'doing', posicao: id })))

    expect(passouDoLimite(quadro, 3)).toBe(true)
    expect(passouDoLimite(quadro, 4)).toBe(false)
  })
})

describe('limitarConcluidos', () => {
  const concluidos = Array.from({ length: 8 }, (_, indice) =>
    umCard({
      id: 10 + indice,
      coluna: 'done',
      posicao: indice,
      concluido_em: new Date(AGORA.getTime() - (8 - indice) * DIA).toISOString(),
    }),
  )

  it('mostra os mais recentes primeiro, até o limite, e conta os ocultos', () => {
    const { quadro, total, ocultos } = limitarConcluidos(montarQuadro(concluidos), 5, false)
    expect(ids(quadro.done)).toEqual([17, 16, 15, 14, 13])
    expect(total).toBe(8)
    expect(ocultos).toBe(3)
  })

  it('expandido mostra todos, ainda do mais recente ao mais antigo', () => {
    const { quadro, ocultos } = limitarConcluidos(montarQuadro(concluidos), 5, true)
    expect(ids(quadro.done)).toEqual([17, 16, 15, 14, 13, 12, 11, 10])
    expect(ocultos).toBe(0)
  })

  it('vale depois dos filtros e não mexe nas outras colunas', () => {
    const quadro = montarQuadro([...concluidos, umCard({ id: 1, coluna: 'todo' })])
    const filtrado = filtrarQuadro(quadro, { ...FILTROS_PADRAO, ocultarConcluidosAntigos: true }, AGORA)
    const resultado = limitarConcluidos(filtrado, 5, false)
    expect(resultado.total).toBe(filtrado.done.length)
    expect(ids(resultado.quadro.todo)).toEqual([1])
  })
})

describe('reordenarMarcos', () => {
  const marcos = [umMarco({ id: 1, ordem: 0 }), umMarco({ id: 2, ordem: 1 }), umMarco({ id: 3, ordem: 2 })]

  it('troca com o vizinho e devolve só o que mudou', () => {
    expect(reordenarMarcos(marcos, 0, 1)).toEqual([
      [2, 0],
      [1, 1],
    ])
    expect(reordenarMarcos(marcos, 2, -1)).toEqual([
      [3, 1],
      [2, 2],
    ])
  })

  it('não sai dos limites', () => {
    expect(reordenarMarcos(marcos, 0, -1)).toEqual([])
    expect(reordenarMarcos(marcos, 2, 1)).toEqual([])
  })

  it('corrige ordens repetidas', () => {
    const repetidos = [umMarco({ id: 1, ordem: 0 }), umMarco({ id: 2, ordem: 0 })]

    expect(reordenarMarcos(repetidos, 0, 1)).toEqual([[1, 1]])
  })
})
