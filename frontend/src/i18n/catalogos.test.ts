// SPDX-License-Identifier: AGPL-3.0-or-later
/// <reference types="node" />
import { resolve } from 'node:path'
import { describe, expect, it } from 'vitest'
import portugues from './pt-BR.json'
import ingles from './en.json'
import tecnicos from './literais-tecnicos.json'
// @ts-expect-error O verificador também roda como módulo Node, sem pipeline TypeScript.
import { verificar, literais, verificarCatalogos, chavesReferenciadas, referenciasEmFontes, verificarUso } from '../../scripts/verificar-mensagens.mjs'

describe('catálogos da interface', () => {
  it('exige as mesmas chaves, valores não vazios e parâmetros nos dois idiomas', () => {
    expect(Object.keys(ingles).sort()).toEqual(Object.keys(portugues).sort())
    expect(verificarCatalogos({ 'pt-BR': portugues, en: ingles })).toEqual([])
    for (const chave of Object.keys(portugues) as Array<keyof typeof portugues>) {
      expect(ingles[chave].trim(), chave).not.toBe('')
    }
  })

  it('rejeita texto fixo novo fora dos arquivos de mensagens', () => {
    expect(verificar(resolve('src'), tecnicos)).toEqual([])
  })

  it('não admite chaves sem uso nem referências ausentes nos catálogos', () => {
    const catalogos = { 'pt-BR': portugues, en: ingles }
    expect(verificarUso(catalogos, referenciasEmFontes(resolve('src'), catalogos))).toEqual([])
  })

  it('detecta chamadas, Mensagem e mapas dinâmicos, ignorando comentários e tipos', () => {
    const fonte = `
      const nomes = { pt: 'idioma.portugues' };
      t(nomes.pt); t('tela.titulo');
      <Mensagem chave="tela.ajuda" />;
      <Mensagem chave={'tela.aviso'} />;
      // t('comentario');
      type Estado = 'somente.tipo';
    `
    const usadas = chavesReferenciadas('Tela.tsx', fonte, ['idioma.portugues', 'comentario', 'somente.tipo'])
    expect([...usadas].sort()).toEqual(['idioma.portugues', 'tela.ajuda', 'tela.aviso', 'tela.titulo'])
  })

  it('reprova uma chave órfã em cada idioma e uma referência desconhecida', () => {
    const catalogos = { 'pt-BR': { usada: 'Olá', orfa: 'Antiga' }, en: { usada: 'Hello', orfa: 'Old' } }
    expect(verificarUso(catalogos, new Set(['usada', 'ausente']))).toEqual([
      'pt-BR: chave sem uso: orfa', 'pt-BR: chave referenciada ausente: ausente',
      'en: chave sem uso: orfa', 'en: chave referenciada ausente: ausente',
    ])
  })

  it('reconhece texto em JSX, atributos, callbacks e templates interpolados', () => {
    const fonte = "<button title=\"New tooltip\" onClick={() => alert('New warning')}>New label {`New value: ${valor}`}</button>"
    const valores = literais('exemplo.tsx', fonte).map((item: { valor: string }) => item.valor)
    expect(valores).toEqual(expect.arrayContaining(['New tooltip', 'New warning', 'New label', 'New value: {p0}']))
    for (const valor of valores) expect(tecnicos).not.toContain(valor)
  })

})
