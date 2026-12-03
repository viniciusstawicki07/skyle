// SPDX-License-Identifier: AGPL-3.0-or-later
import { t, mensagensDinamicas } from '../i18n/idioma.ts'
// Regras do quadro kanban, sem React: agrupar, filtrar e calcular movimentos.
// A posição enviada à API é o índice na coluna completa (sem o card movido),
// mesmo quando há filtros escondendo cards.

import type { Ator, Card, Coluna, TipoCard } from '../api/tipos.ts'

export const COLUNAS: Array<{ id: Coluna; nome: string; cor: string }> = mensagensDinamicas(() => ([
  { id: 'todo', nome: t("comum.kanban.aFazer.texto"), cor: 'var(--sk-stale)' },
  { id: 'doing', nome: t("comum.emAndamento.texto"), cor: 'var(--sk-warning)' },
  { id: 'testing', nome: t("comum.emTestes.texto"), cor: 'var(--sk-testing)' },
  { id: 'done', nome: t("comum.concluido.texto"), cor: 'var(--sk-active)' },
]))

export type Quadro = Record<Coluna, Card[]>

export interface Filtros {
  marco: 'todos' | 'sem' | number
  tipo: 'todos' | TipoCard
  autor: 'todos' | Ator
  ocultarConcluidosAntigos: boolean
  /** Multirepo (fase 15): componente do card; ausente = todos. */
  componente?: 'todos' | 'sem' | number
}

export const FILTROS_PADRAO: Filtros = {
  marco: 'todos',
  tipo: 'todos',
  autor: 'todos',
  ocultarConcluidosAntigos: true,
}

const SETE_DIAS = 7 * 24 * 60 * 60_000

export function montarQuadro(cards: Card[]): Quadro {
  const quadro: Quadro = { todo: [], doing: [], testing: [], done: [] }
  for (const card of cards) quadro[card.coluna].push(card)
  for (const coluna of COLUNAS) {
    quadro[coluna.id].sort((a, b) => a.posicao - b.posicao || a.numero - b.numero)
  }
  return quadro
}

export function passaNoFiltro(card: Card, filtros: Filtros, agora: Date = new Date()): boolean {
  if (filtros.marco === 'sem' && card.marco_id !== null) return false
  if (typeof filtros.marco === 'number' && card.marco_id !== filtros.marco) return false
  if (filtros.tipo !== 'todos' && card.tipo !== filtros.tipo) return false
  if (filtros.autor !== 'todos' && card.autor !== filtros.autor) return false
  if (filtros.componente === 'sem' && card.componente_id) return false
  if (typeof filtros.componente === 'number' && card.componente_id !== filtros.componente) return false
  if (filtros.ocultarConcluidosAntigos && card.coluna === 'done' && card.concluido_em) {
    if (agora.getTime() - new Date(card.concluido_em).getTime() > SETE_DIAS) return false
  }
  return true
}

export function filtrarQuadro(quadro: Quadro, filtros: Filtros, agora: Date = new Date()): Quadro {
  const filtrar = (cards: Card[]) => cards.filter((card) => passaNoFiltro(card, filtros, agora))
  return {
    todo: filtrar(quadro.todo),
    doing: filtrar(quadro.doing),
    testing: filtrar(quadro.testing),
    done: filtrar(quadro.done),
  }
}

/** Instante de conclusão, para ordenar "Concluído" do mais recente ao mais antigo. */
function concluidoEm(card: Card): number {
  return card.concluido_em ? new Date(card.concluido_em).getTime() : -Infinity
}

/**
 * "Concluído" do mais recente ao mais antigo e cortado em `limite` cards, depois
 * dos filtros; `expandido` mostra todos. `ocultos` diz quantos ficaram de fora.
 */
export function limitarConcluidos(
  visivel: Quadro,
  limite: number,
  expandido: boolean,
): { quadro: Quadro; total: number; ocultos: number } {
  const ordenados = [...visivel.done].sort(
    (a, b) => concluidoEm(b) - concluidoEm(a) || a.posicao - b.posicao || a.numero - b.numero,
  )
  const mostrados = expandido ? ordenados : ordenados.slice(0, Math.max(1, limite))
  return {
    quadro: { ...visivel, done: mostrados },
    total: ordenados.length,
    ocultos: ordenados.length - mostrados.length,
  }
}

