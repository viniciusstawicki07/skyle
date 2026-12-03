// SPDX-License-Identifier: AGPL-3.0-or-later
import { useEffect, useRef, useState } from 'react'
import { aoPedirAtualizacao } from './atualizacao.ts'
import { api } from './cliente.ts'
import { modoDemoAtivo } from './demo.ts'
import type { PresencaAgente } from './tipos.ts'

const INTERVALO = 4_000
const BACKOFF_INICIAL = 8_000
const BACKOFF_MAXIMO = 60_000
const TEMPO_MAXIMO_REQUISICAO = 10_000
const TEMPO_EXPIRACAO = 120_000

function expirarPresencas(presencas: PresencaAgente[], agora: number): PresencaAgente[] {
  return presencas.map((item) => {
    const instante = Date.parse(item.em)
    return item.ativa && (!Number.isFinite(instante) || agora - instante >= TEMPO_EXPIRACAO)
      ? { ...item, ativa: false }
      : item
  })
}

/**
 * Atualiza sinais efêmeros sem interferir no feed nem nas leituras do projeto.
 * `aoConsultar` roda a cada volta bem-sucedida do polling (ex.: status dos agentes).
 */
export function usePresencas(workspaceId: number | null, aoConsultar?: () => void): PresencaAgente[] {
  const aoConsultarAtual = useRef(aoConsultar)
  useEffect(() => {
    aoConsultarAtual.current = aoConsultar
  }, [aoConsultar])
  const [snapshot, setSnapshot] = useState<{ workspaceId: number | null; itens: PresencaAgente[] }>(
    { workspaceId: null, itens: [] },
  )
  const atuais = useRef<PresencaAgente[]>([])

  useEffect(() => {
    atuais.current = []
    if (workspaceId === null) return

    const demo = modoDemoAtivo()
    let ativo = true
    let visivel = document.visibilityState !== 'hidden'
    let consultando = false
    let consultarAoVoltar = !visivel
    let demoCarregada = false
    let falhas = 0
    let temporizador: number | undefined
    let temporizadorRequisicao: number | undefined
    let temporizadorRelogio: number | undefined
    let controlador: AbortController | null = null

    const atualizarRelogio = () => {
      if (!ativo || !visivel) return
      const agora = Date.now()
      const atualizadas = expirarPresencas(atuais.current, agora)
      atuais.current = atualizadas
      setSnapshot({ workspaceId, itens: [...atualizadas] })
      agendarRelogio()
    }

    const agendarRelogio = () => {
      if (temporizadorRelogio !== undefined) window.clearTimeout(temporizadorRelogio)
      const agora = Date.now()
      const prazos = atuais.current.flatMap((item) => {
        const instante = Date.parse(item.em)
        if (!Number.isFinite(instante) || agora - instante >= TEMPO_EXPIRACAO) return []
        return [item.ativa ? Math.min(instante + TEMPO_EXPIRACAO, agora + INTERVALO) : agora + INTERVALO]
      })
      if (!ativo || !visivel || prazos.length === 0) {
        temporizadorRelogio = undefined
        return
      }
      temporizadorRelogio = window.setTimeout(atualizarRelogio, Math.max(0, Math.min(...prazos) - agora))
    }

    const guardar = (dados: PresencaAgente[]) => {
      const atualizadas = expirarPresencas(dados, Date.now())
      atuais.current = atualizadas
      setSnapshot({ workspaceId, itens: atualizadas })
      agendarRelogio()
    }

    const limparAgendamento = () => {
      if (temporizador !== undefined) window.clearTimeout(temporizador)
      temporizador = undefined
    }

    const agendar = (atraso: number) => {
      limparAgendamento()
      if (!ativo || !visivel || demo) return
      temporizador = window.setTimeout(() => void consultar(), atraso)
    }

    const consultar = async () => {
      if (!ativo || !visivel) return
      if (consultando) return
      consultando = true
      const atual = new AbortController()
      controlador = atual
      let expirou = false
      temporizadorRequisicao = window.setTimeout(() => {
        expirou = true
        atual.abort()
      }, TEMPO_MAXIMO_REQUISICAO)

      try {
        const resultado = await api.presencas(workspaceId, atual.signal)
        if (ativo && !atual.signal.aborted) {
          guardar(resultado)
          if (demo) demoCarregada = true
          aoConsultarAtual.current?.()
        }
        if (ativo && !atual.signal.aborted) {
          falhas = 0
          if (!demo) agendar(INTERVALO)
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
        if (ativo && visivel && consultarAoVoltar && !demo) {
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
        if (temporizadorRelogio !== undefined) window.clearTimeout(temporizadorRelogio)
        temporizadorRelogio = undefined
        if (consultando) consultarAoVoltar = true
        controlador?.abort()
      } else if (demo) {
        atualizarRelogio()
        consultarAoVoltar = false
        if (!demoCarregada) void consultar()
      } else if (consultando) {
        atualizarRelogio()
        consultarAoVoltar = true
      } else {
        atualizarRelogio()
        consultarAoVoltar = false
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
      sairDoPedido()
      limparAgendamento()
      if (temporizadorRequisicao !== undefined) window.clearTimeout(temporizadorRequisicao)
      if (temporizadorRelogio !== undefined) window.clearTimeout(temporizadorRelogio)
      controlador?.abort()
      document.removeEventListener('visibilitychange', aoMudarVisibilidade)
    }
  }, [workspaceId])

  return snapshot.workspaceId === workspaceId ? snapshot.itens : []
}
