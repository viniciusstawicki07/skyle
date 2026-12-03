// SPDX-License-Identifier: AGPL-3.0-or-later
import { Mensagem } from '../../i18n/Mensagem.tsx'
import { t, mensagensDinamicas, idiomaAtual } from '../../i18n/idioma.ts'
// Aba Estatísticas do projeto (fase 12): filtro de período, indicadores com variação
// contra o período anterior de mesmo tamanho, tokens por dia/semana empilhados por
// tipo, cards mais caros (clicáveis), mix de modelos, ai-memory, "sem card" e o
// benchmark Claude × Codex por card concluído. Custo sempre "equivalente em API".
// Na fase 14, o painel "Insights" no topo e o "Copiar resumo para análise".
// Na fase 15, o tempo das tarefas e o tempo ativo no benchmark.

import { useId, useState } from 'react'
import { api } from '../../api/cliente.ts'
import type { EstatisticasProjeto, Insight, LadoBenchmark, LinkInsight, Projeto, TipoCard, TokensUso } from '../../api/tipos.ts'
import { useRecurso } from '../../api/useRecurso.ts'
import { FiltroPeriodo } from '../../componentes/FiltroPeriodo.tsx'
import { GraficoTokens } from '../../componentes/GraficoTokens.tsx'
import { ListaInsights } from '../../componentes/PainelInsights.tsx'
import { AvisoCusto, TokensPorTipo } from '../../componentes/TokensPorTipo.tsx'
import { AvisoSemPreco } from '../../componentes/AvisoSemPreco.tsx'
import { duracao } from '../../util/tempoTarefas.ts'
import { DivisaoBenchmark, TempoDoPeriodo, TempoPorModelo } from './TempoEstatisticas.tsx'
import {
  NOME_AGENTE,
  consultaDoPeriodo,
  custoEmDolares,
  porcentagem,
  tokensCobrados,
  tokensCompletos,
  tokensCurtos,
  variacao,
  type EscolhaPeriodo,
} from '../../util/uso.ts'

interface AbaEstatisticasProps {
  projeto: Projeto
  aoAbrirCard: (cardId: number, tipo: TipoCard) => void
  aoAbrirLinkInsight?: (link: LinkInsight) => void
}

const SEPARADOR = '|'

const buscarInsights = (slug: string, sinal: AbortSignal): Promise<Insight[]> => api.insights({ projeto: slug }, sinal)

type EstadoCopia = 'parado' | 'copiando' | 'copiado' | 'erro'

/** "3 insights: 1 alerta, 2 atenção" ou "nenhum insight", para o painel recolhido. */
function resumoDosInsights(insights: Insight[]): string {
  if (insights.length === 0) return t("projeto.estatisticas.nenhumInsightNosUltimosDias.texto")
  const contar = (severidade: Insight['severidade']) => insights.filter((item) => item.severidade === severidade).length
  const partes = (['alerta', 'atencao', 'info'] as const)
    .map(estado => ({ estado, count: contar(estado) }))
    .filter(item => item.count > 0)
    .map(item => t('projeto.insights.quantidadePorSeveridade', item))
  const detalhe = new Intl.ListFormat(idiomaAtual(), { style: 'short', type: 'unit' }).format(partes)
  return t('projeto.estatisticas.nosUltimosDias.texto', { p0: insights.length, p2: detalhe })
}

