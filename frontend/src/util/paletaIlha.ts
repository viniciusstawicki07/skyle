// SPDX-License-Identifier: AGPL-3.0-or-later
// Paleta das ilhas (#141). Antes, a noite e a ilha fria vinham de um `filter` CSS no
// elemento da ilha, que obrigava o navegador a refazer o filtro a cada quadro das
// animações. Agora cada cor do desenho é um token (--sk-ilha-c-<hex>) com o valor já
// calculado para o dia, a noite, a ilha fria e a fria à noite, em IlhaPaleta.css.
//
// O cálculo repete a matemática dos filtros CSS que existiam (Filter Effects, em sRGB):
// noite = brightness(0.84) saturate(0.92) (tokens --sk-ilha-noite-* em docs/marca) e
// fria = saturate(0.35) brightness(1.04), seguida da noite no tema escuro.
// IlhaPaleta.css é gerado por `cssDaPaleta()`; o teste confere que o arquivo está em dia.

import type { CSSProperties } from 'react'

export const NOITE = { brilho: 0.84, saturacao: 0.92 }
export const FRIA = { saturacao: 0.35, brilho: 1.04 }

type Rgb = [number, number, number]
type Passo = { tipo: 'brilho' | 'saturacao'; valor: number }

function paraRgb(hex: string): Rgb {
  const limpo = hex.replace('#', '')
  return [0, 2, 4].map((i) => parseInt(limpo.slice(i, i + 2), 16)) as Rgb
}

function paraHex([r, g, b]: Rgb): string {
  return `#${[r, g, b].map((c) => Math.round(Math.min(255, Math.max(0, c))).toString(16).padStart(2, '0')).join('').toUpperCase()}`
}

function aplicar([r, g, b]: Rgb, { tipo, valor: s }: Passo): Rgb {
  if (tipo === 'brilho') return [r * s, g * s, b * s].map((c) => Math.min(255, c)) as Rgb
  return [
    (0.213 + 0.787 * s) * r + (0.715 - 0.715 * s) * g + (0.072 - 0.072 * s) * b,
    (0.213 - 0.213 * s) * r + (0.715 + 0.285 * s) * g + (0.072 - 0.072 * s) * b,
    (0.213 - 0.213 * s) * r + (0.715 - 0.715 * s) * g + (0.072 + 0.928 * s) * b,
  ].map((c) => Math.min(255, Math.max(0, c))) as Rgb
}

const PASSOS_NOITE: Passo[] = [{ tipo: 'brilho', valor: NOITE.brilho }, { tipo: 'saturacao', valor: NOITE.saturacao }]
const PASSOS_FRIA: Passo[] = [{ tipo: 'saturacao', valor: FRIA.saturacao }, { tipo: 'brilho', valor: FRIA.brilho }]

export type ModoIlha = 'dia' | 'noite' | 'fria' | 'fria-noite'

/** Cor de `hex` no modo pedido, como o filtro antigo a mostrava. */
export function ajustarCor(hex: string, modo: ModoIlha): string {
  const passos = modo === 'dia' ? [] : modo === 'noite' ? PASSOS_NOITE : modo === 'fria' ? PASSOS_FRIA : [...PASSOS_FRIA, ...PASSOS_NOITE]
  return paraHex(passos.reduce(aplicar, paraRgb(hex)))
}

/** Nome do token de uma cor do desenho. */
export function tokenDaCor(hex: string): string {
  return `--sk-ilha-c-${hex.replace('#', '').toLowerCase()}`
}

/** Valor CSS de uma cor do desenho (segue o tema e o calor da ilha). */
export function corDaIlha(hex: string): string {
  return `var(${tokenDaCor(hex)}, ${hex})`
}

export function pintura(hex: string): CSSProperties {
  return { fill: corDaIlha(hex) }
}

export function contorno(hex: string): CSSProperties {
  return { stroke: corDaIlha(hex) }
}

const SELETORES: Array<[ModoIlha, string]> = [
  ['dia', '.ilha'],
  ['noite', ':root[data-tema="escuro"] .ilha'],
  ['fria', '.ilha[data-heat="cold"]'],
  ['fria-noite', ':root[data-tema="escuro"] .ilha[data-heat="cold"]'],
]

/** Conteúdo de IlhaPaleta.css para as cores do desenho. */
export function cssDaPaleta(cores: string[]): string {
  const unicas = [...new Set(cores.map((cor) => cor.toUpperCase()))].sort()
  const blocos = SELETORES.map(([modo, seletor]) => [
    `${seletor} {`,
    ...unicas.map((hex) => `  ${tokenDaCor(hex)}: ${ajustarCor(hex, modo)};`),
    '}',
  ].join('\n'))
  return [
    '/* SPDX-License-Identifier: AGPL-3.0-or-later */',
    '/* Gerado por cssDaPaleta() em src/util/paletaIlha.ts (#141): não edite à mão.',
    '   Cores das ilhas já calculadas para o dia, a noite, a ilha fria e a fria à noite. */',
    '',
    blocos.join('\n\n'),
    '',
  ].join('\n')
}
