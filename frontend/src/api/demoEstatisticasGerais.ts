// SPDX-License-Identifier: AGPL-3.0-or-later
// Estatísticas gerais fictícias: todos os valores são derivados dos dados da
// demonstração e da mesma série determinística usada pela aba Estatísticas.
import type {
  BenchmarkAgenteEstatisticas,
  BenchmarkEsforcoEstatisticas,
  BenchmarkModeloEstatisticas,
  Bug,
  Card,
  ChamadaSessao,
  CoberturaAnteriorEstatisticas,
  EntregaEstatisticas,
  EstatisticasGerais,
  IndicadoresPeriodoEstatisticas,
  Insight,
  LinksDrilldownEstatisticas,
  MedianaDuracaoEstatisticas,
  MedianasEficiencia,
  PeriodoUso,
  ProjetoComIlha,
  ResumoProjetoEstatisticas,
  ResumoWorkspaceEstatisticas,
  RitmoSemanalEstatisticas,
  SecaoExportacaoEstatisticas,
  SessaoDetalhe,
  SeloChangelogEstatisticas,
  TempoPartes,
  TrechoTempo,
  TokensUso,
  Workspace,
} from './tipos.ts'
import { estatisticasDemo } from './demoUso.ts'

const DIA = 86_400_000
const MINIMO_AMOSTRA = 5
const CHAVES_TOKENS = ['mensagens', 'entrada', 'saida', 'raciocinio', 'cache_lido', 'cache_criado'] as const
const ZERO_TEMPO: TempoPartes = {
  modelo: 0, ferramenta: 0, usuario: 0, pausa: 0,
  aprovacao: 0, pergunta: 0, resposta: 0, ativo: 0,
}

type Periodo = PeriodoUso

interface ContextoDemoEstatisticas {
  workspaces: Workspace[]
  projetos: ProjetoComIlha[]
  cards: Card[]
  bugs: Bug[]
  sessoes: SessaoDetalhe[]
  insights: Insight[]
  consulta: URLSearchParams
  ancora: Date
}

interface Janela {
  periodo: Periodo
  anterior: Periodo
}

interface ProjetoJanela {
  projeto: ProjetoComIlha
  cards: Card[]
  stats: ReturnType<typeof estatisticasDemo>
  sessoes: SessaoDetalhe[]
}

function inicioDoDia(data: Date): Date {
  const inicio = new Date(data)
  inicio.setHours(0, 0, 0, 0)
  return inicio
}

function somarDias(data: Date, dias: number): Date {
  const resultado = new Date(data)
  resultado.setDate(resultado.getDate() + dias)
  return resultado
}

function diasCalendarioEntre(inicio: Date, fim: Date): number {
  const ordinal = (data: Date) => Date.UTC(data.getFullYear(), data.getMonth(), data.getDate()) / DIA
  return Math.round(ordinal(fim) - ordinal(inicio))
}

function periodoDaConsulta(consulta: URLSearchParams, ancora: Date): Janela {
  const desdeInformado = consulta.get('desde')
  const ateInformado = consulta.get('ate')
  let desde: Date
  let ate: Date
  if (desdeInformado && ateInformado) {
    const inicio = new Date(desdeInformado)
    const fim = new Date(ateInformado)
    if (Number.isFinite(inicio.getTime()) && Number.isFinite(fim.getTime()) && fim > inicio) {
      desde = inicio
      ate = fim
    } else {
      const dias = Math.min(90, Math.max(1, Number(consulta.get('dias')) || 7))
      ate = somarDias(inicioDoDia(ancora), 1)
      desde = somarDias(ate, -dias)
    }
  } else {
    const dias = Math.min(90, Math.max(1, Number(consulta.get('dias')) || 7))
    ate = somarDias(inicioDoDia(ancora), 1)
    desde = somarDias(ate, -dias)
  }
  const duracao = Math.max(1, diasCalendarioEntre(desde, ate))
  const periodo = { desde: desde.toISOString(), ate: ate.toISOString(), dias: duracao }
  const inicioAnterior = somarDias(desde, -duracao)
  const anterior = { desde: inicioAnterior.toISOString(), ate: periodo.desde, dias: duracao }
  return { periodo, anterior }
}

/** Ajusta a janela para o relógio real da série demo sem perder a distância
 * relativa à âncora da visita. Isso mantém testes com relógio injetado estáveis. */
function consultaDeUso(periodo: Periodo, ancora: Date): URLSearchParams {
  const fimAncora = somarDias(inicioDoDia(ancora), 1)
  const deslocamento = diasCalendarioEntre(new Date(periodo.ate), fimAncora)
  const fimReal = somarDias(somarDias(inicioDoDia(new Date()), 1), -deslocamento)
  const dias = Math.max(1, Math.round(periodo.dias))
  const inicioReal = somarDias(fimReal, -dias)
  return new URLSearchParams({ desde: inicioReal.toISOString(), ate: fimReal.toISOString() })
}

function tokensVazios(): TokensUso {
  return {
    mensagens: 0, entrada: 0, saida: 0, raciocinio: 0, cache_lido: 0,
    cache_criado: 0, custo: 0, tokens_sem_preco: 0, modelos_sem_preco: [],
  }
}

function somarTokens(lista: TokensUso[]): TokensUso {
  const total = tokensVazios()
  for (const item of lista) {
    total.mensagens += item.mensagens
    total.entrada += item.entrada
    total.saida += item.saida
    total.raciocinio += item.raciocinio
    total.cache_lido += item.cache_lido
    total.cache_criado += item.cache_criado
    total.tokens_sem_preco += item.tokens_sem_preco
    total.custo = total.custo === null || item.custo === null
      ? null
      : total.custo + item.custo
    total.modelos_sem_preco = [...new Set([...total.modelos_sem_preco, ...item.modelos_sem_preco])].sort()
  }
  if (total.custo !== null) total.custo = arredondar(total.custo, 2)
  return total
}

function tokensDaSessao(sessao: SessaoDetalhe): TokensUso {
  const total = tokensVazios()
  for (const chamada of sessao.linha) {
    total.mensagens += 1
    total.entrada += chamada.entrada
    total.saida += chamada.saida
    total.cache_lido += chamada.cache_lido
    total.cache_criado += chamada.cache_criado
  }
  total.raciocinio = Math.round(total.saida * 0.22)
  total.custo = custoEquivalente(total)
  return total
}

function escalarTokens(base: TokensUso, fracao: number): TokensUso {
  const resultado = tokensVazios()
  resultado.mensagens = Math.round(base.mensagens * fracao)
  resultado.entrada = Math.round(base.entrada * fracao)
  resultado.saida = Math.round(base.saida * fracao)
  resultado.raciocinio = Math.round(base.raciocinio * fracao)
  resultado.cache_lido = Math.round(base.cache_lido * fracao)
  resultado.cache_criado = Math.round(base.cache_criado * fracao)
  resultado.tokens_sem_preco = Math.round(base.tokens_sem_preco * fracao)
  resultado.custo = base.custo === null ? null : arredondar(base.custo * fracao, 2)
  resultado.modelos_sem_preco = [...base.modelos_sem_preco]
  return resultado
}

function somarTempo(lista: TempoPartes[]): TempoPartes {
  return lista.reduce<TempoPartes>((total, item) => ({
    modelo: total.modelo + item.modelo,
    ferramenta: total.ferramenta + item.ferramenta,
    usuario: total.usuario + item.usuario,
    pausa: total.pausa + item.pausa,
    aprovacao: total.aprovacao + item.aprovacao,
    pergunta: total.pergunta + item.pergunta,
    resposta: total.resposta + item.resposta,
    ativo: total.ativo + item.ativo,
  }), { ...ZERO_TEMPO })
}

function arredondar(valor: number, casas = 0): number {
  const fator = 10 ** casas
  return Math.round(valor * fator) / fator
}

function hash64(texto: string): string {
  return Array.from({ length: 8 }, (_, parte) => {
    let estado = (0x811c9dc5 ^ Math.imul(parte + 1, 0x9e3779b1)) >>> 0
    for (const caractere of texto) {
      estado ^= caractere.charCodeAt(0)
      estado = Math.imul(estado, 0x01000193)
    }
    estado ^= estado >>> 16
    estado = Math.imul(estado, 0x7feb352d)
    estado ^= estado >>> 15
    return (estado >>> 0).toString(16).padStart(8, '0')
  }).join('')
}

function distribuir(total: number, quantidade: number, indice: number): number {
  const base = Math.floor(total / quantidade)
  return base + (indice < total - base * quantidade ? 1 : 0)
}

function dividirTokens(tokens: TokensUso): Record<'claude' | 'codex', TokensUso> {
  const claude = escalarTokens(tokens, 0.62)
  const codex: TokensUso = {
    mensagens: tokens.mensagens - claude.mensagens,
    entrada: tokens.entrada - claude.entrada,
    saida: tokens.saida - claude.saida,
    raciocinio: tokens.raciocinio - claude.raciocinio,
    cache_lido: tokens.cache_lido - claude.cache_lido,
    cache_criado: tokens.cache_criado - claude.cache_criado,
    custo: tokens.custo === null || claude.custo === null ? null : arredondar(tokens.custo - claude.custo, 2),
    tokens_sem_preco: tokens.tokens_sem_preco - claude.tokens_sem_preco,
    modelos_sem_preco: [...tokens.modelos_sem_preco],
  }
  return { claude, codex }
}

