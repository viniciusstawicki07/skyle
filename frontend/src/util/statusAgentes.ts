// SPDX-License-Identifier: AGPL-3.0-or-later
import { t, mensagensDinamicas } from '../i18n/idioma.ts'
import type { StatusAgente } from '../api/tipos.ts'
import { tempoRelativo } from './tempo.ts'

/** Sinal nos últimos 10 min conta como conectado. */
export const JANELA_RECENTE_MS = 10 * 60_000

export type EstadoConexao = 'recente' | 'antigo' | 'nunca'

export const NOME_AGENTE: Record<StatusAgente['agente'], string> = mensagensDinamicas(() => ({
  claude: t("comum.claudeCode.texto"),
  codex: t("comum.codex.texto"),
  antigravity: t("comum.antigravity.texto"),
}))

function instante(iso: string | null): number | null {
  if (!iso) return null
  const valor = Date.parse(iso)
  return Number.isFinite(valor) ? valor : null
}

/** Verde com sinal recente, cinza com sinal antigo, contorno vazio sem nenhum sinal. */
export function estadoDaConexao(item: StatusAgente, agora: number): EstadoConexao {
  const sinais = [instante(item.mcp_em), instante(item.hooks_em)].filter((v): v is number => v !== null)
  if (sinais.length === 0) return 'nunca'
  return agora - Math.max(...sinais) <= JANELA_RECENTE_MS ? 'recente' : 'antigo'
}

/** "MCP há 3 min · hooks há 1 min", "MCP há 3 min · hooks nunca conectados"... */
export function descricaoDaConexao(item: StatusAgente, agora: number): string {
  const data = new Date(agora)
  if (!item.mcp_em && !item.hooks_em) return t("comum.statusAgentes.mcpEHooksNuncaConectados.texto")
  const mcp = item.mcp_em ? t("comum.statusAgentes.mcp.texto", { p0: tempoRelativo(item.mcp_em, data) }) : t("comum.statusAgentes.mcpNuncaConectado.texto")
  const hooks = item.hooks_em ? t("comum.statusAgentes.hooks.texto", { p0: tempoRelativo(item.hooks_em, data) }) : t("comum.statusAgentes.hooksNuncaConectados.texto")
  return `${mcp} · ${hooks}`
}
