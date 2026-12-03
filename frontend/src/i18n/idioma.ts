// SPDX-License-Identifier: AGPL-3.0-or-later
import { useSyncExternalStore } from 'react'
import { IntlMessageFormat } from 'intl-messageformat'
import portugues from './pt-BR.json'
import ingles from './en.json'

export const CATALOGOS = { 'pt-BR': portugues, en: ingles }
export type Idioma = keyof typeof CATALOGOS
export type PreferenciaIdioma = Idioma | 'sistema'
export type ChaveMensagem = keyof typeof portugues
export const NOMES_IDIOMAS: Record<Idioma, ChaveMensagem> = {
  'pt-BR': 'idioma.portugues', en: 'idioma.ingles',
}
export const IDIOMAS_DISPONIVEIS = Object.keys(CATALOGOS) as Idioma[]
export const CHAVE_IDIOMA = 'skyle.idioma'
const ouvintes = new Set<() => void>()
let semArmazenamento: PreferenciaIdioma | null = null

export function lerPreferenciaIdioma(): PreferenciaIdioma {
  if (semArmazenamento !== null) return semArmazenamento
  try {
    const valor = localStorage.getItem(CHAVE_IDIOMA)
    return valor && Object.hasOwn(CATALOGOS, valor) ? valor as Idioma : 'sistema'
  } catch {
    return 'sistema'
  }
}

export function detectarIdioma(idiomas: readonly string[] = typeof navigator === 'undefined' ? [] : navigator.languages): Idioma {
  for (const idioma of idiomas) {
    const lingua = idioma.toLowerCase().split('-')[0]
    const disponivel = IDIOMAS_DISPONIVEIS.find(id => id.toLowerCase().split('-')[0] === lingua)
    if (disponivel) return disponivel
  }
  return 'pt-BR'
}

export function idiomaAtual(): Idioma {
  const preferencia = lerPreferenciaIdioma()
  return preferencia === 'sistema' ? detectarIdioma() : preferencia
}

export function aplicarIdioma(): void {
  if (typeof document !== 'undefined') document.documentElement.lang = idiomaAtual()
}

function avisar(): void {
  aplicarIdioma()
  for (const ouvinte of ouvintes) ouvinte()
}

export function escolherIdioma(preferencia: PreferenciaIdioma): void {
  try {
    if (preferencia === 'sistema') localStorage.removeItem(CHAVE_IDIOMA)
    else localStorage.setItem(CHAVE_IDIOMA, preferencia)
    semArmazenamento = null
  } catch {
    semArmazenamento = preferencia
  }
  avisar()
}

function assinar(ouvinte: () => void): () => void {
  ouvintes.add(ouvinte)
  const outraAba = (evento: StorageEvent) => {
    if (evento.key === CHAVE_IDIOMA || evento.key === null) {
      semArmazenamento = null
      avisar()
    }
  }
  window.addEventListener('storage', outraAba)
  window.addEventListener('languagechange', avisar)
  return () => {
    ouvintes.delete(ouvinte)
    window.removeEventListener('storage', outraAba)
    window.removeEventListener('languagechange', avisar)
  }
}

export function useIdioma(): string {
  return useSyncExternalStore(assinar, () => `${lerPreferenciaIdioma()}:${idiomaAtual()}`, () => 'sistema:pt-BR')
}

const formatadores = new Map<string, IntlMessageFormat>()

export function usaIcu(texto: string): boolean {
  return /\{\w+,\s*(?:plural|select|selectordinal|number|date|time)[,}]/.test(texto)
}

/** Parâmetros React permanecem elementos; nenhum HTML de tradução é interpretado. */
export function partesDaMensagem(chave: ChaveMensagem, parametros: Record<string, unknown> = {}): unknown[] {
  const texto = CATALOGOS[idiomaAtual()][chave]
  if (usaIcu(texto)) {
    const cache = `${idiomaAtual()}:${chave}`
    let formato = formatadores.get(cache)
    if (!formato) {
      formato = new IntlMessageFormat(texto, idiomaAtual(), undefined, { ignoreTag: true })
      formatadores.set(cache, formato)
    }
    const valores = Object.fromEntries(Object.entries(parametros).map(([nome, valor]) =>
      [nome, typeof valor === 'boolean' || valor == null ? '' : valor]))
    return formato.formatToParts<unknown>(valores).map(parte => parte.value)
  }
  return texto.split(/(\{\w+\})/g).map(parte => {
    const nome = /^\{(\w+)\}$/.exec(parte)?.[1]
    if (!nome || !Object.hasOwn(parametros, nome)) return parte
    const valor = parametros[nome]
    return typeof valor === 'number' ? numero(valor) : typeof valor === 'boolean' ? '' : valor ?? ''
  })
}

export function t(chave: ChaveMensagem, parametros: Record<string, unknown> = {}): string {
  return partesDaMensagem(chave, parametros).map(String).join('')
}

/** Mantém os catálogos de rótulos declarados fora dos componentes no idioma atual. */
export function mensagensDinamicas<T extends object>(criar: () => T): T {
  const cache = new Map<Idioma, T>()
  const obter = () => {
    const idioma = idiomaAtual()
    let valor = cache.get(idioma)
    if (!valor) {
      valor = criar()
      cache.set(idioma, valor)
    }
    return valor
  }
  return new Proxy(obter(), {
    get(_alvo, chave) {
      const atual = obter()
      const valor: unknown = Reflect.get(atual, chave)
      return typeof valor === 'function' ? valor.bind(atual) : valor
    },
  })
}

export function numero(valor: number, opcoes?: Intl.NumberFormatOptions): string {
  return new Intl.NumberFormat(idiomaAtual(), opcoes).format(valor)
}

export function data(valor: Date | number, opcoes?: Intl.DateTimeFormatOptions): string {
  return new Intl.DateTimeFormat(idiomaAtual(), opcoes).format(valor)
}
