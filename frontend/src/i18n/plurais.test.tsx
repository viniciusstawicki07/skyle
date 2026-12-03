// SPDX-License-Identifier: AGPL-3.0-or-later
import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { IntlMessageFormat } from 'intl-messageformat'
import { parse, TYPE, type MessageFormatElement } from '@formatjs/icu-messageformat-parser'
import { CATALOGOS, escolherIdioma, t, usaIcu } from './idioma.ts'
import { Mensagem } from './Mensagem.tsx'

describe('frases inteiras e plurais', () => {
  it.each([0, 1, 23])('formata %i dias, passos, cards e chamadas em inglês', count => {
    escolherIdioma('en')
    expect(t('frases.filtroPeriodo.dias', { dias: count })).toBe(`${count} ${count === 1 ? 'day' : 'days'}`)
    expect(t('frases.cartaoKanban.passos', { length: 0, length2: count })).toBe(`0/${count} ${count === 1 ? 'step' : 'steps'}`)
    expect(t('frases.resumoEstatisticas.cards', { valor: count })).toBe(`${count} ${count === 1 ? 'card' : 'cards'}`)
    expect(t('estatisticas.estatisticasGerais.chamadas.texto', { p0: 'Codex', count }))
      .toBe(`Codex · ${count} ${count === 1 ? 'call' : 'calls'}`)
  })

  it.each([0, 1, 23])('formata %i em português, inclusive o zero plural', count => {
    escolherIdioma('pt-BR')
    expect(t('frases.filtroPeriodo.dias', { dias: count })).toBe(`${count} ${count === 1 ? 'dia' : 'dias'}`)
    expect(t('frases.resumoEstatisticas.cards', { valor: count })).toBe(`${count} ${count === 1 ? 'card' : 'cards'}`)
  })

  it('preserva destaque, não interpreta HTML e não imprime false em parâmetros opcionais', () => {
    escolherIdioma('en')
    render(<Mensagem chave="frases.barraTempo.ativo" parametros={{ destaque: <strong>1 min</strong> }} />)
    expect(screen.getByText('1 min').tagName).toBe('STRONG')
    expect(document.body.textContent).toContain('Active 1 min')
    expect(t('frases.resumoEstatisticas.cardCards', { valor: 1, custoEmDolares: '$1.00', valor2: false })).not.toContain('false')
  })

  it.each([0, 1, 23])('valida todas as mensagens ICU nos dois idiomas com quantidade %i', count => {
    for (const [idioma, catalogo] of Object.entries(CATALOGOS)) {
      for (const [chave, mensagem] of Object.entries(catalogo)) {
        if (!usaIcu(mensagem)) continue
        const valores: Record<string, string | number> = {}
        function coletar(elementos: MessageFormatElement[]) {
          for (const elemento of elementos) {
            if (elemento.type === TYPE.plural) {
              valores[elemento.value] = count
              for (const opcao of Object.values(elemento.options)) coletar(opcao.value)
            } else if (elemento.type === TYPE.select) {
              valores[elemento.value] = 'other'
              for (const opcao of Object.values(elemento.options)) coletar(opcao.value)
            } else if (elemento.type !== TYPE.literal && elemento.type !== TYPE.pound && elemento.type !== TYPE.tag) valores[elemento.value] ??= 'valor'
          }
        }
        coletar(parse(mensagem, { ignoreTag: true }))
        expect(() => new IntlMessageFormat(mensagem, idioma, undefined, { ignoreTag: true }).format(valores), chave).not.toThrow()
      }
    }
  })
})