function PainelInsightsDoProjeto({
  projeto,
  consulta,
  aoAbrirLink,
}: {
  projeto: Projeto
  consulta: string | null
  aoAbrirLink: (link: LinkInsight) => void
}) {
  const [recurso, recarregar] = useRecurso(projeto.slug, buscarInsights)
  const [copia, setCopia] = useState<EstadoCopia>('parado')
  // Recolhido por padrão: a lista só aparece quando você pede, para não poluir a aba.
  const [aberto, setAberto] = useState(false)
  const idLista = useId()
  const copiar = async () => {
    if (!consulta) return
    setCopia('copiando')
    try {
      const { texto } = await api.resumoParaAnalise(projeto.slug, consulta)
      await navigator.clipboard.writeText(texto)
      setCopia('copiado')
    } catch {
      setCopia('erro')
    }
  }
  return (
    <section className="painel-branco estatisticas__insights" aria-labelledby="titulo-insights">
      <div className="estatisticas__insights-topo">
        <h2 id="titulo-insights" className="titulo-secao">
          <button
            type="button"
            className="botao-recolher"
            aria-expanded={aberto}
            aria-controls={idLista}
            onClick={() => setAberto(!aberto)}
          ><Mensagem chave="frases.estatisticas.insights" parametros={{ destaque: <span className="botao-recolher__seta" aria-hidden="true">
              {aberto ? '▾' : '▸'}
            </span> }} /></button>
        </h2>
        <span className="texto-apoio">{t("frases.estatisticas.regrasNoServidorSemIA", { valor: recurso.estado === 'pronto' ? resumoDosInsights(recurso.dados) : t("comum.ultimosDias.texto") })}</span>
        <button type="button" className="botao-claro estatisticas__copiar" onClick={() => void copiar()} disabled={!consulta || copia === 'copiando'}>
          {t("projeto.estatisticas.copiarResumoParaAnalise.texto")}</button>
      </div>
      <p className="texto-apoio estatisticas__copia" role="status">
        {copia === 'copiado' && t("projeto.estatisticas.resumoDoPeriodoCopiadoSoNumerosAgregadosProntoPara.texto")}
        {copia === 'erro' && t("projeto.estatisticas.naoFoiPossivelCopiarOResumo.texto")}
      </p>
      {recurso.estado === 'erro' && <p className="aviso-erro">{t("frases.estatisticas.naoFoiPossivelLerOsInsights", { message: recurso.erro.message })}</p>}
      <div id={idLista} hidden={!aberto}>
        {aberto && recurso.estado === 'carregando' && <p className="texto-apoio">{t("projeto.estatisticas.conferindoOsInsights.texto")}</p>}
        {aberto && recurso.estado === 'pronto' && (
          <ListaInsights insights={recurso.dados} aoAbrirLink={aoAbrirLink} aoAlterar={recarregar} />
        )}
      </div>
    </section>
  )
}

const buscar = (chave: string, sinal: AbortSignal): Promise<EstatisticasProjeto> => {
  const [slug, consulta] = chave.split(SEPARADOR)
  return api.estatisticas(slug, consulta, sinal)
}

function Indicador({ nome, valor, detalhe, delta }: { nome: string; valor: string; detalhe?: string; delta: string | null | undefined }) {
  return (
    <div className="indicador">
      <div className="indicador__nome">{nome}</div>
      <div className="indicador__valor" title={detalhe}>
        {valor}
      </div>
      {delta !== undefined && (
        <div className="indicador__delta">{delta === null ? t("projeto.estatisticas.semBaseParaComparar.texto") : t("projeto.estatisticas.contraOPeriodoAnterior.texto", { p0: delta })}</div>
      )}
    </div>
  )
}

