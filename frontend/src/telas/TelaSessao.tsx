// SPDX-License-Identifier: AGPL-3.0-or-later
import { Mensagem } from '../i18n/Mensagem.tsx'
import { t, idiomaAtual } from '../i18n/idioma.ts'
// Página de uma sessão de agente (fase 14), aberta pelo link de um insight: linha do
// tempo das chamadas com o tamanho do contexto e a saída, compactações marcadas,
// passos de ferramenta dos hooks e o card ligado. Só números e nomes, nunca conteúdo.
// Na fase 15, as quatro partes do tempo (modelo, ferramentas, espera e pausas).

import { useState } from 'react'
import { api } from '../api/cliente.ts'
import type { ChamadaSessao, SessaoDetalhe } from '../api/tipos.ts'
import { useRecurso } from '../api/useRecurso.ts'
import { BarraTempo } from '../componentes/BarraTempo.tsx'
import { FaixaTempo } from '../componentes/FaixaTempo.tsx'
import { NOME_AGENTE, tokensCompletos, tokensCurtos } from '../util/uso.ts'

interface TelaSessaoProps {
  hash: string
  aoAbrirCard: (projeto: string, cardId: number) => void
  aoAbrirProjeto: (projeto: string) => void
}

const LINHAS_INICIAIS = 100
const LARGURA = 960
const ALTURA = 220
const MARGEM = { topo: 12, base: 24, esquerda: 76, direita: 8 }

const buscar = (hash: string, sinal: AbortSignal): Promise<SessaoDetalhe> => api.sessao(hash, sinal)

