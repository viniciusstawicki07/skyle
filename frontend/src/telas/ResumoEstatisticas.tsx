// SPDX-License-Identifier: AGPL-3.0-or-later
import { Mensagem } from '../i18n/Mensagem.tsx'
import { t, mensagensDinamicas, idiomaAtual } from '../i18n/idioma.ts'
import type { ReactNode } from 'react'
import type { BenchmarkAgenteEstatisticas, EstatisticasGerais, MedianaDuracaoEstatisticas } from '../api/tipos.ts'
import { custoEmDolares, NOME_AGENTE, porcentagem, tokensCurtos } from '../util/uso.ts'
import { AvisoSemPreco } from '../componentes/AvisoSemPreco.tsx'
import { duracao } from '../util/tempoTarefas.ts'
import { calcularVariacao, frasesResumo, recomendacaoTempo, taxaCache } from './estatisticasResumo.ts'
import './ResumoEstatisticas.css'

type Props = {
  dados: EstatisticasGerais
  aoAnalisar: (aba?: 'tokens' | 'tempo' | 'entrega') => void
  aoNavegar: (href: string, workspaceId?: number) => void
}
const nomeAgente = (nome: string) => nome === 'claude' ? t("comum.claudeCode.texto") : NOME_AGENTE[nome] ?? nome

function Quadro({ titulo, nota, children, className = '' }: { titulo: string; nota?: string; children: ReactNode; className?: string }) {
  return <section className={`resumo-estat__quadro ${className}`} aria-label={titulo}>
    <header><h2>{titulo}</h2>{nota && <p>{nota}</p>}</header>{children}
  </section>
}

function Tendencia({ valores, nome }: { valores: Array<number | null>; nome: string }) {
  const conhecidos = valores.filter((v): v is number => v !== null)
  if (conhecidos.length < 2) return <span className="resumo-estat__sem-serie">{t("estatisticas.resumoEstatisticas.semTendenciaDiariaSuficiente.texto")}</span>
  const max = Math.max(1, ...conhecidos)
  const pontos = valores.map((v, i) => v === null ? null : `${i / Math.max(1, valores.length - 1) * 140},${36 - v / max * 30}`)
  const segmentos = pontos.join(' ').split(/\s{2,}/).filter(Boolean)
  return <svg className="resumo-estat__tendencia" viewBox="0 0 140 40" preserveAspectRatio="none" role="img" aria-label={t("estatisticas.resumoEstatisticas.porDia.texto", { p0: nome, p1: valores.map((v) => v === null ? t("estatisticas.resumoEstatisticas.semDados.texto") : Number(v.toFixed(2))).join(', ') })}>
    {segmentos.map((p, i) => <polyline key={i} points={p} fill="none" stroke="currentColor" strokeWidth="2" vectorEffect="non-scaling-stroke" />)}
  </svg>
}

function Indicador({ nome, valor, nota, atual, anterior, coberto, subirBom, serie }: {
  nome: string; valor: string; nota: string; atual: number | null; anterior: number | null; coberto: boolean; subirBom: boolean | null; serie: Array<number | null>
}) {
  const delta = calcularVariacao(atual, anterior, coberto, subirBom)
  return <article className="resumo-estat__kpi"><span>{nome}</span><div><strong>{valor}</strong><span className={`estatisticas-gerais__delta estatisticas-gerais__delta--${delta.tom}`} title={delta.titulo}>{delta.texto}</span></div><Tendencia nome={nome} valores={serie} /><small>{nota}</small></article>
}

type Metrica = { nome: string; valor: (a: BenchmarkAgenteEstatisticas) => number | null; formato: (n: number) => string; maiorBom?: boolean }
const METRICAS: Metrica[] = mensagensDinamicas(() => ([
  { nome: t("estatisticas.resumoEstatisticas.tempoPorCard.texto"), valor: (a) => a.medianas.mediana_tempo_ativo_segundos, formato: duracao },
  { nome: t("estatisticas.resumoEstatisticas.custoPorCard.texto"), valor: (a) => a.medianas.mediana_custo ?? null, formato: custoEmDolares },
  { nome: t("comum.saidaPorCard.texto"), valor: (a) => a.medianas.mediana_saida, formato: tokensCurtos },
  { nome: t("comum.acertoDeCache.texto"), valor: (a) => a.taxa_cache, formato: porcentagem, maiorBom: true },
  { nome: t("estatisticas.resumoEstatisticas.cardsReabertos.texto"), valor: (a) => a.medianas.taxa_reabertura, formato: porcentagem },
]))

