// SPDX-License-Identifier: AGPL-3.0-or-later
/// <reference types="node" />
import { mkdtempSync, mkdirSync, readFileSync, writeFileSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { describe, expect, it } from 'vitest'
// @ts-expect-error A migração é um programa Node independente do build do navegador.
import { migrar } from '../../scripts/migrar-chaves-i18n.mjs'
import manifesto from './migracao-chaves.json'

describe('migração automática de chaves', () => {
  it('preserva o manifesto histórico com destinos semânticos únicos, inclusive de mensagens aposentadas', () => {
    const destinos = Object.values(manifesto.chaves)
    expect(new Set(destinos).size).toBe(destinos.length)
    for (const [antiga, destino] of Object.entries(manifesto.chaves)) {
      expect(antiga).toMatch(/^m[0-9a-f]{10}$/)
      expect(destino).toMatch(/^[a-zA-Z][\w]*(?:\.[\w]+)+$/)
    }
  })

  it('migra sem alterar traduções nem literais técnicos e é idempotente', () => {
    const raiz = mkdtempSync(join(tmpdir(), 'skyle-i18n-'))
    try {
      mkdirSync(join(raiz, 'src/i18n'), { recursive: true })
      const mensagens = { m123456789a: 'Olá {nome}: não perder espaços! ', outro: 'Já semântico' }
      for (const idioma of ['pt-BR', 'en']) writeFileSync(join(raiz, `src/i18n/${idioma}.json`), JSON.stringify(mensagens))
      const fonte = "const protocolo = 'm123456789a'; const frase = t('m123456789a', { nome: 'Ada' })"
      writeFileSync(join(raiz, 'src/Tela.tsx'), fonte)
      const mapa = { m123456789a: 'tela.saudacao' }
      const antes = readFileSync(join(raiz, 'src/Tela.tsx'), 'utf8')
      expect(migrar(raiz, mapa, false).traducoes).toBe(2)
      expect(readFileSync(join(raiz, 'src/Tela.tsx'), 'utf8')).toBe(antes)
      expect(migrar(raiz, mapa, true).semPerdas).toBe(true)
      const catalogo = JSON.parse(readFileSync(join(raiz, 'src/i18n/en.json'), 'utf8'))
      expect(catalogo['tela.saudacao']).toBe(mensagens.m123456789a)
      const resultado = readFileSync(join(raiz, 'src/Tela.tsx'), 'utf8')
      expect(resultado).toContain("const protocolo = 'm123456789a'")
      expect(resultado).toContain('t("tela.saudacao"')
      expect(migrar(raiz, mapa, true).referencias).toBe(0)
    } finally { rmSync(raiz, { recursive: true, force: true }) }
  })
})