function distribuirTempo(tempo: TempoPartes, quantidade: number, indice: number): TempoPartes {
  const resultado: TempoPartes = {
    modelo: distribuir(tempo.modelo, quantidade, indice),
    ferramenta: distribuir(tempo.ferramenta, quantidade, indice),
    usuario: distribuir(tempo.usuario, quantidade, indice),
    pausa: distribuir(tempo.pausa, quantidade, indice),
    aprovacao: distribuir(tempo.aprovacao, quantidade, indice),
    pergunta: distribuir(tempo.pergunta, quantidade, indice),
    resposta: distribuir(tempo.resposta, quantidade, indice),
    ativo: 0,
  }
  resultado.ativo = resultado.modelo + resultado.ferramenta + resultado.usuario
  return resultado
}

function dividirTempo(tempo: TempoPartes): Record<'claude' | 'codex', TempoPartes> {
  const claude: TempoPartes = {
    modelo: Math.round(tempo.modelo * 0.59),
    ferramenta: Math.round(tempo.ferramenta * 0.5),
    usuario: Math.round(tempo.usuario * 0.56),
    pausa: Math.round(tempo.pausa * 0.62),
    aprovacao: Math.round(tempo.aprovacao * 0.56),
    pergunta: Math.round(tempo.pergunta * 0.56),
    resposta: Math.round(tempo.resposta * 0.56),
    ativo: 0,
  }
  claude.ativo = claude.modelo + claude.ferramenta + claude.usuario
  const codex: TempoPartes = {
    modelo: tempo.modelo - claude.modelo,
    ferramenta: tempo.ferramenta - claude.ferramenta,
    usuario: tempo.usuario - claude.usuario,
    pausa: tempo.pausa - claude.pausa,
    aprovacao: tempo.aprovacao - claude.aprovacao,
    pergunta: tempo.pergunta - claude.pergunta,
    resposta: tempo.resposta - claude.resposta,
    ativo: 0,
  }
  codex.ativo = codex.modelo + codex.ferramenta + codex.usuario
  return { claude, codex }
}

function custoEquivalente(tokens: TokensUso): number {
  return arredondar(
    (tokens.entrada * 5 + tokens.saida * 25 + tokens.cache_lido * 0.5 + tokens.cache_criado * 6.25) / 1_000_000,
    2,
  )
}

function montarTrechos(inicio: Date, tempo: TempoPartes, modelo: string): TrechoTempo[] {
  const segmentos: Array<{ parte: TrechoTempo['parte']; segundos: number; motivo: TrechoTempo['motivo']; ferramenta: string | null }> = [
    { parte: 'modelo', segundos: tempo.modelo, motivo: null, ferramenta: null },
    { parte: 'ferramenta', segundos: tempo.ferramenta, motivo: null, ferramenta: 'Bash' },
    { parte: 'usuario', segundos: tempo.aprovacao, motivo: 'aprovacao', ferramenta: null },
    { parte: 'usuario', segundos: tempo.pergunta, motivo: 'pergunta', ferramenta: null },
    { parte: 'usuario', segundos: tempo.resposta, motivo: 'resposta', ferramenta: null },
    { parte: 'pausa', segundos: tempo.pausa, motivo: null, ferramenta: null },
  ]
  let cursor = inicio.getTime()
  return segmentos.filter((item) => item.segundos > 0).map((item) => {
    const fim = cursor + item.segundos * 1000
    const trecho: TrechoTempo = {
      inicio: new Date(cursor).toISOString(),
      fim: new Date(fim).toISOString(),
      segundos: item.segundos,
      parte: item.parte,
      motivo: item.motivo,
      ferramenta: item.ferramenta,
      executavel: item.ferramenta === 'Bash' ? 'npm' : null,
      modelo: item.parte === 'modelo' ? modelo : null,
      esforco: item.parte === 'modelo' ? (modelo === 'claude-demo' ? 'alto' : 'médio') : null,
    }
    cursor = fim
    return trecho
  })
}

function montarSessao(
  agente: string,
  modelo: string,
  inicio: Date,
  tokens: TokensUso,
  tempo: TempoPartes,
  projeto: ProjetoComIlha | null,
  card: Card | null,
  identificador: string,
): SessaoDetalhe {
  const quantidade = Math.max(1, tokens.mensagens)
  const duracaoSegundos = tempo.ativo + tempo.pausa
  const fim = new Date(inicio.getTime() + Math.max(60, duracaoSegundos) * 1000)
  const linha: ChamadaSessao[] = Array.from({ length: quantidade }, (_, indice) => {
    const chamadaEm = new Date(inicio.getTime() + Math.floor((Math.max(0, duracaoSegundos - 1) * indice) / quantidade) * 1000)
    return {
      em: chamadaEm.toISOString(),
      contexto: distribuir(tokens.entrada + tokens.cache_lido + tokens.cache_criado, quantidade, indice),
      entrada: distribuir(tokens.entrada, quantidade, indice),
      cache_lido: distribuir(tokens.cache_lido, quantidade, indice),
      cache_criado: distribuir(tokens.cache_criado, quantidade, indice),
      saida: distribuir(tokens.saida, quantidade, indice),
      modelo,
      card_id: card?.id ?? null,
      compactacao: indice > 0 && indice % 50 === 0,
    }
  })
  const compactacoes = linha.filter((item) => item.compactacao).length
  const contextoTotal = linha.reduce((soma, item) => soma + item.contexto, 0)
  const ferramentas = tempo.ferramenta > 0
    ? [
        { em: new Date(inicio.getTime() + Math.floor(duracaoSegundos * 0.35) * 1000).toISOString(), ferramenta: 'Bash', arquivo: null },
        { em: new Date(inicio.getTime() + Math.floor(duracaoSegundos * 0.7) * 1000).toISOString(), ferramenta: 'Edit', arquivo: null },
      ]
    : []
  return {
    sessao_hash: hash64(identificador),
    agente,
    modelo,
    projeto_slug: projeto?.slug ?? null,
    projeto_nome: projeto?.nome ?? null,
    inicio_em: inicio.toISOString(),
    fim_em: fim.toISOString(),
    duracao_min: arredondar((fim.getTime() - inicio.getTime()) / 60_000, 2),
    minutos_ativos: arredondar(tempo.ativo / 60, 2),
    chamadas: tokens.mensagens,
    contexto_medio: Math.round(contextoTotal / quantidade),
    contexto_maximo: Math.max(0, ...linha.map((item) => item.contexto)),
    saida_total: tokens.saida,
    compactacoes,
    maior_trecho_sem_compactacao: Math.min(quantidade, 50),
    maior_sequencia_saida_baixa: 0,
    cards: card ? [{ id: card.id, numero: card.numero, titulo: card.titulo, chamadas: tokens.mensagens }] : [],
    linha,
    ferramentas,
    tempo,
    trechos: montarTrechos(inicio, tempo, modelo),
  }
}

