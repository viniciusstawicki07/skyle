// SPDX-License-Identifier: AGPL-3.0-or-later
// Regras compartilhadas da fila de revisão (fase 23): tela Revisar, "Aguardando você"
// no Início e a contagem da barra lateral.

import type { Aguardando } from '../api/tipos.ts'

/** Acima disso, o card em testes ganha destaque ("há N dias"). */
export const LIMITE_DIAS_ESPERA = 7

const DIA_MS = 86_400_000

/** Dias inteiros desde a entrada em "Em testes" (0 sem data). */
export function diasEmTestes(emTestesEm: string | null | undefined, agora: number = Date.now()): number {
  if (!emTestesEm) return 0
  const instante = Date.parse(emTestesEm)
  return Number.isNaN(instante) ? 0 : Math.max(0, Math.floor((agora - instante) / DIA_MS))
}

export interface ProjetoAguardando {
  slug: string
  nome: string
  quantidade: number
  /** Dias do card mais antigo do projeto em testes. */
  diasMaisAntigo: number
}

/** "Aguardando você" por projeto, do projeto com mais cards para o com menos. */
export function aguardandoPorProjeto(itens: Aguardando[], agora: number = Date.now()): ProjetoAguardando[] {
  const porSlug = new Map<string, ProjetoAguardando>()
  for (const { card, projeto_slug, projeto_nome } of itens) {
    const atual = porSlug.get(projeto_slug) ?? { slug: projeto_slug, nome: projeto_nome, quantidade: 0, diasMaisAntigo: 0 }
    atual.quantidade += 1
    atual.diasMaisAntigo = Math.max(atual.diasMaisAntigo, diasEmTestes(card.em_testes_em, agora))
    porSlug.set(projeto_slug, atual)
  }
  return [...porSlug.values()].sort((a, b) => b.quantidade - a.quantidade || a.nome.localeCompare(b.nome))
}

/** Uma entrada do CHANGELOG na tela Revisar: a categoria (quando o agente a deu) e o texto. */
export interface EntradaChangelog {
  categoria: string | null
  texto: string
}

// Categorias do Keep a Changelog, com os nomes em português que alguns agentes usam.
const CATEGORIAS: Record<string, string> = {
  added: 'Added', adicionado: 'Added', adicionados: 'Added',
  changed: 'Changed', alterado: 'Changed', alterados: 'Changed', mudou: 'Changed',
  deprecated: 'Deprecated', obsoleto: 'Deprecated', obsoletos: 'Deprecated',
  removed: 'Removed', removido: 'Removed', removidos: 'Removed',
  fixed: 'Fixed', corrigido: 'Fixed', corrigidos: 'Fixed',
  security: 'Security', 'segurança': 'Security',
}

function categoria(nome: string): string | null {
  return CATEGORIAS[nome.trim().toLocaleLowerCase('pt-BR')] ?? null
}

/**
 * Separa a linha do CHANGELOG guardada no card em entradas, uma por linha da lista.
 *
 * Aceita o que os agentes mandam no `skyle_done`: itens em linhas ("- ..."), títulos
 * "### Added" que valem para os itens seguintes, o prefixo "Added: " e várias entradas
 * coladas na mesma linha ("... (#15) - Outra ... (#15)"), separadas depois da referência
 * ao card. Texto sem categoria fica com `categoria: null`.
 */
export function entradasDoChangelog(texto: string | null | undefined): EntradaChangelog[] {
  if (!texto?.trim()) return []
  const entradas: EntradaChangelog[] = []
  let secao: string | null = null
  for (const linhaBruta of texto.split(/\r?\n/)) {
    const linha = linhaBruta.trim()
    if (!linha) continue
    const titulo = /^#{2,4}\s+(.+)$/.exec(linha)
    if (titulo) {
      secao = categoria(titulo[1])
      continue
    }
    const item = /^[-*]\s+(.*)$/.exec(linha)
    if (!item && entradas.length > 0 && !/^[-*]/.test(linha)) {
      entradas[entradas.length - 1].texto += ` ${linha}`
      continue
    }
    const corpo = item ? item[1] : linha
    for (const parte of corpo.split(/(?<=\(#\d+\)\.?)\s+[-–]\s+/)) {
      const prefixo = /^([A-Za-zÀ-ú]+):\s+(.+)$/.exec(parte)
      const dePrefixo = prefixo ? categoria(prefixo[1]) : null
      entradas.push({
        categoria: dePrefixo ?? secao,
        texto: (dePrefixo && prefixo ? prefixo[2] : parte).trim(),
      })
    }
  }
  return entradas.filter((entrada) => entrada.texto)
}

// "Revisados hoje": os cards revisados no dia, guardados neste navegador.
const CHAVE_HOJE = 'skyle.revisar.hoje'

function diaLocal(agora: Date): string {
  return `${agora.getFullYear()}-${agora.getMonth() + 1}-${agora.getDate()}`
}

/** Ids dos cards concluídos ou reabertos hoje pela tela Revisar neste navegador. */
export function revisadosHoje(agora: Date = new Date()): number[] {
  try {
    const salvo = JSON.parse(localStorage.getItem(CHAVE_HOJE) ?? '{}') as { dia?: string; ids?: unknown } | null
    if (!salvo || salvo.dia !== diaLocal(agora) || !Array.isArray(salvo.ids)) return []
    return salvo.ids.filter((id): id is number => typeof id === 'number')
  } catch {
    return []
  }
}

/** Grava a lista de hoje (some no dia seguinte). */
export function salvarRevisadosHoje(ids: number[], agora: Date = new Date()): void {
  try {
    localStorage.setItem(CHAVE_HOJE, JSON.stringify({ dia: diaLocal(agora), ids: [...new Set(ids)] }))
  } catch {
    // Sem armazenamento, a contagem vale só nesta visita.
  }
}
