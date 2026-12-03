// SPDX-License-Identifier: AGPL-3.0-or-later
// Uso fictício da demonstração: tokens, tempo, benchmark e insights, gerados de forma
// determinística. Os números de cada dia vêm de uma semente pelo slug do projeto e pela
// distância do dia até hoje, então a mesma tela mostra os mesmos números a cada visita
// (e as capturas do README batem com a demo). As datas acompanham o dia de hoje.

import type {
  Card,
  EstatisticasProjeto,
  Insight,
  LadoBenchmark,
  PeriodoUso,
  PontoSerieUso,
  ProjetoComIlha,
  TempoPartes,
  TokensUso,
  UsoDaSemana,
} from './tipos.ts'

const DIA = 86_400_000

/** Gerador pseudoaleatório pequeno e estável (mulberry32). */
function gerador(semente: number): () => number {
  let estado = semente >>> 0
  return () => {
    estado = (estado + 0x6d2b79f5) >>> 0
    let t = estado
    t = Math.imul(t ^ (t >>> 15), t | 1)
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61)
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296
  }
}

function hash(texto: string): number {
  let valor = 2166136261
  for (const letra of texto) {
    valor ^= letra.charCodeAt(0)
    valor = Math.imul(valor, 16777619)
  }
  return valor >>> 0
}

/** Escala de uso de cada projeto: o mais ativo usa mais. */
const ESCALA: Record<string, number> = { 'horizonte-studio': 1, 'rota-clara': 0.35 }

function tokens(campos: Partial<TokensUso> = {}): TokensUso {
  return {
    mensagens: 0,
    entrada: 0,
    saida: 0,
    raciocinio: 0,
    cache_lido: 0,
    cache_criado: 0,
    custo: null,
    tokens_sem_preco: 0,
    modelos_sem_preco: [],
    ...campos,
  }
}

function somar(lista: TokensUso[]): TokensUso {
  const total = tokens({ custo: 0 })
  for (const item of lista) {
    total.mensagens += item.mensagens
    total.entrada += item.entrada
    total.saida += item.saida
    total.raciocinio += item.raciocinio
    total.cache_lido += item.cache_lido
    total.cache_criado += item.cache_criado
    total.custo = Math.round(((total.custo ?? 0) + (item.custo ?? 0)) * 100) / 100
  }
  return total
}

/** Início do dia local que está `distancia` dias antes de hoje. */
function inicioDoDia(distancia: number): Date {
  const hoje = new Date()
  hoje.setHours(0, 0, 0, 0)
  return new Date(hoje.getTime() - distancia * DIA)
}

/** Uso de um dia: a semente é o slug e a distância até hoje, nunca a data, então os
 * totais de 7, 14 e 30 dias são sempre os mesmos. A cada sete dias, dois mais calmos. */
function usoDoDia(slug: string, distancia: number): TokensUso {
  const escala = ESCALA[slug] ?? 0
  if (escala === 0) return tokens({ custo: 0 })
  const aleatorio = gerador(hash(slug) ^ Math.imul(distancia + 1, 2654435761))
  const ritmo = (distancia % 7 >= 5 ? 0.25 : 0.7) + aleatorio() * 0.9
  const fator = escala * ritmo
  const mensagens = Math.round(110 * fator)
  const entrada = Math.round(8_400 * fator)
  const saida = Math.round(46_000 * fator * (0.8 + aleatorio() * 0.4))
  const cacheLido = Math.round(3_900_000 * fator)
  const cacheCriado = Math.round(150_000 * fator * (0.7 + aleatorio() * 0.6))
  const custo = (entrada * 5 + saida * 25 + cacheLido * 0.5 + cacheCriado * 6.25) / 1_000_000
  return tokens({
    mensagens,
    entrada,
    saida,
    raciocinio: Math.round(saida * 0.22),
    cache_lido: cacheLido,
    cache_criado: cacheCriado,
    custo: Math.round(custo * 100) / 100,
  })
}

function periodoDe(consulta: URLSearchParams): { periodo: PeriodoUso; distancias: number[] } {
  const desde = consulta.get('desde')
  const ate = consulta.get('ate')
  let dias = Number(consulta.get('dias') ?? 7)
  let ultimo = 0
  if (desde && ate) {
    const fim = new Date(ate).getTime()
    dias = Math.max(1, Math.round((fim - new Date(desde).getTime()) / DIA))
    ultimo = Math.max(0, Math.round((inicioDoDia(0).getTime() + DIA - fim) / DIA))
  }
  dias = Math.min(Math.max(1, dias || 7), 90)
  const distancias = Array.from({ length: dias }, (_, indice) => ultimo + dias - 1 - indice)
  return {
    periodo: {
      desde: inicioDoDia(distancias[0]).toISOString(),
      ate: new Date(inicioDoDia(ultimo).getTime() + DIA).toISOString(),
      dias,
    },
    distancias,
  }
}

