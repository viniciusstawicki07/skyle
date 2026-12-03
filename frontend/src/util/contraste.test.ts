// SPDX-License-Identifier: AGPL-3.0-or-later
// Contraste AA dos tokens nos dois temas e paridade entre tokens.json e tokens.css (fase 16).

import tokensCss from '../../../docs/marca/tokens.css?raw'
import tokensJson from '../../../docs/marca/tokens.json?raw'
import { contraste } from './contraste.ts'

type Tema = 'claro' | 'escuro'
type Par = [string, string]
interface ValorTema {
  claro: string
  escuro: string
}
interface Tokens {
  tema: Record<string, Record<string, ValorTema> | string>
  contraste: { minimo: { texto: number; componentes: number }; texto: Par[]; componentes: Par[] }
}

const tokens = JSON.parse(tokensJson) as Tokens
const grupos = Object.values(tokens.tema).filter(
  (grupo): grupo is Record<string, ValorTema> => typeof grupo === 'object',
)
const todos: Record<string, ValorTema> = Object.assign({}, ...grupos)

function cor(nome: string, tema: Tema): string {
  const valor = todos[nome]?.[tema]
  if (!valor) throw new Error(`token sem valor no tema ${tema}: ${nome}`)
  return valor
}

/** Declarações `--sk-*` do primeiro bloco `seletor { ... }` a partir de `desde`. */
function bloco(seletor: string, desde = 0): Record<string, string> {
  const inicio = tokensCss.indexOf(`${seletor} {`, desde)
  if (inicio < 0) throw new Error(`bloco ausente: ${seletor}`)
  const fim = tokensCss.indexOf('}', inicio)
  const declaracoes: Record<string, string> = {}
  for (const [, nome, valor] of tokensCss.slice(inicio, fim).matchAll(/--sk-([\w-]+):\s*([^;]+);/g)) {
    declaracoes[nome] = valor.trim()
  }
  return declaracoes
}

describe('contraste AA dos tokens', () => {
  for (const tema of ['claro', 'escuro'] as const) {
    it.each(tokens.contraste.texto)(`texto ${tema}: %s sobre %s`, (frente, fundo) => {
      expect(contraste(cor(frente, tema), cor(fundo, tema))).toBeGreaterThanOrEqual(tokens.contraste.minimo.texto)
    })
    it.each(tokens.contraste.componentes)(`componente ${tema}: %s sobre %s`, (frente, fundo) => {
      expect(contraste(cor(frente, tema), cor(fundo, tema))).toBeGreaterThanOrEqual(
        tokens.contraste.minimo.componentes,
      )
    })
  }

  it('calcula o contraste como o WCAG', () => {
    expect(contraste('#000000', '#FFFFFF')).toBeCloseTo(21, 5)
    expect(contraste('#777777', '#FFFFFF')).toBeCloseTo(4.48, 2)
  })
})

describe('tokens.css confere com o tokens.json', () => {
  // O claro dos estados e das sombras já vem do bloco de marca no começo do arquivo.
  const claro = { ...bloco(':root'), ...bloco(':root', tokensCss.indexOf('/* ---- Tema')) }
  const escuro = bloco(':root[data-tema="escuro"]')

  it.each(Object.entries(todos))('--sk-%s', (nome, valor) => {
    expect(escuro[nome]).toBe(valor.escuro)
    expect(claro[nome]).toBe(valor.claro)
  })
})
