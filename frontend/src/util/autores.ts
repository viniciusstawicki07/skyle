// SPDX-License-Identifier: AGPL-3.0-or-later
import { t, mensagensDinamicas } from '../i18n/idioma.ts'
import type { Ator } from '../api/tipos.ts'

interface Autor {
  nome: string
  inicial: string
  cor: string
  fundo: string
  texto: string
}

// Cores de autor (docs/marca) e avatares do painel "Atividade" (docs/mockup/Main.dc.html).
export const AUTORES: Record<Ator, Autor> = mensagensDinamicas(() => ({
  voce: { nome: t("comum.autores.voce.texto"), inicial: 'V', cor: 'var(--sk-you)', fundo: 'var(--sk-voce-fundo)', texto: 'var(--sk-voce-texto)' },
  claude: { nome: t("comum.claude.texto"), inicial: 'C', cor: 'var(--sk-claude)', fundo: 'var(--sk-claude-fundo)', texto: 'var(--sk-claude-texto)' },
  codex: { nome: t("comum.codex.texto"), inicial: 'X', cor: 'var(--sk-codex)', fundo: 'var(--sk-codex-fundo)', texto: 'var(--sk-codex-texto)' },
  antigravity: { nome: t("comum.antigravity.texto"), inicial: 'AG', cor: 'var(--sk-antigravity)', fundo: 'var(--sk-antigravity-fundo)', texto: 'var(--sk-antigravity-texto)' },
  sistema: { nome: t("comum.skyle.texto"), inicial: 'S', cor: 'var(--sk-stale)', fundo: 'var(--sk-superficie-3)', texto: 'var(--sk-texto-2)' },
}))

/** Agentes MCP usam a paleta neutra e mantêm sua identificação visível. */
export function autorDe(ator: Ator): Autor {
  return Object.hasOwn(AUTORES, ator) ? AUTORES[ator] : { ...AUTORES.sistema, nome: ator, inicial: ator.slice(0, 1).toUpperCase() }
}
