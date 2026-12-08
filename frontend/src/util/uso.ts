// SPDX-License-Identifier: AGPL-3.0-or-later
import { t, mensagensDinamicas, idiomaAtual } from '../i18n/idioma.ts'
// Formatação e período das estatísticas de uso (fase 12). Tokens sempre por tipo:
// nunca um "total" misturado na interface. O raciocínio já está dentro da saída.

import type { TokensUso } from '../api/tipos.ts'

/** Tipos empilhados nos gráficos, de baixo para cima; o cache lido vai em tom mais claro. */
export const TIPOS_GRAFICO = mensagensDinamicas(() => ([
  { campo: 'entrada', nome: t("comum.entradaNova.texto"), classe: 'tipo-entrada' },
  { campo: 'saida', nome: t("comum.saida.texto"), classe: 'tipo-saida' },
  { campo: 'cache_criado', nome: t("comum.cacheCriado.texto"), classe: 'tipo-cache-criado' },
  { campo: 'cache_lido', nome: t("comum.cacheLido.texto"), classe: 'tipo-cache-lido' },
] as const))

/** Os cinco tipos, na ordem das tabelas. */
export const TIPOS_TABELA = mensagensDinamicas(() => ([
  { campo: 'entrada', nome: t("comum.entradaNova.texto") },
  { campo: 'saida', nome: t("comum.saida.texto") },
  { campo: 'raciocinio', nome: t("comum.raciocinioJaNaSaida.texto") },
  { campo: 'cache_lido', nome: t("comum.cacheLido.texto") },
  { campo: 'cache_criado', nome: t("comum.cacheCriado.texto") },
] as const))

export type CampoTipo = (typeof TIPOS_TABELA)[number]['campo']

export const NOME_AGENTE: Record<string, string> = { claude: t("comum.claude.texto"), codex: t("comum.codex.texto"), antigravity: t("comum.antigravity.texto"), 'ai-memory': 'ai-memory' }

const compacto = mensagensDinamicas(() => (new Intl.NumberFormat(idiomaAtual(), { notation: 'compact', maximumFractionDigits: 1 })
))
const inteiro = mensagensDinamicas(() => (new Intl.NumberFormat(idiomaAtual())
))
const dolares = mensagensDinamicas(() => (new Intl.NumberFormat(idiomaAtual(), { style: 'currency', currency: 'USD', maximumFractionDigits: 2 })
))
const centavos = mensagensDinamicas(() => (new Intl.NumberFormat(idiomaAtual(), { style: 'currency', currency: 'USD', maximumFractionDigits: 4 })
))

/** "1,2 mi", "830 mil", "12". */
export function tokensCurtos(valor: number): string {
  return compacto.format(valor)
}

/** "1.234.567". */
export function tokensCompletos(valor: number): string {
  return inteiro.format(valor)
}

/** "US$ 12,30"; valores pequenos com mais casas para não virar zero. */
export function custoEmDolares(valor: number | null): string {
  if (valor === null) return t("comum.semPreco.texto")
  return valor > 0 && valor < 0.01 ? centavos.format(valor) : dolares.format(valor)
}

/** Soma dos tipos cobrados, só para tamanho de barras e ordenação; nunca mostrada como "total". */
export function tokensCobrados(tokens: Pick<TokensUso, 'entrada' | 'saida' | 'cache_lido' | 'cache_criado'>): number {
  return tokens.entrada + tokens.saida + tokens.cache_lido + tokens.cache_criado
}

/** Variação contra o período anterior: "+12%", "−8%", "igual"; null sem base. */
export function variacao(atual: number, anterior: number | null | undefined): string | null {
  if (anterior === null || anterior === undefined || anterior === 0) return null
  const percentual = Math.round((atual / anterior - 1) * 100)
  if (percentual === 0) return t("comum.uso.igual.texto")
  return percentual > 0 ? `+${percentual}%` : `−${Math.abs(percentual)}%`
}

export function porcentagem(fracao: number | null): string {
  return fracao === null ? '—' : `${Math.round(fracao * 100)}%`
}

export type EscolhaPeriodo =
  | { tipo: 'dias'; dias: 7 | 14 | 30 }
  | { tipo: 'personalizado'; de: string; ate: string }
  | { tipo: 'todo' }

/** "AAAA-MM-DD" da data local. */
export function dataLocal(data: Date): string {
  const mes = String(data.getMonth() + 1).padStart(2, '0')
  const dia = String(data.getDate()).padStart(2, '0')
  return `${data.getFullYear()}-${mes}-${dia}`
}

/** Meia-noite local de "AAAA-MM-DD". */
function meiaNoite(iso: string): Date {
  const [ano, mes, dia] = iso.split('-').map(Number)
  return new Date(ano, mes - 1, dia)
}

/** Parâmetros da API: "dias=7" ou o intervalo personalizado, do início do dia `de`
 * ao fim do dia `ate` (no fuso do navegador). Null se o intervalo for inválido. */
export function consultaDoPeriodo(escolha: EscolhaPeriodo): string | null {
  if (escolha.tipo === 'dias') return `dias=${escolha.dias}`
  if (escolha.tipo === 'todo') return 'todo=true'
  if (!escolha.de || !escolha.ate) return null
  let inicio = meiaNoite(escolha.de)
  let fim = meiaNoite(escolha.ate)
  if (inicio > fim) [inicio, fim] = [fim, inicio]
  fim = new Date(fim.getFullYear(), fim.getMonth(), fim.getDate() + 1)
  const parametros = new URLSearchParams({ desde: inicio.toISOString(), ate: fim.toISOString() })
  return parametros.toString()
}

/** "13/10" ou "13/10 a 19/10" para um ponto da série. */
export function rotuloDoPonto(inicio: string, fim: string, granularidade: 'dia' | 'semana'): string {
  const formato = new Intl.DateTimeFormat(idiomaAtual(), { day: '2-digit', month: '2-digit' })
  const comeco = new Date(inicio)
  if (granularidade === 'dia') return formato.format(comeco)
  const ultimoDia = new Date(new Date(fim).getTime() - 1)
  return t("comum.a.texto", { p0: formato.format(comeco), p1: formato.format(ultimoDia) })
}
