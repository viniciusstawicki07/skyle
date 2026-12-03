// SPDX-License-Identifier: AGPL-3.0-or-later
import { t } from '../i18n/idioma.ts'
// Contraste WCAG 2.x entre duas cores #RRGGBB (fase 16). Usado pelo teste que confere os
// pares de tokens nos dois temas (docs/marca/tokens.json, chave `contraste`).

function canal(valor: number): number {
  const c = valor / 255
  return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4
}

/** Luminância relativa de uma cor #RRGGBB. */
export function luminancia(hex: string): number {
  const limpo = hex.replace('#', '')
  if (!/^[0-9a-fA-F]{6}$/.test(limpo)) throw new Error(t("comum.contraste.corInvalida.texto", { p0: hex }))
  const [r, g, b] = [0, 2, 4].map((inicio) => canal(parseInt(limpo.slice(inicio, inicio + 2), 16)))
  return 0.2126 * r + 0.7152 * g + 0.0722 * b
}

/** Razão de contraste (1 a 21) entre duas cores. */
export function contraste(a: string, b: string): number {
  const [clara, escura] = [luminancia(a), luminancia(b)].sort((x, y) => y - x)
  return (clara + 0.05) / (escura + 0.05)
}
