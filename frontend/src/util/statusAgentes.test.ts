// SPDX-License-Identifier: AGPL-3.0-or-later
import { describe, expect, it } from 'vitest'
import { descricaoDaConexao, estadoDaConexao } from './statusAgentes.ts'

const agora = Date.parse('2026-10-10T12:00:00.000Z')
const minutosAtras = (n: number) => new Date(agora - n * 60_000).toISOString()

describe('status de conexão dos agentes', () => {
  it('fica verde com qualquer sinal nos últimos 10 min', () => {
    expect(estadoDaConexao({ agente: 'claude', mcp_em: minutosAtras(40), hooks_em: minutosAtras(10) }, agora)).toBe('recente')
    expect(estadoDaConexao({ agente: 'claude', mcp_em: minutosAtras(2), hooks_em: null }, agora)).toBe('recente')
  })

  it('fica cinza quando já houve sinal, mas não recente', () => {
    expect(estadoDaConexao({ agente: 'codex', mcp_em: minutosAtras(11), hooks_em: minutosAtras(90) }, agora)).toBe('antigo')
  })

  it('fica vazia quando nunca houve sinal', () => {
    expect(estadoDaConexao({ agente: 'codex', mcp_em: null, hooks_em: null }, agora)).toBe('nunca')
  })

  it('descreve os dois canais e indica qual falta', () => {
    expect(descricaoDaConexao({ agente: 'claude', mcp_em: minutosAtras(3), hooks_em: minutosAtras(1) }, agora)).toBe(
      'MCP há 3 min · hooks há 1 min',
    )
    expect(descricaoDaConexao({ agente: 'claude', mcp_em: minutosAtras(3), hooks_em: null }, agora)).toBe(
      'MCP há 3 min · hooks nunca conectados',
    )
    expect(descricaoDaConexao({ agente: 'codex', mcp_em: null, hooks_em: minutosAtras(0) }, agora)).toBe(
      'MCP nunca conectado · hooks agora',
    )
    expect(descricaoDaConexao({ agente: 'codex', mcp_em: null, hooks_em: null }, agora)).toBe('MCP e hooks nunca conectados')
  })
})