/** Gera sessões de detalhe consistentes com a série fictícia de uso já existente. */
export function criarSessoesDemo(projetos: ProjetoComIlha[], cards: Card[], ancora: Date): SessaoDetalhe[] {
  const sessoes: SessaoDetalhe[] = []
  const diasTotais = 90
  for (const projeto of projetos) {
    const cardsProjeto = cards.filter((card) => card.projeto_id === projeto.id)
    for (let deslocamento = 0; deslocamento < diasTotais;) {
      const dias = Math.min(14, diasTotais - deslocamento)
      const fim = somarDias(somarDias(inicioDoDia(ancora), 1), -deslocamento)
      const inicio = somarDias(fim, -dias)
      const periodo = { desde: inicio.toISOString(), ate: fim.toISOString(), dias }
      const stats = estatisticasDemo(projeto, cardsProjeto, consultaDeUso(periodo, ancora))
      const tempos = dividirTempo(stats.tempo?.partes ?? { ...ZERO_TEMPO })
      const temposAgente = new Map((stats.tempo?.agentes ?? []).map((item) => [item.agente, item.partes]))
      const quantidade = stats.serie.length
      stats.serie.forEach((ponto, indice) => {
        const usoTotal: TokensUso = {
          mensagens: ponto.mensagens,
          entrada: ponto.entrada,
          saida: ponto.saida,
          raciocinio: ponto.raciocinio,
          cache_lido: ponto.cache_lido,
          cache_criado: ponto.cache_criado,
          custo: ponto.custo,
          tokens_sem_preco: ponto.tokens_sem_preco,
          modelos_sem_preco: [...ponto.modelos_sem_preco],
        }
        const tokensAgente = dividirTokens(usoTotal)
        const temposDoDia = {
          claude: distribuirTempo(temposAgente.get('claude') ?? tempos.claude, quantidade, indice),
          codex: distribuirTempo(temposAgente.get('codex') ?? tempos.codex, quantidade, indice),
        }
        const periodoDia = { desde: ponto.inicio, ate: ponto.fim, dias: 1 }
        for (const agente of ['claude', 'codex'] as const) {
          const tokens = tokensAgente[agente]
          if (tokens.mensagens === 0) continue
          // A chamada do dia em que o card foi concluído fica atribuída a ele.
          // Isso evita concentrar uma semana inteira no primeiro card encontrado
          // e permite uma mediana por card com a coorte fictícia existente.
          const cardConcluidoNoDia = cardsProjeto
            .filter((item) => item.autor === agente && item.coluna === 'done' && estaNoPeriodo(item.concluido_em, periodoDia))
            .sort((a, b) => a.id - b.id)[0]
          const card = cardConcluidoNoDia ?? cardsProjeto
            .filter((item) => cardRelacionado(item, periodoDia))
            .sort((a, b) => a.id - b.id)
            .find((item) => item.autor === agente && item.coluna === 'done')
            ?? cardsProjeto.filter((item) => cardRelacionado(item, periodoDia)).find((item) => item.autor === agente)
            ?? null
          const inicioSessao = new Date(ponto.inicio)
          inicioSessao.setHours(10 + (agente === 'codex' ? 2 : 0), 0, 0, 0)
          sessoes.push(montarSessao(
            agente,
            agente === 'claude' ? 'claude-demo' : 'codex-demo',
            inicioSessao,
            tokens,
            temposDoDia[agente],
            projeto,
            card,
            projeto.slug + '|' + agente + '|' + ponto.inicio,
          ))
        }
      })
      deslocamento += dias
    }
  }
  for (const [indice, agente] of (['claude', 'codex'] as const).entries()) {
    const inicio = new Date(ancora)
    inicio.setDate(inicio.getDate() - (indice ? 4 : 2))
    inicio.setHours(15, 0, 0, 0)
    const tokens = tokensVazios()
    tokens.mensagens = 3
    tokens.entrada = indice ? 7_200 : 8_100
    tokens.saida = indice ? 4_200 : 4_800
    tokens.raciocinio = indice ? 900 : 1_050
    tokens.cache_lido = indice ? 18_000 : 24_000
    tokens.cache_criado = indice ? 650 : 800
    tokens.custo = custoEquivalente(tokens)
    const tempo: TempoPartes = {
      modelo: 150, ferramenta: 105, usuario: 60, pausa: 45,
      aprovacao: 24, pergunta: 12, resposta: 24, ativo: 315,
    }
    sessoes.push(montarSessao(
      agente,
      agente === 'claude' ? 'claude-demo' : 'codex-demo',
      inicio,
      tokens,
      tempo,
      null,
      null,
      'fora-projetos|' + agente + '|' + inicio.toISOString(),
    ))
  }
  return sessoes
}

function estaNoPeriodo(valor: string | null | undefined, periodo: Periodo): boolean {
  if (!valor) return false
  const data = new Date(valor).getTime()
  return Number.isFinite(data) && data >= new Date(periodo.desde).getTime() && data < new Date(periodo.ate).getTime()
}

function cardRelacionado(card: Card, periodo: Periodo): boolean {
  return [card.criado_em, card.iniciado_em, card.em_testes_em, card.concluido_em].some((data) => estaNoPeriodo(data, periodo))
}

function cardsConcluidos(cards: Card[], periodo: Periodo): Card[] {
  return cards.filter((card) => card.coluna === 'done' && estaNoPeriodo(card.concluido_em, periodo))
}

function mediana(valores: number[]): number | null {
  if (valores.length < MINIMO_AMOSTRA) return null
  const ordenados = [...valores].sort((a, b) => a - b)
  const meio = Math.floor(ordenados.length / 2)
  return ordenados.length % 2
    ? ordenados[meio]
    : arredondar((ordenados[meio - 1] + ordenados[meio]) / 2, 2)
}

function linksPara(projetos: ProjetoComIlha[], cards: Card[], sessoes: SessaoDetalhe[] = []): LinksDrilldownEstatisticas {
  const projetosUnicos = [...new Map(projetos.map((projeto) => [projeto.id, projeto])).values()]
  const linksProjeto = projetosUnicos.map((projeto) => ({
    id: projeto.id,
    slug: projeto.slug,
    nome: projeto.nome,
    projeto: projeto.slug,
    aba_estatisticas: '/projetos/' + encodeURIComponent(projeto.slug) + '/estatisticas',
  }))
  const projetoUnico = projetosUnicos.length === 1 ? projetosUnicos[0] : null
  const projetoPorId = new Map(projetosUnicos.map((projeto) => [projeto.id, projeto]))
  const cardsUnicos = [...new Map(cards.map((card) => [card.id, card])).values()]
    .filter((card) => projetoPorId.has(card.projeto_id))
    .sort((a, b) => a.projeto_id - b.projeto_id || a.numero - b.numero)
  return {
    projeto_id: projetoUnico?.id ?? null,
    projeto_slug: projetoUnico?.slug ?? null,
    projeto: projetoUnico?.slug ?? null,
    aba_estatisticas: projetoUnico
      ? '/projetos/' + encodeURIComponent(projetoUnico.slug) + '/estatisticas'
      : null,
    projetos: linksProjeto,
    cards: cardsUnicos.flatMap((card) => {
      const projeto = projetoPorId.get(card.projeto_id)
      if (!projeto) return []
      const aba = card.tipo === 'bug' ? 'bugs' : 'kanban'
      return [{
        id: card.id,
        numero: card.numero,
        titulo: card.titulo,
        url: '/projetos/' + encodeURIComponent(projeto.slug) + '/' + aba + '?card_id=' + card.id,
      }]
    }),
    sessoes: [...new Map(sessoes.map((sessao) => [sessao.sessao_hash, sessao])).values()]
      .map((sessao) => ({
        hash: sessao.sessao_hash,
        agente: sessao.agente,
        modelo: sessao.modelo,
        url: '/sessoes/' + sessao.sessao_hash,
      })),
  }
}

function mapearJanelas(
  projetos: ProjetoComIlha[],
  cards: Card[],
  periodo: Periodo,
  ancora: Date,
  sessoes: SessaoDetalhe[],
): ProjetoJanela[] {
  const consulta = consultaDeUso(periodo, ancora)
  return projetos.map((projeto) => {
    const cardsProjeto = cards.filter((card) => card.projeto_id === projeto.id)
    return {
      projeto,
      cards: cardsProjeto,
      stats: estatisticasDemo(projeto, cardsProjeto, consulta),
      sessoes: sessoes.filter((sessao) => sessao.projeto_slug === projeto.slug && estaNoPeriodo(sessao.inicio_em, periodo)),
    }
  })
}

function metricasDaJanela(
  projetos: ProjetoComIlha[],
  janelas: ProjetoJanela[],
  cards: Card[],
  bugs: Bug[],
  periodo: Periodo,
  ancora: Date,
  sessoes: SessaoDetalhe[],
  incluirForaDosProjetos = false,
): IndicadoresPeriodoEstatisticas {
  const projetosIds = new Set(projetos.map((projeto) => projeto.id))
  const cardsEscopo = cards.filter((card) => projetosIds.has(card.projeto_id))
  const cardsNoPeriodo = cardsEscopo.filter((card) => cardRelacionado(card, periodo))
  const concluidos = cardsConcluidos(cardsEscopo, periodo)
  const bugsProjeto = bugs.filter((bug) => projetosIds.has(bug.card.projeto_id))
  const bugsAbertos = bugsProjeto.filter((bug) => bug.card.coluna !== 'done').length
  const bugsCorrigidos = bugsProjeto.filter((bug) =>
    bug.card.coluna === 'done' && estaNoPeriodo(bug.card.concluido_em, periodo),
  ).length
  const commitsVinculados = projetos.filter((projeto) =>
    projeto.modo !== 'ideia' &&
    cards.some((card) => card.projeto_id === projeto.id) &&
    estaNoPeriodo(new Date(ancora.getTime() - 2 * 3_600_000).toISOString(), periodo),
  ).length
  const versoes = projetos.filter((projeto) =>
    Boolean(projeto.versao) &&
    estaNoPeriodo(new Date(ancora.getTime() - 30 * 3_600_000).toISOString(), periodo),
  ).length
  const sessoesDosProjetos = janelas.flatMap((janela) => janela.sessoes)
  const sessoesFora = incluirForaDosProjetos
    ? sessoes.filter((sessao) => sessao.projeto_slug === null && estaNoPeriodo(sessao.inicio_em, periodo))
    : []
  const tokensProjeto = somarTokens(janelas.map((janela) => janela.stats.resumo))
  const tokens = somarTokens([tokensProjeto, ...sessoesFora.map(tokensDaSessao)])
  const tempo = somarTempo([
    ...janelas.map((janela) => janela.stats.tempo?.partes ?? ZERO_TEMPO),
    ...sessoesFora.map((sessao) => sessao.tempo ?? ZERO_TEMPO),
  ])
  return {
    tokens,
    tempo,
    tempo_ativo_segundos: tempo.ativo,
    cards_concluidos: concluidos.length,
    bugs_abertos_atual: bugsAbertos,
    bugs_corrigidos: bugsCorrigidos,
    versoes_fechadas: versoes,
    commits_ligados: commitsVinculados,
    links: linksPara(projetos, cardsNoPeriodo, [...sessoesDosProjetos, ...sessoesFora]),
  }
}

