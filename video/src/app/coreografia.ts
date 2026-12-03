// SPDX-License-Identifier: AGPL-3.0-or-later
// Coreografia da interface real: a cada quadro, os elementos do app (cartões, rótulos,
// chips, números) recebem opacidade, deslocamento e brilho calculados a partir da batida.
// Usa as propriedades `translate`, `scale` e `filter`, que somam com as animações CSS do
// app sem brigar com elas.
import { mola } from '../anim.ts'

export type Efeito = 'subir' | 'pop' | 'acender' | 'deslizar' | 'sumir'

export interface Passo {
  seletor: string
  /** Batida em que o primeiro elemento entra. */
  inicio: number
  /** Batidas entre um elemento e o seguinte. */
  intervalo?: number
  efeito?: Efeito
  /** Deslocamento em px para "subir" e "deslizar". */
  distancia?: number
  /** Só os N primeiros elementos. */
  maximo?: number
}

export function elementos(raiz: HTMLElement, seletor: string): HTMLElement[] {
  return Array.from(raiz.querySelectorAll<HTMLElement>(seletor))
}

export function coreografar(raiz: HTMLElement, b: number, passos: Passo[]): void {
  for (const { seletor, inicio, intervalo = 0.25, efeito = 'subir', distancia = 28, maximo } of passos) {
    elementos(raiz, seletor).slice(0, maximo).forEach((el, i) => {
      const p = mola(b, inicio + i * intervalo, efeito === 'pop' ? 260 : 170, efeito === 'pop' ? 13 : 18)
      const q = Math.min(1, Math.max(0, p))
      if (efeito === 'subir') {
        el.style.opacity = String(q)
        el.style.translate = `0 ${(1 - p) * distancia}px`
      } else if (efeito === 'deslizar') {
        el.style.opacity = String(q)
        el.style.translate = `${(1 - p) * distancia}px 0`
      } else if (efeito === 'pop') {
        el.style.opacity = String(Math.min(1, q * 2))
        el.style.scale = String(0.4 + 0.6 * p)
      } else if (efeito === 'sumir') {
        el.style.opacity = String(1 - q)
      } else {
        // Acender: do apagado (frio, sem cor) ao aceso, com um clarão no meio.
        const clarao = Math.max(0, Math.sin(Math.min(1, q) * Math.PI)) * 0.5
        el.style.filter = `brightness(${0.3 + 0.7 * q + clarao}) saturate(${0.2 + 0.8 * q}) drop-shadow(0 0 ${24 * clarao}px rgba(94, 211, 196, ${clarao}))`
        el.style.scale = String(0.92 + 0.08 * Math.min(1, p))
      }
    })
  }
}

/** Números que contam do zero até o valor que o app mostra (mantém o formato). */
export function contar(raiz: HTMLElement, seletor: string, b: number, inicio: number, duracao = 3, intervalo = 0.3): void {
  elementos(raiz, seletor).forEach((el, i) => {
    const original = el.dataset.videoOriginal ?? el.textContent ?? ''
    el.dataset.videoOriginal = original
    const t = Math.min(1, Math.max(0, (b - inicio - i * intervalo) / duracao))
    const p = 1 - (1 - t) ** 3
    const novo = original.replace(/\d[\d.,]*/, (numero) => {
      const decimal = /[.,](\d{1,2})$/.exec(numero)
      const casas = decimal ? decimal[1].length : 0
      const separador = decimal ? numero[numero.length - casas - 1] : ''
      const valor = Number(numero.replace(/[.,]/g, '')) / 10 ** casas
      const atual = (valor * p).toFixed(casas)
      return separador ? atual.replace('.', separador) : atual
    })
    if (el.textContent !== novo) el.textContent = novo
  })
}

/**
 * Posição de um elemento dentro da raiz, em px do layout (antes da câmera 3D): soma os
 * offsets até a raiz, descontando a rolagem, então vale com a janela girada.
 */
export function posicaoNoApp(raiz: HTMLElement, el: Element | null): { x: number; y: number; l: number; a: number } | null {
  if (!(el instanceof HTMLElement)) return null
  let x = 0
  let y = 0
  let atual: HTMLElement | null = el
  while (atual && atual !== raiz) {
    x += atual.offsetLeft
    y += atual.offsetTop
    const pai: HTMLElement | null = atual.offsetParent as HTMLElement | null
    for (let p: HTMLElement | null = atual.parentElement; p && p !== pai && p !== raiz; p = p.parentElement) {
      x -= p.scrollLeft
      y -= p.scrollTop
    }
    if (pai && pai !== raiz) {
      x -= pai.scrollLeft
      y -= pai.scrollTop
    }
    atual = pai && raiz.contains(pai) ? pai : null
  }
  return { x, y, l: el.offsetWidth, a: el.offsetHeight }
}
