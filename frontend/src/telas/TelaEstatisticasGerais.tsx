// SPDX-License-Identifier: AGPL-3.0-or-later
import { Mensagem } from '../i18n/Mensagem.tsx'
import { t, mensagensDinamicas, idiomaAtual } from '../i18n/idioma.ts'
import { useEffect, useId, useMemo, useRef, useState, type ReactNode } from 'react'
import { api } from '../api/cliente.ts'
import { useRecurso } from '../api/useRecurso.ts'
import type {
  BenchmarkEsforcoEstatisticas,
  BenchmarkModeloEstatisticas,
  EstatisticasGerais,
  IndicadoresPeriodoEstatisticas,
  ItemRankingProjeto,
  LinksDrilldownEstatisticas,
  MedianaDuracaoEstatisticas,
  MedianasEficiencia,
  ResumoProjetoEstatisticas,
  SecaoExportacaoEstatisticas,
  TempoPartes,
  Workspace,
} from '../api/tipos.ts'
import { ChipAtualizacao } from '../componentes/ChipAtualizacao.tsx'
import { FiltroPeriodo } from '../componentes/FiltroPeriodo.tsx'
import {
  NOME_AGENTE,
  consultaDoPeriodo,
  custoEmDolares,
  porcentagem,
  tokensCobrados,
  tokensCompletos,
  tokensCurtos,
  type EscolhaPeriodo,
} from '../util/uso.ts'
import { duracao } from '../util/tempoTarefas.ts'
import { useModoEstatisticas } from './useModoEstatisticas.ts'
import { AnaliseEstatisticas } from './AnaliseEstatisticas.tsx'
import { TabelaEstatisticas } from './TabelaEstatisticas.tsx'
import { ResumoEstatisticas } from './ResumoEstatisticas.tsx'
import './TelaEstatisticasGerais.css'

type Props = {
  escopo: 'workspace' | 'todos'
  workspaces: Workspace[]
  workspaceAtual: Workspace | null
  aoTrocarWorkspace: (id: number) => void
  aoMudarEscopo: (escopo: 'workspace' | 'todos') => void
  aoNavegar: (href: string, workspaceId?: number) => void
}

type TipoRanking = 'por_tokens' | 'por_custo' | 'por_tempo_ativo' | 'por_cards_concluidos'
type CampoToken = 'entrada' | 'saida' | 'raciocinio' | 'cache_lido' | 'cache_criado'
type DetalheAberto = { titulo: string; links: LinksDrilldownEstatisticas; workspaceId: number | null; consulta: string }

const PERIOD0_INICIAL: EscolhaPeriodo = mensagensDinamicas(() => ({ tipo: 'dias', dias: 7 }))
const NOMES_TOKENS: Record<CampoToken, string> = mensagensDinamicas(() => ({
  entrada: t("comum.entradaNova.texto"),
  saida: t("comum.saidaIncluiRaciocinio.texto"),
  raciocinio: t("estatisticas.estatisticasGerais.raciocinioIncluidoNaSaida.texto"),
  cache_lido: t("comum.cacheLido.texto"),
  cache_criado: t("comum.cacheCriado.texto"),
}))
const ORDEM_TOKENS: CampoToken[] = ['entrada', 'saida', 'cache_lido', 'cache_criado', 'raciocinio']
const OPCOES_RANKING: Array<{ id: TipoRanking; nome: string }> = mensagensDinamicas(() => ([
  { id: 'por_tokens', nome: t("estatisticas.estatisticasGerais.tokensPorTipo.texto") },
  { id: 'por_custo', nome: t("comum.custoEquivalente.texto") },
  { id: 'por_tempo_ativo', nome: t("estatisticas.comum.tempoAtivo.texto") },
  { id: 'por_cards_concluidos', nome: t("estatisticas.comum.cardsConcluidos.texto") },
]))
const SECOES_EXPORTACAO: Array<{ id: SecaoExportacaoEstatisticas; nome: string }> = mensagensDinamicas(() => ([
  { id: 'totais', nome: t("estatisticas.estatisticasGerais.totais.texto") },
  { id: 'projetos', nome: t("estatisticas.estatisticasGerais.projetosEEficiencia.texto") },
  { id: 'workspaces', nome: t("comum.workspaces.texto") },
  { id: 'benchmarks', nome: t("estatisticas.estatisticasGerais.benchmarks.texto") },
  { id: 'entrega', nome: t("estatisticas.comum.ritmoDeEntrega.texto") },
  { id: 'saude', nome: t("estatisticas.estatisticasGerais.saude.texto") },
]))
const LINKS_VAZIOS: LinksDrilldownEstatisticas = {
  projeto_id: null,
  projeto_slug: null,
  projeto: null,
  aba_estatisticas: null,
  projetos: [],
  cards: [],
  sessoes: [],
}

const buscarEstatisticas = (consulta: string, sinal: AbortSignal): Promise<EstatisticasGerais> =>
  api.estatisticasGerais(consulta, sinal)

function montarConsulta(escopo: Props['escopo'], workspaceId: number | null, escolha: EscolhaPeriodo): string | null {
  const consultaPeriodo = consultaDoPeriodo(escolha)
  if (!consultaPeriodo || (escopo === 'workspace' && workspaceId === null)) return null
  const parametros = new URLSearchParams(consultaPeriodo)
  if (escopo === 'workspace' && workspaceId !== null) parametros.set('workspace_id', String(workspaceId))
  return parametros.toString()
}

function normalizarBusca(texto: string): string {
  return texto.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLocaleLowerCase(idiomaAtual())
}

function correspondeBusca(texto: string, busca: string): boolean {
  const termos = normalizarBusca(busca).split(/[^\p{L}\p{N}]+/u).filter(Boolean)
  const conteudo = normalizarBusca(texto)
  return termos.every((termo) => conteudo.includes(termo))
}

function nomeToken(chave: string): string {
  return chave in NOMES_TOKENS ? NOMES_TOKENS[chave as CampoToken] : chave.replaceAll('_', ' ')
}

function dataCurta(valor: string | null): string {
  if (!valor) return '—'
  const data = new Date(valor)
  return Number.isNaN(data.getTime()) ? '—' : new Intl.DateTimeFormat(idiomaAtual(), { dateStyle: 'short' }).format(data)
}

function dataFimExclusivo(valor: string): string {
  const instante = Date.parse(valor)
  return Number.isNaN(instante) ? '—' : dataCurta(new Date(instante - 1).toISOString())
}

function rotuloPeriodo(dados: EstatisticasGerais): string {
  const inicio = dataCurta(dados.periodo.desde)
  const fim = dataFimExclusivo(dados.periodo.ate)
  return t("comum.a.texto", { p0: inicio, p1: fim })
}

type Variacao = { texto: string; titulo: string; tom: 'bom' | 'ruim' | 'neutro' }

/** Variação contra o período anterior; `subirEhBom` decide a cor (null = sem juízo). */
function variacao(atual: number | null, anterior: number | null, disponivel: boolean, subirEhBom: boolean | null): Variacao {
  if (!disponivel || atual === null || anterior === null) return { texto: t("comum.semBase.texto"), titulo: t("comum.semBaseComparavelNoPeriodoAnterior.texto"), tom: 'neutro' }
  if (anterior === 0) return { texto: t("comum.semBase.texto"), titulo: t("estatisticas.estatisticasGerais.oPeriodoAnteriorEZeroNaoHaPercentual.texto"), tom: 'neutro' }
  const percentual = Math.round((atual / anterior - 1) * 100)
  if (percentual === 0) return { texto: '= 0%', titulo: t("estatisticas.estatisticasGerais.igualAoPeriodoAnterior.texto"), tom: 'neutro' }
  const subiu = percentual > 0
  const tom = subirEhBom === null ? 'neutro' : subiu === subirEhBom ? 'bom' : 'ruim'
  return {
    texto: `${subiu ? '↑' : '↓'} ${Math.abs(percentual)}%`,
    titulo: t("estatisticas.estatisticasGerais.contraOPeriodoAnterior.texto", { p0: subiu ? '+' : '−', p1: Math.abs(percentual) }),
    tom,
  }
}

const CORES_TOKENS: Record<Exclude<CampoToken, 'raciocinio'>, string> = {
  entrada: 'var(--sk-grafico-entrada)',
  saida: 'var(--sk-grafico-saida)',
  cache_lido: 'var(--sk-grafico-cache-lido)',
  cache_criado: 'var(--sk-grafico-cache-criado)',
}
const CORES_TEMPO = {
  modelo: 'var(--sk-tempo-modelo)',
  ferramenta: 'var(--sk-tempo-ferramenta)',
  usuario: 'var(--sk-tempo-usuario)',
  pausa: 'var(--sk-tempo-pausa)',
} as const

/** Barra empilhada decorativa; os números ficam no texto ao lado. */
function BarraEmpilhada({ partes }: { partes: Array<{ chave: string; valor: number; cor: string }> }) {
  const total = partes.reduce((soma, parte) => soma + Math.max(0, parte.valor), 0)
  return (
    <span className="estatisticas-gerais__empilhada" aria-hidden="true">
      {total > 0 && partes.filter((parte) => parte.valor > 0).map((parte) => (
        <span key={parte.chave} style={{ width: `${(parte.valor / total) * 100}%`, background: parte.cor }} />
      ))}
    </span>
  )
}

function textoAgente(agente: string): string {
  return NOME_AGENTE[agente] ?? agente
}

function tipoCard(texto: string | null): string {
  if (texto === 'feature') return t("estatisticas.comum.melhoria.texto")
  if (texto === 'bug') return t("comum.bug.texto")
  if (texto === 'tarefa') return t("comum.tarefa.texto")
  return texto ?? t("comum.todosOsTipos.texto")
}

function valorRanking(item: ItemRankingProjeto, tipo: TipoRanking, token?: string): string {
  if (tipo === 'por_tokens') return t("estatisticas.estatisticasGerais.tokens.texto", { p0: tokensCurtos(item.valor), p1: nomeToken(token ?? item.unidade) })
  if (tipo === 'por_custo') return custoEmDolares(item.valor)
  if (tipo === 'por_tempo_ativo') return duracao(item.valor)
  return t("estatisticas.estatisticasGerais.cards.texto", { p0: item.valor })
}

function amostraTexto(n: number, minimo: number): string {
  return t("estatisticas.estatisticasGerais.amostraPequenaMinimoDe.texto", { p0: n, p2: minimo })
}

function textoMotivoUsoFora(motivo: string | null): string {
  if (motivo === null) return t("estatisticas.estatisticasGerais.nenhumUsoForaDosProjetosRegistrado.texto")
  if (motivo === 'uso_sem_projeto_nao_pode_ser_atribuido_a_workspace') {
    return t("estatisticas.estatisticasGerais.oUsoForaDosProjetosNaoPertenceANenhum.texto")
  }
  return motivo.replaceAll('_', ' ')
}

function rotuloSeveridade(severidade: string): string {
  return ({ info: t("comum.info.texto"), atencao: t("comum.atencao.texto"), alerta: t("comum.alerta.texto") } as Record<string, string>)[severidade] ?? severidade
}

function NumeroDetalhavel({
  rotulo,
  valor,
  aoAbrir,
}: {
  rotulo: string
  valor: ReactNode
  aoAbrir: () => void
}) {
  return (
    <button type="button" className="estatisticas-gerais__numero-detalhavel" aria-label={t("estatisticas.estatisticasGerais.verDetalhesDe.texto", { p0: rotulo })} onClick={aoAbrir}>
      {valor}
    </button>
  )
}

