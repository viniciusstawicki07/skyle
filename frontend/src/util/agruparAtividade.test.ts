// SPDX-License-Identifier: AGPL-3.0-or-later
import type { EventoAtividade } from '../api/tipos.ts'
import { agruparPorCard, parteDoEvento } from './agruparAtividade.ts'

function evento(id: number, tipo: string, texto: string, campos: Partial<EventoAtividade> = {}): EventoAtividade {
  return {
    id, projeto_id: 1, card_id: 13, ator: 'codex', tipo, texto,
    em: new Date(2026, 10, 24, 10, id).toISOString(),
    projeto_slug: 'catalogo-livros', projeto_nome: 'Catálogo de Livros', url: null,
    card_numero: 13, card_titulo: 'Corrigir o formulário', ...campos,
  }
}

describe('agruparPorCard', () => {
  it('junta criado, andamento, testes e commit do mesmo card numa linha, na ordem dos fatos', () => {
    const linhas = agruparPorCard([
      evento(4, 'commit_ligado', '#13 citado no commit 6b1698f: fix', { ator: 'sistema' }),
      evento(3, 'skyle_done', '#13 em testes: pronto'),
      evento(2, 'skyle_start', '#13 em andamento'),
      evento(1, 'card_criado', '#13 criado: Corrigir o formulário'),
    ])

    expect(linhas).toHaveLength(1)
    const [linha] = linhas
    expect(linha.tipo).toBe('card')
    if (linha.tipo !== 'card') return
    expect(linha.titulo).toBe('#13 Corrigir o formulário')
    expect(linha.recente.id).toBe(4)
    expect(linha.passos.map((passo) => passo.parte)).toEqual(['criado', 'andamento', 'testes', 'commit'])
    expect(linha.passos[3].texto).toBe('commit 6b1698f')
    expect(linha.passos[0].texto).toMatch(/^criado \d{2}:\d{2}$/)
  })

  it('mantém eventos soltos: card com um evento só, edições e eventos sem card', () => {
    const linhas = agruparPorCard([
      evento(3, 'card_editado', '#13 editado'),
      evento(2, 'skyle_done', '#13 em testes'),
      evento(1, 'tag_criada', 'Tag v1.0.0 criada', { card_id: null, card_numero: null }),
    ])
    expect(linhas.map((linha) => linha.tipo)).toEqual(['evento', 'evento', 'evento'])
  })

  it('reconhece as colunas do card_movido e a reabertura', () => {
    expect(parteDoEvento(evento(1, 'card_movido', '#13 movido para Concluído'))).toBe('concluido')
    expect(parteDoEvento(evento(1, 'card_movido', '#13 movido para Em testes'))).toBe('testes')
    expect(parteDoEvento(evento(1, 'card_movido', '#13 movido para A fazer'))).toBe('reaberto')
    expect(parteDoEvento(evento(1, 'card_reaberto', '#13 reaberto: falhou'))).toBe('reaberto')
    expect(parteDoEvento(evento(1, 'card_reordenado', '#13 reordenado'))).toBeNull()
  })
})