function serieDe(slug: string, distancias: number[]): { serie: PontoSerieUso[]; granularidade: 'dia' | 'semana' } {
  const diarios = distancias.map((distancia) => ({
    ...usoDoDia(slug, distancia),
    inicio: inicioDoDia(distancia).toISOString(),
    fim: new Date(inicioDoDia(distancia).getTime() + DIA).toISOString(),
  }))
  if (diarios.length <= 14) return { serie: diarios, granularidade: 'dia' }
  const semanas: PontoSerieUso[] = []
  for (let indice = 0; indice < diarios.length; indice += 7) {
    const bloco = diarios.slice(indice, indice + 7)
    semanas.push({ ...somar(bloco), inicio: bloco[0].inicio, fim: bloco[bloco.length - 1].fim })
  }
  return { serie: semanas, granularidade: 'semana' }
}

function partes(modelo: number, ferramenta: number, usuario: number, pausa: number): TempoPartes {
  const aprovacao = Math.round(usuario * 0.35)
  const pergunta = Math.round(usuario * 0.1)
  return {
    modelo,
    ferramenta,
    usuario,
    pausa,
    aprovacao,
    pergunta,
    resposta: usuario - aprovacao - pergunta,
    ativo: modelo + ferramenta + usuario,
  }
}

function escalar(base: TokensUso, fracao: number): TokensUso {
  return tokens({
    mensagens: Math.round(base.mensagens * fracao),
    entrada: Math.round(base.entrada * fracao),
    saida: Math.round(base.saida * fracao),
    raciocinio: Math.round(base.raciocinio * fracao),
    cache_lido: Math.round(base.cache_lido * fracao),
    cache_criado: Math.round(base.cache_criado * fracao),
    custo: base.custo === null ? null : Math.round(base.custo * fracao * 100) / 100,
  })
}

function lado(agente: 'claude' | 'codex', n: number, base: number, minutos: number): LadoBenchmark {
  return {
    agente,
    n,
    mediana_entrada: Math.round(4_800 * base),
    mediana_saida: Math.round(29_000 * base),
    mediana_cache_lido: Math.round(2_300_000 * base),
    mediana_cache_criado: Math.round(78_000 * base),
    mediana_custo: Math.round(2.6 * base * 100) / 100,
    n_custo: n,
    mediana_horas: Math.round(minutos / 20) / 10 + 1.2,
    n_bugs: 2,
    bug_mediana_entrada: Math.round(2_400 * base),
    bug_mediana_saida: Math.round(14_000 * base),
    bug_mediana_cache_lido: Math.round(1_100_000 * base),
    bug_mediana_cache_criado: Math.round(36_000 * base),
    taxa_reabertura: agente === 'claude' ? 0.1 : 0.14,
    mediana_minutos_ativos: minutos,
    fracao_modelo: agente === 'claude' ? 0.47 : 0.41,
    fracao_ferramenta: agente === 'claude' ? 0.37 : 0.47,
    fracao_usuario: agente === 'claude' ? 0.16 : 0.12,
  }
}

