// SPDX-License-Identifier: AGPL-3.0-or-later
// Grade de batidas e trilha. Todos os tempos do vídeo são contados em batidas: trocar o
// BPM ou a primeira batida reajusta cenas, animações e efeitos sonoros de uma vez.

export const FPS = 60

export const TRILHA = {
  /**
   * Arquivo em video/audio/. "gerado/trilha-provisoria.wav" é a trilha feita por síntese
   * (npm run audio); troque pelo nome da faixa escolhida. Vazio: sem música.
   */
  arquivo: 'gerado/trilha-provisoria.wav',
  /** Batidas por minuto da faixa. */
  bpm: 120,
  /** Segundo do vídeo em que cai a batida 0. */
  primeiraBatida: 0,
  /** Segundo da faixa em que o vídeo começa (para pular uma introdução longa). */
  inicioNaFaixa: 0,
  /** Volume da música (0 a 1) e quanto ela abaixa quando entra um efeito importante. */
  volume: 0.6,
  abaixaEmEfeito: 0.55,
  fadeSaida: 1.5,
}

/**
 * Cortes entre as cenas, em batidas: gancho, o que é, início, agente, revisar, bug,
 * números, desktop e fim. A última marca é o fim do vídeo (116 batidas a 120 BPM = 58 s).
 */
export const CORTES = [0, 8, 20, 32, 50, 64, 74, 88, 100, 116]

export const quadrosPorBatida = () => (FPS * 60) / TRILHA.bpm

/** Quadro do vídeo em que cai a batida `b`. */
export const quadroDaBatida = (b: number) => Math.round((TRILHA.primeiraBatida + (b * 60) / TRILHA.bpm) * FPS)

export function cenas(): Array<{ inicio: number; duracao: number; batidas: number; batidaInicial: number }> {
  return CORTES.slice(0, -1).map((b, i) => {
    const inicio = i === 0 ? 0 : quadroDaBatida(b)
    const fim = quadroDaBatida(CORTES[i + 1])
    return { inicio, duracao: fim - inicio, batidas: CORTES[i + 1] - b, batidaInicial: b }
  })
}

export const DURACAO_TOTAL = quadroDaBatida(CORTES[CORTES.length - 1])