function Indicadores({ dados }: { dados: EstatisticasProjeto }) {
  const anterior = dados.resumo_anterior
  const comparar = (campo: keyof Pick<TokensUso, 'entrada' | 'saida' | 'cache_lido' | 'cache_criado'>) =>
    anterior ? variacao(dados.resumo[campo], anterior[campo]) : undefined
  const custo = dados.resumo.custo
  return (
    <>
      {!dados.anterior && (
        <p className="aviso-historico" role="note">{t("frases.estatisticas.semHistoricoSuficienteParaCompararComOsDias", { valor: Math.round(dados.periodo.dias) })}</p>
      )}
      <div className="indicadores">
        <Indicador nome={t("comum.entradaNova.texto")} valor={tokensCurtos(dados.resumo.entrada)} detalhe={tokensCompletos(dados.resumo.entrada)} delta={comparar('entrada')} />
        <Indicador nome={t("comum.saidaIncluiRaciocinio.texto")} valor={tokensCurtos(dados.resumo.saida)} detalhe={t("projeto.estatisticas.dosQuaisDeRaciocinio.texto", { p0: tokensCompletos(dados.resumo.saida), p1: tokensCompletos(dados.resumo.raciocinio) })} delta={comparar('saida')} />
        <Indicador nome={t("comum.cacheLido.texto")} valor={tokensCurtos(dados.resumo.cache_lido)} detalhe={tokensCompletos(dados.resumo.cache_lido)} delta={comparar('cache_lido')} />
        <Indicador nome={t("comum.cacheCriado.texto")} valor={tokensCurtos(dados.resumo.cache_criado)} detalhe={tokensCompletos(dados.resumo.cache_criado)} delta={comparar('cache_criado')} />
        <Indicador
          nome={t("comum.acertoDeCache.texto")}
          valor={porcentagem(dados.taxa_cache)}
          delta={anterior ? (dados.taxa_cache_anterior === null || dados.taxa_cache === null ? null : t("projeto.estatisticas.pP.texto", { p0: Math.round((dados.taxa_cache - dados.taxa_cache_anterior) * 100) })) : undefined}
        />
        <Indicador
          nome={t("comum.custoEquivalenteEmApi.texto")}
          valor={dados.resumo.mensagens ? custoEmDolares(custo) : '—'}
          delta={anterior ? variacao(custo ?? 0, anterior.custo) : undefined}
        />
      </div>
      {dados.resumo.tokens_sem_preco > 0 && <AvisoSemPreco modelos={dados.resumo.modelos_sem_preco} />}
    </>
  )
}

function CardsCaros({ dados, aoAbrirCard }: { dados: EstatisticasProjeto; aoAbrirCard: (id: number, tipo: TipoCard) => void }) {
  if (dados.cards_caros.length === 0) return <p className="texto-apoio">{t("projeto.estatisticas.nenhumCardComUsoNoPeriodo.texto")}</p>
  const maior = Math.max(...dados.cards_caros.map((card) => card.tokens.custo ?? 0))
  const maiorTokens = Math.max(...dados.cards_caros.map((card) => tokensCobrados(card.tokens)))
  return (
    <ol className="lista-barras">
      {dados.cards_caros.map((card, indice) => {
        const fracao = maior > 0 ? (card.tokens.custo ?? 0) / maior : tokensCobrados(card.tokens) / maiorTokens
        return (
          <li key={card.id}>
            <button
              type="button"
              className="lista-barras__item"
              onClick={() => aoAbrirCard(card.id, card.tipo)}
              aria-label={t("projeto.estatisticas.abrirCardCustoSaidaTokens.texto", { p0: card.numero, p1: card.titulo, p2: custoEmDolares(card.tokens.custo), p3: tokensCompletos(card.tokens.saida) })}
            >
              <span className="mono lista-barras__numero">#{card.numero}</span>
              <span className="lista-barras__titulo">{card.titulo}</span>
              <span className="lista-barras__trilho" aria-hidden="true">
                <span className="lista-barras__barra barra-horizontal" style={{ width: `${fracao * 100}%`, animationDelay: `${indice * 70}ms` }} />
              </span>
              <span className="mono lista-barras__valor">{custoEmDolares(card.tokens.custo)}</span>
              <span className="lista-barras__detalhe">{t("frases.estatisticas.saidaCacheLido", { valor: card.agentes.map((agente) => NOME_AGENTE[agente] ?? agente).join(' + '), tokensCurtossaida: tokensCurtos(card.tokens.saida), tokensCurtoscachelido: tokensCurtos(card.tokens.cache_lido) })}</span>
            </button>
          </li>
        )
      })}
    </ol>
  )
}

