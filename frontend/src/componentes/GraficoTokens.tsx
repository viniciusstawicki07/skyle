// SPDX-License-Identifier: AGPL-3.0-or-later
import { t, idiomaAtual } from '../i18n/idioma.ts'
// Tokens por dia ou por semana, em barras empilhadas por tipo (entrada nova, saída,
// cache criado e cache lido, este em tom mais claro). As barras crescem da base, em
// cascata (700 ms, seção 7 do HANDOFF), exceto com "reduzir movimento". Cada barra tem
// rótulo acessível com os números, e a mesma série existe como tabela.

import { useState } from 'react'
import type { PontoSerieUso } from '../api/tipos.ts'
import { TIPOS_GRAFICO, TIPOS_TABELA, custoEmDolares, rotuloDoPonto, tokensCompletos, tokensCurtos } from '../util/uso.ts'

const LARGURA = 640
const ALTURA = 240
const ESQUERDA = 52
const DIREITA = 8
const TOPO = 14
const BASE = 200
const VAO = 2

interface GraficoTokensProps {
  pontos: PontoSerieUso[]
  granularidade: 'dia' | 'semana'
}

function descricao(ponto: PontoSerieUso, rotulo: string): string {
  const partes = TIPOS_GRAFICO.map((tipo) => `${tipo.nome.toLowerCase()} ${tokensCompletos(ponto[tipo.campo])}`)
  return `${rotulo}: ${partes.join(', ')}`
}

/** Teto "redondo" do eixo: 1, 2 ou 5 × 10^n acima do maior valor. */
function teto(maior: number): number {
  if (maior <= 0) return 1
  const ordem = 10 ** Math.floor(Math.log10(maior))
  return [1, 2, 5, 10].map((passo) => passo * ordem).find((valor) => valor >= maior) ?? maior
}