function eficiencia(
  cards: Card[],
  sessoes: SessaoDetalhe[],
  bugsCorrigidos: Card[],
  periodo: Periodo,
): MedianasEficiencia {
  const concluidos = cardsConcluidos(cards, periodo)
  const amostrasPorCard = new Map<number, TokensUso>()
  const tempoPorCard = new Map<number, number>()
  for (const sessao of sessoes) {
    const tokensSessao = tokensDaSessao(sessao)
    for (const item of sessao.cards) {
      const tokensExistentes = amostrasPorCard.get(item.id)
      amostrasPorCard.set(item.id, tokensExistentes ? somarTokens([tokensExistentes, tokensSessao]) : tokensSessao)
      tempoPorCard.set(item.id, (tempoPorCard.get(item.id) ?? 0) + (sessao.tempo?.ativo ?? 0))
    }
  }
  const idsConcluidos = new Set(concluidos.map((card) => card.id))
  const amostrasTokens = [...amostrasPorCard.entries()]
    .filter(([id]) => idsConcluidos.has(id))
    .map(([, tokens]) => tokens)
  const amostrasTempo = [...tempoPorCard.entries()]
    .filter(([id]) => idsConcluidos.has(id))
    .map(([, segundos]) => segundos)
  const minimo = MINIMO_AMOSTRA
  const nTokens = amostrasTokens.length
  const nTempo = amostrasTempo.length
  const nBugs = bugsCorrigidos.length
  const somaTokens = somarTokens(amostrasTokens)
  return {
    n_cards: concluidos.length,
    minimo_amostra: minimo,
    aviso_amostra: concluidos.length < minimo,
    n_tokens: nTokens,
    aviso_amostra_tokens: nTokens < minimo,
    n_tempo: nTempo,
    aviso_amostra_tempo: nTempo < minimo,
    mediana_entrada: mediana(amostrasTokens.map((item) => item.entrada)),
    mediana_saida: mediana(amostrasTokens.map((item) => item.saida)),
    mediana_raciocinio: mediana(amostrasTokens.map((item) => item.raciocinio)),
    mediana_cache_lido: mediana(amostrasTokens.map((item) => item.cache_lido)),
    mediana_cache_criado: mediana(amostrasTokens.map((item) => item.cache_criado)),
    mediana_tempo_ativo_segundos: mediana(amostrasTempo),
    mediana_custo: mediana(amostrasTokens.filter((item) => item.custo !== null && item.tokens_sem_preco === 0).map((item) => item.custo!)),
    n_bugs_corrigidos: nBugs,
    tokens_por_bug_corrigido: nBugs
      ? {
          entrada: arredondar(somaTokens.entrada / nBugs, 2),
          saida: arredondar(somaTokens.saida / nBugs, 2),
          raciocinio: arredondar(somaTokens.raciocinio / nBugs, 2),
          cache_lido: arredondar(somaTokens.cache_lido / nBugs, 2),
          cache_criado: arredondar(somaTokens.cache_criado / nBugs, 2),
        }
      : null,
    taxa_reabertura: concluidos.length
      ? arredondar(concluidos.filter((card) => card.reaberto_vezes > 0).length / concluidos.length, 4)
      : null,
    base: 'cards_concluidos_no_periodo_e_uso_no_periodo',
  }
}

function variacao(atual: number, anterior: number, coberta: boolean): { valor_atual: number; valor_anterior: number; percentual: number | null } | null {
  if (!coberta || anterior === 0) return null
  return { valor_atual: atual, valor_anterior: anterior, percentual: arredondar(((atual - anterior) / anterior) * 100, 2) }
}

function coberturaAnterior(
  metricas: IndicadoresPeriodoEstatisticas,
  cards: Card[],
  periodo: Periodo,
  projetos: ProjetoComIlha[],
): CoberturaAnteriorEstatisticas {
  const usoTokens = metricas.tokens.mensagens > 0
  const tempo = metricas.tempo_ativo_segundos > 0
  const cardsDoPeriodo = cards.some((card) => projetos.some((projeto) => projeto.id === card.projeto_id) && cardRelacionado(card, periodo))
  const commits = metricas.commits_ligados > 0
  const versoes = metricas.versoes_fechadas > 0
  return { uso_tokens: usoTokens, tempo, cards: cardsDoPeriodo, commits, versoes }
}

function resumoProjeto(
  linha: ProjetoJanela,
  todosCards: Card[],
  bugs: Bug[],
  periodo: Periodo,
  ancora: Date,
  sessoes: SessaoDetalhe[],
): ResumoProjetoEstatisticas {
  const bugsProjeto = bugs.filter((bug) => bug.card.projeto_id === linha.projeto.id && bug.card.coluna === 'done' && estaNoPeriodo(bug.card.concluido_em, periodo))
  const metricas = metricasDaJanela(
    [linha.projeto],
    [linha],
    todosCards.filter((card) => card.projeto_id === linha.projeto.id),
    bugs,
    periodo,
    ancora,
    sessoes,
  )
  const ultima = linha.projeto.ultima_atividade_em
  const diasDesdeAtividade = ultima ? (ancora.getTime() - new Date(ultima).getTime()) / DIA : Number.POSITIVE_INFINITY
  return {
    id: linha.projeto.id,
    slug: linha.projeto.slug,
    nome: linha.projeto.nome,
    workspace_id: linha.projeto.workspace_id,
    workspace: '',
    metricas,
    eficiencia: eficiencia(linha.cards, linha.sessoes, bugsProjeto.map((bug) => bug.card), periodo),
    parado: diasDesdeAtividade > 30,
    ultima_atividade_em: ultima,
    fonte_atividade: ultima ? 'projeto' : 'sem_atividade',
    anterior: null,
  }
}

function linhaDoRanking(
  itens: ResumoProjetoEstatisticas[],
  valor: (item: ResumoProjetoEstatisticas) => number,
  unidade: string,
) {
  return [...itens]
    .sort((a, b) => valor(b) - valor(a) || a.nome.localeCompare(b.nome, 'pt-BR'))
    .map((item, indice) => ({
      projeto_id: item.id,
      slug: item.slug,
      nome: item.nome,
      posicao: indice + 1,
      valor: valor(item),
      unidade,
    }))
}

function percentagemCache(tokens: TokensUso): number | null {
  const base = tokens.cache_lido + tokens.cache_criado + tokens.entrada
  return base > 0 ? arredondar(tokens.cache_lido / base, 6) : null
}

function contextoMedio(tokens: TokensUso, sessoes: SessaoDetalhe[]): number | null {
  const chamadasComTokens = sessoes.reduce(
    (total, sessao) => total + sessao.linha.filter((chamada) => chamada.contexto + chamada.saida > 0).length,
    0,
  )
  if (chamadasComTokens === 0) return null
  return arredondar(
    (tokens.entrada + tokens.cache_lido + tokens.cache_criado) / chamadasComTokens,
    1,
  )
}

function concluirBenchmarkAgente(
  agente: string,
  tipo: string | null,
  projetos: ProjetoComIlha[],
  cards: Card[],
  periodo: Periodo,
  sessoes: SessaoDetalhe[],
  incluirForaDosProjetos = false,
): BenchmarkAgenteEstatisticas {
  const cardsPorId = new Map(cards.map((card) => [card.id, card]))
  const sessoesPermitidas = incluirForaDosProjetos
    ? sessoes.filter((sessao) => sessao.projeto_slug === null || projetos.some((projeto) => projeto.slug === sessao.projeto_slug))
    : sessoes.filter((sessao) => sessao.projeto_slug !== null && projetos.some((projeto) => projeto.slug === sessao.projeto_slug))
  const sessoesDoAgente = sessoesPermitidas
    .filter((sessao) => sessao.agente === agente && estaNoPeriodo(sessao.inicio_em, periodo))
    .filter((sessao) => !tipo || sessao.cards.some((item) => cardsPorId.get(item.id)?.tipo === tipo))
  const tokens = somarTokens(sessoesDoAgente.map(tokensDaSessao))
  const tempo = somarTempo(sessoesDoAgente.map((sessao) => sessao.tempo ?? ZERO_TEMPO))
  const cardsAgente = cards.filter((card) =>
    card.autor === agente &&
    (!tipo || card.tipo === tipo) &&
    cardsConcluidos([card], periodo).length > 0,
  )
  const cardsContribuintes = cards.filter((card) =>
    card.autor === agente &&
    (!tipo || card.tipo === tipo) &&
    cardRelacionado(card, periodo),
  )
  const projetosComSessao = projetos.filter((projeto) => sessoesDoAgente.some((sessao) => sessao.projeto_slug === projeto.slug))
  const links = linksPara(projetosComSessao, cardsContribuintes, sessoesDoAgente)
  const eficienciaAgente = eficiencia(cardsAgente, sessoesDoAgente, cardsAgente.filter((card) => card.tipo === 'bug'), periodo)
  return {
    agente,
    tipo_card: tipo,
    tokens,
    tempo,
    taxa_cache: percentagemCache(tokens),
    contexto_medio_tokens: contextoMedio(tokens, sessoesDoAgente),
    chamadas: tokens.mensagens,
    sessoes: sessoesDoAgente.length,
    cards_concluidos: cardsAgente.length,
    medianas: eficienciaAgente,
    links,
  }
}

