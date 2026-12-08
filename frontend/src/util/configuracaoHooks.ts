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

// Antigravity: o PreToolUse entra a pedido; a resposta fixa do script não muda a decisão.
const EVENTOS_ANTIGRAVITY = ['SessionStart', 'PreToolUse', 'PostToolUse', 'Stop'] as const
// Só PreToolUse e PostToolUse levam `matcher` no hooks.json do Antigravity.
const COM_MATCHER: readonly string[] = ['PreToolUse', 'PostToolUse']
/** Nome do grupo do Skyle no hooks.json do Antigravity, o mesmo do instalador. */
export const GRUPO_ANTIGRAVITY = 'skyle-presenca'

const ARGUMENTOS_POWERSHELL = ['-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-File'] as const

export const CAMINHO_EXEMPLO_HOOK = 'C:\\caminho\\Skyle\\scripts\\skyle-presenca.ps1'
export const CAMINHO_EXEMPLO_POSIX = '/caminho/Skyle/scripts/skyle-presenca.sh'

export function sistemaPosix(): boolean {
  return /Mac|Linux/i.test(navigator.platform)
}

function comandoPosix(caminho: string, agente: 'claude' | 'codex' | 'antigravity', evento = ''): string {
  const escapado = "'" + caminho.trim().replace(/'/g, "'\"'\"'") + "'"
  return `/bin/sh ${escapado} ${agente}${evento ? ` ${evento}` : ''}`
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

/** Antigravity: mesma linha do Codex, com o evento no fim para o script responder sem ler o stdin. */
export function linhaAntigravity(caminho: string, evento: string): string {
  if (caminho.trim().startsWith('/')) return comandoPosix(caminho, 'antigravity', evento)
  return `powershell.exe ${ARGUMENTOS_POWERSHELL.join(' ')} "${caminho.trim().replace(/\\/g, '/')}" antigravity ${evento}`
}

function grupoAntigravity(caminho: string): Record<string, unknown[]> {
  return Object.fromEntries(EVENTOS_ANTIGRAVITY.map((evento) => {
    const entrada = { type: 'command', command: linhaAntigravity(caminho, evento), timeout: 5 }
    return [evento, COM_MATCHER.includes(evento) ? [{ matcher: '*', hooks: [entrada] }] : [entrada]]
  }))
}

function grupo(eventos: readonly string[], entrada: Record<string, unknown>): Record<string, unknown[]> {
  return Object.fromEntries(eventos.map((evento) => [evento, [{ hooks: [entrada] }]]))
}

/** Objetos parciais para mesclar em hooks do usuário sem substituir o restante. */
export function configuracoesHooks(caminho: string): { claude: string; codex: string; antigravity: string } {
  return {
    claude: JSON.stringify({ hooks: grupo(EVENTOS_CLAUDE, entradaClaude(caminho)) }, null, 2),
    codex: JSON.stringify({ hooks: grupo(EVENTOS_CODEX, entradaCodex(caminho)) }, null, 2),
    antigravity: JSON.stringify({ [GRUPO_ANTIGRAVITY]: grupoAntigravity(caminho) }, null, 2),
  }
}

/** Trecho do MCP para ~/.gemini/config/mcp_config.json. O Antigravity não documenta variável de
 * ambiente nos cabeçalhos, então o token entra no arquivo global (nunca no .agents do projeto). */
export function configuracaoMcpAntigravity(origem: string, marcador: string): string {
  return JSON.stringify({
    mcpServers: { skyle: { serverUrl: `${origem}/mcp`, headers: { Authorization: `Bearer ${marcador}` } } },
  }, null, 2)
}