function horario(iso: string): string {
  return new Date(iso).toLocaleString(idiomaAtual(), { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit', second: '2-digit' })
}

function duracao(minutos: number): string {
  if (minutos < 60) return t("comum.min.texto", { p0: Math.round(minutos) })
  return t("comum.h.texto", { p0: (minutos / 60).toLocaleString(idiomaAtual(), { maximumFractionDigits: 1 }) })
}

/** Contexto de cada chamada (área) e saída (barras na base), com as compactações marcadas. */
function LinhaDoTempo({ linha }: { linha: ChamadaSessao[] }) {
  if (linha.length === 0) return <p className="texto-apoio">{t("sessao.semChamadasComTokensNestaSessao.texto")}</p>
  const maior = Math.max(...linha.map((chamada) => chamada.contexto), 1)
  const maiorSaida = Math.max(...linha.map((chamada) => chamada.saida), 1)
  const largura = LARGURA - MARGEM.esquerda - MARGEM.direita
  const altura = ALTURA - MARGEM.topo - MARGEM.base
  const x = (indice: number) => MARGEM.esquerda + (linha.length === 1 ? largura / 2 : (indice / (linha.length - 1)) * largura)
  const y = (valor: number) => MARGEM.topo + altura - (valor / maior) * altura
  const pontos = linha.map((chamada, indice) => `${x(indice).toFixed(1)},${y(chamada.contexto).toFixed(1)}`)
  const area = `M${x(0).toFixed(1)},${y(0)} L${pontos.join(' L')} L${x(linha.length - 1).toFixed(1)},${y(0)} Z`
  const compactacoes = linha.flatMap((chamada, indice) => (chamada.compactacao ? [indice] : []))
  const descricao = t("sessao.chamadasContextoMaximoDeTokensCompactacoes.texto", { p0: linha.length, p1: tokensCompletos(maior), p2: compactacoes.length })
  return (
    <figure className="linha-sessao">
      <svg viewBox={`0 0 ${LARGURA} ${ALTURA}`} role="img" aria-label={descricao} className="linha-sessao__svg">
        {[0, 0.5, 1].map((fracao) => (
          <g key={fracao}>
            <line className="linha-sessao__grade" x1={MARGEM.esquerda} x2={LARGURA - MARGEM.direita} y1={y(maior * fracao)} y2={y(maior * fracao)} />
            <text className="linha-sessao__eixo" x={MARGEM.esquerda - 6} y={y(maior * fracao) + 4} textAnchor="end">
              {tokensCurtos(maior * fracao)}
            </text>
          </g>
        ))}
        <path className="linha-sessao__area" d={area} />
        <polyline className="linha-sessao__contexto" points={pontos.join(' ')} />
        {linha.map((chamada, indice) => (
          <line
            key={indice}
            className="linha-sessao__saida"
            x1={x(indice)}
            x2={x(indice)}
            y1={ALTURA - MARGEM.base}
            y2={ALTURA - MARGEM.base - (chamada.saida / maiorSaida) * 14}
          />
        ))}
        {compactacoes.map((indice) => (
          <line key={`c${indice}`} className="linha-sessao__compactacao" x1={x(indice)} x2={x(indice)} y1={MARGEM.topo} y2={ALTURA - MARGEM.base} />
        ))}
      </svg>
      <figcaption className="linha-sessao__legenda">
        <span><span className="linha-sessao__chave linha-sessao__chave--contexto" aria-hidden="true" /> {t("sessao.contextoPorChamada.texto")}</span>
        <span><span className="linha-sessao__chave linha-sessao__chave--saida" aria-hidden="true" /> {t("sessao.saidaEscalaPropriaNaBase.texto")}</span>
        <span><span className="linha-sessao__chave linha-sessao__chave--compactacao" aria-hidden="true" /> {t("sessao.compactacao.texto")}</span>
      </figcaption>
    </figure>
  )
}

function Resumo({ dados }: { dados: SessaoDetalhe }) {
  const itens: [string, string][] = [
    [t("sessao.chamadas.texto"), tokensCompletos(dados.chamadas)],
    [t("sessao.doInicioAoFim.texto"), duracao(dados.duracao_min)],
    [t("sessao.tempoAtivoSemPausasDeMin.texto"), duracao(dados.minutos_ativos)],
    [t("comum.contextoMedio.texto"), tokensCurtos(dados.contexto_medio)],
    [t("sessao.contextoMaximo.texto"), tokensCurtos(dados.contexto_maximo)],
    [t("sessao.saidaTotal.texto"), tokensCurtos(dados.saida_total)],
    [t("sessao.compactacoes.texto"), String(dados.compactacoes)],
    [t("sessao.maiorTrechoSemCompactar.texto"), t('comum.quantidade.chamadas', { count: dados.maior_trecho_sem_compactacao })],
    [t("sessao.maiorSequenciaDeSaidaQuaseNula.texto"), t('comum.quantidade.chamadas', { count: dados.maior_sequencia_saida_baixa })],
  ]
  return (
    <div className="indicadores">
      {itens.map(([nome, valor]) => (
        <div key={nome} className="indicador">
          <div className="indicador__nome">{nome}</div>
          <div className="indicador__valor">{valor}</div>
        </div>
      ))}
    </div>
  )
}

export function TelaSessao({ hash, aoAbrirCard, aoAbrirProjeto }: TelaSessaoProps) {
  const [recurso] = useRecurso(hash, buscar)
  const [todas, setTodas] = useState(false)
  const [todasFerramentas, setTodasFerramentas] = useState(false)

  if (recurso.estado === 'carregando') return <p className="texto-apoio">{t("sessao.carregandoASessao.texto")}</p>
  if (recurso.estado === 'erro') return <p className="aviso-erro">{t("frases.sessao.naoFoiPossivelLerASessao", { message: recurso.erro.message })}</p>
  const dados = recurso.dados
  const numeroDoCard = new Map(dados.cards.map((card) => [card.id, card.numero]))
  const chamadas = todas ? dados.linha : dados.linha.slice(0, LINHAS_INICIAIS)
  const ferramentas = todasFerramentas ? dados.ferramentas : dados.ferramentas.slice(0, LINHAS_INICIAIS)

  return (
    <div className="sessao">
      <header className="sessao__topo">
        <div className="rotulo-secao"><Mensagem chave="frases.sessao.sessao" parametros={{ valor: NOME_AGENTE[dados.agente] ?? dados.agente, destaque: <span className="mono">{dados.sessao_hash.slice(0, 8)}</span>, valor2: dados.modelo && <> · <span className="mono">{dados.modelo}</span></> }} /></div>
        <h1 className="titulo-tela">
          {dados.projeto_slug ? (
            <button type="button" className="link-texto sessao__projeto" onClick={() => aoAbrirProjeto(dados.projeto_slug!)}>
              {dados.projeto_nome}
            </button>
          ) : (
            t("comum.foraDosProjetos.texto")
          )}
        </h1>
        <p className="texto-apoio">{t("frases.sessao.soNumerosENomesDeFerramentaEArquivo", { horarioinicioem: horario(dados.inicio_em), horariofimem: horario(dados.fim_em) })}</p>
      </header>

      <Resumo dados={dados} />

      <section className="painel-branco sessao__painel" aria-labelledby="titulo-linha-sessao">
        <h2 id="titulo-linha-sessao" className="titulo-secao">{t("sessao.linhaDoTempo.texto")}</h2>
        <LinhaDoTempo linha={dados.linha} />
      </section>

      {dados.tempo && dados.trechos && (
        <section className="painel-branco sessao__painel" aria-labelledby="titulo-tempo-sessao">
          <h2 id="titulo-tempo-sessao" className="titulo-secao">{t("sessao.ondeOTempoFoiGasto.texto")}</h2>
          <BarraTempo partes={dados.tempo} rotulo={t("sessao.tempoDaSessao.texto")} />
          <FaixaTempo trechos={dados.trechos} />
          <p className="texto-apoio">
            {t("sessao.daEsquerdaParaADireitaNaOrdemEmQue.texto")}</p>
        </section>
      )}

      <section className="painel-branco sessao__painel" aria-labelledby="titulo-cards-sessao">
        <h2 id="titulo-cards-sessao" className="titulo-secao">{t("comum.cardsLigados.texto")}</h2>
        {dados.cards.length === 0 ? (
          <p className="texto-apoio">{t("sessao.nenhumaChamadaDestaSessaoFicouLigadaAUmCard.texto")}</p>
        ) : (
          <ul className="sessao__cards">
            {dados.cards.map((card) => (
              <li key={card.id}>
                <button type="button" className="link-texto" onClick={() => dados.projeto_slug && aoAbrirCard(dados.projeto_slug, card.id)}>
                  <span className="mono">#{card.numero}</span> {card.titulo}
                </button>{' '}
                <span className="texto-apoio">· {t('comum.quantidade.chamadas', { count: card.chamadas })}</span>
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="painel-branco sessao__painel" aria-labelledby="titulo-chamadas-sessao">
        <h2 id="titulo-chamadas-sessao" className="titulo-secao">{t("sessao.chamadas.texto")}</h2>
        <div className="sessao__tabela-rolagem">
          <table className="tabela-uso">
            <thead>
              <tr>
                <th scope="col">#</th>
                <th scope="col">{t("sessao.horario.texto")}</th>
                <th scope="col">{t("sessao.contexto.texto")}</th>
                <th scope="col">{t("comum.cacheLido.texto")}</th>
                <th scope="col">{t("comum.saida.texto")}</th>
                <th scope="col">{t("comum.card.rotulo")}</th>
                <th scope="col">{t("comum.modelo.rotulo")}</th>
              </tr>
            </thead>
            <tbody>
              {chamadas.map((chamada, indice) => (
                <tr key={indice} className={chamada.compactacao ? 'sessao__compactou' : undefined}>
                  <td className="mono">{indice + 1}</td>
                  <td>{horario(chamada.em)}</td>
                  <td className="mono">
                    {tokensCompletos(chamada.contexto)}
                    {chamada.compactacao && <span className="sessao__marca"> {t("sessao.compactacao.sufixo")}</span>}
                  </td>
                  <td className="mono">{tokensCompletos(chamada.cache_lido)}</td>
                  <td className="mono">{tokensCompletos(chamada.saida)}</td>
                  <td className="mono">{chamada.card_id !== null ? `#${numeroDoCard.get(chamada.card_id) ?? '?'}` : '—'}</td>
                  <td className="mono">{chamada.modelo ?? '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {dados.linha.length > LINHAS_INICIAIS && (
          <button type="button" className="botao-claro" onClick={() => setTodas(!todas)}>
            {todas ? t("comum.mostrarMenos.texto") : t("sessao.mostrarTodasAsChamadas.texto", { p0: dados.linha.length })}
          </button>
        )}
      </section>

      <section className="painel-branco sessao__painel" aria-labelledby="titulo-ferramentas-sessao">
        <h2 id="titulo-ferramentas-sessao" className="titulo-secao">{t("comum.ferramentas.texto")}</h2>
        {dados.ferramentas.length === 0 ? (
          <p className="texto-apoio">{t("sessao.semPassosDeFerramentaOsHooksDePresencaNao.texto")}</p>
        ) : (
          <>
            <ol className="sessao__ferramentas">
              {ferramentas.map((passo, indice) => (
                <li key={indice}>
                  <span className="texto-apoio">{horario(passo.em)}</span> <span className="mono">{passo.ferramenta}</span>
                  {passo.arquivo && <span className="mono"> · {passo.arquivo}</span>}
                </li>
              ))}
            </ol>
            {dados.ferramentas.length > LINHAS_INICIAIS && (
              <button type="button" className="botao-claro" onClick={() => setTodasFerramentas(!todasFerramentas)}>
                {todasFerramentas ? t("comum.mostrarMenos.texto") : t("sessao.mostrarOsPassos.texto", { p0: dados.ferramentas.length })}
              </button>
            )}
          </>
        )}
      </section>
    </div>
  )
}
