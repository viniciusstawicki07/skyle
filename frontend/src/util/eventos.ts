// SPDX-License-Identifier: AGPL-3.0-or-later
import { t } from '../i18n/idioma.ts'
import type { EventoDoWorkspace } from '../api/tipos.ts'
import { autorDe } from './autores.ts'

const TIPOS_DE_CARD = new Set([
  'card_criado',
  'card_movido',
  'card_editado',
  'card_reordenado',
  'card_excluido',
  'card_reaberto',
  'skyle_start',
  'skyle_done',
  'next_bug',
  'skyle_passo',
  'commit_ligado',
])

const TIPOS_DE_BUG = new Set([...TIPOS_DE_CARD, 'bug_editado', 'anexo_adicionado'])

export function eventoAlteraCard(evento: EventoDoWorkspace): boolean {
  return TIPOS_DE_CARD.has(evento.tipo)
}

export function eventoAlteraBug(evento: EventoDoWorkspace): boolean {
  return TIPOS_DE_BUG.has(evento.tipo)
}

export function eventoAlteraMarco(evento: EventoDoWorkspace): boolean {
  return [
    'card_criado',
    'card_movido',
    'card_editado',
    'card_excluido',
    'card_reaberto',
    'skyle_start',
    'skyle_done',
    'next_bug',
    'marco_criado',
    'marco_editado',
  ].includes(evento.tipo)
}

export function eventoAlteraAguardando(evento: EventoDoWorkspace): boolean {
  return ['card_movido', 'card_excluido', 'card_reaberto', 'skyle_start', 'skyle_done'].includes(evento.tipo)
}

export function movimentoDoAgente(evento: EventoDoWorkspace): { id: number; mensagem: string } | null {
  if (evento.ator !== 'claude' && evento.ator !== 'codex' && evento.ator !== 'antigravity') return null
  if (evento.card_id === null) return null

  const numero = evento.texto.match(/^#(\d+)/)?.[1]
  if (!numero) return null

  let destino: string | null = null
  if (evento.tipo === 'card_movido') {
    destino = evento.texto.match(/ movido para (.+)$/)?.[1] ?? null
  } else if (evento.tipo === 'skyle_done') {
    destino = t("comum.emTestes.texto")
  } else if (evento.tipo === 'skyle_start' || evento.tipo === 'next_bug') {
    destino = t("comum.emAndamento.texto")
  }
  if (!destino) return null

  return {
    id: evento.card_id,
    mensagem: t("comum.eventos.moveuPara.texto", { p0: autorDe(evento.ator).nome, p1: numero, p2: destino }),
  }
}
