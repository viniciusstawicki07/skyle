// SPDX-License-Identifier: AGPL-3.0-or-later
/** Comando do PowerShell que grava o token na variável de ambiente do usuário. */
export function comandoVariavelToken(token: string): string {
  const escapado = token.replaceAll("'", "''")
  return `[Environment]::SetEnvironmentVariable('SKYLE_TOKEN', '${escapado}', 'User')`
}
