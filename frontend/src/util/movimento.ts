// SPDX-License-Identifier: AGPL-3.0-or-later
// Duração das transições (seção 7 do HANDOFF). As animações em CSS já somem
// com prefers-reduced-motion; aqui o JS também deixa de esperar por elas.

export const SAIDA_DA_HOME_MS = 380
export const SAIDA_DO_PROJETO_MS = 280

export function reduzirMovimento(): boolean {
  // A chave Animações desligada (Configurações › Aparência) vale o mesmo que o sistema.
  if (typeof document !== 'undefined' && document.documentElement.dataset.animacoes === 'desligadas') return true
  return typeof window !== 'undefined' && typeof window.matchMedia === 'function'
    ? window.matchMedia('(prefers-reduced-motion: reduce)').matches
    : false
}
