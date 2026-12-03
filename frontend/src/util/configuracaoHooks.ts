// SPDX-License-Identifier: AGPL-3.0-or-later
// O PreToolUse fica de fora: o PostToolUse basta para a presença e cada evento custa
// uma partida do PowerShell.
const EVENTOS_CLAUDE = [
  'SessionStart',
  'UserPromptSubmit',
  'PostToolUse',
  'Notification',
  'Stop',
  'SessionEnd',
] as const

const EVENTOS_CODEX = [
  'SessionStart',
  'UserPromptSubmit',
  'PostToolUse',
  'Stop',
  'Interrupt',
  'SessionEnd',
] as const

const ARGUMENTOS_POWERSHELL = ['-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-File'] as const

export const CAMINHO_EXEMPLO_HOOK = 'C:\\caminho\\Skyle\\scripts\\skyle-presenca.ps1'
export const CAMINHO_EXEMPLO_POSIX = '/caminho/Skyle/scripts/skyle-presenca.sh'

export function sistemaPosix(): boolean {
  return /Mac|Linux/i.test(navigator.platform)
}

function comandoPosix(caminho: string, agente: 'claude' | 'codex'): string {
  const escapado = "'" + caminho.trim().replace(/'/g, "'\"'\"'") + "'"
  return `/bin/sh ${escapado} ${agente}`
}

/** A linha do Codex passa por um shell desconhecido: nada que bash, cmd ou PowerShell expandam. */
export function caminhoHookValido(caminho: string): boolean {
  const valor = caminho.trim()
  if (valor.startsWith('/')) return valor.endsWith('.sh') && ![...valor].some(c => c.charCodeAt(0) < 32 || c.charCodeAt(0) === 127)
  return /^[A-Za-z]:\\.+\.ps1$/i.test(valor)
    && !/["%&|<>^!$`]/.test(valor)
    && ![...valor].some((caractere) => caractere.charCodeAt(0) < 32)
}

/** Claude Code: `args` faz o comando rodar sem shell, em qualquer plataforma. */
function entradaClaude(caminho: string): Record<string, unknown> {
  if (caminho.trim().startsWith('/')) return { type: 'command', command: comandoPosix(caminho, 'claude'), timeout: 1 }
  return {
    type: 'command',
    command: 'powershell.exe',
    args: [...ARGUMENTOS_POWERSHELL, caminho.trim(), 'claude'],
    timeout: 1,
  }
}

/** Codex: texto único com barras normais, que o bash não come. */
export function linhaCodex(caminho: string): string {
  return `powershell.exe ${ARGUMENTOS_POWERSHELL.join(' ')} "${caminho.trim().replace(/\\/g, '/')}" codex`
}

function entradaCodex(caminho: string): Record<string, unknown> {
  if (caminho.trim().startsWith('/')) return { type: 'command', command: comandoPosix(caminho, 'codex'), timeout: 1 }
  const linha = linhaCodex(caminho)
  return { type: 'command', command: linha, commandWindows: linha, timeout: 1 }
}

function grupo(eventos: readonly string[], entrada: Record<string, unknown>): Record<string, unknown[]> {
  return Object.fromEntries(eventos.map((evento) => [evento, [{ hooks: [entrada] }]]))
}

/** Objetos parciais para mesclar em hooks do usuário sem substituir o restante. */
export function configuracoesHooks(caminho: string): { claude: string; codex: string } {
  return {
    claude: JSON.stringify({ hooks: grupo(EVENTOS_CLAUDE, entradaClaude(caminho)) }, null, 2),
    codex: JSON.stringify({ hooks: grupo(EVENTOS_CODEX, entradaCodex(caminho)) }, null, 2),
  }
}
