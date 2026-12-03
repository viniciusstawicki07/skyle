// SPDX-License-Identifier: AGPL-3.0-or-later
import { useEffect, useSyncExternalStore } from 'react'
import { aoPedirAtualizacao } from './atualizacao.ts'
import { api } from './cliente.ts'
import { modoDemoAtivo } from './demo.ts'
import type { StatusAgentes } from './tipos.ts'

/** Os sinais têm resolução de minuto; não vale consultar a cada volta do polling. */
export const INTERVALO_STATUS = 30_000

export interface StatusComRelogio {
  dados: StatusAgentes | null
  demo: boolean
  erro: boolean
}

let atual: StatusComRelogio | null = null
let ultimaConsulta = 0
let emAndamento: Promise<void> | null = null
const ouvintes = new Set<() => void>()

function publicar(valor: StatusComRelogio | null) {
  atual = valor
  ouvintes.forEach((ouvinte) => ouvinte())
}

/**
 * Atualiza o status junto com o polling da presença: no máximo uma consulta a
 * cada 30 s, sem laço próprio. `forcar` ignora o intervalo (primeira leitura).
 */
export function atualizarStatusAgentes(forcar = false): Promise<void> {
  const demo = modoDemoAtivo()
  const mesmoModo = atual?.demo === demo
  if (emAndamento) return emAndamento
  if (!forcar && mesmoModo && Date.now() - ultimaConsulta < INTERVALO_STATUS) return Promise.resolve()
  ultimaConsulta = Date.now()
  emAndamento = api
    .statusAgentes()
    .then((dados) => publicar({ dados, demo, erro: false }))
    .catch(() => {
      // Preserva o último resultado, mas o marca como desatualizado até a próxima leitura.
      ultimaConsulta = 0
      const anterior = atual?.demo === demo ? atual : null
      publicar(anterior ? { ...anterior, erro: true } : { dados: null, demo, erro: true })
    })
    .finally(() => {
      emAndamento = null
    })
  return emAndamento
}

/** Só para os testes: esquece o status guardado. */
export function esquecerStatusAgentes(): void {
  ultimaConsulta = 0
  emAndamento = null
  publicar(null)
}

function inscrever(ouvinte: () => void) {
  ouvintes.add(ouvinte)
  return () => ouvintes.delete(ouvinte)
}

/** Status compartilhado pela barra lateral e pelas Configurações. */
export function useStatusAgentes(): StatusComRelogio | null {
  const valor = useSyncExternalStore(inscrever, () => atual)
  const demo = modoDemoAtivo()
  const valido = valor && valor.demo === demo ? valor : null

  useEffect(() => {
    if (!valido) void atualizarStatusAgentes(true)
  }, [valido])

  useEffect(() => aoPedirAtualizacao(() => void atualizarStatusAgentes(true)), [])

  return valido
}