function Delta({ variacao: dado }: { variacao?: Variacao }) {
  if (!dado) return null
  return (
    <span className={`estatisticas-gerais__delta estatisticas-gerais__delta--${dado.tom}`} title={dado.titulo}>
      {dado.texto}
      <span className="sr-only"> ({dado.titulo})</span>
    </span>
  )
}

function BotaoIndicador({
  nome,
  valor,
  detalhe,
  delta,
  nota,
  variante = 'destaque',
  cor,
  aoAbrir,
}: {
  nome: string
  valor: string
  detalhe?: string
  delta?: Variacao
  nota?: string
  variante?: 'destaque' | 'compacto'
  cor?: string
  aoAbrir: () => void
}) {
  return (
    <button type="button" className={`estatisticas-gerais__indicador estatisticas-gerais__indicador--${variante}`} onClick={aoAbrir}>
      <span className="estatisticas-gerais__indicador-nome">
        {cor && <span className="estatisticas-gerais__legenda-cor" style={{ background: cor }} aria-hidden="true" />}
        {nome}
      </span>
      <span className="estatisticas-gerais__indicador-linha">
        <span className="estatisticas-gerais__indicador-valor" title={detalhe}>{valor}</span>
        <Delta variacao={delta} />
      </span>
      {nota && <span className="estatisticas-gerais__indicador-nota">{nota}</span>}
    </button>
  )
}

function Secao({ id, titulo, descricao, children, className = '' }: { id?: string; titulo: string; descricao?: string; children: ReactNode; className?: string }) {
  const tituloId = useId()
  return (
    <section id={id} className={`estatisticas-gerais__secao ${className}`.trim()} aria-labelledby={tituloId}>
      <header className="estatisticas-gerais__secao-cabecalho">
        <div>
          <h2 id={tituloId} className="titulo-secao">{titulo}</h2>
          {descricao && <p className="texto-apoio">{descricao}</p>}
        </div>
      </header>
      {children}
    </section>
  )
}

function Vazio({ children }: { children: ReactNode }) {
  return <p className="estatisticas-gerais__vazio texto-apoio">{children}</p>
}

