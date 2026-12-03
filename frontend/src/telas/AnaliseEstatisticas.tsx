// SPDX-License-Identifier: AGPL-3.0-or-later
import { t, idiomaAtual } from '../i18n/idioma.ts'
import type { ReactNode } from 'react'
import type { EstatisticasGerais, LinksDrilldownEstatisticas, MedianaDuracaoEstatisticas, TempoPartes } from '../api/tipos.ts'
import { custoEmDolares, NOME_AGENTE, porcentagem, tokensCurtos } from '../util/uso.ts'
import { duracao } from '../util/tempoTarefas.ts'
import { calcularVariacao, taxaCache } from './estatisticasResumo.ts'
import { TabelaEstatisticas } from './TabelaEstatisticas.tsx'
import type { AbaEstatisticas } from './useModoEstatisticas.ts'

type Props = { dados: EstatisticasGerais; aba: AbaEstatisticas; busca: string; aoNavegar: (url: string, workspaceId?: number) => void; aoDetalhar: (titulo: string, links: LinksDrilldownEstatisticas) => void }
const normalizar = (valor: string) => valor.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLocaleLowerCase(idiomaAtual())
const correspondeFiltro = (texto: string, busca: string) => normalizar(busca).split(/\s+/).every((t) => normalizar(texto).includes(t))
const nomeAgente = (nome: string) => nome === 'claude' ? t("comum.claudeCode.texto") : NOME_AGENTE[nome] ?? nome
const tipo = (nome: string | null) => ({ feature: t("estatisticas.comum.melhoria.texto"), tarefa: t("comum.tarefa.texto"), bug: t("comum.bug.texto") }[nome ?? ''] ?? t("comum.todos.texto"))

function Quadro({ titulo, children }: { titulo: string; children: ReactNode }) {
  return <section className="estatisticas-gerais__secao" aria-label={titulo}><h2 className="titulo-secao">{titulo}</h2>{children}</section>
}

function Tabela({ nome, children }: { nome: string; children: ReactNode }) {
  return <div className="estatisticas-gerais__tabela-wrap" role="region" aria-label={nome} tabIndex={0}><TabelaEstatisticas>{children}</TabelaEstatisticas></div>
}

function TempoBarra({ tempo }: { tempo: TempoPartes }) {
  return <><span className="estatisticas-gerais__empilhada" role="img" aria-label={t("estatisticas.analiseEstatisticas.modeloFerramentasEspera.texto", { p0: duracao(tempo.modelo), p1: duracao(tempo.ferramenta), p2: duracao(tempo.usuario) })}>{(['modelo', 'ferramenta', 'usuario'] as const).map((p) => <span key={p} style={{ width: `${tempo.ativo > 0 ? tempo[p] / tempo.ativo * 100 : 0}%`, background: `var(--sk-tempo-${p})` }} />)}</span><small>{t("frases.analiseEstatisticas.modeloFerramentasEspera", { duracaomodelo: duracao(tempo.modelo), duracaoferramenta: duracao(tempo.ferramenta), duracaousuario: duracao(tempo.usuario) })}</small></>
}

function DuracaoAmostra({ dado, destaque, aoDetalhar }: { dado: MedianaDuracaoEstatisticas; destaque?: boolean; aoDetalhar: Props['aoDetalhar'] }) {
  return <button className={destaque ? 'estatisticas-gerais__etapa-longa' : 'estatisticas-gerais__numero-detalhavel'} onClick={() => aoDetalhar(dado.base, dado.links)}><Mensagem chave="estatisticas.analise.duracaoComEtapa" parametros={{ duracao: duracao(dado.mediana_segundos), etapa: destaque ? <small>{t('estatisticas.analise.etapaMaior')}</small> : null }} />{dado.aviso_amostra && <small>{t("frases.analiseEstatisticas.amostraPequenaN", { n: dado.n })}</small>}</button>
}