export function GraficoTokens({ pontos, granularidade }: GraficoTokensProps) {
  const [foco, setFoco] = useState<number | null>(null)
  // O cache lido costuma ser quase tudo; sem ele na escala, os outros tipos aparecem.
  const [comCacheLido, setComCacheLido] = useState(true)
  const tipos = comCacheLido ? TIPOS_GRAFICO : TIPOS_GRAFICO.filter((tipo) => tipo.campo !== 'cache_lido')
  const alturaDoPonto = (ponto: PontoSerieUso) => tipos.reduce((soma, tipo) => soma + ponto[tipo.campo], 0)
  const maximo = teto(Math.max(...pontos.map(alturaDoPonto), 0))
  const altura = BASE - TOPO
  const faixa = (LARGURA - ESQUERDA - DIREITA) / Math.max(pontos.length, 1)
  const largura = Math.min(faixa * 0.62, 56)
  const pular = pontos.length > 20 ? 5 : pontos.length > 10 ? 2 : 1
  const atraso = pontos.length > 20 ? 14 : pontos.length > 10 ? 28 : 45
  const rotulos = pontos.map((ponto) => rotuloDoPonto(ponto.inicio, ponto.fim, granularidade))
  const destacado = foco === null ? null : pontos[foco]

  return (
    <div className="grafico-tokens">
      <div className="grafico-tokens__topo">
        <ul className="legenda" aria-label={t("componentes.graficoTokens.legenda.texto")}>
          {tipos.map((tipo) => (
            <li key={tipo.campo}>
              <span className={`legenda__amostra ${tipo.classe}`} aria-hidden="true" />
              {tipo.nome}
            </li>
          ))}
        </ul>
        <label className="grafico-tokens__opcao">
          <input type="checkbox" checked={comCacheLido} onChange={(evento) => setComCacheLido(evento.target.checked)} />
          {t("componentes.graficoTokens.incluirCacheLido.texto")}</label>
      </div>
      <p className="grafico-tokens__foco mono" aria-live="polite">
        {destacado && foco !== null
          ? `${rotulos[foco]} · ${TIPOS_GRAFICO.map((tipo) => `${tipo.nome} ${tokensCurtos(destacado[tipo.campo])}`).join(' · ')} · ${custoEmDolares(destacado.custo)}`
          : t("componentes.graficoTokens.passeOMouseOuOFocoNasBarras.texto")}
      </p>
      <svg
        viewBox={`0 0 ${LARGURA} ${ALTURA}`}
        width="100%"
        role="group"
        aria-label={t("componentes.graficoTokens.tokensPorPorTipo.texto", { p0: granularidade })}
        className="grafico-tokens__svg"
      >
        {[0.25, 0.5, 0.75, 1].map((fracao) => {
          const y = BASE - fracao * altura
          return (
            <g key={fracao} aria-hidden="true">
              <line x1={ESQUERDA} x2={LARGURA - DIREITA} y1={y} y2={y} className="grafico-tokens__grade" />
              <text x={ESQUERDA - 6} y={y + 4} textAnchor="end" className="grafico-tokens__eixo">
                {tokensCurtos(maximo * fracao)}
              </text>
            </g>
          )
        })}
        {pontos.map((ponto, indice) => {
          const x = ESQUERDA + indice * faixa + (faixa - largura) / 2
          let topo = BASE
          const segmentos = tipos.map((tipo) => {
            const valor = ponto[tipo.campo]
            const h = (valor / maximo) * altura
            if (h <= 0) return null
            const desenho = Math.max(h - (topo < BASE ? VAO : 0), 0.5)
            topo -= h
            return (
              <rect
                key={tipo.campo}
                x={x}
                y={topo}
                width={largura}
                height={desenho}
                rx={2}
                className={`${tipo.classe} barra-cresce`}
                style={{ animationDelay: `${indice * atraso}ms`, transformOrigin: `0px ${BASE}px` }}
              />
            )
          })
          const rotulo = descricao(ponto, rotulos[indice])
          return (
            <g
              key={ponto.inicio}
              tabIndex={0}
              role="img"
              aria-label={rotulo}
              opacity={foco === null || foco === indice ? 1 : 0.45}
              onMouseEnter={() => setFoco(indice)}
              onMouseLeave={() => setFoco(null)}
              onFocus={() => setFoco(indice)}
              onBlur={() => setFoco(null)}
              className="grafico-tokens__barra"
            >
              <title>{rotulo}</title>
              {segmentos}
              <rect x={ESQUERDA + indice * faixa} y={TOPO} width={faixa} height={BASE - TOPO} fill="transparent" />
              {(pontos.length - 1 - indice) % pular === 0 && (
                <text x={x + largura / 2} y={BASE + 18} textAnchor="middle" className="grafico-tokens__eixo">
                  {granularidade === 'dia' ? rotulos[indice] : new Intl.DateTimeFormat(idiomaAtual(), { day: '2-digit', month: '2-digit' }).format(new Date(pontos[indice].inicio))}
                </text>
              )}
            </g>
          )
        })}
        <line x1={ESQUERDA} x2={LARGURA - DIREITA} y1={BASE} y2={BASE} className="grafico-tokens__base" />
      </svg>
      <details className="grafico-tokens__tabela">
        <summary>{t("componentes.graficoTokens.verComoTabela.texto")}</summary>
        <div className="tabela-rolavel">
          <table className="tabela-uso">
            <caption>{t("frases.graficoTokens.tokensPor", { granularidade: granularidade })}</caption>
            <thead>
              <tr>
                <th scope="col">{granularidade === 'dia' ? t("componentes.graficoTokens.dia.texto") : t("componentes.graficoTokens.semana.texto")}</th>
                {TIPOS_TABELA.map((tipo) => (
                  <th key={tipo.campo} scope="col">
                    {tipo.nome}
                  </th>
                ))}
                <th scope="col">{t("comum.custoEquivalente.texto")}</th>
              </tr>
            </thead>
            <tbody>
              {pontos.map((ponto, indice) => (
                <tr key={ponto.inicio}>
                  <th scope="row">{rotulos[indice]}</th>
                  {TIPOS_TABELA.map((tipo) => (
                    <td key={tipo.campo}>{tokensCompletos(ponto[tipo.campo])}</td>
                  ))}
                  <td>{ponto.mensagens ? custoEmDolares(ponto.custo) : '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>
    </div>
  )
}
