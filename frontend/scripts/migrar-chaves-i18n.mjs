// SPDX-License-Identifier: AGPL-3.0-or-later
// Migração explícita e idempotente: o manifesto congela os nomes semânticos.
import { readFileSync, writeFileSync, readdirSync, existsSync } from 'node:fs'
import { resolve, relative, basename } from 'node:path'
import { fileURLToPath } from 'node:url'
import ts from 'typescript'

const padraoAntigo = /^m[0-9a-f]{10}$/
const ler = nome => JSON.parse(readFileSync(nome, 'utf8'))
const gravar = (nome, valor) => writeFileSync(nome, JSON.stringify(valor, null, 2) + '\n')
function arquivos(pasta) {
  return readdirSync(pasta, { withFileTypes: true }).flatMap(item => item.isDirectory()
    ? arquivos(resolve(pasta, item.name)) : [resolve(pasta, item.name)])
}
function chamadas(nome, texto) {
  const fonte = ts.createSourceFile(nome, texto, ts.ScriptTarget.Latest, true,
    nome.endsWith('tsx') ? ts.ScriptKind.TSX : ts.ScriptKind.TS)
  const resultado = []
  function visitar(node) {
    if (ts.isCallExpression(node) && node.expression.getText(fonte) === 't'
      && ts.isStringLiteral(node.arguments[0])) {
      resultado.push({ chave: node.arguments[0].text, inicio: node.arguments[0].getStart(fonte), fim: node.arguments[0].end })
    }
    ts.forEachChild(node, visitar)
  }
  visitar(fonte)
  return resultado
}
function tela(nome) {
  const limpo = nome.replaceAll('\\', '/')
  const base = basename(nome).replace(/\.(test\.)?tsx?$/, '').replace(/^(?:Tela|Secao|Aba)/, '')
  const rotulo = base.charAt(0).toLowerCase() + base.slice(1)
  if (limpo.includes('/configuracoes/')) return 'configuracoes.' + rotulo
  if (limpo.includes('/projeto/')) return 'projeto.' + rotulo
  if (/Estatisticas/.test(base)) return 'estatisticas.' + rotulo
  if (limpo.includes('/telas/')) return rotulo
  if (limpo.includes('/componentes/')) return 'componentes.' + rotulo
  return 'comum.' + rotulo
}

export function gerarMapa(raiz) {
  const caminho = resolve(raiz, 'src/i18n/migracao-chaves.json')
  if (existsSync(caminho)) throw new Error('O manifesto existente é estável e não deve ser regenerado.')
  const portugues = ler(resolve(raiz, 'src/i18n/pt-BR.json'))
  const usos = new Map()
  for (const nome of arquivos(resolve(raiz, 'src')).filter(n => /\.(ts|tsx)$/.test(n) && !n.includes('.test.'))) {
    for (const item of chamadas(nome, readFileSync(nome, 'utf8'))) {
      if (!usos.has(item.chave)) usos.set(item.chave, new Set())
      usos.get(item.chave).add(tela(nome))
    }
  }
  const ocupadas = new Set(Object.keys(portugues).filter(k => !padraoAntigo.test(k)))
  const mapa = {}
  for (const [antiga, mensagem] of Object.entries(portugues)) {
    if (!padraoAntigo.test(antiga)) continue
    const locais = [...(usos.get(antiga) ?? [])]
    const prefixo = locais.length === 1 ? locais[0] : locais.length > 1 && locais.every(l => l.startsWith('estatisticas.')) ? 'estatisticas.comum' : 'comum'
    const palavras = mensagem.replace(/\{[^}]*\}/g, ' ').normalize('NFD').replace(/[\u0300-\u036f]/g, '').match(/[a-zA-Z][a-zA-Z0-9]*/g) ?? ['valor']
    const camel = partes => partes.map((p, i) => i ? p[0].toUpperCase() + p.slice(1).toLowerCase() : p.toLowerCase()).join('')
    let limite = Math.min(9, palavras.length)
    let nova = prefixo + '.' + camel(palavras.slice(0, limite)) + '.texto'
    while (ocupadas.has(nova) && limite < palavras.length) nova = prefixo + '.' + camel(palavras.slice(0, ++limite)) + '.texto'
    if (ocupadas.has(nova)) {
      const formato = mensagem.startsWith(' ') && mensagem.endsWith(' ') ? 'fragmento'
        : mensagem.startsWith(' ') ? 'sufixo' : mensagem.endsWith(' ') ? 'prefixo'
        : mensagem.includes(' · ') ? 'detalhe' : mensagem.includes('{') ? 'comValores'
        : mensagem.endsWith('?') ? 'pergunta' : 'rotulo'
      nova = prefixo + '.' + camel(palavras) + '.' + formato
    }
    if (ocupadas.has(nova)) throw new Error('Colisão semântica: ' + nova)
    mapa[antiga] = nova
    ocupadas.add(nova)
  }
  gravar(caminho, { versao: 1, chaves: mapa })
  return mapa
}

export function migrar(raiz, mapa, aplicar = false) {
  const planos = []
  let traducoes = 0
  for (const nome of arquivos(resolve(raiz, 'src/i18n')).filter(n => /(?:^|[/\\])[a-z]{2}(?:-[A-Z]{2})?\.json$/.test(n))) {
    const antes = ler(nome)
    const depois = {}
    for (const [antiga, valor] of Object.entries(antes)) {
      const nova = mapa[antiga] ?? antiga
      if (Object.hasOwn(depois, nova)) throw new Error('Chave duplicada: ' + nova)
      depois[nova] = valor
      if (nova !== antiga) traducoes++
    }
    for (const [antiga, valor] of Object.entries(antes)) {
      if (JSON.stringify(depois[mapa[antiga] ?? antiga]) !== JSON.stringify(valor)) {
        throw new Error('Tradução alterada: ' + antiga)
      }
    }
    planos.push({ nome, texto: JSON.stringify(depois, null, 2) + '\n' })
  }
  let referencias = 0
  for (const nome of arquivos(resolve(raiz, 'src')).filter(n => /\.(ts|tsx)$/.test(n))) {
    let texto = readFileSync(nome, 'utf8')
    const trocas = chamadas(nome, texto).filter(c => mapa[c.chave])
    for (const troca of trocas.sort((a, b) => b.inicio - a.inicio)) {
      texto = texto.slice(0, troca.inicio) + JSON.stringify(mapa[troca.chave]) + texto.slice(troca.fim)
    }
    if (trocas.length) planos.push({ nome, texto })
    referencias += trocas.length
  }
  if (aplicar) for (const plano of planos) writeFileSync(plano.nome, plano.texto)
  return { traducoes, referencias, arquivos: planos.length, semPerdas: true }
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const raiz = fileURLToPath(new URL('..', import.meta.url))
  const mapa = process.argv.includes('--gerar') ? gerarMapa(raiz) : ler(resolve(raiz, 'src/i18n/migracao-chaves.json')).chaves
  console.log(migrar(raiz, mapa, process.argv.includes('--apply')))
  if (!process.argv.includes('--apply')) console.log('Simulação; use --apply para gravar.')
}
