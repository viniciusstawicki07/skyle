// SPDX-License-Identifier: AGPL-3.0-or-later
import { t } from '../i18n/idioma.ts'
import type { EstatisticasGerais, TempoPartes, TokensUso } from '../api/tipos.ts'
import { NOME_AGENTE } from '../util/uso.ts'

export function taxaCache(tokens: TokensUso): number | null {
  const base = tokens.entrada + tokens.cache_criado + tokens.cache_lido
  return base > 0 ? tokens.cache_lido / base : null
}

export function calcularVariacao(atual: number | null, anterior: number | null, disponivel: boolean, subirEhBom: boolean | null) {
  if (!disponivel || atual === null || anterior === null || anterior === 0) {
    return { texto: t("comum.semBase.texto"), titulo: t("comum.semBaseComparavelNoPeriodoAnterior.texto"), tom: 'neutro' as const }
  }
  const percentual = Math.round((atual / anterior - 1) * 100)
  return {
    texto: percentual === 0 ? '= 0%' : `${percentual > 0 ? '↑' : '↓'} ${Math.abs(percentual)}%`,
    titulo: t("estatisticasResumo.contraOPeriodoAnterior.texto", { p0: percentual }),
    tom: percentual === 0 || subirEhBom === null ? 'neutro' as const : (percentual > 0) === subirEhBom ? 'bom' as const : 'ruim' as const,
  }
}

export function recomendacaoTempo(nome: string, tempo: TempoPartes): string | null {
  if (tempo.ativo <= 0) return null
  const percentual = (valor: number) => `${Math.round(valor / tempo.ativo * 100)}%`
  if (tempo.modelo / tempo.ativo > 0.55) return t("estatisticasResumo.oModeloPensandoOcupaDoTempoAtivoEmCards.texto", { p0: nome, p1: percentual(tempo.modelo) })
  if (tempo.ferramenta / tempo.ativo > 0.55) return t("estatisticasResumo.ferramentasOcupamDoTempoAtivoRevejaOsTestesE.texto", { p0: nome, p1: percentual(tempo.ferramenta) })
  if (tempo.usuario / tempo.ativo > 0.55) return t("estatisticasResumo.aEsperaPorVoceOcupaDoTempoAtivoRevise.texto", { p0: nome, p1: percentual(tempo.usuario) })
  return null
}

export function frasesResumo(dados: EstatisticasGerais): Array<{ texto: string; tom: 'bom' | 'aviso' | 'neutro'; icone: string }> {
  const agentes = dados.benchmarks.agentes
  const ordenados = [...agentes].sort((a, b) => b.cards_concluidos - a.cards_concluidos)
  const primeiro = ordenados[0]
  const segundo = ordenados[1]
  let entrega = t("estatisticasResumo.semDadosSuficientesParaCompararAsEntregasDosAgentes.texto")
  if (primeiro && segundo && primeiro.cards_concluidos > segundo.cards_concluidos) {
    const a = primeiro.medianas.mediana_tempo_ativo_segundos
    const b = segundo.medianas.mediana_tempo_ativo_segundos
    const medido = !primeiro.medianas.aviso_amostra_tempo && !segundo.medianas.aviso_amostra_tempo && a !== null && b !== null && b > 0
    entrega = t('estatisticas.resumo.comparacaoEntregas', {
      agente: NOME_AGENTE[primeiro.agente] ?? primeiro.agente,
      primeiro: primeiro.cards_concluidos, segundo: segundo.cards_concluidos,
      amostra: medido ? 'sim' : 'nao',
      variacao: medido ? Math.round(Math.abs(a / b - 1) * 100) : 0,
      direcao: medido && a <= b ? 'menor' : 'maior',
    })
  } else if (primeiro && segundo && primeiro.cards_concluidos > 0) entrega = t("estatisticasResumo.osAgentesEmpataramEmCardsEntreguesCardsCompartilhadosContam.texto", { p0: primeiro.cards_concluidos })
  const recomendacao = agentes.map((a) => recomendacaoTempo(NOME_AGENTE[a.agente] ?? a.agente, a.tempo)).find(Boolean)
  const ciclo = dados.entrega.cycle_time.mediana_segundos
  const espera = dados.entrega.espera_em_testes.mediana_segundos
  const fila = dados.visual?.fila_mediana_segundos ?? null
  const etapas: Array<[string, number | null]> = [[t("comum.emAFazer.texto"), fila], [t("estatisticasResumo.oTrabalhoDoAgente.texto"), ciclo], [t("estatisticasResumo.aEsperaPeloSeuTeste.texto"), espera]]
  const disponiveis = etapas.filter((item): item is [string, number] => item[1] !== null)
  const maior = [...disponiveis].sort((a, b) => b[1] - a[1])[0]
  return [
    { texto: entrega, tom: 'bom', icone: '↗' },
    { texto: recomendacao ?? (agentes.some((a) => a.tempo.ativo > 0) ? t("estatisticasResumo.oTempoAtivoEstaDistribuidoNenhumaPartePassaDe.texto") : t("estatisticasResumo.semTempoObservadoSuficienteParaRecomendarAjustes.texto")), tom: recomendacao ? 'aviso' : 'neutro', icone: '◷' },
    { texto: maior && disponiveis.length === 3 ? t("estatisticasResumo.eAEtapaMaisLongaDoCicloComparandoAs.texto", { p0: maior[0] }) : t("estatisticasResumo.semAmostraSuficienteNasTresEtapasParaApontarA.texto"), tom: 'neutro', icone: '→' },
  ]
}
