// SPDX-License-Identifier: AGPL-3.0-or-later
import { t, mensagensDinamicas, idiomaAtual, data, numero } from '../i18n/idioma.ts'
const MINUTO = 60_000
const HORA = 60 * MINUTO
const DIA = 24 * HORA

/** "agora", "há 40 min", "há 3 h", "ontem", "há 5 dias", "há 1 mês", "há 2 anos". */
export function tempoRelativo(iso: string, agora: Date = new Date()): string {
  const passado = agora.getTime() - new Date(iso).getTime()
  if (passado < MINUTO) return t("comum.tempo.agora.texto")
  if (passado < HORA) return t("comum.tempo.haMin.texto", { p0: numero(Math.floor(passado / MINUTO)) })
  if (passado < DIA) return t("comum.tempo.haH.texto", { p0: numero(Math.floor(passado / HORA)) })
  const dias = Math.floor(passado / DIA)
  if (dias === 1) return t("comum.tempo.ontem.texto")
  if (dias < 30) return new Intl.RelativeTimeFormat(idiomaAtual(), { numeric: 'auto' }).format(-dias, 'day')
  const meses = Math.floor(dias / 30)
  if (meses < 12) return new Intl.RelativeTimeFormat(idiomaAtual(), { numeric: 'always' }).format(-meses, 'month')
  const anos = Math.floor(dias / 365)
  return new Intl.RelativeTimeFormat(idiomaAtual(), { numeric: 'always' }).format(-Math.max(1, anos), 'year')
}

/** "2026-10-13" → "13/10/2026", sem passar pelo fuso (a data já é do dia). */
export function dataCurta(iso: string): string {
  const valor = new Date(`${iso.slice(0, 10)}T12:00:00Z`)
  return Number.isNaN(valor.getTime()) ? '—' : data(valor, { day: '2-digit', month: '2-digit', year: 'numeric', timeZone: 'UTC' })
}

/** Texto do chip de atualização: "Atualizado agora", "há 25 s", "há 3 min"... */
export function textoAtualizacao(ultimoSucesso: number | null, agora: number): string {
  if (ultimoSucesso === null) return t("comum.tempo.atualizando.texto")
  const passado = Math.max(0, agora - ultimoSucesso)
  if (passado < 10_000) return t("comum.tempo.atualizadoAgora.texto")
  if (passado < MINUTO) return t("comum.tempo.atualizadoHaS.texto", { p0: Math.floor(passado / 1000) })
  return t("comum.tempo.atualizado.texto", { p0: tempoRelativo(new Date(ultimoSucesso).toISOString(), new Date(agora)) })
}

const NOME_AUTOR: Record<string, string> = mensagensDinamicas(() => ({
  voce: t("comum.tempo.voce.texto"),
  claude: t("comum.claude.texto"),
  codex: t("comum.codex.texto"),
  antigravity: t("comum.antigravity.texto"),
  sistema: t("comum.skyle.texto"),
}))

export function nomeDoAutor(ator: string | null): string {
  return ator ? (NOME_AUTOR[ator] ?? ator) : ''
}
