// SPDX-License-Identifier: AGPL-3.0-or-later
// Componentes do projeto aberto (fase 15): o nome de cada um, para o chip nos cards.
// Vazio (ou com um só componente) não mostra chip nem filtro.

import { createContext, useContext } from 'react'
import type { Componente } from '../api/tipos.ts'

export const ComponentesDoProjeto = createContext<Componente[]>([])

/** Nome do componente do card, só quando o projeto tem mais de um. */
export function useNomeDoComponente(componenteId: number | null | undefined): string | null {
  const componentes = useContext(ComponentesDoProjeto)
  if (componentes.length < 2 || componenteId === null || componenteId === undefined) return null
  return componentes.find((item) => item.id === componenteId)?.nome ?? null
}
