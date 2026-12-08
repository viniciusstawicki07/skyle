// SPDX-License-Identifier: AGPL-3.0-or-later
// Antigravity como agente pronto (fase 28): autoria, presença no card e nomes nas listas.
import { describe, expect, it } from 'vitest'
import { umCard } from '../test/apiFalsa.ts'
import { autorDe } from './autores.ts'
import { presencaDoCard } from './presenca.ts'
import { NOME_AGENTE } from './statusAgentes.ts'
import { nomeDoAutor } from './tempo.ts'

describe('Antigravity', () => {
  it('tem cor e iniciais próprias, sem cair na paleta neutra dos agentes cadastrados', () => {
    expect(autorDe('antigravity')).toMatchObject({
      nome: 'Antigravity',
      inicial: 'AG',
      cor: 'var(--sk-antigravity)',
      fundo: 'var(--sk-antigravity-fundo)',
      texto: 'var(--sk-antigravity-texto)',
    })
    expect(autorDe('outro-agente').cor).toBe('var(--sk-stale)')
  })

  it('mostra o card em andamento como parado enquanto não chega sinal', () => {
    const card = umCard({ id: 7, projeto_id: 3, coluna: 'doing', agente_atual: 'antigravity' })
    expect(presencaDoCard(card, [])).toMatchObject({ agente: 'antigravity', card_id: 7, ativa: false })
  })

  it('aparece pelo nome no status de conexão e na autoria', () => {
    expect(NOME_AGENTE.antigravity).toBe('Antigravity')
    expect(nomeDoAutor('antigravity')).toBe('Antigravity')
  })
})
