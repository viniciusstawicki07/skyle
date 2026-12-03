// SPDX-License-Identifier: AGPL-3.0-or-later
import { t } from '../i18n/idioma.ts'
// Pastas do desktop (Configurações › Pastas), compartilhadas com a confirmação das
// pastas de um backup (#124).

import { api } from '../api/cliente.ts'
import type { PastasDesktop } from '../api/tipos.ts'

export type CampoPasta = keyof PastasDesktop

export const CAMPOS_PASTAS: CampoPasta[] = ['raiz_projetos', 'fonte_claude', 'fonte_codex', 'fonte_ai_memory', 'pasta_backup']

export function rotuloDaPasta(campo: CampoPasta): string {
  switch (campo) {
    case 'raiz_projetos':
      return t('configuracoes.pastas.raizProjetos.rotulo')
    case 'fonte_claude':
      return t('configuracoes.pastas.fonteClaude.rotulo')
    case 'fonte_codex':
      return t('configuracoes.pastas.fonteCodex.rotulo')
    case 'fonte_ai_memory':
      return t('configuracoes.pastas.fonteAiMemory.rotulo')
    case 'pasta_backup':
      return t('configuracoes.pastas.pastaBackup.rotulo')
  }
}

/** Consulta até o servidor novo responder sem pedir reinício (ou desistir). */
export async function esperarReinicio(limite = 60000): Promise<boolean> {
  const fim = Date.now() + limite
  while (Date.now() < fim) {
    await new Promise((resolver) => window.setTimeout(resolver, 1000))
    try {
      const estado = await api.desktop()
      if (!estado.reiniciar_necessario) return true
    } catch {
      // Servidor reiniciando: tenta de novo.
    }
  }
  return false
}