function blocosSemanais(periodo: Periodo): { inicio: Date; fim: Date }[] {
  const resultado: { inicio: Date; fim: Date }[] = []
  const inicio = new Date(periodo.desde)
  const limite = new Date(periodo.ate)
  for (let cursor = new Date(inicio); cursor < limite;) {
    const fim = new Date(Math.min(somarDias(cursor, 7).getTime(), limite.getTime()))
    resultado.push({ inicio: cursor, fim })
    cursor = fim
  }
  return resultado
}

function makePeriodo(inicio: Date, fim: Date): Periodo {
  return {
    desde: inicio.toISOString(),
    ate: fim.toISOString(),
    dias: Math.max(1, (fim.getTime() - inicio.getTime()) / DIA),
  }
}

function estatisticasPorSemana(
  projetos: ProjetoComIlha[],
  cards: Card[],
  blocos: { inicio: Date; fim: Date }[],
  sessoes: SessaoDetalhe[],
  incluirForaDosProjetos = false,
): { benchmarks: EstatisticasGerais['benchmarks']['semanal']; entrega: RitmoSemanalEstatisticas[] } {
  const benchmarks: EstatisticasGerais['benchmarks']['semanal'] = []
  const entrega: RitmoSemanalEstatisticas[] = []
  for (const bloco of blocos) {
    const periodo = makePeriodo(bloco.inicio, bloco.fim)
    const cardsDoBloco = cards.filter((card) => card.projeto_id && projetos.some((projeto) => projeto.id === card.projeto_id) && cardRelacionado(card, periodo))
    const concluidos = cardsConcluidos(cards, periodo)
    const sessoesNoBloco = sessoes.filter((sessao) =>
      (sessao.projeto_slug !== null && projetos.some((projeto) => projeto.slug === sessao.projeto_slug) ||
        incluirForaDosProjetos && sessao.projeto_slug === null) &&
      estaNoPeriodo(sessao.inicio_em, periodo),
    )
    const porAgente = Object.fromEntries(['claude', 'codex'].map((agente) => [
      agente,
      somarTokens(sessoesNoBloco.filter((sessao) => sessao.agente === agente).map(tokensDaSessao)),
    ]))
    benchmarks.push({
      inicio: periodo.desde,
      fim: periodo.ate,
      tokens: somarTokens(sessoesNoBloco.map(tokensDaSessao)),
      por_agente: porAgente,
      tempo: somarTempo(sessoesNoBloco.map((sessao) => sessao.tempo ?? ZERO_TEMPO)),
      cards_concluidos: concluidos.length,
      links: linksPara(
        projetos.filter((projeto) => sessoesNoBloco.some((sessao) => sessao.projeto_slug === projeto.slug)),
        cardsDoBloco,
        sessoesNoBloco,
      ),
    })
    entrega.push({
      inicio: periodo.desde,
      fim: periodo.ate,
      cards_concluidos: concluidos.length,
      links: linksPara(
        projetos.filter((projeto) => concluidos.some((card) => card.projeto_id === projeto.id)),
        concluidos,
        sessoesNoBloco,
      ),
    })
  }
  return { benchmarks, entrega }
}

function duracaoSegundos(inicio: string | null | undefined, fim: string | null | undefined): number | null {
  if (!inicio || !fim) return null
  const duracao = (new Date(fim).getTime() - new Date(inicio).getTime()) / 1000
  return Number.isFinite(duracao) && duracao >= 0 ? duracao : null
}

function duracaoNoPeriodo(
  inicio: string | null | undefined,
  fim: string | null | undefined,
  periodo: Periodo,
): number | null {
  if (!inicio || !fim) return null
  const inicioMs = Math.max(new Date(inicio).getTime(), new Date(periodo.desde).getTime())
  const fimMs = Math.min(new Date(fim).getTime(), new Date(periodo.ate).getTime())
  return Number.isFinite(inicioMs) && Number.isFinite(fimMs) && fimMs > inicioMs
    ? (fimMs - inicioMs) / 1000
    : null
}

function medianaDuracao(
  cards: Card[],
  valores: (card: Card) => number | null,
  base: string,
  projetos: ProjetoComIlha[],
  sessoes: SessaoDetalhe[],
): MedianaDuracaoEstatisticas {
  const amostras = cards.map((card) => ({ card, valor: valores(card) }))
    .filter((item): item is { card: Card; valor: number } => item.valor !== null)
  return {
    n: amostras.length,
    minimo_amostra: MINIMO_AMOSTRA,
    aviso_amostra: amostras.length < MINIMO_AMOSTRA,
    mediana_segundos: mediana(amostras.map((item) => item.valor)),
    base,
    links: linksPara(
      projetos,
      amostras.map((item) => item.card),
      sessoes.filter((sessao) => sessao.cards.some((item) => amostras.some((amostra) => amostra.card.id === item.id))),
    ),
  }
}

function entrega(
  projetos: ProjetoComIlha[],
  cards: Card[],
  periodo: Periodo,
  blocos: { inicio: Date; fim: Date }[],
  ancora: Date,
  sessoes: SessaoDetalhe[],
): EntregaEstatisticas {
  const emEscopo = cards.filter((card) => projetos.some((projeto) => projeto.id === card.projeto_id))
  const lead = emEscopo.filter((card) => card.coluna === 'done' && estaNoPeriodo(card.concluido_em, periodo))
  const ciclo = emEscopo.filter((card) => card.em_testes_em && estaNoPeriodo(card.em_testes_em, periodo))
  const espera = emEscopo.filter((card) =>
    (card.coluna === 'testing' || card.coluna === 'done') && card.em_testes_em,
  )
  const { entrega: semanas } = estatisticasPorSemana(projetos, cards, blocos, sessoes)
  return {
    concluidos_por_semana: semanas,
    lead_time: medianaDuracao(lead, (card) => duracaoSegundos(card.criado_em, card.concluido_em), 'cards_concluidos_no_periodo', projetos, sessoes),
    cycle_time: medianaDuracao(ciclo, (card) => duracaoSegundos(card.iniciado_em, card.em_testes_em), 'cards_que_entraram_em_testes_no_periodo', projetos, sessoes),
    espera_em_testes: medianaDuracao(
      espera,
      (card) => duracaoNoPeriodo(
        card.em_testes_em,
        card.coluna === 'done' && card.concluido_em ? card.concluido_em : ancora.toISOString(),
        periodo,
      ),
      'trechos_em_testes_atual_recortados_ao_periodo',
      projetos,
      sessoes,
    ),
  }
}

