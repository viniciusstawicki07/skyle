// SPDX-License-Identifier: AGPL-3.0-or-later
import { t, mensagensDinamicas } from '../i18n/idioma.ts'
// Tema da interface (fase 16): Sistema, Claro ou Escuro. A escolha é preferência de tela e
// fica só neste navegador (localStorage). O index.html aplica o tema antes da primeira
// pintura com a mesma chave e a mesma regra; aqui o app mantém a raiz em dia depois disso.

import { useSyncExternalStore } from 'react'

export type PreferenciaTema = 'sistema' | 'claro' | 'escuro'
export type Tema = 'claro' | 'escuro'

export const CHAVE_TEMA = 'skyle.tema'
export const OPCOES_TEMA: Array<{ id: PreferenciaTema; nome: string; descricao: string }> = mensagensDinamicas(() => ([
  { id: 'sistema', nome: t("comum.tema.sistema.texto"), descricao: t("comum.tema.acompanhaOTemaDoComputador.texto") },
  { id: 'claro', nome: t("comum.claro.texto"), descricao: t("comum.tema.oSkyleDeDia.texto") },
  { id: 'escuro', nome: t("comum.escuro.texto"), descricao: t("comum.tema.oSkyleANoite.texto") },
]))

const CONSULTA_ESCURO = "(prefers-color-scheme: dark)"
const ouvintes = new Set<() => void>()

function preferenciaValida(valor: unknown): valor is PreferenciaTema {
  return valor === 'sistema' || valor === 'claro' || valor === 'escuro'
}

export function lerPreferencia(): PreferenciaTema {
  try {
    const valor = localStorage.getItem(CHAVE_TEMA)
    return preferenciaValida(valor) ? valor : 'sistema'
  } catch {
    return 'sistema'
  }
}

function consultaEscuro(): MediaQueryList | null {
  return typeof window !== 'undefined' && typeof window.matchMedia === 'function'
    ? window.matchMedia(CONSULTA_ESCURO)
    : null
}

export function temaDoSistema(): Tema {
  return consultaEscuro()?.matches ? 'escuro' : 'claro'
}

export function resolverTema(preferencia: PreferenciaTema): Tema {
  return preferencia === 'sistema' ? temaDoSistema() : preferencia
}

/** Marca a raiz com o tema (os tokens escuros valem em :root[data-tema="escuro"]). */
export function aplicarTema(tema: Tema = resolverTema(lerPreferencia())): void {
  if (typeof document === 'undefined') return
  const raiz = document.documentElement
  if (raiz.dataset.tema === tema) return
  // Troca seca: sem isso, as transições de cor de cada botão fariam a tela "escorrer" de um
  // tema para o outro. As cores já assumem o valor final antes de as transições voltarem.
  raiz.dataset.temaTrocando = ''
  raiz.dataset.tema = tema
  void getComputedStyle(raiz).color
  setTimeout(() => delete raiz.dataset.temaTrocando, 0)
}

function avisar(): void {
  aplicarTema()
  for (const ouvinte of ouvintes) ouvinte()
}

export function escolherTema(preferencia: PreferenciaTema): void {
  try {
    if (preferencia === 'sistema') localStorage.removeItem(CHAVE_TEMA)
    else localStorage.setItem(CHAVE_TEMA, preferencia)
  } catch {
    // Sem armazenamento (navegação privada restrita): o tema vale só até recarregar.
    aplicarTema(resolverTema(preferencia))
    for (const ouvinte of ouvintes) ouvinte()
    return
  }
  avisar()
}

/** Troca entre claro e escuro a partir do tema em uso (a escolha deixa de seguir o sistema). */
export function alternarTema(): Tema {
  const proximo: Tema = temaAtual() === 'escuro' ? 'claro' : 'escuro'
  escolherTema(proximo)
  return proximo
}

/** Tema aplicado agora na raiz (ou o calculado, se a raiz ainda não foi marcada). */
export function temaAtual(): Tema {
  const marcado = typeof document !== 'undefined' ? document.documentElement.dataset.tema : undefined
  return marcado === 'escuro' || marcado === 'claro' ? marcado : resolverTema(lerPreferencia())
}

function assinar(ouvinte: () => void): () => void {
  ouvintes.add(ouvinte)
  const consulta = consultaEscuro()
  const aoMudarSistema = () => {
    if (lerPreferencia() === 'sistema') avisar()
  }
  const aoMudarOutraAba = (evento: StorageEvent) => {
    if (evento.key === CHAVE_TEMA || evento.key === null) avisar()
  }
  consulta?.addEventListener?.('change', aoMudarSistema)
  window.addEventListener('storage', aoMudarOutraAba)
  return () => {
    ouvintes.delete(ouvinte)
    consulta?.removeEventListener?.('change', aoMudarSistema)
    window.removeEventListener('storage', aoMudarOutraAba)
  }
}

function retrato(): string {
  return `${lerPreferencia()}:${temaAtual()}`
}

/** Preferência escolhida e o tema em uso, atualizados quando qualquer um dos dois muda. */
export function useTema(): { preferencia: PreferenciaTema; tema: Tema } {
  const [preferencia, tema] = useSyncExternalStore(assinar, retrato, () => 'sistema:claro').split(':')
  return { preferencia: preferencia as PreferenciaTema, tema: tema as Tema }
}
