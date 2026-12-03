// SPDX-License-Identifier: AGPL-3.0-or-later
import { idiomaAtual, mensagensDinamicas } from '../i18n/idioma.ts'
import { Children, cloneElement, isValidElement, useState, type ReactElement, type ReactNode } from 'react'

type Elemento = ReactElement<Record<string, unknown>>
const elementos = (valor: ReactNode) => Children.toArray(valor).filter(isValidElement) as Elemento[]

function valorDaCelula(valor: unknown): string | number | null {
  if (valor === null || valor === undefined || typeof valor === 'boolean') return null
  if (typeof valor === 'string' || typeof valor === 'number') return valor
  if (Array.isArray(valor)) return valor.map(valorDaCelula).join(' ')
  if (!isValidElement(valor)) return null
  const props = valor.props as Record<string, unknown>
  if ('data-ordem' in props) return props['data-ordem'] as string | number | null
  // Os indicadores antigos continuam ordenáveis dentro dos detalhes complementares.
  for (const campo of ['tempo', 'tokens', 'eficiencia']) {
    const dado = props[campo] as Record<string, unknown> | undefined
    if (dado) return (dado.ativo ?? dado.saida ?? dado.mediana_tempo_ativo_segundos ?? null) as number | null
  }
  return valorDaCelula(props.valor ?? props.children)
}

const colacao = mensagensDinamicas(() => (new Intl.Collator(idiomaAtual(), { numeric: true, sensitivity: 'base' })
))

/** Valores ausentes ficam no fim nas duas direções; empates preservam a ordem. */
export function TabelaEstatisticas({ children }: { children: ReactNode }) {
  const [ordem, setOrdem] = useState<{ coluna: number; desc: boolean } | null>(null)
  const partes = elementos(children)
  const cabecalho = partes.find((p) => p.type === 'thead')
  const corpo = partes.find((p) => p.type === 'tbody')
  const linhaCabecalho = cabecalho && elementos(cabecalho.props.children as ReactNode)[0]
  const linhas = corpo ? elementos(corpo.props.children as ReactNode) : []
  const ordenadas = ordem ? [...linhas].sort((a, b) => {
    const esquerda = valorDaCelula(elementos(a.props.children as ReactNode)[ordem.coluna])
    const direita = valorDaCelula(elementos(b.props.children as ReactNode)[ordem.coluna])
    if (esquerda === null) return direita === null ? 0 : 1
    if (direita === null) return -1
    const comparacao = typeof esquerda === 'number' && typeof direita === 'number' ? esquerda - direita : colacao.compare(String(esquerda), String(direita))
    return ordem.desc ? -comparacao : comparacao
  }) : linhas
  return <table>{partes.map((parte, i) => {
    if (parte === corpo) return cloneElement(parte, { key: i }, ordenadas)
    if (parte !== cabecalho || !linhaCabecalho) return parte
    return <thead key={i}><tr>{elementos(linhaCabecalho.props.children as ReactNode).map((celula, coluna) => <th scope="col" key={coluna} aria-sort={ordem?.coluna === coluna ? ordem.desc ? 'descending' : 'ascending' : 'none'}><button type="button" className="estatisticas-gerais__ordenar" onClick={() => setOrdem({ coluna, desc: ordem?.coluna === coluna ? !ordem.desc : false })}>{celula.props.children as ReactNode}<span aria-hidden="true">{ordem?.coluna === coluna ? ordem.desc ? ' ↓' : ' ↑' : ' ↕'}</span></button></th>)}</tr></thead>
  })}</table>
}
