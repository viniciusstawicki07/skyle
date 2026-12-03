// SPDX-License-Identifier: AGPL-3.0-or-later
// Literais técnicos existentes são explícitos; novos textos visíveis pertencem aos catálogos.
import { readFileSync, readdirSync } from 'node:fs'
import { resolve } from 'node:path'
import ts from 'typescript'
import { parse, TYPE } from '@formatjs/icu-messageformat-parser'
import { fileURLToPath } from 'node:url'

export function fontes(dir) {
  return readdirSync(dir, { withFileTypes: true }).flatMap(entrada => entrada.isDirectory()
    ? fontes(resolve(dir, entrada.name)) : [resolve(dir, entrada.name)])
    .filter(nome => /\.(ts|tsx)$/.test(nome) && !/\.test\.|[/\\]test[/\\]|[/\\]api[/\\](?:demo|tipos)/.test(nome))
}

export function literais(nome, texto) {
  const fonte = ts.createSourceFile(nome, texto, ts.ScriptTarget.Latest, true, nome.endsWith('tsx') ? ts.ScriptKind.TSX : ts.ScriptKind.TS)
  const encontrados = []
  function visitar(node) {
    const pai = node.parent
    const ehTexto = ts.isJsxText(node)
    if (ehTexto || ts.isStringLiteral(node) || ts.isNoSubstitutionTemplateLiteral(node) || ts.isTemplateExpression(node)) {
      const chave = (ts.isPropertyAssignment(pai) || ts.isPropertySignature(pai)) && pai.name === node
      const modulo = ts.isImportDeclaration(pai) || ts.isExportDeclaration(pai) || ts.isLiteralTypeNode(pai)
      const traducao = ts.isCallExpression(pai) && pai.expression.getText(fonte) === 't' && pai.arguments[0] === node
      const mensagem = ts.isJsxAttribute(pai) && pai.name.text === 'chave'
        && pai.parent.parent.tagName?.getText(fonte) === 'Mensagem'
      const atributo = ts.isJsxExpression(pai) ? pai.parent : pai
      const tecnico = ts.isJsxAttribute(atributo) && ['className', 'id', 'name', 'type', 'value', 'role', 'aria-labelledby', 'aria-describedby', 'tabIndex'].includes(atributo.name.text)
      if (!chave && !modulo && !traducao && !mensagem && !tecnico) {
        const valor = ts.isTemplateExpression(node)
          ? node.head.text + node.templateSpans.map((p, i) => `{p${i}}${p.literal.text}`).join('')
          : node.text
        if (/\p{L}/u.test(valor)) encontrados.push({ valor: ehTexto ? valor.trim() : valor, jsx: ehTexto, linha: fonte.getLineAndCharacterOfPosition(node.getStart(fonte)).line + 1 })
      }
    }
    ts.forEachChild(node, visitar)
  }
  visitar(fonte)
  return encontrados
}

export function parametrosDaMensagem(texto) {
  const parametros = new Set()
  if (!/\{\w+,\s*(?:plural|select|selectordinal|number|date|time)[,}]/.test(texto)) {
    for (const match of texto.matchAll(/\{(\w+)\}/g)) parametros.add(match[1])
    return [...parametros].sort()
  }
  function visitar(elementos) {
    for (const elemento of elementos) {
      if (![TYPE.literal, TYPE.pound].includes(elemento.type)) parametros.add(elemento.value)
      if (elemento.options) for (const opcao of Object.values(elemento.options)) visitar(opcao.value)
      if (elemento.children) visitar(elemento.children)
    }
  }
  visitar(parse(texto, { ignoreTag: true }))
  return [...parametros].sort()
}

export function verificarCatalogos(catalogos, referencia = 'pt-BR') {
  const erros = []
  const chaves = Object.keys(catalogos[referencia]).sort()
  for (const [idioma, catalogo] of Object.entries(catalogos)) {
    if (JSON.stringify(Object.keys(catalogo).sort()) !== JSON.stringify(chaves)) erros.push(idioma + ': chaves divergentes')
    for (const chave of chaves) {
      const texto = catalogo[chave]
      if (/^m[0-9a-f]{10}$/.test(chave)) erros.push(chave + ': chave por hash')
      if (typeof texto !== 'string' || !texto.trim()) { erros.push(idioma + ': ' + chave); continue }
      try {
        if (JSON.stringify(parametrosDaMensagem(texto)) !== JSON.stringify(parametrosDaMensagem(catalogos[referencia][chave]))) erros.push(idioma + ': parâmetros de ' + chave)
      } catch { erros.push(idioma + ': ICU inválido em ' + chave) }
    }
  }
  return erros
}

