// SPDX-License-Identifier: AGPL-3.0-or-later
// Efeitos sonoros (gerados por scripts/gerar-audio.mjs em audio/gerado/). Cada cena lista
// os seus, em batidas contadas a partir do início dela; o vídeo soma o início da cena.

export type Som =
  | 'clique' | 'toque' | 'pop' | 'whoosh' | 'whoosh-curto' | 'sino' | 'brilho'
  | 'alerta' | 'riser' | 'impacto' | 'explosao' | 'digitacao'

export interface EventoSom {
  batida: number
  som: Som
  volume?: number
  /** Efeito importante: a música abaixa um pouco enquanto ele toca. */
  importante?: boolean
}

/** Duração aproximada de cada efeito, em segundos (para abaixar a música). */
export const DURACAO_SOM: Record<Som, number> = {
  clique: 0.05, toque: 0.12, pop: 0.14, whoosh: 0.9, 'whoosh-curto': 0.5, sino: 1.6, brilho: 0.8,
  alerta: 0.5, riser: 2, impacto: 1.6, explosao: 1.8, digitacao: 1.25,
}
