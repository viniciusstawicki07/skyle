// SPDX-License-Identifier: AGPL-3.0-or-later
import { t } from '../i18n/idioma.ts'
// Posição das ilhas no mapa e textos dos rótulos.

import type { ProjetoComIlha, Resumo } from '../api/tipos.ts'
import { tarefasAtivas } from './ilha.ts'
import { tempoRelativo } from './tempo.ts'

export interface ItemDoMapa {
  projeto: ProjetoComIlha
  resumo?: Resumo
}

// Vagas do mockup (Main.dc.html); a partir da quinta ilha, o padrão se repete abaixo.
const VAGAS = [
  { esquerda: 2, topo: 20 },
  { esquerda: 53, topo: 0 },
  { esquerda: 24, topo: 330 },
  { esquerda: 65, topo: 310 },
]
const ALTURA_BLOCO = 620
// Folga acima da primeira fileira: a flutuação sobe 9 px (keyframe `flutuar`), o
// hover sobe o rótulo mais 4 px e a sombra e o contorno de foco vazam alguns pixels.
export const MARGEM_SUPERIOR = 28
// Largura da ilha (`.mapa__ilha`) e folga mínima até as bordas laterais do mapa.
export const LARGURA_ILHA = 220
export const MARGEM_LATERAL = 12
// Espaço abaixo das ilhas para o mar de nuvens e a legenda não cobrirem nenhuma.
const MARGEM_INFERIOR = 110
// Abaixo desta largura duas ilhas não cabem lado a lado: o mapa vira uma coluna só.
export const LARGURA_MINIMA_DUAS_COLUNAS = 2 * LARGURA_ILHA + 3 * MARGEM_LATERAL + 20
// Altura de cada ilha na coluna única: rótulo, desenho e um respiro.
const ALTURA_FILEIRA_ESTREITA = 330

export function posicaoDaIlha(
  indice: number,
  total: number,
  estreito = false,
): { esquerda: number; topo: number } {
  if (estreito) return { esquerda: 50, topo: MARGEM_SUPERIOR + indice * ALTURA_FILEIRA_ESTREITA }
  if (total === 1) return { esquerda: 36, topo: 120 }
  const vaga = VAGAS[indice % VAGAS.length]
  return {
    esquerda: vaga.esquerda,
    topo: MARGEM_SUPERIOR + vaga.topo + Math.floor(indice / VAGAS.length) * ALTURA_BLOCO,
  }
}

/** `left` da ilha: a porcentagem da vaga, sem deixar a ilha passar das bordas laterais. */
export function esquerdaDaIlha(esquerda: number, estreito = false): string {
  if (estreito) return `calc(50% - ${LARGURA_ILHA / 2}px)`
  return `clamp(${MARGEM_LATERAL}px, ${esquerda}%, calc(100% - ${LARGURA_ILHA + MARGEM_LATERAL}px))`
}

export function alturaDoMapa(total: number, estreito = false): number {
  if (estreito) {
    return MARGEM_SUPERIOR + Math.max(1, total) * ALTURA_FILEIRA_ESTREITA + MARGEM_INFERIOR
  }
  return (
    MARGEM_SUPERIOR +
    Math.max(1, Math.ceil(total / VAGAS.length)) * ALTURA_BLOCO +
    MARGEM_INFERIOR
  )
}

/** Ritmo de flutuação de cada ilha: entre 6 e 9 s, defasado. */
export function ritmoDaIlha(indice: number): { duracao: number; atraso: number } {
  return { duracao: 6 + ((indice * 1.37) % 3), atraso: -indice * 1.7 }
}

/** Linha de apoio do rótulo: tarefas ativas, ou há quanto tempo está parado. */
export function legendaDaIlha({ projeto, resumo }: ItemDoMapa, agora: Date = new Date()): string {
  if (projeto.ilha.atividade === 'parado') {
    const desde = projeto.ultima_atividade_em ?? projeto.criado_em
    return t("comum.mapa.parado.texto", { p0: tempoRelativo(desde, agora) })
  }
  if (!resumo) return t("comum.carregando.texto")
  return t('comum.quantidade.tarefasAtivas', { count: tarefasAtivas(resumo) })
}
