// SPDX-License-Identifier: AGPL-3.0-or-later
import { data, t } from '../i18n/idioma.ts'
// "Agrupar por card" da Atividade (fase 23, #130): criado, andamento, testes e commit
// do mesmo card no mesmo dia viram uma linha só, na posição do evento mais recente.

import type { EventoAtividade } from '../api/tipos.ts'

export type ParteDoCard = 'criado' | 'andamento' | 'testes' | 'concluido' | 'reaberto' | 'commit'

export interface PassoDoCard {
  parte: ParteDoCard
  texto: string
}

export type LinhaDoFeed =
  | { tipo: 'evento'; evento: EventoAtividade }
  | { tipo: 'card'; chave: string; recente: EventoAtividade; titulo: string; passos: PassoDoCard[] }

const DESTINOS: Array<[RegExp, ParteDoCard]> = [
  [/ movido para Em andamento$/, 'andamento'],
  [/ movido para Em testes$/, 'testes'],
  [/ movido para Conclu[ií]do$/, 'concluido'],
  [/ movido para A fazer$/, 'reaberto'],
]

/** Parte da história do card que o evento representa; null se não entra no agrupamento. */
export function parteDoEvento(evento: EventoAtividade): ParteDoCard | null {
  switch (evento.tipo) {
    case 'card_criado': return 'criado'
    case 'skyle_start':
    case 'next_bug': return 'andamento'
    case 'skyle_done': return 'testes'
    case 'card_reaberto': return 'reaberto'
    case 'commit_ligado': return 'commit'
    case 'card_movido': return DESTINOS.find(([padrao]) => padrao.test(evento.texto))?.[1] ?? null
    default: return null
  }
}

function textoDoPasso(parte: ParteDoCard, evento: EventoAtividade): string {
  const hora = data(new Date(evento.em), { hour: '2-digit', minute: '2-digit' })
  if (parte === 'commit') {
    const hash = evento.texto.match(/ commit ([0-9a-f]{4,40})/)?.[1]
    return hash ? t('atividade.passoCommit', { hash }) : t('atividade.passoCommitSemHash')
  }
  switch (parte) {
    case 'criado': return t('atividade.passoCriado', { hora })
    case 'andamento': return t('atividade.passoAndamento', { hora })
    case 'testes': return t('atividade.passoTestes', { hora })
    case 'concluido': return t('atividade.passoConcluido', { hora })
    default: return t('atividade.passoReaberto', { hora })
  }
}

/**
 * Junta os eventos de card do mesmo dia (a lista já vem de um dia só, do mais novo
 * para o mais antigo). Um card com um evento só continua como evento comum.
 */
export function agruparPorCard(eventos: EventoAtividade[]): LinhaDoFeed[] {
  const porCard = new Map<number, EventoAtividade[]>()
  for (const evento of eventos) {
    if (evento.card_id === null || parteDoEvento(evento) === null) continue
    porCard.set(evento.card_id, [...(porCard.get(evento.card_id) ?? []), evento])
  }
  const linhas: LinhaDoFeed[] = []
  const vistos = new Set<number>()
  for (const evento of eventos) {
    const doCard = evento.card_id === null ? undefined : porCard.get(evento.card_id)
    if (!doCard || doCard.length < 2 || parteDoEvento(evento) === null) {
      linhas.push({ tipo: 'evento', evento })
      continue
    }
    if (vistos.has(evento.card_id!)) continue
    vistos.add(evento.card_id!)
    const cronologicos = [...doCard].reverse()
    const titulo = evento.card_numero !== null && evento.card_numero !== undefined
      ? `#${evento.card_numero} ${evento.card_titulo ?? ''}`.trim()
      : evento.texto
    linhas.push({
      tipo: 'card',
      chave: `card-${evento.card_id}-${evento.id}`,
      recente: evento,
      titulo,
      passos: cronologicos.map((item) => {
        const parte = parteDoEvento(item)!
        return { parte, texto: textoDoPasso(parte, item) }
      }),
    })
  }
  return linhas
}