/** Referências em código de produção, incluindo mapas usados por t(chave). */
export function chavesReferenciadas(nome, texto, conhecidas = []) {
  const catalogo = new Set(conhecidas)
  const usadas = new Set()
  const fonte = ts.createSourceFile(nome, texto, ts.ScriptTarget.Latest, true, nome.endsWith('tsx') ? ts.ScriptKind.TSX : ts.ScriptKind.TS)
  function visitar(node) {
    if (ts.isStringLiteralLike(node)) {
      const pai = node.parent
      const chamada = ts.isCallExpression(pai) && pai.expression.getText(fonte) === 't' && pai.arguments[0] === node
      const atributo = ts.isJsxExpression(pai) ? pai.parent : pai
      const mensagem = ts.isJsxAttribute(atributo) && atributo.name.text === 'chave'
        && atributo.parent.parent.tagName?.getText(fonte) === 'Mensagem'
      const tecnico = ts.isImportDeclaration(pai) || ts.isExportDeclaration(pai) || ts.isLiteralTypeNode(pai)
        || (ts.isPropertyAssignment(pai) && pai.name === node)
      if (chamada || mensagem || (!tecnico && catalogo.has(node.text))) usadas.add(node.text)
    }
    ts.forEachChild(node, visitar)
  }
  visitar(fonte)
  return usadas
}

export function referenciasEmFontes(raiz, catalogos) {
  const conhecidas = Object.keys(Object.assign({}, ...Object.values(catalogos)))
  return new Set(fontes(raiz).flatMap(nome => [...chavesReferenciadas(nome, readFileSync(nome, 'utf8'), conhecidas)]))
}

export function verificarUso(catalogos, referencias) {
  const erros = []
  for (const [idioma, catalogo] of Object.entries(catalogos)) {
    for (const chave of Object.keys(catalogo)) if (!referencias.has(chave)) erros.push(`${idioma}: chave sem uso: ${chave}`)
    for (const chave of referencias) if (!Object.hasOwn(catalogo, chave)) erros.push(`${idioma}: chave referenciada ausente: ${chave}`)
  }
  return erros
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const raiz = fileURLToPath(new URL('..', import.meta.url))
  const pasta = resolve(raiz, 'src/i18n')
  const catalogos = Object.fromEntries(readdirSync(pasta).filter(n => /^[a-z]{2}(?:-[A-Z]{2})?\.json$/.test(n))
    .map(n => [n.slice(0, -5), JSON.parse(readFileSync(resolve(pasta, n), 'utf8'))]))
  const fontesDaInterface = resolve(raiz, 'src')
  const erros = [...verificarCatalogos(catalogos), ...verificarUso(catalogos, referenciasEmFontes(fontesDaInterface, catalogos)),
    ...verificar(fontesDaInterface, JSON.parse(readFileSync(resolve(pasta, 'literais-tecnicos.json'), 'utf8')))]
  if (erros.length) { console.error(erros.join('\n')); process.exitCode = 1 }
  else console.log('Mensagens: chaves semânticas, parâmetros, ICU, referências e textos fixos válidos; nenhuma chave sem uso.')
}

export function verificar(raiz, permitidos) {
  const tecnicos = new Set(permitidos)
  const marca = new Set(['skyle', 'Claude Code', 'Codex', 'CHANGELOG', 'SKYLE_TOKEN', '/mcp', 'v'])
  return fontes(raiz).flatMap(nome => literais(nome, readFileSync(nome, 'utf8'))
    .filter(item => item.jsx ? !marca.has(item.valor) : !tecnicos.has(item.valor))
    .map(item => `${nome}:${item.linha}: ${item.valor}`))
}