function MixModelos({ dados }: { dados: EstatisticasProjeto }) {
  if (dados.modelos.length === 0) return <p className="texto-apoio">{t("projeto.estatisticas.nenhumModeloNoPeriodo.texto")}</p>
  const soma = dados.modelos.reduce((total, modelo) => total + tokensCobrados(modelo.tokens), 0)
  return (
    <ul className="lista-barras">
      {dados.modelos.map((modelo, indice) => {
        const fracao = soma ? tokensCobrados(modelo.tokens) / soma : 0
        return (
          <li key={`${modelo.agente}-${modelo.modelo}`} className="lista-barras__item lista-barras__item--estatico">
            <span className={`etiqueta-agente etiqueta-agente--${modelo.agente}`}>{NOME_AGENTE[modelo.agente] ?? modelo.agente}</span>
            <span className="lista-barras__titulo mono">{modelo.modelo ?? t("comum.semModelo.texto")}</span>
            <span className="lista-barras__trilho" aria-hidden="true">
              <span className="lista-barras__barra barra-horizontal" style={{ width: `${fracao * 100}%`, animationDelay: `${indice * 70}ms` }} />
            </span>
            <span className="mono lista-barras__valor">{porcentagem(fracao)}</span>
            <span className="lista-barras__detalhe">{t("frases.estatisticas.entradaNovaSaidaCacheLidoCacheCriado", { tokensCurtosentrada: tokensCurtos(modelo.tokens.entrada), tokensCurtossaida: tokensCurtos(modelo.tokens.saida), tokensCurtoscachelido: tokensCurtos(modelo.tokens.cache_lido), tokensCurtoscachecriado: tokensCurtos(modelo.tokens.cache_criado), valor: modelo.tokens.modelos_sem_preco.length ? t("comum.semPreco.texto") : custoEmDolares(modelo.tokens.custo) })}</span>
          </li>
        )
      })}
    </ul>
  )
}

type Metrica = { nome: string; valor: (lado: LadoBenchmark) => number | null; formato: (valor: number) => string; nota?: (lado: LadoBenchmark) => string }

const horas = (valor: number) => (valor < 1 ? t("comum.min.texto", { p0: Math.round(valor * 60) }) : t("comum.h.texto", { p0: valor.toLocaleString(idiomaAtual(), { maximumFractionDigits: 1 }) }))

const METRICAS: Metrica[] = mensagensDinamicas(() => ([
  { nome: t("projeto.estatisticas.entradaNovaPorCard.texto"), valor: (l) => l.mediana_entrada, formato: tokensCurtos },
  { nome: t("comum.saidaPorCard.texto"), valor: (l) => l.mediana_saida, formato: tokensCurtos },
  { nome: t("projeto.estatisticas.cacheLidoPorCard.texto"), valor: (l) => l.mediana_cache_lido, formato: tokensCurtos },
  { nome: t("projeto.estatisticas.custoEquivalentePorCard.texto"), valor: (l) => l.mediana_custo, formato: custoEmDolares, nota: (l) => t("projeto.estatisticas.nComPreco.texto", { p0: l.n_custo }) },
  { nome: t("projeto.estatisticas.tempoAteEmTestesCardComUmAgente.texto"), valor: (l) => l.mediana_horas, formato: horas },
  { nome: t("projeto.estatisticas.tempoAtivoPorCard.texto"), valor: (l) => l.mediana_minutos_ativos ?? null, formato: (v) => duracao(v * 60) },
  { nome: t("projeto.estatisticas.saidaPorBugCorrigido.texto"), valor: (l) => l.bug_mediana_saida, formato: tokensCurtos, nota: (l) => t("projeto.estatisticas.nBugs.texto", { p0: l.n_bugs }) },
  { nome: t("projeto.estatisticas.entradaNovaPorBugCorrigido.texto"), valor: (l) => l.bug_mediana_entrada, formato: tokensCurtos, nota: (l) => t("projeto.estatisticas.nBugs.texto", { p0: l.n_bugs }) },
  { nome: t("projeto.estatisticas.taxaDeReabertura.texto"), valor: (l) => l.taxa_reabertura, formato: (v) => porcentagem(v) },
]))