export function colunaDoCard(quadro: Quadro, cardId: number): Coluna | null {
  for (const coluna of COLUNAS) {
    if (quadro[coluna.id].some((card) => card.id === cardId)) return coluna.id
  }
  return null
}

const PREFIXO_COLUNA = 'coluna-'

export const idDaColuna = (coluna: Coluna) => `${PREFIXO_COLUNA}${coluna}`

/**
 * Onde o card cai ao soltar sobre `sobre` (outro card ou uma coluna):
 * coluna de destino e índice final na lista visível dessa coluna.
 * Em outra coluna, `abaixo` indica que foi solto abaixo do meio do card alvo.
 */
export function destinoDoArraste(
  visivel: Quadro,
  cardId: number,
  sobre: string | number,
  abaixo = false,
): { coluna: Coluna; indice: number } | null {
  if (typeof sobre === 'string' && sobre.startsWith(PREFIXO_COLUNA)) {
    const coluna = sobre.slice(PREFIXO_COLUNA.length) as Coluna
    const restantes = visivel[coluna].filter((card) => card.id !== cardId)
    return { coluna, indice: restantes.length }
  }
  const coluna = colunaDoCard(visivel, Number(sobre))
  if (coluna === null) return null
  const indice = visivel[coluna].findIndex((card) => card.id === Number(sobre))
  const mesmaColuna = visivel[coluna].some((card) => card.id === cardId)
  return { coluna, indice: !mesmaColuna && abaixo ? indice + 1 : indice }
}

/** Converte o índice na lista visível em posição na coluna completa. */
export function posicaoReal(
  completo: Quadro,
  visivel: Quadro,
  cardId: number,
  coluna: Coluna,
  indiceVisivel: number,
): number {
  const resto = completo[coluna].filter((card) => card.id !== cardId)
  const vistos = visivel[coluna].filter((card) => card.id !== cardId)
  if (indiceVisivel < vistos.length) {
    return resto.findIndex((card) => card.id === vistos[indiceVisivel].id)
  }
  const ultimo = vistos[vistos.length - 1]
  return ultimo ? resto.findIndex((card) => card.id === ultimo.id) + 1 : resto.length
}

/** Novo quadro com o card na coluna e posição pedidas (atualização otimista). */
export function aplicarMovimento(quadro: Quadro, cardId: number, coluna: Coluna, posicao: number): Quadro {
  const origem = colunaDoCard(quadro, cardId)
  if (origem === null) return quadro
  const card = quadro[origem].find((item) => item.id === cardId)!
  const novo: Quadro = { ...quadro, [origem]: quadro[origem].filter((item) => item.id !== cardId) }
  const destino = [...novo[coluna]]
  destino.splice(Math.max(0, Math.min(posicao, destino.length)), 0, { ...card, coluna })
  novo[coluna] = destino
  for (const id of new Set([origem, coluna])) {
    novo[id] = novo[id].map((item, indice) => ({ ...item, posicao: indice }))
  }
  return novo
}

export function cardsDoQuadro(quadro: Quadro): Card[] {
  return COLUNAS.flatMap((coluna) => quadro[coluna.id])
}

export function passouDoLimite(quadro: Quadro, limite: number): boolean {
  return quadro.doing.length > limite
}

/** Limites da checklist de um card (os mesmos do MCP). */
export const LIMITE_PASSOS = 7
export const LIMITE_TEXTO_PASSO = 120

/** Passos digitados um por linha, sem linhas vazias. */
export function passosDoTexto(texto: string): string[] {
  return texto
    .split('\n')
    .map((linha) => linha.trim())
    .filter(Boolean)
}

/** A checklist cabe nos limites. */
export function passosValidos(passos: string[]): boolean {
  return passos.length <= LIMITE_PASSOS && passos.every((passo) => passo.length <= LIMITE_TEXTO_PASSO)
}
