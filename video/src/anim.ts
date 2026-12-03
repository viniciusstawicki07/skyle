// SPDX-License-Identifier: AGPL-3.0-or-later
// Ajudantes de movimento. Tudo sai do quadro atual (nada depende do relógio), então cada
// quadro é igual em qualquer renderização. Os tempos são contados em batidas.
import { createContext, useContext } from 'react'
import { Easing, interpolate, spring, useCurrentFrame, useVideoConfig } from 'remotion'
import { FPS, quadrosPorBatida } from './trilha.ts'
import { TEXTOS, type Idioma, type Textos } from './textos.ts'

/** Curvas da marca (--sk-ease e --sk-ease-exit) e rampas de câmera. */
export const EASE = Easing.bezier(0.2, 0.8, 0.2, 1)
export const EASE_SAIDA = Easing.bezier(0.4, 0, 0.2, 1)
/** Rampa de velocidade: começa devagar, dispara e freia no fim. */
export const RAMPA = Easing.bezier(0.7, 0, 0.1, 1)

const presa = { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' } as const

/** Batida atual dentro da cena (ou do vídeo, fora de uma Sequence). */
export function useBatida(): number {
  return useCurrentFrame() / quadrosPorBatida()
}

/** 0 → 1 entre `inicio` e `inicio + duracao` (em batidas). */
export function surgir(b: number, inicio: number, duracao = 1, curva = EASE): number {
  return interpolate(b, [inicio, inicio + duracao], [0, 1], { ...presa, easing: curva })
}

/** 1 → 0 entre `inicio` e `inicio + duracao`. */
export function sumir(b: number, inicio: number, duracao = 0.75): number {
  if (!Number.isFinite(inicio)) return 1
  return 1 - interpolate(b, [inicio, inicio + duracao], [0, 1], { ...presa, easing: EASE_SAIDA })
}

/** Mola a partir da batida `inicio` (0 → 1, com um leve passar do ponto). */
export function mola(b: number, inicio: number, rigidez = 170, amortecimento = 15): number {
  const quadro = (b - inicio) * quadrosPorBatida()
  if (quadro <= 0) return 0
  return spring({ frame: quadro, fps: FPS, config: { stiffness: rigidez, damping: amortecimento, mass: 1 } })
}

/** Interpolação presa entre pontos (em batidas). */
export function entre(b: number, batidas: number[], valores: number[], curva = EASE): number {
  return interpolate(b, batidas, valores, { ...presa, easing: curva })
}

/** Oscilação de -1 a 1 com período em segundos. */
export function onda(quadro: number, periodo: number, fase = 0): number {
  return Math.sin(2 * Math.PI * (quadro / FPS / periodo + fase))
}

/** Velocidade (por quadro) de uma curva em batidas, para o desfoque de movimento. */
export function velocidade(fn: (b: number) => number, b: number): number {
  const passo = 1 / quadrosPorBatida()
  return Math.abs(fn(b + passo) - fn(b))
}

/** Tamanho da tela: `u` é 1 px numa tela de 1080 no lado menor. */
export function useTela() {
  const { width, height } = useVideoConfig()
  const vertical = height > width
  return { largura: width, altura: height, vertical, u: Math.min(width, height) / 1080 }
}

export const IdiomaContexto = createContext<Idioma>('pt')

export function useIdiomaVideo(): Idioma {
  return useContext(IdiomaContexto)
}

export function useTextos(): Textos {
  return TEXTOS[useContext(IdiomaContexto)]
}