function BenchmarkAgentes({ dados }: { dados: EstatisticasProjeto }) {
  const { lados, minimo } = dados.benchmark
  const poucos = lados.filter((lado) => lado.n < minimo)
  // Amostra pequena demais: uma frase só, em vez das linhas com "—" (fase 23).
  if (poucos.length > 0) {
    return <p className="aviso-historico" role="note">{t("frases.estatisticas.poucosCardsParaCompararOMinimoRecomendadoE", { valor: poucos.map((lado) => `${NOME_AGENTE[lado.agente]}: ${lado.n}`).join(', '), minimo: minimo })}</p>
  }
  // Linhas sem dado em nenhum dos agentes somem.
  const metricas = METRICAS.filter((metrica) => lados.some((lado) => metrica.valor(lado) !== null))
  return (
    <>
      <p className="texto-apoio">{t("frases.estatisticas.medianasPorCardConcluidoNoPeriodoCadaCard", { valor: lados.map((lado) => t("projeto.estatisticas.n.texto", { p0: NOME_AGENTE[lado.agente], p1: lado.n })).join(' · ') })}</p>
      <div className="benchmark">
        {metricas.map((metrica, indice) => {
          const valores = lados.map((lado) => metrica.valor(lado))
          const maior = Math.max(...valores.map((valor) => valor ?? 0))
          return (
            <div key={metrica.nome} className="benchmark__metrica">
              <div className="benchmark__nome">{metrica.nome}</div>
              {lados.map((lado, posicao) => {
                const valor = valores[posicao]
                return (
                  <div key={lado.agente} className="benchmark__linha">
                    <span className="benchmark__agente">{NOME_AGENTE[lado.agente]}</span>
                    <span className="lista-barras__trilho" aria-hidden="true">
                      <span
                        className={`lista-barras__barra barra-horizontal benchmark__barra--${lado.agente}`}
                        style={{ width: `${valor && maior ? (valor / maior) * 100 : 0}%`, animationDelay: `${indice * 80 + posicao * 40}ms` }}
                      />
                    </span>
                    <span className="mono benchmark__valor">
                      {valor === null ? '—' : metrica.formato(valor)}
                      {metrica.nota && <span className="benchmark__nota"> {metrica.nota(lado)}</span>}
                    </span>
                  </div>
                )
              })}
            </div>
          )
        })}
        <DivisaoBenchmark lados={lados} />
      </div>
    </>
  )
}

