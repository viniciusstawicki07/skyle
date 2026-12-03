// SPDX-License-Identifier: AGPL-3.0-or-later
import { useCallback, useEffect, useState } from 'react'
import { aoPedirAtualizacao } from './atualizacao.ts'

export type Recurso<T> =
  | { estado: 'carregando' }
  | { estado: 'pronto'; dados: T }
  | { estado: 'erro'; erro: Error }

type Guardado<T> = { chave: string; versao: number; recurso: Recurso<T> }

const BACKOFF_INICIAL = 8_000
const BACKOFF_MAXIMO = 60_000
const TEMPO_MAXIMO_REQUISICAO = 10_000

/**
 * Busca dados quando a `chave` muda; `recarregar` busca de novo mantendo os
 * dados atuais na tela até a resposta chegar. Leituras falhas são repetidas
 * com backoff e retomadas ao voltar para a aba. `buscar` deve ser estável.
 */
export function useRecurso<T>(
  chave: string | null,
  buscar: (chave: string, sinal: AbortSignal) => Promise<T>,
): [Recurso<T>, () => void] {
  const [guardado, setGuardado] = useState<Guardado<T> | null>(null)
  const [versao, setVersao] = useState(0)

  useEffect(() => {
    if (chave === null) return
    let ativo = true
    let visivel = document.visibilityState !== 'hidden'
    let consultando = false
    let consultarAoVoltar = false
    let falhaPendente = false
    let consultaAbortadaPendente = !visivel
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
      falhaPendente = false
      consultaAbortadaPendente = false
      const atual = new AbortController()
      controlador = atual
      let expirou = false
      temporizadorRequisicao = window.setTimeout(() => {
        expirou = true
        atual.abort()
      }, TEMPO_MAXIMO_REQUISICAO)

      try {
        const dados = await buscar(chave, atual.signal)
        if (ativo && !atual.signal.aborted) {
          falhas = 0
          falhaPendente = false
          setGuardado({ chave, versao, recurso: { estado: 'pronto', dados } })
        }
      } catch (erro: unknown) {
        if (ativo && (expirou || !atual.signal.aborted)) {
          const motivo = erro instanceof Error ? erro : new Error(String(erro))
          setGuardado((anterior) => {
            if (anterior?.chave === chave && anterior.recurso.estado === 'pronto') return anterior
            return { chave, versao, recurso: { estado: 'erro', erro: motivo } }
          })
          const atraso = Math.min(BACKOFF_INICIAL * 2 ** falhas, BACKOFF_MAXIMO)
          falhas += 1
          falhaPendente = true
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
        if (consultando) consultaAbortadaPendente = true
        controlador?.abort()
      } else if (consultando) {
        consultarAoVoltar = true
      } else if (falhaPendente || consultaAbortadaPendente) {
        void consultar()
      }
    }

    document.addEventListener('visibilitychange', aoMudarVisibilidade)
    const sairDoPedido = aoPedirAtualizacao(() => {
      limparAgendamento()
      void consultar()
    })
    if (visivel) void consultar()

    return () => {
      ativo = false
      limparAgendamento()
      if (temporizadorRequisicao !== undefined) window.clearTimeout(temporizadorRequisicao)
      controlador?.abort()
      document.removeEventListener('visibilitychange', aoMudarVisibilidade)
      sairDoPedido()
    }
  }, [chave, buscar, versao])

  const recarregar = useCallback(() => setVersao((atual) => atual + 1), [])

  if (guardado === null || guardado.chave !== chave) return [{ estado: 'carregando' }, recarregar]
  return [guardado.recurso, recarregar]
}