function benchmarks(
  projetos: ProjetoComIlha[],
  cards: Card[],
  periodo: Periodo,
  blocos: { inicio: Date; fim: Date }[],
  sessoes: SessaoDetalhe[],
  incluirForaDosProjetos = false,
): EstatisticasGerais['benchmarks'] {
  const agentes = ['claude', 'codex']
  const escopoCards = cards.filter((card) => projetos.some((projeto) => projeto.id === card.projeto_id))
  const porTipo: BenchmarkAgenteEstatisticas[] = ['feature', 'bug', 'tarefa'].flatMap((tipo) =>
    agentes.map((agente) => concluirBenchmarkAgente(
      agente, tipo, projetos,
      escopoCards.filter((card) => card.tipo === tipo),
      periodo, sessoes, false,
    )),
  )
  const sessoesNoEscopo = sessoes.filter((sessao) =>
    (sessao.projeto_slug !== null && projetos.some((projeto) => projeto.slug === sessao.projeto_slug) ||
      incluirForaDosProjetos && sessao.projeto_slug === null) &&
    estaNoPeriodo(sessao.inicio_em, periodo),
  )
  const porModeloMap = new Map<string, BenchmarkModeloEstatisticas>()
  const porEsforcoMap = new Map<string, BenchmarkEsforcoEstatisticas>()
  for (const sessao of sessoesNoEscopo) {
    const tokens = tokensDaSessao(sessao)
    const tempo = sessao.tempo ?? ZERO_TEMPO
    const projeto = projetos.find((item) => item.slug === sessao.projeto_slug)
    const cardsDaSessao = cards.filter((card) => sessao.cards.some((item) => item.id === card.id))
    const links = linksPara(projeto ? [projeto] : [], cardsDaSessao, [sessao])
    const chaveModelo = sessao.agente + '|' + (sessao.modelo ?? '')
    const modeloAtual = porModeloMap.get(chaveModelo)
    if (modeloAtual) {
      modeloAtual.tokens = somarTokens([modeloAtual.tokens, tokens])
      modeloAtual.tempo = somarTempo([modeloAtual.tempo, tempo])
      modeloAtual.sessoes += 1
      modeloAtual.links = linksPara(
        projetos.filter((item) => modeloAtual.links.projetos.some((link) => link.id === item.id) || item.id === projeto?.id),
        [...cardsDaSessao, ...cards.filter((card) => modeloAtual.links.cards.some((link) => link.id === card.id))],
        [...sessoes.filter((item) => modeloAtual.links.sessoes.some((link) => link.hash === item.sessao_hash)), sessao],
      )
    } else {
      porModeloMap.set(chaveModelo, {
        agente: sessao.agente, modelo: sessao.modelo, tokens, tempo, sessoes: 1, links,
      })
    }
    for (const trecho of (sessao.trechos ?? []).filter((item) => item.parte === 'modelo' && item.esforco)) {
      const esforco = trecho.esforco ?? null
      const chave = [sessao.agente, sessao.modelo ?? '', esforco ?? ''].join('|')
      const atual = porEsforcoMap.get(chave)
      const partes: TempoPartes = { ...ZERO_TEMPO, modelo: trecho.segundos, ativo: trecho.segundos }
      if (atual) {
        atual.tempo = somarTempo([atual.tempo, partes])
        atual.trechos += 1
        atual.sessoes = new Set([...sessoesNoEscopo.filter((item) =>
          item.agente === sessao.agente && item.modelo === sessao.modelo &&
          (item.trechos ?? []).some((parte) => parte.parte === 'modelo' && parte.esforco === esforco),
        ).map((item) => item.sessao_hash)]).size
        atual.links = linksPara(
          projetos.filter((item) => atual.links.projetos.some((link) => link.id === item.id) || item.id === projeto?.id),
          [...cardsDaSessao, ...cards.filter((card) => atual.links.cards.some((link) => link.id === card.id))],
          [...sessoes.filter((item) => atual.links.sessoes.some((link) => link.hash === item.sessao_hash)), sessao],
        )
      } else {
        porEsforcoMap.set(chave, {
          agente: sessao.agente, modelo: sessao.modelo, esforco,
          tempo: partes, trechos: 1, sessoes: 1, links,
        })
      }
    }
  }
  const semana = estatisticasPorSemana(projetos, cards, blocos, sessoes, incluirForaDosProjetos).benchmarks
  for (const modelo of porModeloMap.values()) {
    const amostras = sessoesNoEscopo.filter((s) => s.agente === modelo.agente && s.modelo === modelo.modelo)
    const ids = new Set(amostras.flatMap((s) => s.cards.map((c) => c.id)))
    modelo.medianas = eficiencia(escopoCards.filter((c) => ids.has(c.id)), amostras, [], periodo)
    modelo.papel = null
  }
  return {
    minimo_amostra: MINIMO_AMOSTRA,
    agentes: agentes.map((agente) => concluirBenchmarkAgente(
      agente, null, projetos, escopoCards, periodo, sessoes, incluirForaDosProjetos,
    )),
    por_tipo_card: porTipo,
    por_modelo: [...porModeloMap.values()],
    por_esforco: [...porEsforcoMap.values()],
    semanal: semana,
  }
}

function saude(
  projetos: ProjetoComIlha[],
  cards: Card[],
  insights: Insight[],
  ancora: Date,
  sessoes: SessaoDetalhe[],
  periodo: Periodo,
  incluirForaDosProjetos: boolean,
): EstatisticasGerais['saude'] {
  const changelog: SeloChangelogEstatisticas[] = projetos.map((projeto) => ({
    projeto_id: projeto.id,
    projeto_slug: projeto.slug,
    projeto: projeto.nome,
    selo: projeto.selo_changelog ?? null,
    verificado_em: projeto.selo_changelog ? ancora.toISOString() : null,
    verificacao_disponivel: Boolean(projeto.selo_changelog),
    url: '/projetos/' + encodeURIComponent(projeto.slug) + '/changelog',
  }))
  const severidades = new Map<string, { quantidade: number; cards: Card[]; projetos: ProjetoComIlha[]; sessoes: SessaoDetalhe[] }>()
  for (const insight of insights.filter((item) => !item.entendido && projetos.some((projeto) => projeto.id === item.projeto_id))) {
    const atual = severidades.get(insight.severidade) ?? { quantidade: 0, cards: [], projetos: [], sessoes: [] }
    atual.quantidade += 1
    if (insight.card_id !== null) {
      const card = cards.find((item) => item.id === insight.card_id)
      if (card && !atual.cards.some((item) => item.id === card.id)) atual.cards.push(card)
    }
    if (insight.projeto_id !== null) {
      const projeto = projetos.find((item) => item.id === insight.projeto_id)
      if (projeto && !atual.projetos.some((item) => item.id === projeto.id)) atual.projetos.push(projeto)
    }
    if (insight.sessao_hash) {
      const sessao = sessoes.find((item) => item.sessao_hash === insight.sessao_hash)
      if (sessao && !atual.sessoes.some((item) => item.sessao_hash === sessao.sessao_hash)) atual.sessoes.push(sessao)
    } else if (insight.projeto_slug) {
      const sessao = sessoes.find((item) =>
        item.projeto_slug === insight.projeto_slug &&
        (!insight.card_id || item.cards.some((card) => card.id === insight.card_id)) &&
        (!insight.agente || item.agente === insight.agente),
      )
      if (sessao) atual.sessoes.push(sessao)
    }
    severidades.set(insight.severidade, atual)
  }
  return {
    base: 'estado_atual',
    changelog,
    insights_abertos: [...severidades.entries()].map(([severidade, item]) => ({
      severidade,
      quantidade: item.quantidade,
      links: linksPara(item.projetos, item.cards, item.sessoes),
    })),
    backup: {
      ultimo_em: new Date(ancora.getTime() - 0.4 * 86_400_000).toISOString(),
      ultimo_ok: true,
      ultimo_nome: 'skyle-demo-diario.zip',
      ultimo_sucesso_em: new Date(ancora.getTime() - 0.4 * 86_400_000).toISOString(),
      ultimo_sucesso_nome: 'skyle-demo-diario.zip',
    },
    uso_fora_dos_projetos: incluirForaDosProjetos
      ? somarTokens(sessoes.filter((sessao) => sessao.projeto_slug === null && estaNoPeriodo(sessao.inicio_em, periodo)).map(tokensDaSessao))
      : null,
    motivo_uso_fora_nulo: incluirForaDosProjetos
      ? null
      : 'uso_sem_projeto_nao_pode_ser_atribuido_a_workspace',
  }
}