export function AbaEstatisticas({ projeto, aoAbrirCard, aoAbrirLinkInsight = () => undefined }: AbaEstatisticasProps) {
  const [escolha, setEscolha] = useState<EscolhaPeriodo>({ tipo: 'dias', dias: 7 })
  const consulta = consultaDoPeriodo(escolha)
  const [recurso] = useRecurso(consulta ? `${projeto.slug}${SEPARADOR}${consulta}` : null, buscar)

  return (
    <div className="estatisticas">
      <PainelInsightsDoProjeto projeto={projeto} consulta={consulta} aoAbrirLink={aoAbrirLinkInsight} />
      <div className="estatisticas__filtros">
        <FiltroPeriodo escolha={escolha} aoMudar={setEscolha} permitirTodo />
        <AvisoCusto />
      </div>
      {recurso.estado === 'carregando' && <p className="texto-apoio">{t("comum.somandoOsTokens.texto")}</p>}
      {recurso.estado === 'erro' && <p className="aviso-erro">{t("frases.estatisticas.naoFoiPossivelLerAsEstatisticas", { message: recurso.erro.message })}</p>}
      {recurso.estado === 'pronto' && (
        <div className="estatisticas__conteudo" key={consulta}>
          <Indicadores dados={recurso.dados} />
          <div className="estatisticas__linha">
            <section className="painel-branco estatisticas__grafico" aria-labelledby="titulo-tokens-periodo">
              <h2 id="titulo-tokens-periodo" className="titulo-secao">{t("frases.estatisticas.tokensPor", { granularidade: recurso.dados.granularidade })}</h2>
              <GraficoTokens pontos={recurso.dados.serie} granularidade={recurso.dados.granularidade} />
            </section>
            <section className="painel-branco estatisticas__lateral" aria-labelledby="titulo-benchmark">
              <h2 id="titulo-benchmark" className="titulo-secao">
                {t("projeto.estatisticas.claudeCodex.texto")}</h2>
              <BenchmarkAgentes dados={recurso.dados} />
            </section>
          </div>
          {recurso.dados.tempo && (
            <div className="estatisticas__linha">
              <section className="painel-branco estatisticas__grafico" aria-labelledby="titulo-tempo">
                <h2 id="titulo-tempo" className="titulo-secao">
                  {t("projeto.estatisticas.tempoDasTarefas.texto")}</h2>
                <TempoDoPeriodo tempo={recurso.dados.tempo} />
              </section>
              <section className="painel-branco estatisticas__lateral" aria-labelledby="titulo-tempo-modelos">
                <h2 id="titulo-tempo-modelos" className="titulo-secao">
                  {t("projeto.estatisticas.tempoPorModeloEFerramenta.texto")}</h2>
                <TempoPorModelo tempo={recurso.dados.tempo} />
              </section>
            </div>
          )}
          <div className="estatisticas__linha">
            <section className="painel-branco estatisticas__grafico" aria-labelledby="titulo-cards-caros">
              <h2 id="titulo-cards-caros" className="titulo-secao">
                {t("projeto.estatisticas.cardsMaisCaros.texto")}</h2>
              <CardsCaros dados={recurso.dados} aoAbrirCard={aoAbrirCard} />
            </section>
            <section className="painel-branco estatisticas__lateral" aria-labelledby="titulo-modelos">
              <h2 id="titulo-modelos" className="titulo-secao">
                {t("projeto.estatisticas.mixDeModelos.texto")}</h2>
              <MixModelos dados={recurso.dados} />
            </section>
          </div>
          <div className="estatisticas__linha">
            <section className="painel-branco estatisticas__grafico" aria-labelledby="titulo-sem-card">
              <h2 id="titulo-sem-card" className="titulo-secao">
                {t("projeto.estatisticas.semCard.texto")}</h2>
              <p className="texto-apoio">{t("projeto.estatisticas.usoForaDoIntervaloEntreSkyleStartESkyle.texto")}</p>
              <TokensPorTipo tokens={recurso.dados.sem_card} rotulo={t("projeto.estatisticas.tokensSemCard.texto")} />
            </section>
            {(projeto.ai_memory || recurso.dados.ai_memory.chamadas > 0) && <section className="painel-branco estatisticas__lateral" aria-labelledby="titulo-ai-memory">
              <h2 id="titulo-ai-memory" className="titulo-secao">
                {t("projeto.estatisticas.aiMemory.texto")}</h2>
              <p className="indicador__valor">{tokensCompletos(recurso.dados.ai_memory.chamadas)}</p>
              <p className="texto-apoio">{t('projeto.estatisticas.consolidacoes', { chamadas: recurso.dados.ai_memory.chamadas, anterior: recurso.dados.ai_memory.chamadas_anterior === null ? 'vazio' : 'sim', quantidadeAnterior: recurso.dados.ai_memory.chamadas_anterior ?? 0, modelos: recurso.dados.ai_memory.modelos.length ? 'sim' : 'vazio', nomesModelos: recurso.dados.ai_memory.modelos.join(', ') })}</p>
              <p className="texto-apoio">{t("projeto.estatisticas.tokensIndisponiveisOAiMemoryRegistraSoAChamada.texto")}</p>
            </section>}
          </div>
        </div>
      )}
    </div>
  )
}