/** Aba Estatísticas de um projeto da demonstração. */
export function estatisticasDemo(
  projeto: ProjetoComIlha,
  cards: Card[],
  consulta: URLSearchParams,
): EstatisticasProjeto {
  const { periodo, distancias } = periodoDe(consulta)
  const { serie, granularidade } = serieDe(projeto.slug, distancias)
  const resumo = somar(serie)
  const anteriores = distancias.map((distancia) => distancia + distancias.length)
  const resumoAnterior = somar(anteriores.map((distancia) => usoDoDia(projeto.slug, distancia)))
  const temUso = resumo.mensagens > 0
  const caros = cards
    .filter((card) => card.autor !== 'voce' || card.coluna === 'done')
    .slice(0, 3)
    .map((card, indice) => ({
      id: card.id,
      numero: card.numero,
      titulo: card.titulo,
      tipo: card.tipo,
      coluna: card.coluna,
      agentes: [card.autor === 'codex' ? 'codex' : 'claude'],
      tokens: escalar(resumo, [0.27, 0.18, 0.11][indice] ?? 0.08),
    }))
  const escala = ESCALA[projeto.slug] ?? 0
  const tempoTotal = Math.round(36_000 * escala * (distancias.length / 7))
  return {
    periodo,
    anterior: temUso ? { desde: inicioDoDia(anteriores[0]).toISOString(), ate: periodo.desde, dias: periodo.dias } : null,
    resumo,
    resumo_anterior: temUso ? resumoAnterior : null,
    taxa_cache: temUso ? 0.962 : null,
    taxa_cache_anterior: temUso ? 0.951 : null,
    granularidade,
    serie,
    cards_caros: temUso ? caros : [],
    modelos: temUso
      ? [
          { agente: 'claude', modelo: 'claude-demo', tokens: escalar(resumo, 0.62) },
          { agente: 'codex', modelo: 'codex-demo', tokens: escalar(resumo, 0.38) },
        ]
      : [],
    sem_card: escalar(resumo, 0.09),
    ai_memory: { chamadas: 0, chamadas_anterior: null, modelos: [], tokens_disponiveis: false },
    benchmark: {
      minimo: 5,
      lados: temUso ? [lado('claude', 7, escala, 38), lado('codex', 6, escala * 0.85, 44)] : [],
    },
    tempo: temUso
      ? {
          partes: partes(Math.round(tempoTotal * 0.44), Math.round(tempoTotal * 0.4), Math.round(tempoTotal * 0.16), Math.round(tempoTotal * 0.3)),
          n_cards: 13,
          mediana_ativo_card: 41 * 60,
          agentes: [
            {
              agente: 'claude',
              n: 7,
              mediana_ativo: 38 * 60,
              partes: partes(Math.round(tempoTotal * 0.26), Math.round(tempoTotal * 0.2), Math.round(tempoTotal * 0.09), Math.round(tempoTotal * 0.17)),
              por_minuto: { entrada: 120, saida: 690, cache_lido: 52_000, cache_criado: 1_700 },
            },
            {
              agente: 'codex',
              n: 6,
              mediana_ativo: 44 * 60,
              partes: partes(Math.round(tempoTotal * 0.18), Math.round(tempoTotal * 0.2), Math.round(tempoTotal * 0.07), Math.round(tempoTotal * 0.13)),
              por_minuto: { entrada: 95, saida: 540, cache_lido: 47_000, cache_criado: 1_300 },
            },
          ],
          por_minuto: { entrada: 110, saida: 620, cache_lido: 50_000, cache_criado: 1_500 },
          modelos: [
            { agente: 'claude', modelo: 'claude-demo', esforco: 'alto', partes: partes(Math.round(tempoTotal * 0.26), Math.round(tempoTotal * 0.2), Math.round(tempoTotal * 0.09), 0) },
            { agente: 'codex', modelo: 'codex-demo', esforco: 'médio', partes: partes(Math.round(tempoTotal * 0.18), Math.round(tempoTotal * 0.2), Math.round(tempoTotal * 0.07), 0) },
          ],
          ferramentas: [
            { ferramenta: 'Bash', executavel: 'npm', segundos: Math.round(tempoTotal * 0.14), vezes: 64 },
            { ferramenta: 'Bash', executavel: 'pytest', segundos: Math.round(tempoTotal * 0.1), vezes: 41 },
            { ferramenta: 'Edit', executavel: null, segundos: Math.round(tempoTotal * 0.05), vezes: 120 },
            { ferramenta: 'Read', executavel: null, segundos: Math.round(tempoTotal * 0.03), vezes: 210 },
          ],
        }
      : undefined,
  }
}

/** Tokens da semana do workspace (topo da home). */
export function usoSemanaDemo(projetos: ProjetoComIlha[]): UsoDaSemana {
  const distancias = [6, 5, 4, 3, 2, 1, 0]
  const porProjeto = projetos.map((projeto) => ({
    slug: projeto.slug,
    tokens: somar(distancias.map((distancia) => usoDoDia(projeto.slug, distancia))),
  }))
  return { total: somar(porProjeto.map((item) => item.tokens)), projetos: porProjeto }
}

/** Insights fictícios, fixos: um card caro e uso sem card no projeto mais ativo. */
export function insightsDemo(projetos: ProjetoComIlha[], cards: Card[], filtros: URLSearchParams): Insight[] {
  const projeto = projetos.find((item) => item.slug === 'horizonte-studio')
  const card = cards.find((item) => item.id === 7301)
  if (!projeto || !card) return []
  const base = {
    projeto_id: projeto.id,
    projeto_slug: projeto.slug,
    projeto_nome: projeto.nome,
    sessao_hash: null,
    detectado_em: inicioDoDia(0).toISOString(),
    entendido: false,
  }
  const lista: Insight[] = [
    {
      ...base,
      id: 7601,
      tipo: 'card_caro',
      severidade: 'atencao',
      titulo: 'Card caro',
      valor: `#${card.numero} usou 3,4× a mediana dos cards concluídos`,
      explicacao: 'Este card consumiu bem mais tokens que os outros do projeto.',
      acao: 'Dividir cards grandes em partes menores.',
      link: { tipo: 'card', projeto: projeto.slug, card: card.id },
      card_id: card.id,
      card_numero: card.numero,
      agente: 'claude',
    },
    {
      ...base,
      id: 7602,
      tipo: 'uso_sem_card',
      severidade: 'info',
      titulo: 'Uso sem card',
      valor: '31% dos tokens do projeto sem card',
      explicacao: 'Parte do trabalho dos agentes não ficou ligada a nenhum card.',
      acao: 'Chamar o skyle_start no começo da tarefa.',
      link: { tipo: 'estatisticas', projeto: projeto.slug, dias: 7 },
      card_id: null,
      card_numero: null,
      agente: 'codex',
    },
  ]
  const slug = filtros.get('projeto')
  const cardId = filtros.get('card_id')
  const workspace = filtros.get('workspace_id')
  return lista.filter(
    (insight) =>
      (!slug || insight.projeto_slug === slug) &&
      (!cardId || insight.card_id === Number(cardId)) &&
      (!workspace || projetos.some((item) => item.id === insight.projeto_id && item.workspace_id === Number(workspace))),
  )
}
