// SPDX-License-Identifier: AGPL-3.0-or-later
import type { Card, PresencaAgente } from '../api/tipos.ts'

function maisRecente(a: PresencaAgente, b: PresencaAgente): number {
  if (a.ativa !== b.ativa) return a.ativa ? -1 : 1
  return b.em.localeCompare(a.em)
}

function maisRecentePorChave(
  presencas: PresencaAgente[],
  chave: (presenca: PresencaAgente) => string,
): PresencaAgente[] {
  const grupos = new Map<string, PresencaAgente[]>()
  for (const presenca of presencas) {
    const id = chave(presenca)
    grupos.set(id, [...(grupos.get(id) ?? []), presenca])
  }
  return [...grupos.values()].map((grupo) => [...grupo].sort(maisRecente)[0])
}

/** Reduz sessões repetidas ao último sinal por projeto, agente e destino. */
export function agruparPresencas(presencas: PresencaAgente[]): PresencaAgente[] {
  return maisRecentePorChave(
    presencas,
    (item) => `${item.projeto_id}:${item.agente}:${item.card_id ?? 'orbita'}`,
  )
}

/** Um marcador por agente na ilha, preferindo sessão ativa e depois a mais nova. */
export function presencasDoProjeto(
  presencas: PresencaAgente[],
  projetoId: number,
): PresencaAgente[] {
  const projeto = presencas.filter((item) => item.projeto_id === projetoId)
  return maisRecentePorChave(projeto, (item) => `${item.projeto_id}:${item.agente}`)
    .sort((a, b) => a.agente.localeCompare(b.agente))
}

/** Cards em andamento atribuídos a agente continuam visíveis como parados sem sinal ativo. */
export function presencaDoCard(
  card: Card,
  presencas: PresencaAgente[],
): PresencaAgente | null {
  const agente = card.agente_atual
  if (card.coluna !== 'doing' || (agente !== 'claude' && agente !== 'codex' && agente !== 'antigravity')) {
    return null
  }
  const correspondente = presencas
    .filter((item) => item.projeto_id === card.projeto_id
      && item.agente === card.agente_atual
      && item.card_id === card.id)
    .sort(maisRecente)[0]
  return correspondente ?? {
    projeto_id: card.projeto_id,
    projeto_slug: '',
    agente: card.agente_atual,
    card_id: card.id,
    evento: '',
    ferramenta: null,
    arquivo: null,
    em: card.iniciado_em ?? card.criado_em,
    ativa: false,
  }
}
