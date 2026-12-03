// SPDX-License-Identifier: AGPL-3.0-or-later
import { eventoAlteraAguardando, eventoAlteraBug, eventoAlteraCard, eventoAlteraMarco, movimentoDoAgente } from './eventos.ts'
import { umEvento } from '../test/apiFalsa.ts'

describe('eventos incrementais', () => {
  it('identifica os recursos afetados por eventos de cards, bugs e marcos', () => {
    expect(eventoAlteraAguardando(umEvento({ tipo: 'skyle_done' }))).toBe(true)
    expect(eventoAlteraAguardando(umEvento({ tipo: 'skyle_start' }))).toBe(true)
    expect(eventoAlteraAguardando(umEvento({ tipo: 'card_editado' }))).toBe(false)
    expect(eventoAlteraMarco(umEvento({ tipo: 'card_editado' }))).toBe(true)
    expect(eventoAlteraCard(umEvento({ tipo: 'card_excluido', card_id: null }))).toBe(true)
    expect(eventoAlteraAguardando(umEvento({ tipo: 'card_excluido', card_id: null }))).toBe(true)
    expect(eventoAlteraMarco(umEvento({ tipo: 'card_excluido', card_id: null }))).toBe(true)
    expect(eventoAlteraBug(umEvento({ tipo: 'card_excluido', card_id: null }))).toBe(true)
    expect(eventoAlteraMarco(umEvento({ tipo: 'card_movido' }))).toBe(true)
    expect(eventoAlteraMarco(umEvento({ tipo: 'next_bug' }))).toBe(true)
    expect(eventoAlteraMarco(umEvento({ tipo: 'skyle_start' }))).toBe(true)
    expect(eventoAlteraMarco(umEvento({ tipo: 'skyle_done' }))).toBe(true)
    expect(eventoAlteraMarco(umEvento({ tipo: 'card_reordenado' }))).toBe(false)
    expect(eventoAlteraMarco(umEvento({ tipo: 'skyle_passo' }))).toBe(false)
    expect(eventoAlteraMarco(umEvento({ tipo: 'marco_editado' }))).toBe(true)
    expect(eventoAlteraBug(umEvento({ tipo: 'anexo_adicionado' }))).toBe(true)
    expect(eventoAlteraBug(umEvento({ tipo: 'projeto_editado' }))).toBe(false)
  })

  it('gera aviso curto para movimento feito por agente', () => {
    expect(movimentoDoAgente(umEvento({ ator: 'claude', tipo: 'card_movido', card_id: 42, texto: '#12 movido para Em testes' })))
      .toEqual({ id: 42, mensagem: 'Claude moveu #12 para Em testes' })
    expect(movimentoDoAgente(umEvento({ ator: 'codex', tipo: 'skyle_done', card_id: 19, texto: '#19 em testes: pronto para revisar' })))
      .toEqual({ id: 19, mensagem: 'Codex moveu #19 para Em testes' })
    expect(movimentoDoAgente(umEvento({ ator: 'voce', tipo: 'card_movido', card_id: 42, texto: '#12 movido para Em testes' }))).toBeNull()
  })
})
