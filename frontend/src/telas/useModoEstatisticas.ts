// SPDX-License-Identifier: AGPL-3.0-or-later
import { useEffect, useState } from 'react'

export type ModoEstatisticas = 'resumo' | 'analise'
export type AbaEstatisticas = 'tokens' | 'tempo' | 'entrega' | 'saude'
const CHAVE = 'skyle.estatisticas.modo'
const ABAS: AbaEstatisticas[] = ['tokens', 'tempo', 'entrega', 'saude']

function lerEndereco(): { modo: ModoEstatisticas; aba: AbaEstatisticas } {
  const [modo, assunto] = window.location.hash.slice(1).split('/')
  let lembrado: string | null = null
  try { lembrado = localStorage.getItem(CHAVE) } catch { /* Armazenamento pode estar indisponível. */ }
  return {
    modo: modo === 'analise' || (!modo && lembrado === 'analise') ? 'analise' : 'resumo',
    aba: ABAS.includes(assunto as AbaEstatisticas) ? assunto as AbaEstatisticas : 'tokens',
  }
}

/** O hash permite compartilhar o modo e usar Voltar sem refazer a consulta. */
export function useModoEstatisticas(escopo: string) {
  const [estado, setEstado] = useState(lerEndereco)
  useEffect(() => {
    try { localStorage.setItem(CHAVE, estado.modo) } catch { /* Mantém a navegação sem armazenamento. */ }
    // A navegação de escopo muda a query da rota principal e pode retirar o hash.
    const hash = estado.modo === 'resumo' ? '#resumo' : `#analise/${estado.aba}`
    if (window.location.hash !== hash) window.history.replaceState(null, '', hash)
  }, [estado.modo, estado.aba, escopo])
  useEffect(() => {
    const sincronizar = () => setEstado(lerEndereco())
    window.addEventListener('hashchange', sincronizar)
    window.addEventListener('popstate', sincronizar)
    return () => {
      window.removeEventListener('hashchange', sincronizar)
      window.removeEventListener('popstate', sincronizar)
    }
  }, [])
  const escolher = (modo: ModoEstatisticas, aba: AbaEstatisticas = estado.aba) => {
    const hash = modo === 'resumo' ? '#resumo' : `#analise/${aba}`
    if (window.location.hash !== hash) window.history.pushState(null, '', hash)
    try { localStorage.setItem(CHAVE, modo) } catch { /* A navegação continua sem persistência. */ }
    setEstado({ modo, aba })
  }
  return { ...estado, escolher }
}