function Duelo({ dados }: { dados: EstatisticasGerais }) {
  const nomes = ['claude', 'codex']
  const lados = nomes.map((nome) => dados.benchmarks.agentes.find((a) => a.agente === nome))
  const podeComparar = lados.every((lado) => lado && !lado.medianas.aviso_amostra)
  // Amostra pequena demais: uma frase só, em vez de linhas com "—" (fase 23).
  if (!podeComparar) {
    const poucos = nomes.map((nome, i) => ({ nome: nomeAgente(nome), n: lados[i]?.cards_concluidos ?? 0 }))
    const minimo = dados.benchmarks.minimo_amostra
    return <p className="resumo-estat__frase-amostra">{t('estatisticas.comparacaoAmostraPequena', { agentes: new Intl.ListFormat(idiomaAtual(), { style: 'long', type: 'conjunction' }).format(poucos.map((item) => t('estatisticas.agenteComNCards', { agente: item.nome, count: item.n }))), minimo })}</p>
  }
  // Linhas sem dado dos dois lados somem.
  const metricas = METRICAS.filter((metrica) => lados.every((lado) => lado && metrica.valor(lado) !== null))
  return <><div className="resumo-estat__duelo-cabecalho">{lados.map((a, i) => <div key={i}><strong>{nomeAgente(nomes[i])}</strong><small>{t("frases.resumoEstatisticas.cards", { valor: a?.cards_concluidos ?? 0 })}</small></div>)}</div>
    {metricas.map((metrica) => {
      const valores = lados.map((a) => a ? metrica.valor(a) : null)
      const [a, b] = valores
      const vencedor = podeComparar && a !== null && b !== null && a !== b ? nomeAgente((metrica.maiorBom ? a > b : a < b) ? 'claude' : 'codex') : null
      const max = Math.max(1e-9, ...valores.map((v) => v ?? 0))
      return <div className="resumo-estat__duelo" key={metrica.nome}>
        <div><span>{a === null ? '—' : metrica.formato(a)}</span><span className="resumo-estat__trilho"><i style={{ width: `${(a ?? 0) / max * 100}%` }} /></span></div>
        <div><span>{metrica.nome}</span><small>{vencedor ? t('estatisticas.resumo.melhorAgente', { agente: vencedor }) : a !== null && a === b ? t("estatisticas.resumoEstatisticas.empate.texto") : t("estatisticas.resumoEstatisticas.semComparacao.texto")}</small></div>
        <div><span className="resumo-estat__trilho"><i style={{ width: `${(b ?? 0) / max * 100}%` }} /></span><span>{b === null ? '—' : metrica.formato(b)}</span></div>
      </div>
    })}</>
}

function DuracaoCiclo({ nome, dado, destaque }: { nome: string; dado: MedianaDuracaoEstatisticas; destaque: boolean }) {
  return <div className={destaque ? 'resumo-estat__espera' : ''}><span>{t('estatisticas.resumo.etapaCiclo', { nome, destaque: destaque ? 'sim' : 'nao' })}</span><strong>{duracao(dado.mediana_segundos)}</strong><small>{dado.aviso_amostra ? t("estatisticas.resumoEstatisticas.amostraPequenaCards.texto", { p0: dado.n }) : t("estatisticas.resumoEstatisticas.medianaDeCards.texto", { p0: dado.n })}</small></div>
}