function montarEstatisticas(contexto: ContextoDemoEstatisticas): EstatisticasGerais {
  const workspaceTexto = contexto.consulta.get('workspace_id')
  const workspaceId = workspaceTexto === null ? null : Number(workspaceTexto)
  const workspace = workspaceId === null
    ? null
    : contexto.workspaces.find((item) => item.id === workspaceId) ?? null
  const escopo: EstatisticasGerais['escopo'] = workspaceTexto === null ? 'skyle' : 'workspace'
  const projetos = escopo === 'workspace'
    ? contexto.projetos.filter((projeto) => projeto.workspace_id === workspaceId)
    : contexto.projetos
  const { periodo, anterior } = periodoDaConsulta(contexto.consulta, contexto.ancora)
  const janelas = mapearJanelas(projetos, contexto.cards, periodo, contexto.ancora, contexto.sessoes)
  const janelasAnteriores = mapearJanelas(projetos, contexto.cards, anterior, contexto.ancora, contexto.sessoes)
  const incluirForaDosProjetos = escopo === 'skyle'
  const atuais = metricasDaJanela(projetos, janelas, contexto.cards, contexto.bugs, periodo, contexto.ancora, contexto.sessoes, incluirForaDosProjetos)
  const passadas = metricasDaJanela(projetos, janelasAnteriores, contexto.cards, contexto.bugs, anterior, contexto.ancora, contexto.sessoes, incluirForaDosProjetos)
  const cobertura = coberturaAnterior(passadas, contexto.cards, anterior, projetos)
  const resumoProjetos = janelas.map((janela) => {
    const atual = resumoProjeto(janela, contexto.cards, contexto.bugs, periodo, contexto.ancora, contexto.sessoes)
    const anteriorProjeto = mapearJanelas([janela.projeto], contexto.cards, anterior, contexto.ancora, contexto.sessoes)[0]
    atual.workspace = contexto.workspaces.find((item) => item.id === janela.projeto.workspace_id)?.nome ?? 'Workspace fictício'
    atual.anterior = metricasDaJanela(
      [janela.projeto], [anteriorProjeto],
      contexto.cards.filter((card) => card.projeto_id === janela.projeto.id),
      contexto.bugs,
      anterior,
      contexto.ancora,
      contexto.sessoes,
    )
    return atual
  })
  const varKeys: [string, number, number, boolean][] = [
    ['entrada', atuais.tokens.entrada, passadas.tokens.entrada, cobertura.uso_tokens],
    ['saida', atuais.tokens.saida, passadas.tokens.saida, cobertura.uso_tokens],
    ['raciocinio', atuais.tokens.raciocinio, passadas.tokens.raciocinio, cobertura.uso_tokens],
    ['cache_lido', atuais.tokens.cache_lido, passadas.tokens.cache_lido, cobertura.uso_tokens],
    ['cache_criado', atuais.tokens.cache_criado, passadas.tokens.cache_criado, cobertura.uso_tokens],
    ['custo', atuais.tokens.custo ?? 0, passadas.tokens.custo ?? 0, cobertura.uso_tokens],
    ['tempo_ativo_segundos', atuais.tempo_ativo_segundos, passadas.tempo_ativo_segundos, cobertura.tempo],
    ['cards_concluidos', atuais.cards_concluidos, passadas.cards_concluidos, cobertura.cards],
    ['bugs_corrigidos', atuais.bugs_corrigidos, passadas.bugs_corrigidos, cobertura.cards],
    ['versoes_fechadas', atuais.versoes_fechadas, passadas.versoes_fechadas, cobertura.versoes],
    ['commits_ligados', atuais.commits_ligados, passadas.commits_ligados, cobertura.commits],
  ]
  const variacoes = Object.fromEntries(varKeys.map(([chave, atual, passado, coberto]) => [
    chave, variacao(atual, passado, coberto),
  ]))
  const baseRanking = resumoProjetos
  const rankings: EstatisticasGerais['rankings'] = {
    por_tokens: Object.fromEntries(CHAVES_TOKENS.map((chave) => [
      chave,
      linhaDoRanking(baseRanking, (item) => chave === 'mensagens' ? item.metricas.tokens.mensagens : item.metricas.tokens[chave], 'tokens'),
    ])),
    por_custo: linhaDoRanking(baseRanking, (item) => item.metricas.tokens.custo ?? 0, 'USD'),
    por_tempo_ativo: linhaDoRanking(baseRanking, (item) => item.metricas.tempo_ativo_segundos, 'segundos'),
    por_cards_concluidos: linhaDoRanking(baseRanking, (item) => item.metricas.cards_concluidos, 'cards'),
    parados: resumoProjetos.filter((item) => item.parado).map((item) => item.id),
  }
  const workspaces: ResumoWorkspaceEstatisticas[] = escopo === 'skyle'
    ? contexto.workspaces.map((item) => {
        const projetosWorkspace = contexto.projetos.filter((projeto) => projeto.workspace_id === item.id)
        const atuaisWorkspace = mapearJanelas(projetosWorkspace, contexto.cards, periodo, contexto.ancora, contexto.sessoes)
        const anterioresWorkspace = mapearJanelas(projetosWorkspace, contexto.cards, anterior, contexto.ancora, contexto.sessoes)
        return {
          id: item.id,
          nome: item.nome,
          metricas: metricasDaJanela(projetosWorkspace, atuaisWorkspace, contexto.cards, contexto.bugs, periodo, contexto.ancora, contexto.sessoes),
          anterior: metricasDaJanela(projetosWorkspace, anterioresWorkspace, contexto.cards, contexto.bugs, anterior, contexto.ancora, contexto.sessoes),
        }
      })
    : []
  const blocos = blocosSemanais(periodo)
  const entregas = entrega(projetos, contexto.cards, periodo, blocos, contexto.ancora, contexto.sessoes)
  return {
    escopo,
    workspace_id: workspaceId,
    workspace_nome: workspace?.nome ?? null,
    periodo,
    periodo_anterior: anterior,
    cobertura_anterior: cobertura,
    totais: atuais,
    totais_anterior: passadas,
    variacoes,
    projetos: resumoProjetos,
    rankings,
    workspaces,
    benchmarks: benchmarks(projetos, contexto.cards, periodo, blocos, contexto.sessoes, incluirForaDosProjetos),
    entrega: entregas,
    saude: saude(projetos, contexto.cards, contexto.insights, contexto.ancora, contexto.sessoes, periodo, incluirForaDosProjetos),
    visual: visualDemo(contexto, projetos, periodo, incluirForaDosProjetos),
  }
}

function visualDemo(contexto: ContextoDemoEstatisticas, projetos: ProjetoComIlha[], periodo: Periodo, incluirFora: boolean): NonNullable<EstatisticasGerais['visual']> {
  const diario: NonNullable<EstatisticasGerais['visual']>['diario'] = []
  let inicio = new Date(periodo.desde)
  const fimPeriodo = new Date(periodo.ate)
  while (inicio < fimPeriodo) {
    const fim = new Date(Math.min(somarDias(inicioDoDia(inicio), 1).getTime(), fimPeriodo.getTime()))
    const dia = makePeriodo(inicio, fim)
    const janelas = mapearJanelas(projetos, contexto.cards, dia, contexto.ancora, contexto.sessoes)
    const metricas = metricasDaJanela(projetos, janelas, contexto.cards, contexto.bugs, dia, contexto.ancora, contexto.sessoes, incluirFora)
    diario.push({ dia: inicio.toISOString().slice(0, 10), tokens: metricas.tokens, tempo_ativo_segundos: metricas.tempo_ativo_segundos, cards_concluidos: metricas.cards_concluidos })
    inicio = fim
  }
  const referencia = new Date(fimPeriodo.getTime() - 1)
  const segunda = inicioDoDia(referencia)
  segunda.setDate(segunda.getDate() - (segunda.getDay() + 6) % 7 - 49)
  const oitoSemanas = makePeriodo(segunda, fimPeriodo)
  const filas = contexto.cards.filter((c) => projetos.some((p) => p.id === c.projeto_id) && estaNoPeriodo(c.iniciado_em, periodo)).map((c) => duracaoSegundos(c.criado_em, c.iniciado_em)).filter((n): n is number => n !== null)
  const ferramentas = new Map<string, number>()
  for (const sessao of contexto.sessoes.filter((s) => projetos.some((p) => p.slug === s.projeto_slug) || incluirFora && s.projeto_slug === null)) {
    for (const trecho of sessao.trechos ?? []) {
      if (trecho.parte !== 'ferramenta' || !trecho.executavel) continue
      const segundos = Math.max(0, (Math.min(new Date(trecho.fim).getTime(), fimPeriodo.getTime()) - Math.max(new Date(trecho.inicio).getTime(), new Date(periodo.desde).getTime())) / 1000)
      ferramentas.set(trecho.executavel, (ferramentas.get(trecho.executavel) ?? 0) + segundos)
    }
  }
  const ciclos = projetos.map((p) => {
    const cards = contexto.cards.filter((c) => c.projeto_id === p.id)
    const e = entrega([p], cards, periodo, blocosSemanais(periodo), contexto.ancora, contexto.sessoes)
    const amostras = cards.filter((c) => estaNoPeriodo(c.iniciado_em, periodo)).map((c) => duracaoSegundos(c.criado_em, c.iniciado_em)).filter((n): n is number => n !== null)
    return { projeto_id: p.id, fila: { ...e.cycle_time, n: amostras.length, aviso_amostra: amostras.length < MINIMO_AMOSTRA, mediana_segundos: mediana(amostras), base: 'criacao_ate_inicio' }, ciclo: e.cycle_time, espera: e.espera_em_testes, total: e.lead_time }
  })
  return { diario, ciclos, ferramentas: [...ferramentas].filter(([, segundos]) => segundos > 0).map(([nome, segundos]) => ({ nome, segundos })).sort((a, b) => b.segundos - a.segundos).slice(0, 10), fila_mediana_segundos: mediana(filas), semanas: estatisticasPorSemana(projetos, contexto.cards, blocosSemanais(oitoSemanas), contexto.sessoes).entrega }
}

export function estatisticasGeraisDemo(contexto: ContextoDemoEstatisticas): EstatisticasGerais {
  return montarEstatisticas(contexto)
}

