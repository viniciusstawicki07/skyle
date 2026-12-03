// SPDX-License-Identifier: AGPL-3.0-or-later
import { describe, expect, it } from 'vitest'
import { caminhoHookValido, configuracoesHooks, linhaCodex } from './configuracaoHooks.ts'

type Hook = { command: string; args?: string[]; commandWindows?: string; timeout: number; async?: boolean }
type Config = { hooks: Record<string, { hooks: Hook[] }[]> }

const CAMINHO = 'C:\\Projetos com espaço\\Skyle\\scripts\\skyle-presenca.ps1'

describe('configurações globais de presença', () => {
  it('aceita caminhos POSIX e protege espaços, aspas e metacaracteres no comando', () => {
    const caminho = "/home/user/Projetos com espaço ' $/skyle-presenca.sh"
    expect(caminhoHookValido(caminho)).toBe(true)
    expect(caminhoHookValido('/tmp/linha\nnova/skyle-presenca.sh')).toBe(false)
    const dados = configuracoesHooks(caminho)
    for (const [agente, json] of Object.entries(dados)) {
      const hook = (JSON.parse(json) as Config).hooks.PostToolUse[0].hooks[0]
      expect(hook.command).toBe(`/bin/sh '/home/user/Projetos com espaço '"'"' $/skyle-presenca.sh' ${agente}`)
      expect(hook.commandWindows).toBeUndefined()
      expect(hook.timeout).toBe(1)
    }
  })
  it('gera trechos JSON para merge com timeout de um segundo e sem token ou execução em background', () => {
    const configuracoes = configuracoesHooks(CAMINHO)
    const claude = JSON.parse(configuracoes.claude) as Config
    const codex = JSON.parse(configuracoes.codex) as Config
    const todos = [...Object.values(claude.hooks), ...Object.values(codex.hooks)]

    expect(Object.keys(claude.hooks)).toEqual([
      'SessionStart', 'UserPromptSubmit', 'PostToolUse', 'Notification', 'Stop', 'SessionEnd',
    ])
    expect(Object.keys(codex.hooks)).toEqual([
      'SessionStart', 'UserPromptSubmit', 'PostToolUse', 'Stop', 'Interrupt', 'SessionEnd',
    ])
    expect(todos.flatMap((grupos) => grupos.flatMap((g) => g.hooks)).every((hook) => hook.timeout === 1 && !hook.async)).toBe(true)
    expect(configuracoes.claude).not.toMatch(/SKYLE_TOKEN|Bearer /)
    expect(configuracoes.codex).not.toMatch(/SKYLE_TOKEN|Bearer /)
  })

  it('Claude Code roda o PowerShell sem shell, com o caminho como um argumento só', () => {
    const claude = JSON.parse(configuracoesHooks(CAMINHO).claude) as Config
    const hook = claude.hooks.PostToolUse[0].hooks[0]
    expect(hook.command).toBe('powershell.exe')
    expect(hook.args).toEqual(['-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-File', CAMINHO, 'claude'])
  })

  it('nenhum trecho chama cmd.exe nem o script .cmd antigo', () => {
    const { claude, codex } = configuracoesHooks(CAMINHO)
    for (const texto of [claude, codex]) {
      expect(texto).not.toMatch(/cmd\.exe|\/d \/c|skyle-presenca\.cmd/i)
    }
  })

  it('Codex recebe a mesma linha em command e commandWindows, com barras normais', () => {
    const codex = JSON.parse(configuracoesHooks(CAMINHO).codex) as Config
    const hook = codex.hooks.SessionStart[0].hooks[0]
    const esperado = 'powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -File "C:/Projetos com espaço/Skyle/scripts/skyle-presenca.ps1" codex'
    expect(linhaCodex(CAMINHO)).toBe(esperado)
    expect(hook.command).toBe(esperado)
    expect(hook.commandWindows).toBe(esperado)
    expect(hook.command).not.toContain('\\')
  })

  it('aceita caminho absoluto com espaço/acentos e rejeita caminhos relativos, UNC, .cmd ou metacaracteres', () => {
    expect(caminhoHookValido('C:\\Projetos\\Skyle\\scripts\\skyle-presenca.ps1')).toBe(true)
    expect(caminhoHookValido('C:\\Projetos com espaço\\Ação\\scripts\\skyle-presenca.ps1')).toBe(true)
    expect(caminhoHookValido('.\\scripts\\skyle-presenca.ps1')).toBe(false)
    expect(caminhoHookValido('\\\\servidor\\pasta\\skyle-presenca.ps1')).toBe(false)
    expect(caminhoHookValido('C:\\Projetos\\Skyle\\scripts\\skyle-presenca.cmd')).toBe(false)
    for (const perigoso of ['&', '%', '$', '`', '"', '|', '<', '>', '^', '!']) {
      expect(caminhoHookValido(`C:\\Projetos\\Skyle ${perigoso} x\\scripts\\skyle-presenca.ps1`)).toBe(false)
    }
  })
})