export function ResumoEstatisticas({ dados, aoAnalisar, aoNavegar }: Props) {
  const diario = dados.visual?.diario ?? []
  const atual = dados.totais
  const anterior = dados.totais_anterior
  const cache = taxaCache(atual.tokens)
  const semanas = dados.visual?.semanas ?? []
  const modelos = dados.benchmarks.por_modelo
  // Fase 23: só modelos com mediana entram como linha; os de amostra pequena viram uma frase.
  const modelosComDado = modelos.filter((m) => m.medianas && !m.medianas.aviso_amostra && m.medianas.mediana_tempo_ativo_segundos !== null)
  const modelosPequenos = modelos.filter((m) => !modelosComDado.includes(m))
  const maxModelo = Math.max(1, ...modelosComDado.map((m) => m.medianas?.mediana_tempo_ativo_segundos ?? 0))
  const projetosComDado = dados.projetos.filter((p) => (p.metricas.tokens.custo ?? 0) > 0 || p.metricas.cards_concluidos > 0 || p.metricas.tempo_ativo_segundos > 0)
  const custoProjetos = dados.projetos.reduce((s, p) => s + (p.metricas.tokens.custo ?? 0), 0)
  const cores = ['var(--sk-grafico-cache-criado)', 'var(--sk-grafico-saida)', 'var(--sk-grafico-entrada)', 'var(--sk-grafico-cache-lido)']
  const esperaMaior = dados.entrega.espera_em_testes.mediana_segundos !== null && dados.entrega.cycle_time.mediana_segundos !== null && dados.visual?.fila_mediana_segundos != null && dados.entrega.espera_em_testes.mediana_segundos > Math.max(dados.entrega.cycle_time.mediana_segundos, dados.visual.fila_mediana_segundos)
  return <div className="resumo-estat">
    <section aria-label={t("estatisticas.resumoEstatisticas.emResumo.texto")}><h2>{t("estatisticas.resumoEstatisticas.emResumo.texto")}</h2><div className="resumo-estat__frases">{frasesResumo(dados).map((frase, i) => <article key={i}><span className={`resumo-estat__icone resumo-estat__icone--${frase.tom}`} aria-hidden="true">{frase.icone}</span><p>{frase.texto}</p></article>)}</div></section>
    <section aria-label={t("estatisticas.resumoEstatisticas.numerosDoPeriodo.texto")}><h2>{t("estatisticas.resumoEstatisticas.numerosDoPeriodo.texto")}</h2><div className="resumo-estat__numeros">
      <Indicador nome={t("estatisticas.comum.cardsConcluidos.texto")} valor={String(atual.cards_concluidos)} nota={t("estatisticas.resumoEstatisticas.entregasConcluidasNoPeriodo.texto")} atual={atual.cards_concluidos} anterior={anterior.cards_concluidos} coberto={dados.cobertura_anterior.cards} subirBom={true} serie={diario.map((d) => d.cards_concluidos)} />
      <Indicador nome={t("estatisticas.resumoEstatisticas.tempoAtivoDosAgentes.texto")} valor={duracao(atual.tempo_ativo_segundos).replace(' 00 min', '')} nota={t("estatisticas.resumoEstatisticas.modeloFerramentasEEsperaExcluiPausas.texto")} atual={atual.tempo_ativo_segundos} anterior={anterior.tempo_ativo_segundos} coberto={dados.cobertura_anterior.tempo} subirBom={false} serie={diario.map((d) => d.tempo_ativo_segundos)} />
      <Indicador nome={t("comum.custoEquivalenteEmApi.texto")} valor={custoEmDolares(atual.tokens.custo)} nota={atual.tokens.tokens_sem_preco > 0 ? t("estatisticas.resumoEstatisticas.tokensSemPrecoCustoParcial.texto", { p0: tokensCurtos(atual.tokens.tokens_sem_preco) }) : t("estatisticas.resumoEstatisticas.referenciaDeApiNaoEOValorDaAssinatura.texto")} atual={atual.tokens.custo} anterior={anterior.tokens.custo} coberto={dados.cobertura_anterior.uso_tokens} subirBom={false} serie={diario.map((d) => d.tokens.custo)} />
      <Indicador nome={t("comum.acertoDeCache.texto")} valor={porcentagem(cache)} nota={t("estatisticas.resumoEstatisticas.cacheLidoSobreAEntradaTotal.texto")} atual={cache} anterior={taxaCache(anterior.tokens)} coberto={dados.cobertura_anterior.uso_tokens} subirBom={true} serie={diario.map((d) => taxaCache(d.tokens))} />
    </div></section>
    <div className="resumo-estat__duas-colunas">
      <Quadro titulo={t("estatisticas.resumoEstatisticas.claudeCodeCodex.texto")} nota={t("estatisticas.resumoEstatisticas.medianaPorCardMenorEMelhorExcetoCacheCards.texto")}><Duelo dados={dados} /><button className="resumo-estat__link" onClick={() => aoAnalisar('tempo')}>{t("estatisticas.resumoEstatisticas.verPorTipoDeCard.texto")}</button></Quadro>
      <Quadro titulo={t("estatisticas.resumoEstatisticas.ondeOTempoVai.texto")} nota={t("estatisticas.resumoEstatisticas.divisaoDoTempoAtivoPausasFicamNaAnaliseDetalhada.texto")}>
        {dados.benchmarks.agentes.filter((a) => a.tempo.ativo > 0).map((a) => <div className="resumo-estat__tempo" key={a.agente}><div><strong>{nomeAgente(a.agente)}</strong><span>{duracao(a.tempo.ativo)}</span></div><div className="resumo-estat__partes" role="img" aria-label={t("estatisticas.resumoEstatisticas.modeloFerramentasEspera.texto", { p0: nomeAgente(a.agente), p1: duracao(a.tempo.modelo), p2: duracao(a.tempo.ferramenta), p3: duracao(a.tempo.usuario) })}>
          {(['modelo', 'ferramenta', 'usuario'] as const).map((parte) => <span key={parte} style={{ width: `${a.tempo[parte] / a.tempo.ativo * 100}%`, background: `var(--sk-tempo-${parte})` }} />)}
        </div><small>{t("frases.resumoEstatisticas.modeloFerramentasEspera", { porcentagem: porcentagem(a.tempo.modelo / a.tempo.ativo), porcentagem2: porcentagem(a.tempo.ferramenta / a.tempo.ativo), porcentagem3: porcentagem(a.tempo.usuario / a.tempo.ativo) })}</small>{recomendacaoTempo(nomeAgente(a.agente), a.tempo) && <p className="resumo-estat__recomendacao">{recomendacaoTempo(nomeAgente(a.agente), a.tempo)}</p>}</div>)}
        {!dados.benchmarks.agentes.some((a) => a.tempo.ativo > 0) && <p>{t("estatisticas.resumoEstatisticas.semTempoObservadoNoPeriodo.texto")}</p>}
        <div className="resumo-estat__legenda">{[['modelo', t("comum.modeloPensando.texto")], ['ferramenta', t("comum.ferramentas.texto")], ['usuario', t("comum.esperandoVoce.texto")]].map(([k, nome]) => <span key={k}><i style={{ background: `var(--sk-tempo-${k})` }} />{nome}</span>)}</div>
      </Quadro>
    </div>
    <div className="resumo-estat__duas-colunas">
      <Quadro titulo={t("estatisticas.resumoEstatisticas.modelos.texto")} nota={t("estatisticas.resumoEstatisticas.tempoECustoPorCardConcluidoMedianasPapeisSo.texto")}>
        {modelos.length === 0 && <p>{t("estatisticas.resumoEstatisticas.semModelosObservadosNoPeriodo.texto")}</p>}
        {modelosComDado.map((m, i) => <div className="resumo-estat__modelo" key={`${m.agente}-${m.modelo}-${i}`}><div><strong>{m.modelo ?? t("estatisticas.comum.modeloNaoIdentificado.texto")}</strong><span>{nomeAgente(m.agente)} · {m.papel ?? t("estatisticas.resumoEstatisticas.papelNaoIdentificado.texto")}</span></div><div><span className="resumo-estat__trilho"><i style={{ width: `${(m.medianas?.mediana_tempo_ativo_segundos ?? 0) / maxModelo * 100}%` }} /></span><b>{t("frases.resumoEstatisticas.card", { duracao: duracao(m.medianas?.mediana_tempo_ativo_segundos ?? null) })}</b></div><small>{m.medianas?.mediana_custo == null ? t('estatisticas.nCards', { count: m.medianas?.n_cards ?? 0 }) : <Mensagem chave="frases.resumoEstatisticas.cardCards" parametros={{ custoEmDolares: custoEmDolares(m.medianas.mediana_custo), valor: m.medianas.n_cards, valor2: null }} />}</small></div>)}
        {modelosPequenos.length > 0 && <p className="resumo-estat__frase-amostra">{t('estatisticas.modelosAmostraPequena', { count: modelosPequenos.length, modelos: modelosPequenos.map((m) => m.modelo ?? t("estatisticas.comum.modeloNaoIdentificado.texto")).join(', ') })}</p>}
        <AvisoSemPreco modelos={atual.tokens.modelos_sem_preco} />
      </Quadro>
      <Quadro titulo={t("estatisticas.resumoEstatisticas.paraOndeFoiOEsforco.texto")} nota={t("estatisticas.resumoEstatisticas.participacaoNoCustoDosProjetosValoresSemPrecoFicam.texto")}>
        <div className="resumo-estat__partes" role="img" aria-label={custoProjetos > 0 ? dados.projetos.map((p) => `${p.nome}: ${porcentagem((p.metricas.tokens.custo ?? 0) / custoProjetos)}`).join('; ') : t("estatisticas.resumoEstatisticas.semCustosPrecificados.texto")}>{custoProjetos > 0 && dados.projetos.map((p, i) => <span key={p.id} style={{ width: `${(p.metricas.tokens.custo ?? 0) / custoProjetos * 100}%`, background: cores[i % cores.length] }} />)}</div>
        <div className="estatisticas-gerais__tabela-wrap" role="region" aria-label={t("estatisticas.resumoEstatisticas.esforcoPorProjeto.texto")} tabIndex={0}><table><thead><tr><th>{t("comum.projeto.texto")}</th><th>{t("estatisticas.comum.custo.texto")}</th><th>{t("estatisticas.comum.cards.texto")}</th><th>{t("estatisticas.comum.tempoAtivo.texto")}</th></tr></thead><tbody>{projetosComDado.map((p, i) => <tr key={p.id}><th scope="row"><a href={`/projetos/${encodeURIComponent(p.slug)}/estatisticas`} onClick={(e) => { e.preventDefault(); aoNavegar(e.currentTarget.getAttribute('href')!, p.workspace_id) }}><i className="resumo-estat__ponto" style={{ background: cores[i % cores.length] }} />{p.nome}</a></th><td>{custoEmDolares(p.metricas.tokens.custo)}</td><td>{p.metricas.cards_concluidos}</td><td>{duracao(p.metricas.tempo_ativo_segundos)}</td></tr>)}</tbody></table>{projetosComDado.length === 0 && <p>{t("estatisticas.resumoEstatisticas.nenhumProjetoNesteEscopo.texto")}</p>}</div>
      </Quadro>
    </div>
    <Quadro titulo={t("estatisticas.comum.ritmoDeEntrega.texto")} nota={t("estatisticas.resumoEstatisticas.ultimasOitoSemanasAteOFimDoPeriodoSelecionado.texto")} className="resumo-estat__ritmo">
      <div className="resumo-estat__semanas" role="img" aria-label={semanas.map((s) => t("estatisticas.resumoEstatisticas.cards.texto", { p0: s.inicio.slice(0, 10), p1: s.cards_concluidos })).join('; ') || t("estatisticas.resumoEstatisticas.semDadosSemanais.texto")}>{semanas.map((s, i) => <div key={s.inicio} data-atual={i === semanas.length - 1}><strong>{s.cards_concluidos}</strong><span><i style={{ height: `${s.cards_concluidos / Math.max(1, ...semanas.map((v) => v.cards_concluidos)) * 100}%` }} /></span><small>{t('estatisticas.resumo.semanaAtual', { data: new Intl.DateTimeFormat(idiomaAtual(), { day: '2-digit', month: '2-digit', timeZone: 'UTC' }).format(new Date(s.inicio)), atual: i === semanas.length - 1 ? 'sim' : 'nao' })}</small></div>)}</div>
      <div className="resumo-estat__ciclo"><DuracaoCiclo nome={t("estatisticas.comum.esperandoSeuTeste.texto")} dado={dados.entrega.espera_em_testes} destaque={esperaMaior} /><DuracaoCiclo nome={t("estatisticas.comum.agenteTrabalhando.texto")} dado={dados.entrega.cycle_time} destaque={false} /><DuracaoCiclo nome={t("estatisticas.comum.doCardAEntrega.texto")} dado={dados.entrega.lead_time} destaque={false} /></div>
    </Quadro>
    <button type="button" className="resumo-estat__abrir" onClick={() => aoAnalisar('tokens')}>{t("estatisticas.resumoEstatisticas.abrirAAnaliseDetalhadaComTabelasECsv.texto")}</button>
  </div>
}
