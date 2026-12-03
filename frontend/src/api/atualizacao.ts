// SPDX-License-Identifier: AGPL-3.0-or-later
// Estado das leituras da API para o chip "Atualizado há X" e o botão de atualizar.
// O cliente registra cada leitura (GET); os pollings e recursos da tela se
// inscrevem em `aoPedirAtualizacao` para consultar de novo quando o botão é usado.

import { useSyncExternalStore } from 'react'

export interface EstadoAtualizacao {
  /** Instante (ms) da última leitura bem-sucedida. */
  ultimoSucesso: number | null
  /** A leitura mais recente falhou por rede ou erro do servidor. */
  falhou: boolean
}

/** Sem resposta depois disso, o botão para de girar mesmo assim. */
const ESPERA_MAXIMA_MS = 10_000

let estado: EstadoAtualizacao = { ultimoSucesso: null, falhou: false }
const ouvintes = new Set<() => void>()
const pedidos = new Set<() => void>()
const esperando = new Set<() => void>()

function publicar(novo: EstadoAtualizacao) {
  estado = novo
  ouvintes.forEach((ouvinte) => ouvinte())
  esperando.forEach((resolver) => resolver())
  esperando.clear()
}

export function registrarSucesso(agora: number = Date.now()): void {
  publicar({ ultimoSucesso: agora, falhou: false })
}

export function registrarFalha(): void {
  publicar({ ...estado, falhou: true })
}

/** Inscreve uma leitura que deve se refazer quando o usuário pede atualização. */
export function aoPedirAtualizacao(refazer: () => void): () => void {
  pedidos.add(refazer)
  return () => pedidos.delete(refazer)
}

/** Refaz todas as leituras da tela; resolve na próxima resposta (ou em 10 s). */
export function pedirAtualizacao(): Promise<void> {
  return new Promise((resolver) => {
    const temporizador = window.setTimeout(() => {
      esperando.delete(concluir)
      resolver()
    }, ESPERA_MAXIMA_MS)
    function concluir() {
      window.clearTimeout(temporizador)
      resolver()
    }
    esperando.add(concluir)
    ;[...pedidos].forEach((refazer) => refazer())
  })
}

/** Só para os testes: volta ao estado inicial. */
export function esquecerAtualizacao(): void {
  estado = { ultimoSucesso: null, falhou: false }
  esperando.clear()
  ouvintes.forEach((ouvinte) => ouvinte())
}

function inscrever(ouvinte: () => void) {
  ouvintes.add(ouvinte)
  return () => ouvintes.delete(ouvinte)
}

export function useEstadoAtualizacao(): EstadoAtualizacao {
  return useSyncExternalStore(inscrever, () => estado)
}
