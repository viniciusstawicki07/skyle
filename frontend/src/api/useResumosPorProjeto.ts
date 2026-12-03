// SPDX-License-Identifier: AGPL-3.0-or-later
import { useCallback, useEffect, useRef, useState } from 'react'
import { aoPedirAtualizacao } from './atualizacao.ts'
import { api } from './cliente.ts'
import type { EventoDoWorkspace, ProjetoComIlha, Resumo } from './tipos.ts'

const BACKOFF_INICIAL = 8_000
const BACKOFF_MAXIMO = 60_000
const TEMPO_MAXIMO_REQUISICAO = 10_000

/** Mantém os resumos da home por projeto para atualizar só os que receberam eventos. */
export function useResumosPorProjeto(
  projetos: ProjetoComIlha[],
  eventosNovos: EventoDoWorkspace[],
): Map<string, Resumo> {
  const slugs = projetos.map((projeto) => projeto.slug)
  const chave = slugs.join('\n')
  const slugsAtivos = new Set(slugs)
  const [resumos, setResumos] = useState<Map<string, Resumo>>(() => new Map())
  const versoes = useRef(new Map<string, number>())
  const controles = useRef(new Map<string, AbortController>())
  const tentativas = useRef(new Map<string, number>())
  const temporizadores = useRef(new Map<string, number>())
  const temporizadoresRequisicao = useRef(new Map<string, number>())
  const retomar = useRef(new Set<string>())
  const buscarAtual = useRef<(slugsAlvo: string[], atualizar?: boolean) => void>(() => {})

  const buscar = useCallback((slugsAlvo: string[], atualizar = false) => {
    if (document.visibilityState === 'hidden') {
      slugsAlvo.forEach((slug) => retomar.current.add(slug))
      return
    }
    const pedidos = [...new Set(slugsAlvo)].map((slug) => {
      const emAndamento = controles.current.get(slug)
      if (emAndamento && !atualizar) return null
      emAndamento?.abort()
      const temporizadorAnterior = temporizadoresRequisicao.current.get(slug)
      if (temporizadorAnterior !== undefined) window.clearTimeout(temporizadorAnterior)
      temporizadoresRequisicao.current.delete(slug)
      const timer = temporizadores.current.get(slug)
      if (timer !== undefined) window.clearTimeout(timer)
      temporizadores.current.delete(slug)
      const controle = new AbortController()
      controles.current.set(slug, controle)
      const versao = (versoes.current.get(slug) ?? 0) + 1
      versoes.current.set(slug, versao)
      return { slug, versao, controle }
    }).filter((pedido): pedido is NonNullable<typeof pedido> => pedido !== null)

    for (const pedido of pedidos) {
      retomar.current.delete(pedido.slug)
      let expirou = false
      const timeout = window.setTimeout(() => {
        expirou = true
        pedido.controle.abort()
      }, TEMPO_MAXIMO_REQUISICAO)
      temporizadoresRequisicao.current.set(pedido.slug, timeout)
      void api.resumo(pedido.slug, pedido.controle.signal).then((resumo) => {
        if (versoes.current.get(pedido.slug) !== pedido.versao || pedido.controle.signal.aborted) return
        tentativas.current.delete(pedido.slug)
        setResumos((atuais) => {
          const novos = new Map(atuais)
          novos.set(pedido.slug, resumo)
          return novos
        })
      }).catch(() => {
        if ((pedido.controle.signal.aborted && !expirou) || versoes.current.get(pedido.slug) !== pedido.versao) return
        const falhas = tentativas.current.get(pedido.slug) ?? 0
        const atraso = Math.min(BACKOFF_INICIAL * 2 ** falhas, BACKOFF_MAXIMO)
        tentativas.current.set(pedido.slug, falhas + 1)
        const temporizador = window.setTimeout(() => {
          temporizadores.current.delete(pedido.slug)
          buscarAtual.current([pedido.slug], true)
        }, atraso)
        temporizadores.current.set(pedido.slug, temporizador)
      }).finally(() => {
        if (temporizadoresRequisicao.current.get(pedido.slug) === timeout) {
          window.clearTimeout(timeout)
          temporizadoresRequisicao.current.delete(pedido.slug)
        }
        if (controles.current.get(pedido.slug) === pedido.controle) controles.current.delete(pedido.slug)
      })
    }
  }, [])

  useEffect(() => {
    buscarAtual.current = buscar
  }, [buscar])

  useEffect(() => {
    const atuais = new Set(chave.split('\n').filter(Boolean))
    for (const [slug, controle] of [...controles.current]) {
      if (!atuais.has(slug)) {
        controle.abort()
        controles.current.delete(slug)
      }
    }
    for (const [slug, temporizador] of [...temporizadores.current]) {
      if (!atuais.has(slug)) {
        window.clearTimeout(temporizador)
        temporizadores.current.delete(slug)
      }
    }
    for (const slug of [...tentativas.current.keys()]) {
      if (!atuais.has(slug)) tentativas.current.delete(slug)
    }
    for (const slug of [...retomar.current]) {
      if (!atuais.has(slug)) retomar.current.delete(slug)
    }
    for (const [slug, temporizador] of [...temporizadoresRequisicao.current]) {
      if (!atuais.has(slug)) {
        window.clearTimeout(temporizador)
        temporizadoresRequisicao.current.delete(slug)
      }
    }
    buscar([...atuais], true)
  }, [chave, buscar])

  useEffect(
    () => aoPedirAtualizacao(() => buscar(chave.split('\n').filter(Boolean), true)),
    [chave, buscar],
  )

  useEffect(() => {
    const ativos = new Set(chave.split('\n').filter(Boolean))
    const afetados = eventosNovos
      .map((evento) => evento.projeto_slug)
      .filter((slug): slug is string => slug !== null && ativos.has(slug))
    if (afetados.length > 0) buscar(afetados, true)
  }, [eventosNovos, chave, buscar])

  useEffect(() => {
    const aoMudarVisibilidade = () => {
      if (document.visibilityState === 'hidden') {
        for (const [slug, controle] of controles.current) {
          retomar.current.add(slug)
          controle.abort()
        }
        return
      }
      const pendentes = [...new Set([...tentativas.current.keys(), ...retomar.current])]
      for (const slug of pendentes) {
        const timer = temporizadores.current.get(slug)
        if (timer !== undefined) window.clearTimeout(timer)
        temporizadores.current.delete(slug)
        retomar.current.delete(slug)
      }
      if (pendentes.length > 0) buscar(pendentes, true)
    }
    document.addEventListener('visibilitychange', aoMudarVisibilidade)
    return () => document.removeEventListener('visibilitychange', aoMudarVisibilidade)
  }, [buscar])

  useEffect(() => () => {
    controles.current.forEach((controle) => controle.abort())
    controles.current.clear()
    temporizadores.current.forEach((temporizador) => window.clearTimeout(temporizador))
    temporizadores.current.clear()
    temporizadoresRequisicao.current.forEach((temporizador) => window.clearTimeout(temporizador))
    temporizadoresRequisicao.current.clear()
  }, [])

  return new Map([...resumos].filter(([slug]) => slugsAtivos.has(slug)))
}
