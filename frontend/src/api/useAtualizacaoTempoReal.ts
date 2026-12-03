// SPDX-License-Identifier: AGPL-3.0-or-later
import { useEffect, useRef } from 'react'
import { aoPedirAtualizacao } from './atualizacao.ts'
import { api } from './cliente.ts'
import { modoDemoAtivo } from './demo.ts'
import type { EventoAtividade } from './tipos.ts'

const INTERVALO = 4_000
const BACKOFF_INICIAL = 8_000
const BACKOFF_MAXIMO = 60_000
const TEMPO_MAXIMO_REQUISICAO = 10_000

/** Busca eventos incrementais sem sobrepor requisições ou consultar abas ocultas. */
export function useAtualizacaoTempoReal(
  habilitado: boolean,
  aoReceber: (eventos: EventoAtividade[]) => void,
): void {
  const aoReceberAtual = useRef(aoReceber)

  useEffect(() => {
    aoReceberAtual.current = aoReceber
  }, [aoReceber])

  useEffect(() => {
    if (!habilitado || modoDemoAtivo()) return

    let ativo = true
    let visivel = document.visibilityState !== 'hidden'
    let consultando = false
    let consultarAoVoltar = false
    let cursor: number | null = null
    let falhas = 0
    let temporizador: number | undefined
    let temporizadorRequisicao: number | undefined
    let controlador: AbortController | null = null

    const limparAgendamento = () => {
      if (temporizador !== undefined) window.clearTimeout(temporizador)
      temporizador = undefined
    }

    const agendar = (atraso: number) => {
      limparAgendamento()
      if (!ativo || !visivel) return
      temporizador = window.setTimeout(() => void consultar(), atraso)
    }

    const consultar = async () => {
      if (!ativo || !visivel) return
      if (consultando) {
        consultarAoVoltar = true
        return
      }

      consultando = true
      const atual = new AbortController()
      controlador = atual
      let expirou = false
      temporizadorRequisicao = window.setTimeout(() => {
        expirou = true
        atual.abort()
      }, TEMPO_MAXIMO_REQUISICAO)

      try {
        if (cursor === null) {
          const semente = await api.semearCursorAtividade(atual.signal)
          if (ativo && !atual.signal.aborted) {
            cursor = Number(semente.proximo_cursor ?? 0)
          }
        } else {
          const pagina = await api.atividadeDesde(cursor, atual.signal)
          if (ativo && !atual.signal.aborted && pagina.eventos.length > 0) {
            cursor = pagina.eventos.reduce((maior, evento) => Math.max(maior, evento.id), cursor ?? 0)
            aoReceberAtual.current(pagina.eventos)
          }
        }
        if (ativo && !atual.signal.aborted) {
          falhas = 0
          agendar(INTERVALO)
        }
      } catch {
        if (ativo && (expirou || !atual.signal.aborted)) {
          const atraso = Math.min(BACKOFF_INICIAL * 2 ** falhas, BACKOFF_MAXIMO)
          falhas += 1
          agendar(atraso)
        }
      } finally {
        if (temporizadorRequisicao !== undefined) window.clearTimeout(temporizadorRequisicao)
        temporizadorRequisicao = undefined
        controlador = null
        consultando = false
        if (ativo && visivel && consultarAoVoltar) {
          consultarAoVoltar = false
          limparAgendamento()
          void consultar()
        }
      }
    }

    const aoMudarVisibilidade = () => {
      visivel = document.visibilityState !== 'hidden'
      if (!visivel) {
        limparAgendamento()
        controlador?.abort()
      } else if (consultando) {
        consultarAoVoltar = true
      } else {
        void consultar()
      }
    }

    document.addEventListener('visibilitychange', aoMudarVisibilidade)
    const sairDoPedido = aoPedirAtualizacao(() => {
      limparAgendamento()
      void consultar()
    })
    void consultar()

    return () => {
      ativo = false
      limparAgendamento()
      if (temporizadorRequisicao !== undefined) window.clearTimeout(temporizadorRequisicao)
      controlador?.abort()
      document.removeEventListener('visibilitychange', aoMudarVisibilidade)
      sairDoPedido()
    }
  }, [habilitado])
}
