// SPDX-License-Identifier: AGPL-3.0-or-later
// Chave "Animações" (fase 24, Configurações › Aparência). Desligada, vale o mesmo que
// "reduzir movimento" do sistema: a raiz ganha data-animacoes="desligadas" e o CSS tira
// animações e transições. A escolha fica só neste navegador; o index.html a aplica antes
// da primeira pintura com a mesma chave.

import { useSyncExternalStore } from 'react'

export const CHAVE_ANIMACOES = 'skyle.animacoes'
const DESLIGADAS = 'desligadas'
const ouvintes = new Set<() => void>()

export function animacoesLigadas(): boolean {
  try {
    return localStorage.getItem(CHAVE_ANIMACOES) !== DESLIGADAS
  } catch {
    return typeof document === 'undefined' || document.documentElement.dataset.animacoes !== DESLIGADAS
  }
}

export function aplicarAnimacoes(ligadas: boolean = animacoesLigadas()): void {
  if (typeof document === 'undefined') return
  const raiz = document.documentElement
  if (ligadas) delete raiz.dataset.animacoes
  else raiz.dataset.animacoes = DESLIGADAS
}

/**
 * Página escondida (aba em segundo plano, janela minimizada): a raiz ganha data-oculto e
 * o CSS pausa todas as animações, que voltam de onde pararam ao reaparecer (#141).
 */
export function pausarQuandoEscondida(): () => void {
  if (typeof document === 'undefined') return () => {}
  const atualizar = () => {
    if (document.visibilityState === 'hidden') document.documentElement.dataset.oculto = ''
    else delete document.documentElement.dataset.oculto
  }
  atualizar()
  document.addEventListener('visibilitychange', atualizar)
  return () => document.removeEventListener('visibilitychange', atualizar)
}

/** Sem mexer na janela por este tempo, as animações decorativas descansam. */
export const OCIOSO_MS = 60_000
const EVENTOS_DE_ATIVIDADE = ['pointermove', 'pointerdown', 'keydown', 'wheel', 'touchstart', 'focus'] as const

/**
 * Sem atividade na janela por OCIOSO_MS, a raiz ganha data-ocioso e o CSS pausa as
 * animações; qualquer movimento do mouse, toque, tecla ou rolagem as retoma de onde
 * pararam. No WebView2, cada quadro de animação custa o mesmo, por menor que seja a peça,
 * então o que pesa é ficar animando com ninguém olhando (#141).
 */
export function pausarQuandoOcioso(intervalo: number = OCIOSO_MS): () => void {
  if (typeof window === 'undefined') return () => {}
  const raiz = document.documentElement
  let relogio = 0
  const descansar = () => { raiz.dataset.ocioso = '' }
  const acordar = () => {
    if ('ocioso' in raiz.dataset) delete raiz.dataset.ocioso
    window.clearTimeout(relogio)
    relogio = window.setTimeout(descansar, intervalo)
  }
  acordar()
  for (const evento of EVENTOS_DE_ATIVIDADE) window.addEventListener(evento, acordar, { passive: true, capture: true })
  return () => {
    window.clearTimeout(relogio)
    for (const evento of EVENTOS_DE_ATIVIDADE) window.removeEventListener(evento, acordar, { capture: true })
  }
}

export function escolherAnimacoes(ligadas: boolean): void {
  try {
    if (ligadas) localStorage.removeItem(CHAVE_ANIMACOES)
    else localStorage.setItem(CHAVE_ANIMACOES, DESLIGADAS)
  } catch {
    // Sem armazenamento: vale só até recarregar.
  }
  aplicarAnimacoes(ligadas)
  for (const ouvinte of ouvintes) ouvinte()
}

function assinar(ouvinte: () => void): () => void {
  ouvintes.add(ouvinte)
  const aoMudarOutraAba = (evento: StorageEvent) => {
    if (evento.key === CHAVE_ANIMACOES || evento.key === null) {
      aplicarAnimacoes()
      ouvinte()
    }
  }
  window.addEventListener('storage', aoMudarOutraAba)
  return () => {
    ouvintes.delete(ouvinte)
    window.removeEventListener('storage', aoMudarOutraAba)
  }
}

function estadoAtual(): boolean {
  return typeof document !== 'undefined' && document.documentElement.dataset.animacoes === DESLIGADAS
    ? false
    : animacoesLigadas()
}

export function useAnimacoes(): boolean {
  return useSyncExternalStore(assinar, estadoAtual, () => true)
}