export function AnaliseEstatisticas({ dados, aba, busca, aoNavegar, aoDetalhar }: Props) {
  const projetos = dados.projetos.filter((p) => correspondeFiltro(`${p.nome} ${p.slug} ${p.workspace}`, busca))
  const modelos = dados.benchmarks.por_modelo.filter((m) => correspondeFiltro(`${nomeAgente(m.agente)} ${m.modelo ?? ''}`, busca))
  const celulaProjeto = (id: number) => {
    const p = dados.projetos.find((p) => p.id === id)
    const href = `/projetos/${encodeURIComponent(p?.slug ?? '')}/estatisticas`
    return p ? <a href={href} onClick={(e) => { e.preventDefault(); aoNavegar(href, p.workspace_id) }}>{p.nome}</a> : t("estatisticas.analiseEstatisticas.projetoIndisponivel.texto")
  }
  if (aba === 'tokens') {
    const somas = projetos.reduce((s, p) => ({ entrada: s.entrada + p.metricas.tokens.entrada, saida: s.saida + p.metricas.tokens.saida, lido: s.lido + p.metricas.tokens.cache_lido, criado: s.criado + p.metricas.tokens.cache_criado, custo: s.custo + (p.metricas.tokens.custo ?? 0) }), { entrada: 0, saida: 0, lido: 0, criado: 0, custo: 0 })
    return <>
      <Quadro titulo={t("estatisticas.analiseEstatisticas.porProjeto.texto")}><Tabela nome={t("estatisticas.analiseEstatisticas.tokensECustoPorProjeto.texto")}><thead><tr><th>{t("comum.projeto.texto")}</th><th>{t("comum.entradaNova.texto")}</th><th>{t("comum.saida.texto")}</th><th>{t("comum.cacheLido.texto")}</th><th>{t("comum.cacheCriado.texto")}</th><th>{t("estatisticas.comum.custo.texto")}</th><th>{t("estatisticas.analiseEstatisticas.vsAnterior.texto")}</th></tr></thead><tbody>{projetos.map((p) => {
        const delta = calcularVariacao(p.metricas.tokens.custo, p.anterior?.tokens.custo ?? null, dados.cobertura_anterior.uso_tokens, false)
        return <tr key={p.id}><th scope="row">{celulaProjeto(p.id)}</th>{(['entrada', 'saida', 'cache_lido', 'cache_criado'] as const).map((k) => <td key={k} data-ordem={p.metricas.tokens[k]}>{tokensCurtos(p.metricas.tokens[k])}</td>)}<td data-ordem={p.metricas.tokens.custo}>{custoEmDolares(p.metricas.tokens.custo)}</td><td data-ordem={p.anterior?.tokens.custo ? (p.metricas.tokens.custo ?? 0) / p.anterior.tokens.custo - 1 : null}><span className={`estatisticas-gerais__delta estatisticas-gerais__delta--${delta.tom}`}>{delta.texto}</span></td></tr>
      })}</tbody><tfoot><tr><th scope="row">{t('estatisticas.analise.totalFiltro', { filtro: busca ? 'sim' : 'nao' })}</th><td>{tokensCurtos(somas.entrada)}</td><td>{tokensCurtos(somas.saida)}</td><td>{tokensCurtos(somas.lido)}</td><td>{tokensCurtos(somas.criado)}</td><td>{custoEmDolares(projetos.some((p) => p.metricas.tokens.custo !== null) ? somas.custo : null)}</td><td>—</td></tr></tfoot></Tabela>{projetos.length === 0 && <p>{t("estatisticas.comum.nenhumProjetoCorrespondeAoFiltro.texto")}</p>}</Quadro>
      <Quadro titulo={t("estatisticas.analiseEstatisticas.porAgenteEModelo.texto")}><p className="texto-apoio">{t("frases.analiseEstatisticas.medianasPorCardConcluidoCadaAmostraPrecisaDe", { minimoamostra: dados.benchmarks.minimo_amostra })}</p><Tabela nome={t("estatisticas.analiseEstatisticas.medianasPorAgenteEModelo.texto")}><thead><tr><th>{t("comum.agente.texto")}</th><th>{t("estatisticas.analiseEstatisticas.modeloEsforco.texto")}</th><th>{t("estatisticas.comum.cards.texto")}</th><th>{t("estatisticas.analiseEstatisticas.saidaCard.texto")}</th><th>{t("estatisticas.analiseEstatisticas.custoCard.texto")}</th><th>{t("estatisticas.comum.tempoCard.texto")}</th><th>{t("estatisticas.comum.cache.texto")}</th><th>{t("estatisticas.analiseEstatisticas.amostra.texto")}</th></tr></thead><tbody>{modelos.map((m, i) => <tr key={i}><td>{nomeAgente(m.agente)}</td><th scope="row">{m.modelo ?? t("estatisticas.comum.naoIdentificado.texto")}<small className="estatisticas-gerais__esforcos">{dados.benchmarks.por_esforco.filter((e) => e.agente === m.agente && e.modelo === m.modelo).map((e) => e.esforco ?? t("estatisticas.comum.naoIdentificado.texto")).join(' · ') || t("estatisticas.analiseEstatisticas.esforcoNaoIdentificado.texto")}</small></th><td data-ordem={m.medianas?.n_cards ?? 0}>{m.medianas?.n_cards ?? 0}</td><td data-ordem={m.medianas?.mediana_saida ?? null}>{m.medianas?.mediana_saida == null ? '—' : tokensCurtos(m.medianas.mediana_saida)}</td><td data-ordem={m.medianas?.mediana_custo ?? null}>{custoEmDolares(m.medianas?.mediana_custo ?? null)}</td><td data-ordem={m.medianas?.mediana_tempo_ativo_segundos ?? null}>{duracao(m.medianas?.mediana_tempo_ativo_segundos ?? null)}</td><td data-ordem={taxaCache(m.tokens)}>{porcentagem(taxaCache(m.tokens))}</td><td>{!m.medianas || m.medianas.aviso_amostra ? <span className="resumo-estat__amostra">{t("estatisticas.comum.amostraPequena.texto")}</span> : t("estatisticas.analiseEstatisticas.suficiente.texto")}</td></tr>)}</tbody></Tabela>{modelos.length === 0 && <p>{t("estatisticas.analiseEstatisticas.nenhumModeloCorrespondeAoFiltro.texto")}</p>}</Quadro>
    </>
  }
  if (aba === 'tempo') {
    const linhas = dados.benchmarks.por_tipo_card.filter((a) => correspondeFiltro(`${nomeAgente(a.agente)} ${tipo(a.tipo_card)}`, busca) && (a.tempo.ativo > 0 || a.cards_concluidos > 0))
    return <><Quadro titulo={t("estatisticas.analiseEstatisticas.tempoPorTipoDeCard.texto")}><Tabela nome={t("estatisticas.analiseEstatisticas.tempoPorTipoEAgente.texto")}><thead><tr><th>{t("comum.tipo.texto")}</th><th>{t("comum.agente.texto")}</th><th>{t("estatisticas.comum.cards.texto")}</th><th>{t("estatisticas.analiseEstatisticas.ativoCard.texto")}</th><th>{t("estatisticas.analiseEstatisticas.modeloFerramentasEspera.detalhe")}</th></tr></thead><tbody>{linhas.map((a, i) => <tr key={i}><th scope="row">{tipo(a.tipo_card)}</th><td>{nomeAgente(a.agente)}</td><td data-ordem={a.cards_concluidos}>{a.cards_concluidos}</td><td data-ordem={a.medianas.mediana_tempo_ativo_segundos}>{duracao(a.medianas.mediana_tempo_ativo_segundos)}{a.medianas.aviso_amostra_tempo && <small> {t("estatisticas.analiseEstatisticas.amostraPequena.texto")}</small>}</td><td data-ordem={a.tempo.ativo}><TempoBarra tempo={a.tempo} /></td></tr>)}</tbody></Tabela>{linhas.length === 0 && <p>{t("estatisticas.analiseEstatisticas.semAmostraPorTipoDeCardParaEsteFiltro.texto")}</p>}</Quadro><Quadro titulo={t("estatisticas.analiseEstatisticas.ferramentasMaisLentas.texto")}><p className="texto-apoio">{t("estatisticas.analiseEstatisticas.somaDoTempoDeExecucaoNoPeriodoTodosOs.texto")}</p>{(dados.visual?.ferramentas ?? []).length === 0 ? <p>{t("estatisticas.analiseEstatisticas.nenhumaFerramentaComExecutavelIdentificado.texto")}</p> : <ol className="estatisticas-gerais__ferramentas">{dados.visual!.ferramentas!.map((f) => <li key={f.nome}><strong>{f.nome}</strong><span>{duracao(f.segundos)}</span><span className="estatisticas-gerais__barra" aria-hidden="true"><span style={{ width: `${f.segundos / Math.max(1, ...dados.visual!.ferramentas!.map((x) => x.segundos)) * 100}%` }} /></span></li>)}</ol>}</Quadro></>
  }
  if (aba === 'entrega') return <Quadro titulo={t("estatisticas.analiseEstatisticas.cicloDeEntregaPorProjeto.texto")}><p className="texto-apoio">{t("estatisticas.analiseEstatisticas.medianasComAmostrasIndependentesAMaiorDasTresEtapas.texto")}</p><Tabela nome={t("estatisticas.analiseEstatisticas.etapasDoCicloPorProjeto.texto")}><thead><tr><th>{t("comum.projeto.texto")}</th><th>{t("estatisticas.analiseEstatisticas.concluidos.texto")}</th><th>{t("comum.emAFazer.texto")}</th><th>{t("estatisticas.comum.agenteTrabalhando.texto")}</th><th>{t("estatisticas.comum.esperandoSeuTeste.texto")}</th><th>{t("estatisticas.comum.doCardAEntrega.texto")}</th></tr></thead><tbody>{(dados.visual?.ciclos ?? []).filter((c) => projetos.some((p) => p.id === c.projeto_id)).map((c) => {
    const etapas = [c.fila, c.ciclo, c.espera]
    const max = etapas.every((e) => e.mediana_segundos !== null) ? Math.max(...etapas.map((e) => e.mediana_segundos!)) : null
    return <tr key={c.projeto_id}><th scope="row">{celulaProjeto(c.projeto_id)}</th><td data-ordem={dados.projetos.find((p) => p.id === c.projeto_id)?.metricas.cards_concluidos ?? 0}>{dados.projetos.find((p) => p.id === c.projeto_id)?.metricas.cards_concluidos ?? 0}</td>{[...etapas, c.total].map((d, i) => <td key={i} data-ordem={d.mediana_segundos}><DuracaoAmostra dado={d} destaque={i < 3 && max !== null && d.mediana_segundos === max} aoDetalhar={aoDetalhar} /></td>)}</tr>
  })}</tbody></Tabela>{!(dados.visual?.ciclos?.length) && <p>{t("estatisticas.analiseEstatisticas.semCiclosObservadosPorProjeto.texto")}</p>}</Quadro>
  return null
}
import { Mensagem } from '../i18n/Mensagem.tsx'