function LinksDetalhe({
  detalhe,
  dados,
  aoNavegar,
  aoFechar,
}: {
  detalhe: DetalheAberto
  dados: EstatisticasGerais
  aoNavegar: Props['aoNavegar']
  aoFechar: () => void
}) {
  const titulo = useRef<HTMLHeadingElement>(null)
  const resumoPorSlug = new Map(dados.projetos.map((item) => [item.slug, item]))
  const resumoPorId = new Map(dados.projetos.map((item) => [item.id, item]))
  const inferirWorkspace = (url: string): number | undefined => {
    try {
      const pathname = new URL(url, window.location.origin).pathname
      const slugCodificado = pathname.match(/^\/projetos\/([^/]+)/)?.[1]
      const slug = slugCodificado ? decodeURIComponent(slugCodificado) : null
      return slug ? resumoPorSlug.get(slug)?.workspace_id : undefined
    } catch {
      return undefined
    }
  }
  const projetosPorLink = detalhe.links.projetos.map((link) => {
    const resumo = resumoPorId.get(link.id) ?? resumoPorSlug.get(link.slug)
    return {
      chave: `${link.id}-${link.slug}`,
      nome: resumo?.nome ?? link.nome,
      slug: link.slug,
      url: link.aba_estatisticas || link.projeto || `/projetos/${encodeURIComponent(link.slug)}/estatisticas`,
      workspaceId: resumo?.workspace_id,
    }
  })
  const resumoPorIdDireto = detalhe.links.projeto_id === null ? null : resumoPorId.get(detalhe.links.projeto_id)
  const slugDireto = detalhe.links.projeto_slug ?? resumoPorIdDireto?.slug ?? null
  const resumoDireto = slugDireto ? resumoPorSlug.get(slugDireto) : resumoPorIdDireto
  const urlDireta = detalhe.links.aba_estatisticas || detalhe.links.projeto
  if (slugDireto && !projetosPorLink.some((item) => item.slug === slugDireto)) {
    projetosPorLink.push({
      chave: `direto-${slugDireto}`,
      nome: resumoDireto?.nome ?? detalhe.links.projeto_slug ?? slugDireto,
      slug: slugDireto,
      url: urlDireta ?? `/projetos/${encodeURIComponent(slugDireto)}/estatisticas`,
      workspaceId: resumoDireto?.workspace_id ?? detalhe.workspaceId ?? undefined,
    })
  }
  const temLink = projetosPorLink.length > 0 || detalhe.links.cards.length > 0 || detalhe.links.sessoes.length > 0

  useEffect(() => {
    titulo.current?.focus({ preventScroll: true })
    titulo.current?.scrollIntoView?.({ block: 'nearest', behavior: 'auto' })
  }, [])

  return (
    <section
      className="estatisticas-gerais__detalhe"
      role="dialog"
      aria-modal="false"
      aria-labelledby="estatisticas-detalhe-titulo"
      onKeyDown={(evento) => {
        if (evento.key === 'Escape') {
          evento.preventDefault()
          aoFechar()
        }
      }}
    >
      <div className="estatisticas-gerais__detalhe-topo">
        <div>
          <div className="rotulo-secao">{t("estatisticas.estatisticasGerais.detalheAgregado.texto")}</div>
          <h2 id="estatisticas-detalhe-titulo" className="titulo-secao" ref={titulo} tabIndex={-1}>{detalhe.titulo}</h2>
        </div>
        <button type="button" className="botao-claro" onClick={aoFechar}>{t("comum.fechar.texto")}</button>
      </div>
      {!temLink ? (
        <p className="texto-apoio">{t("estatisticas.estatisticasGerais.nenhumRegistroNoPeriodoTemUmDestinoDeDetalhe.texto")}</p>
      ) : (
        <div className="estatisticas-gerais__detalhe-listas">
          {projetosPorLink.length > 0 && (
            <div>
              <h3>{t("comum.projetos.texto")}</h3>
              <ul>
                {projetosPorLink.map((item) => (
                  <li key={item.chave}>
                    <a href={item.url} onClick={(evento) => { evento.preventDefault(); aoNavegar(item.url, item.workspaceId ?? inferirWorkspace(item.url) ?? undefined) }}>
                      {item.nome} <span className="texto-apoio">{t("estatisticas.estatisticasGerais.abrirEstatisticas.texto")}</span>
                    </a>
                  </li>
                ))}
              </ul>
            </div>
          )}
          {detalhe.links.cards.length > 0 && (
            <div>
              <h3>{t("estatisticas.estatisticasGerais.cardsRelacionados.texto")}</h3>
              <ul>
                {detalhe.links.cards.map((card) => (
                  <li key={card.id}>
                    <a href={card.url} onClick={(evento) => { evento.preventDefault(); aoNavegar(card.url, inferirWorkspace(card.url) ?? detalhe.workspaceId ?? undefined) }}>
                      #{card.numero} · {card.titulo}
                    </a>
                  </li>
                ))}
              </ul>
            </div>
          )}
          {detalhe.links.sessoes.length > 0 && (
            <div>
              <h3>{t("estatisticas.estatisticasGerais.sessoesRelacionadas.texto")}</h3>
              <ul>
                {detalhe.links.sessoes.map((sessao) => (
                  <li key={sessao.hash}>
                    <a href={sessao.url} onClick={(evento) => { evento.preventDefault(); aoNavegar(sessao.url) }}>{t("frases.estatisticasGerais.sessao", { textoAgenteagente: textoAgente(sessao.agente), valor: sessao.modelo ? ` · ${sessao.modelo}` : '', valor2: sessao.hash.slice(0, 8) })}</a>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}
    </section>
  )
}

function CelulaTokens({
  tokens,
  links,
  aoAbrir,
  contexto,
}: {
  tokens: IndicadoresPeriodoEstatisticas['tokens']
  links?: LinksDrilldownEstatisticas
  aoAbrir?: (titulo: string, links: LinksDrilldownEstatisticas) => void
  contexto: string
}) {
  const campos = [
    ['entrada', t("comum.entrada.texto"), tokens.entrada],
    ['saida', t("comum.saida.texto"), tokens.saida],
    ['cache_lido', t("comum.cacheLido.texto"), tokens.cache_lido],
    ['cache_criado', t("comum.cacheCriado.texto"), tokens.cache_criado],
  ] as const
  return (
    <div className="estatisticas-gerais__celula-tokens">
      <BarraEmpilhada partes={campos.map(([campo, , valor]) => ({ chave: campo, valor, cor: CORES_TOKENS[campo] }))} />
      {campos.map(([campo, nome, valor]) => {
        const rotulo = t("estatisticas.estatisticasGerais.tokens.detalhe", { p0: contexto, p1: nomeToken(campo), p2: tokensCompletos(valor) })
        const conteudo = <><span className="estatisticas-gerais__legenda-cor" style={{ background: CORES_TOKENS[campo] }} aria-hidden="true" />{nome} <b>{tokensCurtos(valor)}</b></>
        return links && aoAbrir ? (
          <NumeroDetalhavel key={campo} rotulo={rotulo} valor={conteudo} aoAbrir={() => aoAbrir(rotulo, links)} />
        ) : <span key={campo}>{conteudo}</span>
      })}
    </div>
  )
}

function CelulaTempo({
  tempo,
  links,
  aoAbrir,
  contexto,
}: {
  tempo: TempoPartes
  links?: LinksDrilldownEstatisticas
  aoAbrir?: (titulo: string, links: LinksDrilldownEstatisticas) => void
  contexto: string
}) {
  const campos = [
    ['ativo', t("comum.ativo.texto"), tempo.ativo],
    ['modelo', t("comum.modelo.rotulo"), tempo.modelo],
    ['ferramenta', t("comum.ferramentas.texto"), tempo.ferramenta],
    ['usuario', t("estatisticas.estatisticasGerais.espera.texto"), tempo.usuario],
    ['pausa', t("estatisticas.estatisticasGerais.pausas.texto"), tempo.pausa],
  ] as const
  return (
    <div className="estatisticas-gerais__celula-tempo">
      <BarraEmpilhada partes={(['modelo', 'ferramenta', 'usuario', 'pausa'] as const).map((campo) => ({ chave: campo, valor: tempo[campo], cor: CORES_TEMPO[campo] }))} />
      {campos.map(([campo, nome, valor]) => {
        const rotulo = `${contexto} · ${nome.toLocaleLowerCase(idiomaAtual())}: ${duracao(valor)}`
        const cor = campo === 'ativo' ? null : CORES_TEMPO[campo]
        const conteudo = <>{cor && <span className="estatisticas-gerais__legenda-cor" style={{ background: cor }} aria-hidden="true" />}{nome} <b>{duracao(valor)}</b></>
        return links && aoAbrir ? (
          <NumeroDetalhavel key={campo} rotulo={rotulo} valor={conteudo} aoAbrir={() => aoAbrir(rotulo, links)} />
        ) : <span key={campo}>{conteudo}</span>
      })}
    </div>
  )
}

function CelulaMedianas({
  eficiencia,
  links,
  aoAbrir,
  contexto,
}: {
  eficiencia: MedianasEficiencia
  links: LinksDrilldownEstatisticas
  aoAbrir: (titulo: string, links: LinksDrilldownEstatisticas) => void
  contexto: string
}) {
  const tokens = [
    ['mediana_entrada', t("comum.entrada.texto"), eficiencia.mediana_entrada],
    ['mediana_saida', t("comum.saida.texto"), eficiencia.mediana_saida],
    ['mediana_raciocinio', t("estatisticas.estatisticasGerais.raciocinio.texto"), eficiencia.mediana_raciocinio],
    ['mediana_cache_lido', t("comum.cacheLido.texto"), eficiencia.mediana_cache_lido],
    ['mediana_cache_criado', t("comum.cacheCriado.texto"), eficiencia.mediana_cache_criado],
  ] as const
  return (
    <div className="estatisticas-gerais__eficiencia">
      <span className="estatisticas-gerais__eficiencia-grupo"><b>{t("estatisticas.estatisticasGerais.tokensCard.texto")}</b>
        {eficiencia.aviso_amostra_tokens
          ? <NumeroDetalhavel rotulo={t("estatisticas.estatisticasGerais.amostraDeTokens.texto", { p0: contexto })} valor={amostraTexto(eficiencia.n_tokens, eficiencia.minimo_amostra)} aoAbrir={() => aoAbrir(t("estatisticas.estatisticasGerais.amostraDeTokens.texto", { p0: contexto }), links)} />
          : tokens.map(([campo, nome, valor]) => <NumeroDetalhavel key={campo} rotulo={t("estatisticas.estatisticasGerais.medianaDe.texto", { p0: contexto, p1: nome.toLocaleLowerCase(idiomaAtual()) })} valor={`${nome} ${valor === null ? '—' : tokensCurtos(valor)}`} aoAbrir={() => aoAbrir(t("estatisticas.estatisticasGerais.medianaDe.texto", { p0: contexto, p1: nome.toLocaleLowerCase(idiomaAtual()) }), links)} />)}
      </span>
      <span className="estatisticas-gerais__eficiencia-grupo"><b>{t("estatisticas.estatisticasGerais.tempoCard.texto")}</b>
        <NumeroDetalhavel
          rotulo={t("estatisticas.estatisticasGerais.medianaDeTempoAtivoPorCard.texto", { p0: contexto })}
          valor={eficiencia.aviso_amostra_tempo ? amostraTexto(eficiencia.n_tempo, eficiencia.minimo_amostra) : duracao(eficiencia.mediana_tempo_ativo_segundos)}
          aoAbrir={() => aoAbrir(t("estatisticas.estatisticasGerais.medianaDeTempoAtivoPorCard.texto", { p0: contexto }), links)}
        />
      </span>
      <span className="estatisticas-gerais__eficiencia-grupo"><b>{t("estatisticas.estatisticasGerais.tokensBugCorrigido.texto")}</b>
        {eficiencia.tokens_por_bug_corrigido
          ? Object.entries(eficiencia.tokens_por_bug_corrigido).map(([campo, valor]) => <NumeroDetalhavel key={campo} rotulo={t("estatisticas.estatisticasGerais.tokensPorBugCorrigido.texto", { p0: contexto, p1: nomeToken(campo) })} valor={`${nomeToken(campo)} ${tokensCurtos(valor)}`} aoAbrir={() => aoAbrir(t("estatisticas.estatisticasGerais.tokensPorBugCorrigido.detalhe", { p0: contexto }), links)} />)
          : <NumeroDetalhavel rotulo={t("estatisticas.estatisticasGerais.tokensPorBugCorrigido.detalhe", { p0: contexto })} valor="—" aoAbrir={() => aoAbrir(t("estatisticas.estatisticasGerais.tokensPorBugCorrigido.detalhe", { p0: contexto }), links)} />}
      </span>
      <span className="estatisticas-gerais__eficiencia-grupo"><b>{t("estatisticas.estatisticasGerais.reabertura.texto")}</b>
        <NumeroDetalhavel rotulo={t("estatisticas.estatisticasGerais.taxaDeReabertura.texto", { p0: contexto })} valor={porcentagem(eficiencia.taxa_reabertura)} aoAbrir={() => aoAbrir(t("estatisticas.estatisticasGerais.taxaDeReabertura.texto", { p0: contexto }), links)} />
      </span>
      <span className="texto-apoio estatisticas-gerais__eficiencia-base">
        <NumeroDetalhavel rotulo={t("estatisticas.estatisticasGerais.cardsConcluidosNaAmostra.texto", { p0: contexto , count: eficiencia.n_cards})} valor={t("estatisticas.estatisticasGerais.cardsConcluidos.comValores", { p0: eficiencia.n_cards })} aoAbrir={() => aoAbrir(t("estatisticas.estatisticasGerais.cardsConcluidosNaAmostra.texto", { p0: contexto , count: eficiencia.n_cards}), links)} />
        {' · '}
        <NumeroDetalhavel rotulo={t("estatisticas.estatisticasGerais.amostraDeTokens.texto", { p0: contexto })} valor={t("estatisticas.estatisticasGerais.tokensN.texto", { p0: eficiencia.n_tokens })} aoAbrir={() => aoAbrir(t("estatisticas.estatisticasGerais.amostraDeTokens.texto", { p0: contexto }), links)} />
        {' · '}
        <NumeroDetalhavel rotulo={t("estatisticas.estatisticasGerais.amostraDeTempo.texto", { p0: contexto })} valor={t("estatisticas.estatisticasGerais.tempoN.texto", { p0: eficiencia.n_tempo })} aoAbrir={() => aoAbrir(t("estatisticas.estatisticasGerais.amostraDeTempo.texto", { p0: contexto }), links)} />
      </span>
    </div>
  )
}

function CelulaMedianasCompacta({
  eficiencia,
  links,
  aoAbrir,
  contexto,
}: {
  eficiencia: MedianasEficiencia
  links: LinksDrilldownEstatisticas
  aoAbrir: (titulo: string, links: LinksDrilldownEstatisticas) => void
  contexto: string
}) {
  const resumoMedianaSaida = eficiencia.aviso_amostra_tokens
    ? t("estatisticas.estatisticasGerais.abaixoDoMinimo.texto")
    : t("estatisticas.estatisticasGerais.saida.texto", { p0: eficiencia.mediana_saida === null ? '—' : tokensCurtos(eficiencia.mediana_saida) })
  const resumoTempo = eficiencia.aviso_amostra_tempo
    ? t("estatisticas.estatisticasGerais.abaixoDoMinimo.texto")
    : eficiencia.mediana_tempo_ativo_segundos === null
      ? t("estatisticas.estatisticasGerais.ativo.texto")
      : t("estatisticas.estatisticasGerais.ativo.comValores", { p0: duracao(eficiencia.mediana_tempo_ativo_segundos) })

  return (
    <div className="estatisticas-gerais__medianas-compactas">
      <div className="estatisticas-gerais__medianas-resumo">
        <div className="estatisticas-gerais__medianas-linha">
          <b>{t("estatisticas.estatisticasGerais.tokensCard.rotulo")}</b>
          <NumeroDetalhavel
            rotulo={t("estatisticas.estatisticasGerais.amostraDeTokens.texto", { p0: contexto })}
            valor={`n=${eficiencia.n_tokens}`}
            aoAbrir={() => aoAbrir(t("estatisticas.estatisticasGerais.amostraDeTokens.texto", { p0: contexto }), links)}
          />
          <NumeroDetalhavel
            rotulo={t("estatisticas.estatisticasGerais.medianaDeSaidaPorCard.texto", { p0: contexto })}
            valor={resumoMedianaSaida}
            aoAbrir={() => aoAbrir(eficiencia.aviso_amostra_tokens ? t("estatisticas.estatisticasGerais.amostraDeTokens.texto", { p0: contexto }) : t("estatisticas.estatisticasGerais.medianaDeSaidaPorCard.texto", { p0: contexto }), links)}
          />
        </div>
        <div className="estatisticas-gerais__medianas-linha">
          <b>{t("estatisticas.comum.tempoCard.texto")}</b>
          <NumeroDetalhavel
            rotulo={t("estatisticas.estatisticasGerais.amostraDeTempo.texto", { p0: contexto })}
            valor={`n=${eficiencia.n_tempo}`}
            aoAbrir={() => aoAbrir(t("estatisticas.estatisticasGerais.amostraDeTempo.texto", { p0: contexto }), links)}
          />
          <NumeroDetalhavel
            rotulo={t("estatisticas.estatisticasGerais.medianaDeTempoAtivoPorCard.texto", { p0: contexto })}
            valor={resumoTempo}
            aoAbrir={() => aoAbrir(eficiencia.aviso_amostra_tempo ? t("estatisticas.estatisticasGerais.amostraDeTempo.texto", { p0: contexto }) : t("estatisticas.estatisticasGerais.medianaDeTempoAtivoPorCard.texto", { p0: contexto }), links)}
          />
        </div>
      </div>
      <details className="estatisticas-gerais__medianas-detalhes">
        <summary>{t("estatisticas.estatisticasGerais.verMedianasEEficiencia.texto")}</summary>
        <CelulaMedianas eficiencia={eficiencia} links={links} contexto={contexto} aoAbrir={aoAbrir} />
      </details>
    </div>
  )
}

function AmostraDuracao({ dados, titulo, aoAbrir }: { dados: MedianaDuracaoEstatisticas; titulo: string; aoAbrir: () => void }) {
  return (
    <button type="button" className="estatisticas-gerais__duracao" onClick={aoAbrir}>
      <span>{titulo}</span>
      <strong>{dados.aviso_amostra ? '—' : duracao(dados.mediana_segundos)}</strong>
      {dados.aviso_amostra && <em className="estatisticas-gerais__duracao-aviso">{amostraTexto(dados.n, dados.minimo_amostra)}</em>}
      <small>{t('estatisticas.amostra.registrosObservados', { count: dados.n })}</small>
    </button>
  )
}

function nomeSelo(selo: string | null, verificacaoDisponivel: boolean): string {
  if (!verificacaoDisponivel) return t("estatisticas.estatisticasGerais.verificacaoIndisponivel.texto")
  if (selo === 'verde') return t("comum.changelogEmDia.texto")
  if (selo === 'amarelo') return t("estatisticas.estatisticasGerais.changelogComAviso.texto")
  if (selo === 'vermelho') return t("estatisticas.estatisticasGerais.changelogPrecisaDeAtencao.texto")
  return t("estatisticas.estatisticasGerais.semSeloCalculado.texto")
}

export function TelaEstatisticasGerais({
  escopo,
  workspaces,
  workspaceAtual,
  aoTrocarWorkspace,
  aoMudarEscopo,
  aoNavegar,
}: Props) {
  const { modo, aba, escolher } = useModoEstatisticas(escopo)
  const [escolha, setEscolha] = useState<EscolhaPeriodo>(PERIOD0_INICIAL)
  const [busca, setBusca] = useState('')
  const [tipoRanking, setTipoRanking] = useState<TipoRanking>('por_tokens')
  const [tokenRanking, setTokenRanking] = useState<CampoToken>('entrada')
  const [detalhe, setDetalhe] = useState<DetalheAberto | null>(null)
  const [exportando, setExportando] = useState<string | null>(null)
  const [mensagemExportacao, setMensagemExportacao] = useState<string | null>(null)
  const painel = useRef<HTMLElement>(null)
  const focoAnterior = useRef<HTMLElement | null>(null)
  const consulta = montarConsulta(escopo, workspaceAtual?.id ?? null, escolha)
  const [recurso, recarregar] = useRecurso(consulta, buscarEstatisticas)
  const dados = recurso.estado === 'pronto' ? recurso.dados : null

  useEffect(() => {
    painel.current?.focus({ preventScroll: true })
  }, [])

  const resumoPorSlug = useMemo(() => new Map((dados?.projetos ?? []).map((projeto) => [projeto.slug, projeto])), [dados?.projetos])
  const projetosFiltrados = useMemo(
    () => (dados?.projetos ?? []).filter((projeto) => correspondeBusca(`${projeto.nome} ${projeto.slug} ${projeto.workspace}`, busca)),
    [busca, dados?.projetos],
  )
  const workspacesFiltrados = useMemo(
    () => (dados?.workspaces ?? []).filter((workspace) => correspondeBusca(workspace.nome, busca)),
    [busca, dados?.workspaces],
  )
  const tiposDeToken = useMemo(() => {
    const existentes = Object.keys(dados?.rankings.por_tokens ?? {})
    return existentes.sort((a, b) => {
      const indiceA = ORDEM_TOKENS.indexOf(a as CampoToken)
      const indiceB = ORDEM_TOKENS.indexOf(b as CampoToken)
      return (indiceA < 0 ? ORDEM_TOKENS.length : indiceA) - (indiceB < 0 ? ORDEM_TOKENS.length : indiceB) || a.localeCompare(b)
    })
  }, [dados?.rankings.por_tokens])
  const tokenSelecionado = tiposDeToken.includes(tokenRanking) ? tokenRanking : (tiposDeToken[0] as CampoToken | undefined)
  const ranking = useMemo(() => {
    if (!dados) return []
    if (tipoRanking === 'por_tokens') return tokenSelecionado ? dados.rankings.por_tokens[tokenSelecionado] ?? [] : []
    return dados.rankings[tipoRanking]
  }, [dados, tipoRanking, tokenSelecionado])
  const projetosVisiveisIds = useMemo(() => new Set(projetosFiltrados.map((projeto) => projeto.id)), [projetosFiltrados])
  const rankingFiltrado = ranking.filter((item) => {
    const projeto = resumoPorSlug.get(item.slug)
    return projetosVisiveisIds.has(item.projeto_id) || (!projeto && correspondeBusca(item.nome, busca))
  })

  const abrirDetalhe = (titulo: string, links: LinksDrilldownEstatisticas, workspaceId = workspaceAtual?.id ?? null) => {
    focoAnterior.current = document.activeElement instanceof HTMLElement ? document.activeElement : null
    setDetalhe({ titulo, links, workspaceId, consulta: consulta ?? '' })
  }

  const fecharDetalhe = () => {
    setDetalhe(null)
    const destino = focoAnterior.current
    window.setTimeout(() => destino?.focus({ preventScroll: true }), 0)
  }

  const abrirProjeto = (projeto: ResumoProjetoEstatisticas) => {
    const href = `/projetos/${encodeURIComponent(projeto.slug)}/estatisticas`
    aoNavegar(href, projeto.workspace_id)
  }

  const exportar = async (formato: 'csv' | 'zip', secao?: SecaoExportacaoEstatisticas) => {
    if (!consulta) return
    if (formato === 'csv' && !secao) return
    const id = secao ? `${secao}-csv` : 'zip'
    setExportando(id)
    setMensagemExportacao(null)
    try {
      const resposta = await api.exportarEstatisticasGerais(consulta, formato, secao)
      const arquivo = await resposta.blob()
      const nomePadrao = `estatisticas-${secao ?? 'gerais'}.${formato}`
      const disposicao = resposta.headers.get('content-disposition') ?? ''
      const utf8 = disposicao.match(/filename\*=UTF-8''([^;]+)/i)?.[1]
      const citado = disposicao.match(/filename="?([^";]+)"?/i)?.[1]
      let nome = nomePadrao
      try {
        nome = utf8 ? decodeURIComponent(utf8) : citado ?? nomePadrao
      } catch {
        nome = citado ?? nomePadrao
      }
      const url = URL.createObjectURL(arquivo)
      const ancora = document.createElement('a')
      ancora.href = url
      ancora.download = nome
      document.body.append(ancora)
      ancora.click()
      ancora.remove()
      window.setTimeout(() => URL.revokeObjectURL(url), 0)
      setMensagemExportacao(t("estatisticas.estatisticasGerais.prontoParaBaixar.texto", { p0: nome }))
    } catch (erro) {
      setMensagemExportacao(t("estatisticas.estatisticasGerais.naoFoiPossivelExportar.texto", { p0: secao ?? t("estatisticas.estatisticasGerais.todasAsSecoes.rotulo"), p1: erro instanceof Error ? erro.message : t("estatisticas.estatisticasGerais.erroInesperado.texto") }))
    } finally {
      setExportando(null)
    }
  }

  const resumoAnterior = dados?.totais_anterior
  const cobertura = dados?.cobertura_anterior
  const wsId = workspaceAtual?.id ?? null
  const comparacao = (valor: number | null, anterior: number | null, disponivel: boolean | undefined, subirEhBom: boolean | null) =>
    variacao(valor, anterior, disponivel ?? false, subirEhBom)

  const abrirProjetoRanking = (item: ItemRankingProjeto) => {
    const projeto = resumoPorSlug.get(item.slug)
    const url = `/projetos/${encodeURIComponent(item.slug)}/estatisticas`
    aoNavegar(url, projeto?.workspace_id)
  }

  const rankingFiltradoPorBusca = (item: ItemRankingProjeto) => {
    const resumo = resumoPorSlug.get(item.slug)
    return correspondeBusca(`${item.nome} ${resumo?.workspace ?? ''} ${item.slug}`, busca)
  }

  const tiposFiltrados = (dados?.benchmarks.por_tipo_card ?? []).filter((item) => correspondeBusca(`${item.agente} ${item.tipo_card ?? ''}`, busca))
  const tiposComRegistro = tiposFiltrados.filter((item) => item.cards_concluidos > 0 || tokensCobrados(item.tokens) > 0 || item.tempo.ativo > 0)
  const tiposSemRegistro = tiposFiltrados.length - tiposComRegistro.length

  const projetosParados = (dados?.rankings.parados ?? [])
    .map((id) => dados?.projetos.find((projeto) => projeto.id === id))
    .filter((projeto): projeto is ResumoProjetoEstatisticas => Boolean(projeto))
    .filter((projeto) => correspondeBusca(`${projeto.nome} ${projeto.slug} ${projeto.workspace}`, busca))

  return (
    <section className="estatisticas-gerais" ref={painel} tabIndex={-1} aria-labelledby="estatisticas-gerais-titulo">
      <header className="estatisticas-gerais__topo">
        <div className="cabecalho-linha">
          <div className="rotulo-secao">{escopo === 'todos' ? t("estatisticas.estatisticasGerais.visaoDaInstalacao.texto") : t("estatisticas.estatisticasGerais.valeParaOWorkspaceSelecionado.texto")}</div>
          <ChipAtualizacao />
        </div>
        <div className="estatisticas-gerais__titulo-modos">
          <h1 id="estatisticas-gerais-titulo" className="titulo-tela">{t("comum.estatisticas.texto")}</h1>
          <div className="estatisticas-gerais__opcoes" role="group" aria-label={t("estatisticas.estatisticasGerais.modoDaPagina.texto")}>
            <button type="button" aria-pressed={modo === 'resumo'} onClick={() => escolher('resumo')}>{t("estatisticas.estatisticasGerais.resumoVisual.texto")}</button>
            <button type="button" aria-pressed={modo === 'analise'} onClick={() => escolher('analise')}>{t("estatisticas.estatisticasGerais.analiseDetalhada.texto")}</button>
          </div>
        </div>
        <p className="estatisticas-gerais__subtitulo">
          {escopo === 'todos' ? t("estatisticas.estatisticasGerais.compareWorkspacesProjetosUsoERitmoDeEntrega.texto") : t('estatisticas.saudacaoWorkspace', { nome: workspaceAtual ? 'sim' : 'vazio', workspace: workspaceAtual?.nome ?? '' })}
        </p>

        <div className="estatisticas-gerais__controles">
          <div className="estatisticas-gerais__escopo" role="group" aria-label={t("estatisticas.estatisticasGerais.escopoDasEstatisticas.texto")}>
            <button type="button" aria-pressed={escopo === 'workspace'} onClick={() => aoMudarEscopo('workspace')}>{t("comum.workspace.texto")}</button>
            <button type="button" aria-pressed={escopo === 'todos'} onClick={() => aoMudarEscopo('todos')}>{t("estatisticas.estatisticasGerais.skyleInteiro.texto")}</button>
          </div>
          {escopo === 'workspace' && (
            <label className="estatisticas-gerais__workspace">
              {t("comum.workspace.texto")}<select
                value={workspaceAtual?.id ?? ''}
                onChange={(evento) => {
                  const id = Number(evento.target.value)
                  if (Number.isSafeInteger(id) && id > 0) aoTrocarWorkspace(id)
                }}
                disabled={workspaces.length === 0}
              >
                {workspaces.map((workspace) => <option key={workspace.id} value={workspace.id}>{workspace.nome}</option>)}
              </select>
            </label>
          )}
          <FiltroPeriodo escolha={escolha} aoMudar={setEscolha} permitirTodo />
          {modo === 'analise' && <label className="estatisticas-gerais__busca"><Mensagem chave="frases.estatisticasGerais.filtrarComparativos" parametros={{ destaque: <span>
              <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                <circle cx="10.8" cy="10.8" r="6.3" />
                <path d="m15.5 15.5 4.2 4.2" />
              </svg>
              <input
                type="search"
                value={busca}
                onChange={(evento) => setBusca(evento.target.value)}
                placeholder={t("estatisticas.estatisticasGerais.projetoWorkspaceModelo.texto")}
                aria-label={t("estatisticas.estatisticasGerais.filtrarProjetosWorkspacesEModelos.texto")}
              />
              {busca && <button type="button" onClick={() => setBusca('')} aria-label={t("estatisticas.estatisticasGerais.limparFiltro.texto")}>{t("estatisticas.estatisticasGerais.limpar.texto")}</button>}
            </span> }} /></label>}
          {modo === 'analise' && <button type="button" className="botao-claro" disabled={exportando !== null} onClick={() => void exportar('csv', aba === 'tokens' ? 'projetos' : aba === 'tempo' ? 'benchmarks' : aba)} title={t("estatisticas.estatisticasGerais.exportaTodosOsRegistrosDaSecaoNoPeriodoSelecionado.texto")}>{t("estatisticas.estatisticasGerais.exportarCsv.texto")}</button>}
        </div>
        {mensagemExportacao && <p className="texto-apoio" role="status" aria-live="polite">{mensagemExportacao}</p>}
        {consulta === null && escopo === 'workspace' && workspaces.length === 0 && (
          <p className="estatisticas-gerais__aviso" role="status">{t("estatisticas.estatisticasGerais.crieUmWorkspaceParaConsultarAsEstatisticas.texto")}</p>
        )}
        {escolha.tipo === 'personalizado' && (!escolha.de || !escolha.ate) && (
          <p className="estatisticas-gerais__aviso" role="status">{t("estatisticas.estatisticasGerais.escolhaAsDuasDatasParaConsultarOPeriodo.texto")}</p>
        )}
      </header>

      {consulta !== null && recurso.estado === 'carregando' && (
        <div className="estatisticas-gerais__estado" role="status" aria-live="polite">
          <span className="estatisticas-gerais__skeleton" />
          <span className="estatisticas-gerais__skeleton" />
          <span className="estatisticas-gerais__skeleton" />
          {t("estatisticas.estatisticasGerais.carregandoEstatisticas.texto")}</div>
      )}
      {consulta !== null && recurso.estado === 'erro' && (
        <div className="estatisticas-gerais__estado estatisticas-gerais__estado--erro" role="alert">
          <p>{t("frases.estatisticasGerais.naoFoiPossivelCarregarAsEstatisticas", { message: recurso.erro.message })}</p>
          <button type="button" className="botao-claro" onClick={recarregar}>{t("comum.tentarNovamente.texto")}</button>
        </div>
      )}
      {consulta !== null && dados && (
        <>
          <p className="estatisticas-gerais__periodo texto-apoio">{escolha.tipo === 'todo' ? t("estatisticas.estatisticasGerais.desdeOInicio.texto", { periodo: rotuloPeriodo(dados) }) : t("frases.estatisticasGerais.periodoDeComparacaoComA", { rotuloPeriododados: rotuloPeriodo(dados), dataCurtadesde: dataCurta(dados.periodo_anterior.desde), dataFimExclusivoate: dataFimExclusivo(dados.periodo_anterior.ate) })}</p>
          {modo === 'resumo' && <ResumoEstatisticas dados={dados} aoAnalisar={(aba) => escolher('analise', aba)} aoNavegar={aoNavegar} />}
          {modo === 'analise' && <nav className="estatisticas-gerais__abas" role="tablist" aria-label={t("estatisticas.estatisticasGerais.assuntoDaAnalise.texto")}>{([
            ['tokens', t("estatisticas.estatisticasGerais.tokensECusto.texto"), dados.projetos.length + dados.benchmarks.por_modelo.length],
            ['tempo', t("comum.tempo.texto"), dados.benchmarks.por_tipo_card.filter((a) => a.tempo.ativo > 0 || a.cards_concluidos > 0).length],
            ['entrega', t("estatisticas.estatisticasGerais.entrega.texto"), dados.projetos.length],
            ['saude', t("estatisticas.estatisticasGerais.saude.texto"), dados.saude.changelog.length + dados.saude.insights_abertos.length + 2],
          ] as const).map(([id, nome, quantidade], indice, abas) => <button key={id} id={`aba-estat-${id}`} type="button" role="tab" aria-selected={aba === id} aria-controls={`painel-estat-${id}`} tabIndex={aba === id ? 0 : -1} onClick={() => escolher('analise', id)} onKeyDown={(e) => {
            const destino = e.key === 'ArrowRight' ? (indice + 1) % abas.length : e.key === 'ArrowLeft' ? (indice + abas.length - 1) % abas.length : e.key === 'Home' ? 0 : e.key === 'End' ? abas.length - 1 : null
            if (destino !== null) { e.preventDefault(); escolher('analise', abas[destino][0]); document.getElementById(`aba-estat-${abas[destino][0]}`)?.focus() }
          }}>{nome}<span>{quantidade}</span></button>)}</nav>}
          {modo === 'analise' && <div role="tabpanel" id={`painel-estat-${aba}`} aria-labelledby={`aba-estat-${aba}`}>


          {modo === 'analise' && aba === 'tokens' && <Secao id="estatisticas-totais" titulo={t("estatisticas.estatisticasGerais.composicaoDosTokens.texto")} descricao={t("estatisticas.estatisticasGerais.tiposSeparadosPorPrecoRaciocinioJaEstaIncluidoNa.texto")}>
            <details className="estatisticas-gerais__complementares"><summary>{t("estatisticas.estatisticasGerais.outrosIndicadoresDoPeriodo.texto")}</summary><div className="estatisticas-gerais__destaques">
              <BotaoIndicador
                nome={t("comum.custoEquivalenteEmApi.texto")}
                valor={custoEmDolares(dados.totais.tokens.custo)}
                detalhe={t("estatisticas.estatisticasGerais.tokensSemPrecoConhecido.texto", { p0: tokensCompletos(dados.totais.tokens.tokens_sem_preco) })}
                delta={comparacao(dados.totais.tokens.custo, resumoAnterior?.tokens.custo ?? null, cobertura?.uso_tokens, false)}
                aoAbrir={() => abrirDetalhe(t("comum.custoEquivalenteEmApi.texto"), dados.totais.links, wsId)}
              />
              <BotaoIndicador
                nome={t("estatisticas.comum.tempoAtivo.texto")}
                valor={duracao(dados.totais.tempo_ativo_segundos)}
                delta={comparacao(dados.totais.tempo_ativo_segundos, resumoAnterior?.tempo_ativo_segundos ?? null, cobertura?.tempo, null)}
                aoAbrir={() => abrirDetalhe(t("estatisticas.comum.tempoAtivo.texto"), dados.totais.links, wsId)}
              />
              <BotaoIndicador
                nome={t("estatisticas.comum.cardsConcluidos.texto")}
                valor={tokensCompletos(dados.totais.cards_concluidos)}
                delta={comparacao(dados.totais.cards_concluidos, resumoAnterior?.cards_concluidos ?? null, cobertura?.cards, true)}
                aoAbrir={() => abrirDetalhe(t("estatisticas.comum.cardsConcluidos.texto"), dados.totais.links, wsId)}
              />
              <BotaoIndicador
                nome={t("estatisticas.estatisticasGerais.bugsAbertosAgora.texto")}
                valor={dados.totais.bugs_abertos_atual === null ? '—' : tokensCompletos(dados.totais.bugs_abertos_atual)}
                detalhe={t('comum.retratoAtual')}
                nota={t("estatisticas.estatisticasGerais.retratoDeAgora.texto")}
                aoAbrir={() => abrirDetalhe(t("estatisticas.estatisticasGerais.bugsAbertosAgora.texto"), dados.totais.links, wsId)}
              />
            </div>

            </details>
            <div className="estatisticas-gerais__tokens">
              <div className="estatisticas-gerais__tokens-topo">
                <h3>{t("estatisticas.estatisticasGerais.tokensPorTipo.texto")}</h3>
                <span className="texto-apoio">{t("estatisticas.estatisticasGerais.cadaTipoTemPrecoDiferentePorIssoNaoHa.texto")}</span>
              </div>
              <BarraEmpilhada partes={(['entrada', 'saida', 'cache_lido', 'cache_criado'] as const).map((campo) => ({ chave: campo, valor: dados.totais.tokens[campo], cor: CORES_TOKENS[campo] }))} />
              <div className="estatisticas-gerais__tokens-lista">
                {(['entrada', 'saida', 'cache_lido', 'cache_criado'] as const).map((campo) => {
                  const valor = dados.totais.tokens[campo]
                  return (
                    <BotaoIndicador
                      key={campo}
                      variante="compacto"
                      cor={CORES_TOKENS[campo]}
                      nome={campo === 'saida' ? t("comum.saida.texto") : NOMES_TOKENS[campo]}
                      valor={tokensCurtos(valor)}
                      detalhe={t("estatisticas.estatisticasGerais.tokens.comValores", { p0: tokensCompletos(valor) })}
                      nota={campo === 'saida' ? t("estatisticas.estatisticasGerais.dosQuaisDeRaciocinio.texto", { p0: tokensCurtos(dados.totais.tokens.raciocinio) }) : undefined}
                      delta={comparacao(valor, resumoAnterior?.tokens[campo] ?? null, cobertura?.uso_tokens, false)}
                      aoAbrir={() => abrirDetalhe(NOMES_TOKENS[campo], dados.totais.links, wsId)}
                    />
                  )
                })}
              </div>
            </div>

            <div className="estatisticas-gerais__secundarios">
              <BotaoIndicador
                variante="compacto"
                nome={t("estatisticas.estatisticasGerais.bugsCorrigidos.texto")}
                valor={tokensCompletos(dados.totais.bugs_corrigidos)}
                delta={comparacao(dados.totais.bugs_corrigidos, resumoAnterior?.bugs_corrigidos ?? null, cobertura?.cards, true)}
                aoAbrir={() => abrirDetalhe(t("estatisticas.estatisticasGerais.bugsCorrigidos.texto"), dados.totais.links, wsId)}
              />
              <BotaoIndicador
                variante="compacto"
                nome={t("estatisticas.estatisticasGerais.versoesFechadas.texto")}
                valor={tokensCompletos(dados.totais.versoes_fechadas)}
                delta={comparacao(dados.totais.versoes_fechadas, resumoAnterior?.versoes_fechadas ?? null, cobertura?.versoes, true)}
                aoAbrir={() => abrirDetalhe(t("estatisticas.estatisticasGerais.versoesFechadas.texto"), dados.totais.links, wsId)}
              />
              <BotaoIndicador
                variante="compacto"
                nome={t("estatisticas.estatisticasGerais.commitsLigadosACards.texto")}
                valor={tokensCompletos(dados.totais.commits_ligados)}
                delta={comparacao(dados.totais.commits_ligados, resumoAnterior?.commits_ligados ?? null, cobertura?.commits, true)}
                aoAbrir={() => abrirDetalhe(t("estatisticas.estatisticasGerais.commitsLigadosACards.texto"), dados.totais.links, wsId)}
              />
            </div>
            {dados.totais.tokens.tokens_sem_preco > 0 && (
              <p className="estatisticas-gerais__nota" role="note">{t("frases.estatisticasGerais.oCustoEEquivalenteEmAPIENao", { tokensCompletostokenssempreco: tokensCompletos(dados.totais.tokens.tokens_sem_preco) })}</p>
            )}
          </Secao>}

          <AnaliseEstatisticas dados={dados} aba={aba} busca={busca} aoNavegar={aoNavegar} aoDetalhar={abrirDetalhe} />
          {detalhe && detalhe.consulta === (consulta ?? '') && <LinksDetalhe detalhe={detalhe} dados={dados} aoNavegar={aoNavegar} aoFechar={fecharDetalhe} />}

          {modo === 'analise' && <>
          <div hidden={aba !== 'tokens'}><details className="estatisticas-gerais__complementares"><summary>{t("estatisticas.estatisticasGerais.rankingsWorkspacesEBenchmarksCompletos.texto")}</summary>
          <Secao id="estatisticas-projetos" titulo={t("estatisticas.estatisticasGerais.projetosEEficiencia.texto")} descricao={t("estatisticas.estatisticasGerais.ordeneOsProjetosPorUmIndicadorMedianasAparecemSomente.texto")}>
            <div className="estatisticas-gerais__ranking-controles">
              <div className="estatisticas-gerais__opcoes" role="group" aria-label={t("estatisticas.estatisticasGerais.ordenarProjetosPor.texto")}>
                {OPCOES_RANKING.map((item) => (
                  <button key={item.id} type="button" aria-pressed={tipoRanking === item.id} onClick={() => setTipoRanking(item.id)}>
                    {item.nome}
                  </button>
                ))}
              </div>
              {tipoRanking === 'por_tokens' && (
                <label>
                  {t("estatisticas.estatisticasGerais.tipoDeToken.texto")}<select
                    value={tokenSelecionado ?? ''}
                    onChange={(evento) => setTokenRanking(evento.target.value as CampoToken)}
                    disabled={tiposDeToken.length === 0}
                  >
                    {tiposDeToken.map((tipo) => <option key={tipo} value={tipo}>{nomeToken(tipo)}</option>)}
                  </select>
                </label>
              )}
            </div>
            {rankingFiltrado.length === 0 ? (
              <Vazio>{busca ? t("estatisticas.comum.nenhumProjetoCorrespondeAoFiltro.texto") : t("estatisticas.estatisticasGerais.nenhumProjetoTemRegistrosNestePeriodo.texto")}</Vazio>
            ) : (
              <ol className="estatisticas-gerais__ranking">
                {rankingFiltrado.filter(rankingFiltradoPorBusca).map((item) => {
                  const projeto = resumoPorSlug.get(item.slug)
                  return (
                    <li key={`${tipoRanking}-${tokenSelecionado ?? ''}-${item.projeto_id}`}>
                      <span className="estatisticas-gerais__posicao">{item.posicao}</span>
                      <div className="estatisticas-gerais__projeto-info">
                        <a href={`/projetos/${encodeURIComponent(item.slug)}/estatisticas`} onClick={(evento) => { evento.preventDefault(); abrirProjetoRanking(item) }}>
                          {item.nome}
                        </a>
                        <span className="texto-apoio">{t('estatisticas.ranking.workspace', { workspace: projeto?.workspace ?? t('comum.workspace.texto'), parado: projeto?.parado ? 'sim' : 'nao' })}</span>
                      </div>
                      <button
                        type="button"
                        className="estatisticas-gerais__ranking-valor"
                        aria-label={t("estatisticas.estatisticasGerais.detalharDe.texto", { p0: OPCOES_RANKING.find((opcao) => opcao.id === tipoRanking)?.nome.toLocaleLowerCase(idiomaAtual()) ?? t('comum.indicador'), p1: item.nome, p2: valorRanking(item, tipoRanking, tokenSelecionado) })}
                        onClick={() => abrirDetalhe(`${item.nome} · ${valorRanking(item, tipoRanking, tokenSelecionado)}`, projeto?.metricas.links ?? LINKS_VAZIOS, projeto?.workspace_id ?? null)}
                      >
                        {valorRanking(item, tipoRanking, tokenSelecionado)}
                      </button>
                      {projeto && (
                        <CelulaMedianas
                          eficiencia={projeto.eficiencia}
                          links={projeto.metricas.links}
                          contexto={projeto.nome}
                          aoAbrir={(titulo, links) => abrirDetalhe(titulo, links, projeto.workspace_id)}
                        />
                      )}
                    </li>
                  )
                })}
              </ol>
            )}
            {projetosParados.length > 0 && (
              <div className="estatisticas-gerais__parados">
                <h3>{t("estatisticas.estatisticasGerais.projetosParados.texto")}</h3>
                <ul>
                  {projetosParados.map((projeto) => (
                    <li key={projeto.id}>
                      <a href={`/projetos/${encodeURIComponent(projeto.slug)}/estatisticas`} onClick={(evento) => { evento.preventDefault(); abrirProjeto(projeto) }}>{projeto.nome}</a>
                      <span className="texto-apoio">{projeto.ultima_atividade_em ? t("estatisticas.estatisticasGerais.atividadeEm.texto", { p0: dataCurta(projeto.ultima_atividade_em) }) : t("estatisticas.estatisticasGerais.semAtividadeRegistrada.texto")}</span>
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </Secao>

          {escopo === 'todos' && (
            <Secao id="estatisticas-workspaces" titulo={t("estatisticas.estatisticasGerais.workspacesLadoALado.texto")} descricao={t("estatisticas.estatisticasGerais.cadaWorkspaceMantemOsTiposDeTokenSeparados.texto")}>
              {workspacesFiltrados.length === 0 ? <Vazio>{busca ? t("estatisticas.estatisticasGerais.nenhumWorkspaceCorrespondeAoFiltro.texto") : t("estatisticas.estatisticasGerais.aindaNaoHaWorkspacesParaComparar.texto")}</Vazio> : (
                <div className="estatisticas-gerais__workspaces">
                  {workspacesFiltrados.map((workspace) => (
                    <article className="estatisticas-gerais__workspace-card" key={workspace.id}>
                      <h3>{workspace.nome}</h3>
                      <dl>
                        <div><dt>{t("comum.entrada.texto")}</dt><dd><button type="button" onClick={() => abrirDetalhe(t("estatisticas.estatisticasGerais.entrada.texto", { p0: workspace.nome }), workspace.metricas.links)}>{tokensCurtos(workspace.metricas.tokens.entrada)}</button></dd></div>
                        <div><dt>{t("comum.saida.texto")}</dt><dd><button type="button" onClick={() => abrirDetalhe(t("estatisticas.estatisticasGerais.saida.detalhe", { p0: workspace.nome }), workspace.metricas.links)}>{tokensCurtos(workspace.metricas.tokens.saida)}</button></dd></div>
                        <div><dt>{t("estatisticas.estatisticasGerais.raciocinioIncluidoNaSaida.detalhe")}</dt><dd><button type="button" onClick={() => abrirDetalhe(t("estatisticas.estatisticasGerais.raciocinio.detalhe", { p0: workspace.nome }), workspace.metricas.links)}>{tokensCurtos(workspace.metricas.tokens.raciocinio)}</button></dd></div>
                        <div><dt>{t("comum.cacheLido.texto")}</dt><dd><button type="button" onClick={() => abrirDetalhe(t("estatisticas.estatisticasGerais.cacheLido.texto", { p0: workspace.nome }), workspace.metricas.links)}>{tokensCurtos(workspace.metricas.tokens.cache_lido)}</button></dd></div>
                        <div><dt>{t("comum.cacheCriado.texto")}</dt><dd><button type="button" onClick={() => abrirDetalhe(t("estatisticas.estatisticasGerais.cacheCriado.texto", { p0: workspace.nome }), workspace.metricas.links)}>{tokensCurtos(workspace.metricas.tokens.cache_criado)}</button></dd></div>
                        <div><dt>{t("comum.custoEquivalente.texto")}</dt><dd><button type="button" onClick={() => abrirDetalhe(t("estatisticas.estatisticasGerais.custoEquivalente.detalhe", { p0: workspace.nome }), workspace.metricas.links)}>{custoEmDolares(workspace.metricas.tokens.custo)}</button></dd></div>
                        <div><dt>{t("estatisticas.comum.tempoAtivo.texto")}</dt><dd><button type="button" onClick={() => abrirDetalhe(t("estatisticas.estatisticasGerais.tempoAtivo.texto", { p0: workspace.nome }), workspace.metricas.links)}>{duracao(workspace.metricas.tempo_ativo_segundos)}</button></dd></div>
                        <div><dt>{t("estatisticas.comum.cardsConcluidos.texto")}</dt><dd><button type="button" onClick={() => abrirDetalhe(t("estatisticas.estatisticasGerais.cardsConcluidos.texto", { p0: workspace.nome, count: workspace.metricas.cards_concluidos }), workspace.metricas.links)}>{tokensCompletos(workspace.metricas.cards_concluidos)}</button></dd></div>
                        <div><dt>{t("estatisticas.estatisticasGerais.bugsAbertosAgora.texto")}</dt><dd><button type="button" onClick={() => abrirDetalhe(t("estatisticas.estatisticasGerais.bugsAbertosAgora.detalhe", { p0: workspace.nome }), workspace.metricas.links)}>{workspace.metricas.bugs_abertos_atual === null ? '—' : tokensCompletos(workspace.metricas.bugs_abertos_atual)}</button></dd></div>
                        <div><dt>{t("estatisticas.estatisticasGerais.bugsCorrigidos.texto")}</dt><dd><button type="button" onClick={() => abrirDetalhe(t("estatisticas.estatisticasGerais.bugsCorrigidos.detalhe", { p0: workspace.nome }), workspace.metricas.links)}>{tokensCompletos(workspace.metricas.bugs_corrigidos)}</button></dd></div>
                        <div><dt>{t("estatisticas.estatisticasGerais.versoesFechadas.texto")}</dt><dd><button type="button" onClick={() => abrirDetalhe(t("estatisticas.estatisticasGerais.versoesFechadas.detalhe", { p0: workspace.nome }), workspace.metricas.links)}>{tokensCompletos(workspace.metricas.versoes_fechadas)}</button></dd></div>
                        <div><dt>{t("estatisticas.estatisticasGerais.commitsLigadosACards.texto")}</dt><dd><button type="button" onClick={() => abrirDetalhe(t("estatisticas.estatisticasGerais.commitsLigadosACards.detalhe", { p0: workspace.nome }), workspace.metricas.links)}>{tokensCompletos(workspace.metricas.commits_ligados)}</button></dd></div>
                      </dl>
                      <small className="texto-apoio">{workspace.anterior ? t("estatisticas.estatisticasGerais.periodoAnteriorCardsConcluidos.texto", { p0: workspace.anterior.cards_concluidos }) : t("estatisticas.estatisticasGerais.semRegistrosAnterioresParaComparar.texto")}</small>
                    </article>
                  ))}
                </div>
              )}
            </Secao>
          )}

          <Secao id="estatisticas-benchmarks" titulo={t("estatisticas.estatisticasGerais.benchmarks.texto")} descricao={t("estatisticas.estatisticasGerais.comparacoesAgregadasPorAgenteTipoDeCardModeloE.texto")}>
            <div className="estatisticas-gerais__subsecao">
              <h3>{t("estatisticas.estatisticasGerais.claudeECodex.texto")}</h3>
              {dados.benchmarks.agentes.filter((item) => correspondeBusca(`${item.agente} ${item.tipo_card ?? ''}`, busca)).length === 0 ? <Vazio>{busca ? t("estatisticas.estatisticasGerais.nenhumAgenteCorrespondeAoFiltro.texto") : t("estatisticas.estatisticasGerais.semSessoesDeAgentesNoPeriodo.texto")}</Vazio> : (
                <div className="estatisticas-gerais__tabela-wrap" role="region" aria-label={t("estatisticas.estatisticasGerais.comparacaoEntreClaudeECodex.texto")} tabIndex={0}>
                  <TabelaEstatisticas>
                    <thead><tr><th>{t("comum.agente.texto")}</th><th>{t("estatisticas.estatisticasGerais.tokensPorTipo.texto")}</th><th>{t("estatisticas.estatisticasGerais.medianasPorCard.texto")}</th><th>{t("estatisticas.comum.cache.texto")}</th><th>{t("comum.contextoMedio.texto")}</th><th>{t("estatisticas.estatisticasGerais.divisaoDoTempo.texto")}</th><th>{t("estatisticas.estatisticasGerais.volume.texto")}</th></tr></thead>
                    <tbody>{dados.benchmarks.agentes.filter((item) => correspondeBusca(`${item.agente} ${item.tipo_card ?? ''}`, busca)).map((item) => (
                      <tr key={item.agente}>
                        <th scope="row">{textoAgente(item.agente)}</th>
                        <td><CelulaTokens tokens={item.tokens} links={item.links} aoAbrir={(titulo, links) => abrirDetalhe(titulo, links)} contexto={textoAgente(item.agente)} /></td>
                        <td><CelulaMedianasCompacta eficiencia={item.medianas} links={item.links} contexto={textoAgente(item.agente)} aoAbrir={(titulo, links) => abrirDetalhe(titulo, links)} /></td>
                        <td><NumeroDetalhavel rotulo={t("estatisticas.estatisticasGerais.acertoDeCache.texto", { p0: textoAgente(item.agente) })} valor={porcentagem(item.taxa_cache)} aoAbrir={() => abrirDetalhe(t("estatisticas.estatisticasGerais.acertoDeCache.texto", { p0: textoAgente(item.agente) }), item.links)} /></td>
                        <td><NumeroDetalhavel rotulo={t("estatisticas.estatisticasGerais.contextoMedio.texto", { p0: textoAgente(item.agente) })} valor={item.contexto_medio_tokens === null ? '—' : tokensCurtos(Math.round(item.contexto_medio_tokens))} aoAbrir={() => abrirDetalhe(t("estatisticas.estatisticasGerais.contextoMedio.texto", { p0: textoAgente(item.agente) }), item.links)} /></td>
                        <td><CelulaTempo tempo={item.tempo} links={item.links} aoAbrir={(titulo, links) => abrirDetalhe(titulo, links)} contexto={textoAgente(item.agente)} /></td>
                        <td>
                          <div className="estatisticas-gerais__volume">
                            <NumeroDetalhavel rotulo={t("estatisticas.estatisticasGerais.chamadas.texto", { p0: textoAgente(item.agente) , count: item.chamadas})} valor={<><Mensagem chave="frases.estatisticasGerais.chamadas" parametros={{ destaque: <b>{tokensCompletos(item.chamadas)}</b> , count: item.chamadas}} /></>} aoAbrir={() => abrirDetalhe(t("estatisticas.estatisticasGerais.chamadas.texto", { p0: textoAgente(item.agente) , count: item.chamadas}), item.links)} />
                            <NumeroDetalhavel rotulo={t("estatisticas.estatisticasGerais.cardsConcluidos.texto", { p0: textoAgente(item.agente) , count: item.cards_concluidos})} valor={<><Mensagem chave="frases.estatisticasGerais.cards" parametros={{ destaque: <b>{tokensCompletos(item.cards_concluidos)}</b> , count: item.cards_concluidos}} /></>} aoAbrir={() => abrirDetalhe(t("estatisticas.estatisticasGerais.cardsConcluidos.texto", { p0: textoAgente(item.agente) , count: item.cards_concluidos}), item.links)} />
                            <NumeroDetalhavel rotulo={t("estatisticas.estatisticasGerais.sessoes.texto", { p0: textoAgente(item.agente) , count: item.sessoes})} valor={<><Mensagem chave="frases.estatisticasGerais.sessoes" parametros={{ destaque: <b>{tokensCompletos(item.sessoes)}</b> , count: item.sessoes}} /></>} aoAbrir={() => abrirDetalhe(t("estatisticas.estatisticasGerais.sessoes.texto", { p0: textoAgente(item.agente) , count: item.sessoes}), item.links)} />
                          </div>
                        </td>
                      </tr>
                    ))}</tbody>
                  </TabelaEstatisticas>
                </div>
              )}
            </div>

            <div className="estatisticas-gerais__subsecao">
              <h3>{t("estatisticas.estatisticasGerais.porTipoDeCard.texto")}</h3>
              {tiposComRegistro.length === 0 ? <Vazio>{busca ? t("estatisticas.estatisticasGerais.nenhumTipoDeCardCorrespondeAoFiltro.texto") : t("estatisticas.estatisticasGerais.semAmostraPorTipoDeCardNoPeriodo.texto")}</Vazio> : (
                <div className="estatisticas-gerais__tabela-wrap" role="region" aria-label={t("estatisticas.estatisticasGerais.benchmarksPorTipoDeCard.texto")} tabIndex={0}>
                  <TabelaEstatisticas><thead><tr><th>{t("comum.tipo.texto")}</th><th>{t("comum.agente.texto")}</th><th>{t("estatisticas.estatisticasGerais.tokensPorTipo.texto")}</th><th>{t("estatisticas.estatisticasGerais.medianasPorCard.texto")}</th><th>{t("estatisticas.estatisticasGerais.divisaoDoTempo.texto")}</th><th>{t("estatisticas.comum.cards.texto")}</th></tr></thead>
                    <tbody>{tiposComRegistro.map((item, indice) => (
                      <tr key={`${item.tipo_card}-${item.agente}-${indice}`}>
                        <th scope="row">{tipoCard(item.tipo_card)}</th><td>{textoAgente(item.agente)}</td>
                        <td><CelulaTokens tokens={item.tokens} links={item.links} aoAbrir={(titulo, links) => abrirDetalhe(titulo, links)} contexto={`${tipoCard(item.tipo_card)} · ${textoAgente(item.agente)}`} /></td>
                        <td><CelulaMedianasCompacta eficiencia={item.medianas} links={item.links} contexto={`${tipoCard(item.tipo_card)} · ${textoAgente(item.agente)}`} aoAbrir={(titulo, links) => abrirDetalhe(titulo, links)} /></td>
                        <td><CelulaTempo tempo={item.tempo} links={item.links} aoAbrir={(titulo, links) => abrirDetalhe(titulo, links)} contexto={`${tipoCard(item.tipo_card)} · ${textoAgente(item.agente)}`} /></td>
                        <td><button type="button" onClick={() => abrirDetalhe(`${tipoCard(item.tipo_card)} · ${textoAgente(item.agente)}`, item.links)}>{tokensCompletos(item.cards_concluidos)}</button></td>
                      </tr>
                    ))}</tbody>
                  </TabelaEstatisticas>
                </div>
              )}
              {tiposSemRegistro > 0 && (
                <p className="texto-apoio estatisticas-gerais__ocultos">
                  {t('estatisticas.tipos.combinacoesOcultas', { count: tiposSemRegistro })}
                </p>
              )}
            </div>

            <div className="estatisticas-gerais__subsecao">
              <h3>{t("estatisticas.estatisticasGerais.porModelo.texto")}</h3>
              {filtrarModelos(dados.benchmarks.por_modelo, busca).length === 0 ? <Vazio>{t("estatisticas.estatisticasGerais.semModelosQueCorrespondamAoFiltro.texto")}</Vazio> : (
                <div className="estatisticas-gerais__tabela-wrap" role="region" aria-label={t("estatisticas.estatisticasGerais.benchmarksPorModelo.texto")} tabIndex={0}><TabelaEstatisticas>
                  <thead><tr><th>{t("comum.modelo.rotulo")}</th><th>{t("comum.agente.texto")}</th><th>{t("estatisticas.estatisticasGerais.tokensPorTipo.texto")}</th><th>{t("estatisticas.estatisticasGerais.divisaoDoTempo.texto")}</th><th>{t("estatisticas.estatisticasGerais.sessoes.rotulo")}</th></tr></thead>
                  <tbody>{filtrarModelos(dados.benchmarks.por_modelo, busca).map((item, indice) => (
                    <tr key={`${item.agente}-${item.modelo ?? 'sem-modelo'}-${indice}`}>
                      <th scope="row">{item.modelo ?? t("estatisticas.comum.modeloNaoIdentificado.texto")}</th><td>{textoAgente(item.agente)}</td>
                      <td><CelulaTokens tokens={item.tokens} links={item.links} aoAbrir={(titulo, links) => abrirDetalhe(titulo, links)} contexto={`${item.modelo ?? t("estatisticas.comum.modeloNaoIdentificado.texto")} · ${textoAgente(item.agente)}`} /></td>
                      <td><CelulaTempo tempo={item.tempo} links={item.links} aoAbrir={(titulo, links) => abrirDetalhe(titulo, links)} contexto={`${item.modelo ?? t("estatisticas.comum.modeloNaoIdentificado.texto")} · ${textoAgente(item.agente)}`} /></td>
                      <td><NumeroDetalhavel rotulo={t("estatisticas.estatisticasGerais.sessoes.texto", { p0: item.modelo ?? t("estatisticas.comum.modeloNaoIdentificado.texto") , count: item.sessoes})} valor={tokensCompletos(item.sessoes)} aoAbrir={() => abrirDetalhe(t("estatisticas.estatisticasGerais.sessoes.texto", { p0: item.modelo ?? t("estatisticas.comum.modeloNaoIdentificado.texto") , count: item.sessoes}), item.links)} /></td>
                    </tr>
                  ))}</tbody>
                </TabelaEstatisticas></div>
              )}
            </div>

            <div className="estatisticas-gerais__subsecao">
              <h3>{t("estatisticas.estatisticasGerais.porEsforcoDeRaciocinio.texto")}</h3>
              {filtrarEsforcos(dados.benchmarks.por_esforco, busca).length === 0 ? <Vazio>{t("estatisticas.estatisticasGerais.semDadosDeEsforcoParaEsteFiltro.texto")}</Vazio> : (
                <div className="estatisticas-gerais__tabela-wrap" role="region" aria-label={t("estatisticas.estatisticasGerais.benchmarksPorEsforcoDeRaciocinio.texto")} tabIndex={0}><TabelaEstatisticas>
                  <thead><tr><th>{t("estatisticas.estatisticasGerais.esforco.texto")}</th><th>{t("comum.modelo.rotulo")}</th><th>{t("comum.agente.texto")}</th><th>{t("estatisticas.comum.tempoAtivo.texto")}</th><th>{t("estatisticas.estatisticasGerais.trechos.texto")}</th><th>{t("estatisticas.estatisticasGerais.sessoes.rotulo")}</th></tr></thead>
                  <tbody>{filtrarEsforcos(dados.benchmarks.por_esforco, busca).map((item, indice) => (
                    <tr key={`${item.agente}-${item.modelo ?? 'sem-modelo'}-${item.esforco ?? 'sem-esforco'}-${indice}`}>
                      <th scope="row">{item.esforco ?? t("estatisticas.comum.naoIdentificado.texto")}</th><td>{item.modelo ?? '—'}</td><td>{textoAgente(item.agente)}</td>
                      <td><CelulaTempo tempo={item.tempo} links={item.links} aoAbrir={(titulo, links) => abrirDetalhe(titulo, links)} contexto={`${textoAgente(item.agente)} · ${item.esforco ?? t("estatisticas.estatisticasGerais.esforcoNaoIdentificado.texto")}`} /></td>
                      <td><NumeroDetalhavel rotulo={t("estatisticas.estatisticasGerais.trechosDeEsforco.texto", { p0: textoAgente(item.agente) })} valor={tokensCompletos(item.trechos)} aoAbrir={() => abrirDetalhe(t("estatisticas.estatisticasGerais.trechosDeEsforco.texto", { p0: textoAgente(item.agente) }), item.links)} /></td>
                      <td><NumeroDetalhavel rotulo={t("estatisticas.estatisticasGerais.sessoesPorEsforco.texto", { p0: textoAgente(item.agente) , count: item.sessoes})} valor={tokensCompletos(item.sessoes)} aoAbrir={() => abrirDetalhe(`${textoAgente(item.agente)} · ${item.esforco ?? t("estatisticas.estatisticasGerais.esforcoNaoIdentificado.texto")}`, item.links)} /></td>
                    </tr>
                  ))}</tbody>
                </TabelaEstatisticas></div>
              )}
            </div>

            <div className="estatisticas-gerais__subsecao">
              <h3>{t("estatisticas.estatisticasGerais.tendenciaSemanaASemana.texto")}</h3>
              {dados.benchmarks.semanal.length === 0 ? <Vazio>{t("estatisticas.estatisticasGerais.semSemanasObservadasNestePeriodo.texto")}</Vazio> : (
                <ul className="estatisticas-gerais__semanas">
                  {dados.benchmarks.semanal.map((semana) => (
                    <li key={`${semana.inicio}-${semana.fim}`}>
                      <div><strong>{t("frases.estatisticasGerais.a", { dataCurtainicio: dataCurta(semana.inicio), dataFimExclusivofim: dataFimExclusivo(semana.fim) })}</strong><span className="texto-apoio"><NumeroDetalhavel rotulo={t("estatisticas.estatisticasGerais.semanaDeCardsConcluidos.texto", { p0: dataCurta(semana.inicio) , count: semana.cards_concluidos})} valor={t("estatisticas.estatisticasGerais.cards.texto", { p0: semana.cards_concluidos })} aoAbrir={() => abrirDetalhe(t("estatisticas.estatisticasGerais.cardsConcluidosNaSemanaDe.texto", { p0: dataCurta(semana.inicio) }), semana.links)} /></span></div>
                      <div className="estatisticas-gerais__semana-detalhes">
                        <CelulaTempo tempo={semana.tempo} links={semana.links} aoAbrir={(titulo, links) => abrirDetalhe(titulo, links)} contexto={t("estatisticas.estatisticasGerais.semanaDe.texto", { p0: dataCurta(semana.inicio) })} />
                        <CelulaTokens tokens={semana.tokens} links={semana.links} aoAbrir={(titulo, links) => abrirDetalhe(titulo, links)} contexto={t("estatisticas.estatisticasGerais.semanaDe.texto", { p0: dataCurta(semana.inicio) })} />
                      </div>
                      <button type="button" className="botao-claro" onClick={() => abrirDetalhe(t("estatisticas.estatisticasGerais.semanaDe.texto", { p0: dataCurta(semana.inicio) }), semana.links)}>{t("estatisticas.estatisticasGerais.verDetalhes.texto")}</button>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </Secao>

          </details></div>
          <div hidden={aba !== 'entrega'}><Secao id="estatisticas-entrega" titulo={t("estatisticas.comum.ritmoDeEntrega.texto")} descricao={t("estatisticas.estatisticasGerais.temposCalculadosDosTimestampsDisponiveisNosCardsOsAvisos.texto")}>
            {dados.entrega.concluidos_por_semana.length === 0 ? <Vazio>{t("estatisticas.estatisticasGerais.nenhumCardConcluidoDentroDoPeriodo.texto")}</Vazio> : dados.entrega.concluidos_por_semana.length === 1 ? (
              <p className="estatisticas-gerais__entrega-unica">
                <button type="button" onClick={() => abrirDetalhe(t("estatisticas.estatisticasGerais.cardsConcluidosNoPeriodo.texto"), dados.entrega.concluidos_por_semana[0].links)}><Mensagem chave="frases.estatisticasGerais.cardsConcluidos" parametros={{ destaque: <strong>{tokensCompletos(dados.entrega.concluidos_por_semana[0].cards_concluidos)}</strong> , count: dados.entrega.concluidos_por_semana[0].cards_concluidos}} /></button>
                <span className="texto-apoio">{t("frases.estatisticasGerais.emAOGraficoPorSemanaApareceEm", { dataCurtainicio: dataCurta(dados.entrega.concluidos_por_semana[0].inicio), dataFimExclusivofim: dataFimExclusivo(dados.entrega.concluidos_por_semana[0].fim) })}</span>
              </p>
            ) : (
              <ul className="estatisticas-gerais__entregas-semana">
                {dados.entrega.concluidos_por_semana.map((semana) => {
                  const maximo = Math.max(1, ...dados.entrega.concluidos_por_semana.map((item) => item.cards_concluidos))
                  const largura = Math.max(0, Math.min(100, (semana.cards_concluidos / maximo) * 100))
                  return (
                    <li key={`${semana.inicio}-${semana.fim}`}>
                      <span>{t("frases.estatisticasGerais.a", { dataCurtainicio: dataCurta(semana.inicio), dataFimExclusivofim: dataFimExclusivo(semana.fim) })}</span>
                      <span className="estatisticas-gerais__barra" aria-hidden="true"><span style={{ width: `${largura}%` }} /></span>
                      <button type="button" onClick={() => abrirDetalhe(t("estatisticas.estatisticasGerais.cardsConcluidosNaSemanaDe.texto", { p0: dataCurta(semana.inicio) }), semana.links)}>{tokensCompletos(semana.cards_concluidos)}</button>
                    </li>
                  )
                })}
              </ul>
            )}
            <div className="estatisticas-gerais__duracoes">
              <AmostraDuracao dados={dados.entrega.lead_time} titulo={t("estatisticas.estatisticasGerais.leadTimeCriacaoAteConclusao.texto")} aoAbrir={() => abrirDetalhe(t("estatisticas.estatisticasGerais.leadTime.texto"), dados.entrega.lead_time.links)} />
              <AmostraDuracao dados={dados.entrega.cycle_time} titulo={t("estatisticas.estatisticasGerais.cycleTimeInicioAteTestes.texto")} aoAbrir={() => abrirDetalhe(t("estatisticas.estatisticasGerais.cycleTime.texto"), dados.entrega.cycle_time.links)} />
              <AmostraDuracao dados={dados.entrega.espera_em_testes} titulo={t("estatisticas.estatisticasGerais.esperaEmTestes.texto")} aoAbrir={() => abrirDetalhe(t("estatisticas.estatisticasGerais.esperaEmTestes.texto"), dados.entrega.espera_em_testes.links)} />
            </div>
          </Secao>

          </div><div hidden={aba !== 'saude'}><Secao id="estatisticas-saude" titulo={t("estatisticas.estatisticasGerais.saude.texto")} descricao={t("estatisticas.estatisticasGerais.estadoAtualDeChangelogInsightsEBackupNaoRepresenta.texto")}>
            <div className="estatisticas-gerais__saude">
              <article className="estatisticas-gerais__saude-card">
                <h3>CHANGELOG</h3>
                {dados.saude.changelog.filter((item) => correspondeBusca(`${item.projeto} ${item.projeto_slug}`, busca)).length === 0 ? <Vazio>{busca ? t("estatisticas.estatisticasGerais.nenhumChangelogCorrespondeAoFiltro.texto") : t("estatisticas.estatisticasGerais.nenhumProjetoComVerificacaoDeChangelog.texto")}</Vazio> : (
                  <ul>{dados.saude.changelog.filter((item) => correspondeBusca(`${item.projeto} ${item.projeto_slug}`, busca)).map((item) => {
                    const projeto = resumoPorSlug.get(item.projeto_slug)
                    return <li key={item.projeto_id}>
                      <a className={`estatisticas-gerais__selo estatisticas-gerais__selo--${item.selo ?? 'cinza'}`} href={item.url} onClick={(evento) => { evento.preventDefault(); aoNavegar(item.url, projeto?.workspace_id) }}>
                        {item.projeto} · {nomeSelo(item.selo, item.verificacao_disponivel)}
                      </a>
                      <span className="texto-apoio">{item.verificado_em ? t("estatisticas.estatisticasGerais.verificado.texto", { p0: dataCurta(item.verificado_em) }) : t("estatisticas.estatisticasGerais.semHorarioDeVerificacao.texto")}</span>
                    </li>
                  })}</ul>
                )}
              </article>
              <article className="estatisticas-gerais__saude-card">
                <h3>{t("estatisticas.estatisticasGerais.insightsAbertos.texto")}</h3>
                {dados.saude.insights_abertos.length === 0 ? <Vazio>{t("estatisticas.estatisticasGerais.nenhumInsightAberto.texto")}</Vazio> : (
                  <ul>{dados.saude.insights_abertos.map((item) => (
                    <li key={item.severidade}>
                      <button type="button" className="estatisticas-gerais__insight" onClick={() => abrirDetalhe(t("estatisticas.estatisticasGerais.insights.texto", { p0: rotuloSeveridade(item.severidade) }), item.links)}>
                        <span>{rotuloSeveridade(item.severidade)}</span><strong>{tokensCompletos(item.quantidade)}</strong>
                      </button>
                    </li>
                  ))}</ul>
                )}
              </article>
              <article className="estatisticas-gerais__saude-card">
                <h3>{t("comum.backup.texto")}</h3>
                <button type="button" className="estatisticas-gerais__backup" onClick={() => aoNavegar('/configuracoes/backup')}>
                  <strong>{dados.saude.backup.ultimo_ok === true ? t("estatisticas.estatisticasGerais.ultimaTentativaConcluida.texto") : dados.saude.backup.ultimo_ok === false ? t("estatisticas.estatisticasGerais.ultimaTentativaFalhou.texto") : t("estatisticas.estatisticasGerais.semTentativaConhecida.texto")}</strong>
                  <span>{dados.saude.backup.ultimo_em ? dataCurta(dados.saude.backup.ultimo_em) : t("estatisticas.estatisticasGerais.nenhumaDataRegistrada.texto")}</span>
                  {dados.saude.backup.ultimo_nome && <small>{dados.saude.backup.ultimo_nome}</small>}
                  <span className="texto-apoio">{t("comum.abrirConfiguracoesBackup.texto")}</span>
                </button>
                {dados.saude.backup.ultimo_sucesso_em && <p className="texto-apoio">{t("frases.estatisticasGerais.ultimoSucesso", { dataCurtaultimosucessoem: dataCurta(dados.saude.backup.ultimo_sucesso_em), valor: dados.saude.backup.ultimo_sucesso_nome ? ` · ${dados.saude.backup.ultimo_sucesso_nome}` : '' })}</p>}
              </article>
              <article className="estatisticas-gerais__saude-card">
                <h3>{t("estatisticas.estatisticasGerais.usoForaDosProjetos.texto")}</h3>
                {dados.saude.uso_fora_dos_projetos ? (
                  <button type="button" className="estatisticas-gerais__uso-fora" onClick={() => aoNavegar('/configuracoes/uso')}>
                    <CelulaTokens tokens={dados.saude.uso_fora_dos_projetos} contexto="Uso fora dos projetos" />
                    <span>{t("frases.estatisticasGerais.custoEquivalente", { custoEmDolarescusto: custoEmDolares(dados.saude.uso_fora_dos_projetos.custo) })}</span>
                    <span className="texto-apoio">{t("estatisticas.estatisticasGerais.abrirConfiguracoesFontesDeUso.texto")}</span>
                  </button>
                ) : (
                  <p className="texto-apoio">{textoMotivoUsoFora(dados.saude.motivo_uso_fora_nulo)}</p>
                )}
              </article>
            </div>
          </Secao>

          </div><details className="estatisticas-gerais__complementares"><summary>{t("estatisticas.estatisticasGerais.outrasExportacoesCsvEZip.texto")}</summary><Secao id="estatisticas-exportar" titulo={t("estatisticas.estatisticasGerais.exportar.texto")} descricao={t("estatisticas.estatisticasGerais.baixeUmCsvPorSecaoOuUmZipCom.texto")}>
            <div className="estatisticas-gerais__exportacoes">
              {SECOES_EXPORTACAO.filter((item) => item.id !== 'workspaces' || escopo === 'todos').map((item) => (
                <div className="estatisticas-gerais__exportacao" key={item.id}>
                  <span>{item.nome}</span>
                  <button type="button" className="botao-claro" disabled={exportando !== null} onClick={() => void exportar('csv', item.id)}>
                    {exportando === `${item.id}-csv` ? t("estatisticas.estatisticasGerais.preparandoCsv.texto") : 'CSV'}
                  </button>
                </div>
              ))}
              <div className="estatisticas-gerais__exportacao">
                <span>{t("estatisticas.estatisticasGerais.todasAsSecoes.texto")}</span>
                <button type="button" className="botao-claro" disabled={exportando !== null} onClick={() => void exportar('zip')}>
                  {exportando === 'zip' ? t("estatisticas.estatisticasGerais.preparandoZip.texto") : t("estatisticas.estatisticasGerais.baixarZip.texto")}
                </button>
              </div>
            </div>
          </Secao></details>
          </>}
          </div>}
        </>
      )}
      {consulta === null && !(escopo === 'workspace' && workspaces.length === 0) && !(escolha.tipo === 'personalizado' && (!escolha.de || !escolha.ate)) && (
        <p className="estatisticas-gerais__aviso" role="alert">{t("estatisticas.estatisticasGerais.naoFoiPossivelMontarAConsultaDoPeriodoSelecionado.texto")}</p>
      )}
    </section>
  )
}

function filtrarModelos(itens: BenchmarkModeloEstatisticas[], busca: string): BenchmarkModeloEstatisticas[] {
  return itens.filter((item) => correspondeBusca(`${item.agente} ${item.modelo ?? ''}`, busca))
}

function filtrarEsforcos(itens: BenchmarkEsforcoEstatisticas[], busca: string): BenchmarkEsforcoEstatisticas[] {
  return itens.filter((item) => correspondeBusca(`${item.agente} ${item.modelo ?? ''} ${item.esforco ?? ''}`, busca))
}

