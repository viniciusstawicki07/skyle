// SPDX-License-Identifier: AGPL-3.0-or-later
import { describe, expect, it } from 'vitest'
import { umCard } from '../test/apiFalsa.ts'
import type { PresencaAgente } from '../api/tipos.ts'
import { agruparPresencas, presencaDoCard, presencasDoProjeto } from './presenca.ts'

function sinal(campos: Partial<PresencaAgente> = {}): PresencaAgente {
  return {
    projeto_id: 1,
    projeto_slug: 'skyle',
    agente: 'claude',
    card_id: 1,
    evento: 'PostToolUse',
    ferramenta: 'Edit',
    arquivo: 'App.tsx',
    em: '2026-10-09T12:00:00Z',
    ativa: true,
    ...campos,
  }
}

describe('agruparPresencas', () => {
  it('mantém sessões por card e prefere a ativa antes da mais recente', () => {
    const ativa = sinal({ em: '2026-10-09T11:00:00Z' })
    const paradaMaisNova = sinal({ em: '2026-10-09T12:00:00Z', ativa: false })
    const outroCard = sinal({ card_id: 2, em: '2026-10-09T12:30:00Z' })

    expect(agruparPresencas([paradaMaisNova, outroCard, ativa])).toEqual([ativa, outroCard])
  })

  it('resume um agente por ilha e associa sinal somente ao card correspondente', () => {
    const card = umCard({ id: 44, projeto_id: 8, coluna: 'doing', agente_atual: 'codex' })
    const deOutroProjeto = sinal({ projeto_id: 1, agente: 'codex', card_id: 44 })
    const doProjetoEmOutroCard = sinal({ projeto_id: 8, agente: 'codex', card_id: 45, em: '2026-10-08T12:00:00Z' })
    const correspondente = sinal({ projeto_id: 8, agente: 'codex', card_id: 44 })

    expect(presencasDoProjeto([deOutroProjeto, doProjetoEmOutroCard, correspondente], 8)).toEqual([
      correspondente,
    ])
    expect(presencaDoCard(card, [deOutroProjeto, doProjetoEmOutroCard])).toMatchObject({
      ativa: false,
      agente: 'codex',
      evento: '',
    })
    expect(presencaDoCard(card, [deOutroProjeto, correspondente])).toBe(correspondente)
  })

  it('não atribui presença a um card fora de Em andamento ou sem agente', () => {
    const sinalDoCard = sinal()
    expect(presencaDoCard(umCard({ coluna: 'testing', agente_atual: 'claude' }), [sinalDoCard])).toBeNull()
    expect(presencaDoCard(umCard({ coluna: 'doing', agente_atual: null }), [sinalDoCard])).toBeNull()
  })
})
