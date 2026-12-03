// SPDX-License-Identifier: AGPL-3.0-or-later
import type { Marco } from '../api/tipos.ts'

/**
 * Troca o item do índice com o vizinho (direção -1 sobe, 1 desce) e devolve
 * só os pares [id, nova ordem] que mudaram, já numerados de 0 em diante.
 */
export function reordenar<T extends { id: number; ordem: number }>(
  itens: T[],
  indice: number,
  direcao: -1 | 1,
): Array<[number, number]> {
  const alvo = indice + direcao
  if (alvo < 0 || alvo >= itens.length) return []
  const nova = [...itens]
  ;[nova[indice], nova[alvo]] = [nova[alvo], nova[indice]]
  return nova.flatMap((item, posicao) => (item.ordem === posicao ? [] : [[item.id, posicao] as [number, number]]))
}

export const reordenarMarcos: (marcos: Marco[], indice: number, direcao: -1 | 1) => Array<[number, number]> = reordenar
