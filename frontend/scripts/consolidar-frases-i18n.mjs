// SPDX-License-Identifier: AGPL-3.0-or-later
// Consolida sequências JSX sem alterar a marcação dos valores em destaque.
import { readFileSync, writeFileSync, readdirSync } from 'node:fs'
import { resolve, relative, dirname, basename } from 'node:path'
import ts from 'typescript'

const raiz = resolve('src')
const idiomas = ['pt-BR', 'en']
const catalogos = Object.fromEntries(idiomas.map(l => [l, JSON.parse(readFileSync(`src/i18n/${l}.json`, 'utf8'))]))
const inline = new Set(['strong', 'span', 'code', 'time', 'em', 'a', 'kbd', 'b', 'small', 'i'])
function arquivos(dir) { return readdirSync(dir, { withFileTypes: true }).flatMap(e => e.isDirectory() ? arquivos(resolve(dir, e.name)) : [resolve(dir, e.name)]) }
function textoJsx(texto) {
  const linhas = texto.split(/\r\n|\n|\r/)
  let ultima = 0
  linhas.forEach((l, i) => { if (/\S/.test(l)) ultima = i })
  return linhas.map((l, i) => {
    let limpa = l.replaceAll('\t', ' ')
    if (i) limpa = limpa.trimStart()
    if (i !== linhas.length - 1) limpa = limpa.trimEnd()
    return limpa ? limpa + (i !== ultima ? ' ' : '') : ''
  }).join('')
}
let total = 0
for (const nome of arquivos(raiz).filter(n => n.endsWith('.tsx') && !/\.test\.|[/\\](?:test|i18n)[/\\]/.test(n))) {
  let texto = readFileSync(nome, 'utf8')
  const fonte = ts.createSourceFile(nome, texto, ts.ScriptTarget.Latest, true, ts.ScriptKind.TSX)
  const trocas = []
  let rico = false
  const prefixo = 'frases.' + basename(nome, '.tsx').replace(/^(?:Tela|Secao|Aba)/, '').replace(/^./, l => l.toLowerCase())
  function visitar(node) {
    if (ts.isJsxElement(node) || ts.isJsxFragment(node)) {
      const filhos = node.children
      const significativos = filhos.filter(f => !ts.isJsxText(f) || /\S/.test(f.text))
      const expressoes = significativos.filter(ts.isJsxExpression)
      const traducaoDireta = expr => expr && (ts.isCallExpression(expr) && expr.expression.getText(fonte) === 't'
        || ts.isBinaryExpression(expr) && expr.operatorToken.kind === ts.SyntaxKind.PlusToken && (traducaoDireta(expr.left) || traducaoDireta(expr.right)))
      const contemT = expressoes.some(f => traducaoDireta(f.expression))
      const permitidos = filhos.every(f => ts.isJsxText(f) || ts.isJsxExpression(f)
        || ts.isJsxElement(f) && inline.has(f.openingElement.tagName.getText(fonte)))
      if (significativos.length > 1 && contemT && permitidos) {
        const parametros = {}
        const mensagens = Object.fromEntries(idiomas.map(l => [l, '']))
        let temElemento = false
        function temJsx(expr) {
          if (ts.isJsxElement(expr) || ts.isJsxSelfClosingElement(expr)) return true
          let resultado = false
          ts.forEachChild(expr, filho => { resultado ||= temJsx(filho) })
          return resultado
        }
        function parametro(codigo, sugestao) {
          let chave = sugestao?.replace(/[^a-zA-Z0-9]/g, '') || 'valor'
          chave = chave.charAt(0).toLowerCase() + chave.slice(1)
          if (!/^[a-zA-Z]/.test(chave)) chave = 'valor'
          const base = chave
          let indice = 2
          while (Object.hasOwn(parametros, chave) && parametros[chave] !== codigo) chave = base + indice++
          parametros[chave] = codigo
          return '{' + chave + '}'
        }
        function sugestao(expr) {
          if (ts.isIdentifier(expr)) return expr.text
          if (ts.isPropertyAccessExpression(expr)) return expr.name.text
          if (ts.isCallExpression(expr) && ts.isIdentifier(expr.expression)) return expr.expression.text + (expr.arguments[0] ? sugestao(expr.arguments[0]) ?? '' : '')
          return undefined
        }
        function expressao(expr) {
          if (ts.isCallExpression(expr) && expr.expression.getText(fonte) === 't' && ts.isStringLiteral(expr.arguments[0])) {
            const chave = expr.arguments[0].text
            const valores = {}
            const objeto = expr.arguments[1]
            if (objeto && !ts.isObjectLiteralExpression(objeto)) return null
            for (const prop of objeto?.properties ?? []) {
              if (!ts.isPropertyAssignment(prop)) return null
              valores[prop.name.getText(fonte)] = parametro(prop.initializer.getText(fonte), sugestao(prop.initializer))
            }
            return Object.fromEntries(idiomas.map(l => [l, catalogos[l][chave]?.replace(/\{(\w+)\}/g, (token, k) => valores[k] ?? token)]))
          }
          if (ts.isStringLiteral(expr) && !/\p{L}/u.test(expr.text)) return Object.fromEntries(idiomas.map(l => [l, expr.text]))
          if (ts.isBinaryExpression(expr) && expr.operatorToken.kind === ts.SyntaxKind.PlusToken) {
            const a = expressao(expr.left), b = expressao(expr.right)
            if (a && b) return Object.fromEntries(idiomas.map(l => [l, a[l] + b[l]]))
          }
          const valor = parametro(expr.getText(fonte), sugestao(expr))
          temElemento ||= temJsx(expr)
          return Object.fromEntries(idiomas.map(l => [l, valor]))
        }
        let valido = true
        for (const filho of filhos) {
          let partes
          if (ts.isJsxText(filho)) partes = Object.fromEntries(idiomas.map(l => [l, textoJsx(filho.text)]))
          else if (ts.isJsxExpression(filho)) partes = filho.expression ? expressao(filho.expression) : Object.fromEntries(idiomas.map(l => [l, '']))
          else {
            temElemento = true
            const valor = parametro(filho.getText(fonte), filho.openingElement.tagName.getText(fonte) === 'a' ? 'link' : filho.openingElement.tagName.getText(fonte) === 'code' ? 'codigo' : 'destaque')
            partes = Object.fromEntries(idiomas.map(l => [l, valor]))
          }
          if (!partes || idiomas.some(l => typeof partes[l] !== 'string')) { valido = false; break }
          for (const l of idiomas) mensagens[l] += partes[l]
        }
        if (valido) {
          for (const l of idiomas) mensagens[l] = mensagens[l].replace(/\s+/g, ' ').trim()
          const palavras = mensagens['pt-BR'].replace(/\{[^}]*\}/g, '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').match(/[a-zA-Z]+/g) ?? ['valores']
          let quantidade = Math.min(8, palavras.length)
          const sufixo = n => palavras.slice(0, n).map((p, i) => i ? p[0].toUpperCase() + p.slice(1) : p[0].toLowerCase() + p.slice(1)).join('')
          let chave = prefixo + '.' + sufixo(quantidade)
          while (catalogos['pt-BR'][chave] && catalogos['pt-BR'][chave] !== mensagens['pt-BR'] && quantidade < palavras.length) chave = prefixo + '.' + sufixo(++quantidade)
          if (catalogos['pt-BR'][chave] && catalogos['pt-BR'][chave] !== mensagens['pt-BR']) {
            chave += '.' + Object.keys(parametros).join('E')
          }
          if (catalogos['pt-BR'][chave] && catalogos['pt-BR'][chave] !== mensagens['pt-BR']) throw new Error(chave)
          for (const l of idiomas) catalogos[l][chave] = mensagens[l]
          const objeto = Object.entries(parametros).map(([k, v]) => k + ': ' + v).join(', ')
          const valor = temElemento
            ? `<Mensagem chave=${JSON.stringify(chave)} parametros={{ ${objeto} }} />`
            : `{t(${JSON.stringify(chave)}, { ${objeto} })}`
          trocas.push({ inicio: (node.openingElement ?? node.openingFragment).end, fim: (node.closingElement ?? node.closingFragment).pos, valor })
          rico ||= temElemento
          total++
          return
        }
      }
    }
    ts.forEachChild(node, visitar)
  }
  visitar(fonte)
  for (const troca of trocas.sort((a, b) => b.inicio - a.inicio)) texto = texto.slice(0, troca.inicio) + troca.valor + texto.slice(troca.fim)
  if (rico) {
    const caminho = relative(dirname(nome), resolve('src/i18n/Mensagem.tsx')).replaceAll('\\', '/')
    if (!texto.includes('import { Mensagem }')) texto = `import { Mensagem } from '${caminho.startsWith('.') ? caminho : './' + caminho}'\n` + texto
  }
  if (trocas.length) writeFileSync(nome, texto)
}
for (const l of idiomas) writeFileSync(`src/i18n/${l}.json`, JSON.stringify(catalogos[l], null, 2) + '\n')
console.log(total + ' frases consolidadas')
