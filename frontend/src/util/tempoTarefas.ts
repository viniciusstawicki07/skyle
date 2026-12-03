// SPDX-License-Identifier: AGPL-3.0-or-later
import { t, mensagensDinamicas, numero } from '../i18n/idioma.ts'
// Tempo das tarefas (fase 15): as quatro partes do tempo de um card ou sessão.
// Só números e nomes: nada da conversa chega à interface.

import type { TempoPartes, TrechoTempo } from '../api/tipos.ts'

/** Partes do tempo ativo, na ordem da barra; a pausa fica fora dela. */
export const PARTES_ATIVAS = mensagensDinamicas(() => ([
  { campo: 'modelo', nome: t("comum.modeloPensando.texto"), classe: 'tempo-modelo' },
  { campo: 'ferramenta', nome: t("comum.ferramentas.texto"), classe: 'tempo-ferramenta' },
  { campo: 'usuario', nome: t("comum.esperandoVoce.texto"), classe: 'tempo-usuario' },
] as const))

export const NOME_MOTIVO: Record<string, string> = mensagensDinamicas(() => ({
  aprovacao: t("comum.tempoTarefas.aprovacao.texto"),
  pergunta: t("comum.tempoTarefas.pergunta.texto"),
  resposta: t("comum.tempoTarefas.proximoPedido.texto"),
}))

export const NOME_PARTE: Record<string, string> = mensagensDinamicas(() => ({
  modelo: t("comum.modeloPensando.texto"),
  ferramenta: t("comum.tempoTarefas.ferramenta.texto"),
  usuario: t("comum.esperandoVoce.texto"),
  pausa: t("comum.tempoTarefas.pausa.texto"),
}))

/** "45 s", "12 min", "1 h 05 min", "3 d 4 h". */
export function duracao(segundos: number | null | undefined): string {
  if (segundos === null || segundos === undefined) return '—'
  const total = Math.max(0, Math.round(segundos))
  if (total < 60) return t("comum.tempoTarefas.s.texto", { p0: numero(total) })
  const minutos = Math.round(total / 60)
  if (minutos < 60) return t("comum.min.texto", { p0: numero(minutos) })
  const horas = Math.floor(minutos / 60)
  if (horas < 48) return t("comum.tempoTarefas.hMin.texto", { p0: numero(horas), p1: numero(minutos % 60, { minimumIntegerDigits: 2 }) })
  return t("comum.tempoTarefas.dH.texto", { p0: numero(Math.floor(horas / 24)), p1: numero(horas % 24) })
}

/** Fração de cada parte ativa no tempo ativo (0 sem tempo). */
export function fracaoDaParte(partes: TempoPartes, campo: 'modelo' | 'ferramenta' | 'usuario'): number {
  return partes.ativo > 0 ? partes[campo] / partes.ativo : 0
}

/** "aprovação 2 min · pergunta 30 s" (só motivos com tempo). */
export function motivosDaEspera(partes: TempoPartes): string {
  return (['aprovacao', 'pergunta', 'resposta'] as const)
    .filter((motivo) => partes[motivo] > 0)
    .map((motivo) => `${NOME_MOTIVO[motivo]} ${duracao(partes[motivo])}`)
    .join(' · ')
}

/** Nome exibido da ferramenta: o executável quando é comando de terminal. */
export function nomeDaFerramenta(ferramenta: string | null, executavel: string | null): string {
  const nome = (ferramenta ?? '?').replace(/^mcp__([^_]+(?:_[^_]+)*)__/, '$1 › ')
  return executavel ? `${executavel} (${nome})` : nome
}

export interface BlocoFaixa {
  parte: TrechoTempo['parte']
  segundos: number
  titulo: string
}

/** Junta trechos seguidos da mesma parte (e da mesma ferramenta) num bloco só. */
export function blocosDaFaixa(trechos: TrechoTempo[]): BlocoFaixa[] {
  const blocos: (BlocoFaixa & { chave: string })[] = []
  for (const trecho of trechos) {
    const nome =
      trecho.parte === 'ferramenta'
        ? nomeDaFerramenta(trecho.ferramenta, trecho.executavel)
        : trecho.parte === 'usuario' && trecho.motivo
          ? `${NOME_PARTE.usuario} (${NOME_MOTIVO[trecho.motivo]})`
          : NOME_PARTE[trecho.parte]
    const chave = `${trecho.parte}|${nome}`
    const ultimo = blocos[blocos.length - 1]
    if (ultimo && ultimo.chave === chave) {
      ultimo.segundos += trecho.segundos
    } else {
      blocos.push({ chave, parte: trecho.parte, segundos: trecho.segundos, titulo: nome })
    }
  }
  return blocos.map(({ parte, segundos, titulo }) => ({ parte, segundos, titulo: `${titulo}: ${duracao(segundos)}` }))
}