function celulaCsv(valor: unknown): string {
  const bruto = valor === null || valor === undefined ? '' : String(valor)
  const texto = typeof valor === 'string' && /^[\s]*[=+\-@]/.test(bruto) ? "'" + bruto : bruto
  return '"' + texto.replace(/"/g, '""') + '"'
}

type LinhaCsvDemo = Record<string, unknown>

function achatarCsv(valor: unknown, prefixo = '', saida: LinhaCsvDemo = {}): LinhaCsvDemo {
  if (Array.isArray(valor)) {
    if (prefixo) {
      saida[prefixo] = valor
        .filter((item) => item === null || typeof item !== 'object')
        .map((item) => item === null ? '' : String(item))
        .join('; ')
    }
    return saida
  }
  if (valor && typeof valor === 'object') {
    for (const [chave, item] of Object.entries(valor)) {
      if (['links', 'url', 'aba_estatisticas'].includes(chave)) continue
      if (chave === 'metricas' && item && typeof item === 'object') {
        achatarCsv(item, prefixo, saida)
      } else if (['tokens', 'tempo'].includes(chave) && item && typeof item === 'object') {
        achatarCsv(item, prefixo ? `${prefixo}_${chave}` : chave, saida)
      } else if (item && typeof item === 'object') {
        achatarCsv(item, prefixo ? `${prefixo}_${chave}` : chave, saida)
      } else {
        saida[prefixo ? `${prefixo}_${chave}` : chave] = item
      }
    }
    return saida
  }
  if (prefixo) saida[prefixo] = valor
  return saida
}

function linhaDaSecao(dados: EstatisticasGerais, categoria: string, valor: unknown): LinhaCsvDemo {
  const campos = valor && typeof valor === 'object' && !Array.isArray(valor)
    ? valor as Record<string, unknown>
    : { valor }
  const periodo = categoria === 'anterior' ? dados.periodo_anterior : dados.periodo
  return {
    categoria,
    escopo: dados.escopo,
    workspace_id: dados.workspace_id,
    workspace_nome: dados.workspace_nome,
    desde: periodo.desde,
    ate: periodo.ate,
    ...achatarCsv(campos),
  }
}

function linhasDaSecao(dados: EstatisticasGerais, secao: SecaoExportacaoEstatisticas): LinhaCsvDemo[] {
  if (secao === 'totais') {
    return [
      linhaDaSecao(dados, 'atual', dados.totais),
      linhaDaSecao(dados, 'anterior', dados.totais_anterior),
      ...Object.entries(dados.variacoes).map(([chave, valor]) => linhaDaSecao(dados, `variacao_${chave}`, { valor })),
    ]
  }
  if (secao === 'projetos') {
    return dados.projetos.map((item) => linhaDaSecao(dados, 'projeto', item))
  }
  if (secao === 'workspaces') {
    return dados.workspaces.map((item) => linhaDaSecao(dados, 'workspace', item))
  }
  if (secao === 'benchmarks') {
    return [
      ...(dados.visual?.ferramentas ?? []).map((item) => linhaDaSecao(dados, 'ferramenta', item)),
      ...dados.benchmarks.agentes.map((item) => linhaDaSecao(dados, 'benchmarks_agentes', item)),
      ...dados.benchmarks.por_tipo_card.map((item) => linhaDaSecao(dados, 'benchmarks_por_tipo_card', item)),
      ...dados.benchmarks.por_modelo.map((item) => linhaDaSecao(dados, 'benchmarks_por_modelo', item)),
      ...dados.benchmarks.por_esforco.map((item) => linhaDaSecao(dados, 'benchmarks_por_esforco', item)),
      ...dados.benchmarks.semanal.map((item) => linhaDaSecao(dados, 'benchmarks_semanal', item)),
    ]
  }
  if (secao === 'entrega') {
    return [
      ...(dados.visual?.ciclos ?? []).map((item) => linhaDaSecao(dados, 'ciclo_projeto', item)),
      ...dados.entrega.concluidos_por_semana.map((item) => linhaDaSecao(dados, 'concluidos_por_semana', item)),
      linhaDaSecao(dados, 'lead_time', dados.entrega.lead_time),
      linhaDaSecao(dados, 'cycle_time', dados.entrega.cycle_time),
      linhaDaSecao(dados, 'espera_em_testes', dados.entrega.espera_em_testes),
    ]
  }
  return [
    ...dados.saude.changelog.map((item) => linhaDaSecao(dados, 'changelog', item)),
    ...dados.saude.insights_abertos.map((item) => linhaDaSecao(dados, 'insight', item)),
    linhaDaSecao(dados, 'backup', dados.saude.backup),
    ...(dados.saude.uso_fora_dos_projetos
      ? [linhaDaSecao(dados, 'uso_fora_dos_projetos', dados.saude.uso_fora_dos_projetos)]
      : []),
  ]
}

function csv(registros: LinhaCsvDemo[]): string {
  const colunas = [...new Set(registros.flatMap((linha) => Object.keys(linha)))]
  const linhas = [colunas, ...registros.map((linha) => colunas.map((coluna) => linha[coluna] ?? ''))]
  return '\uFEFF' + linhas.map((linha) => linha.map(celulaCsv).join(',')).join('\r\n') + '\r\n'
}

function bytesDeCsv(dados: EstatisticasGerais, secao: SecaoExportacaoEstatisticas): Uint8Array {
  return new TextEncoder().encode(csv(linhasDaSecao(dados, secao)))
}

function crc32(bytes: Uint8Array): number {
  let crc = 0xffffffff
  for (const byte of bytes) {
    crc ^= byte
    for (let indice = 0; indice < 8; indice += 1) {
      crc = (crc >>> 1) ^ ((crc & 1) ? 0xedb88320 : 0)
    }
  }
  return (crc ^ 0xffffffff) >>> 0
}

function juntar(partes: Uint8Array[]): Uint8Array {
  const tamanho = partes.reduce((soma, parte) => soma + parte.length, 0)
  const resultado = new Uint8Array(tamanho)
  let deslocamento = 0
  for (const parte of partes) {
    resultado.set(parte, deslocamento)
    deslocamento += parte.length
  }
  return resultado
}

function zipArquivos(arquivos: { nome: string; conteudo: Uint8Array }[]): Uint8Array {
  const encoder = new TextEncoder()
  const locais: Uint8Array[] = []
  const centrais: Uint8Array[] = []
  let deslocamento = 0
  for (const arquivo of arquivos) {
    const nomeBytes = encoder.encode(arquivo.nome)
    const crc = crc32(arquivo.conteudo)
    const local = new Uint8Array(30 + nomeBytes.length)
    const l = new DataView(local.buffer)
    l.setUint32(0, 0x04034b50, true)
    l.setUint16(4, 20, true)
    l.setUint16(6, 0, true)
    l.setUint16(8, 0, true)
    l.setUint16(10, 0, true)
    l.setUint16(12, 0x21, true)
    l.setUint32(14, crc, true)
    l.setUint32(18, arquivo.conteudo.length, true)
    l.setUint32(22, arquivo.conteudo.length, true)
    l.setUint16(26, nomeBytes.length, true)
    l.setUint16(28, 0, true)
    local.set(nomeBytes, 30)
    locais.push(local, arquivo.conteudo)
    const central = new Uint8Array(46 + nomeBytes.length)
    const c = new DataView(central.buffer)
    c.setUint32(0, 0x02014b50, true)
    c.setUint16(4, 20, true)
    c.setUint16(6, 20, true)
    c.setUint16(8, 0, true)
    c.setUint16(10, 0, true)
    c.setUint16(12, 0, true)
    c.setUint16(14, 0x21, true)
    c.setUint32(16, crc, true)
    c.setUint32(20, arquivo.conteudo.length, true)
    c.setUint32(24, arquivo.conteudo.length, true)
    c.setUint16(28, nomeBytes.length, true)
    c.setUint16(30, 0, true)
    c.setUint16(32, 0, true)
    c.setUint16(34, 0, true)
    c.setUint16(36, 0, true)
    c.setUint32(38, 0, true)
    c.setUint32(42, deslocamento, true)
    central.set(nomeBytes, 46)
    centrais.push(central)
    deslocamento += local.length + arquivo.conteudo.length
  }
  const blocoCentral = juntar(centrais)
  const fim = new Uint8Array(22)
  const e = new DataView(fim.buffer)
  e.setUint32(0, 0x06054b50, true)
  e.setUint16(4, 0, true)
  e.setUint16(6, 0, true)
  e.setUint16(8, arquivos.length, true)
  e.setUint16(10, arquivos.length, true)
  e.setUint32(12, blocoCentral.length, true)
  e.setUint32(16, deslocamento, true)
  e.setUint16(20, 0, true)
  return juntar([...locais, blocoCentral, fim])
}

export function exportarEstatisticasGeraisDemo(
  dados: EstatisticasGerais,
  secao: SecaoExportacaoEstatisticas,
  formato: 'csv' | 'zip',
): Response {
  const nome = 'estatisticas-gerais-' + secao
  if (formato === 'zip') {
    const secoes: SecaoExportacaoEstatisticas[] = ['totais', 'projetos', 'workspaces', 'benchmarks', 'entrega', 'saude']
    const arquivo = zipArquivos(secoes.map((item) => ({
      nome: item + '.csv',
      conteudo: bytesDeCsv(dados, item),
    })))
    return new Response(arquivo.buffer as ArrayBuffer, {
      headers: {
        'Content-Type': 'application/zip',
        'Content-Disposition': 'attachment; filename="estatisticas-gerais.zip"',
      },
    })
  }
  return new Response(csv(linhasDaSecao(dados, secao)), {
    headers: {
      'Content-Type': 'text/csv; charset=utf-8',
      'Content-Disposition': 'attachment; filename="' + nome + '.csv"',
    },
  })
}
