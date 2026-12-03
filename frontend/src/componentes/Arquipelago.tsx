// SPDX-License-Identifier: AGPL-3.0-or-later
import { t } from '../i18n/idioma.ts'
// Mapa de projetos: uma ilha por projeto, com nuvens e cristais low poly.

import { useEffect, useRef, useState, type CSSProperties } from 'react'
import type { PresencaAgente, Resumo } from '../api/tipos.ts'
import { agenteTrabalhando, COR_ATIVIDADE, propsDaIlha, varianteDoProjeto } from '../util/ilha.ts'
import {
  alturaDoMapa,
  esquerdaDaIlha,
  LARGURA_MINIMA_DUAS_COLUNAS,
  legendaDaIlha,
  posicaoDaIlha,
  ritmoDaIlha,
  type ItemDoMapa,
} from '../util/mapa.ts'
import { Cristal, Nuvem } from './Decoracao.tsx'
import { Island } from './Island.tsx'
import { OrbitaPresencas } from './PresencaAgentes.tsx'

interface ArquipelagoProps {
  itens: ItemDoMapa[]
  abrindo: string | null
  aoAbrir: (slug: string) => void
  presencas?: PresencaAgente[]
}

const NUVENS_ATRAS = [
  { topo: 60, largura: 180, duracao: 95, atraso: 10, opacidade: 0.9 },
  { topo: 250, largura: 240, duracao: 120, atraso: 70, opacidade: 0.75 },
  { topo: 470, largura: 200, duracao: 105, atraso: 40, opacidade: 0.85 },
]
const NUVENS_FRENTE = [
  { topo: 190, largura: 150, duracao: 70, atraso: 25, opacidade: 0.7 },
  { topo: 420, largura: 210, duracao: 85, atraso: 60, opacidade: 0.6 },
]
const CRISTAIS = [
  { esquerda: 46, topo: 90, tamanho: 14, duracao: 5, atraso: 1 },
  { esquerda: 93, topo: 230, tamanho: 12, duracao: 6, atraso: 3 },
  { esquerda: 5, topo: 330, tamanho: 13, duracao: 5.5, atraso: 2 },
  { esquerda: 60, topo: 560, tamanho: 11, duracao: 6.5, atraso: 4 },
  { esquerda: 88, topo: 40, tamanho: 10, duracao: 5.2, atraso: 0 },
]

// Estrelas do modo noite: fixas e discretas (sem piscar), só visíveis com --sk-estrelas > 0.
const ESTRELAS: Array<[number, number, number]> = [
  [378, 246, 1.2], [299, 219, 1], [465, 8, 1.2], [681, 138, 1], [658, 119, 0.8], [311, 160, 1],
  [690, 78, 1.5], [325, 17, 1], [625, 135, 0.8], [165, 20, 1.2], [475, 157, 1], [325, 191, 1],
  [438, 50, 1], [514, 222, 1.5], [666, 94, 1.5], [308, 28, 1], [93, 9, 1.5], [390, 126, 1.2],
  [166, 164, 1], [332, 241, 1.2], [75, 90, 1.2], [753, 12, 1.2], [511, 13, 1.2], [723, 68, 1.2],
  [635, 46, 1.2], [678, 17, 1], [732, 124, 1.2], [386, 22, 1.5], [52, 210, 1.5], [335, 250, 1.5],
  [692, 42, 1], [335, 57, 0.8], [562, 68, 1], [17, 207, 0.8], [124, 30, 1.2], [164, 136, 1],
  [190, 11, 1], [546, 131, 0.8],
]

function Etiquetas({ resumo }: { resumo?: Resumo }) {
  if (!resumo) return null
  const aguardando = resumo.colunas.testing
  const bugs = resumo.bugs_abertos
  if (aguardando === 0 && bugs === 0) return null
  return (
    <span className="ilha-rotulo__etiquetas">
      {aguardando > 0 && (
        <span className="etiqueta etiqueta--aguardando">{t("frases.arquipelago.aguardandoVoce", { aguardando: aguardando })}</span>
      )}
      {bugs > 0 && <span className="etiqueta etiqueta--bug">{t('comum.quantidade.bugs', { count: bugs })}</span>}
    </span>
  )
}

/** Se o mapa ficou estreito demais para duas ilhas lado a lado. */
function useMapaEstreito() {
  const ref = useRef<HTMLDivElement>(null)
  const [estreito, setEstreito] = useState(false)
  useEffect(() => {
    const elemento = ref.current
    if (typeof ResizeObserver === 'undefined' || !elemento) return
    const medir = () => setEstreito(elemento.clientWidth < LARGURA_MINIMA_DUAS_COLUNAS)
    const observador = new ResizeObserver(medir)
    observador.observe(elemento)
    medir()
    return () => observador.disconnect()
  }, [])
  return { ref, estreito }
}

/** Mapa fora da tela (rolado para longe): céu, nuvens e ilhas param (#141). */
function useMapaForaDaTela() {
  const ref = useRef<HTMLElement>(null)
  const [fora, setFora] = useState(false)
  useEffect(() => {
    const elemento = ref.current
    if (typeof IntersectionObserver === 'undefined' || !elemento) return
    const observador = new IntersectionObserver(([entrada]) => setFora(!entrada.isIntersecting))
    observador.observe(elemento)
    return () => observador.disconnect()
  }, [])
  return { ref, fora }
}

export function Arquipelago({ itens, abrindo, aoAbrir, presencas = [] }: ArquipelagoProps) {
  const { ref, estreito } = useMapaEstreito()
  const { ref: refMapa, fora } = useMapaForaDaTela()
  const altura = alturaDoMapa(itens.length, estreito)
  return (
    <section ref={refMapa} className="mapa" data-fora={fora ? '' : undefined} aria-label={t("componentes.arquipelago.mapaDeProjetos.texto")}>
      <div className="mapa__rolagem" ref={ref}>
        <div className="mapa__ceu" style={{ height: altura }}>
          <svg className="mapa__estrelas" viewBox="0 0 770 400" preserveAspectRatio="xMidYMin slice" width="100%" height="100%" aria-hidden="true">
            {ESTRELAS.map(([x, y, r]) => (
              <circle key={`${x}-${y}`} cx={x} cy={y} r={r} />
            ))}
          </svg>
          <svg className="mapa__fundo" viewBox="0 0 770 640" preserveAspectRatio="none" width="100%" height="100%" aria-hidden="true">
            <polyline points="0,40 90,10 170,55 260,18 350,60 430,22 520,58 610,14 700,50 770,24" fill="none" className="mapa__crista" stroke="#FFFFFF" strokeWidth="1.2" opacity="0.8" />
            <polyline points="90,10 130,0 170,55 215,0 260,18 300,0 350,60 390,0 430,22" fill="none" className="mapa__crista" stroke="#FFFFFF" strokeWidth="1" opacity="0.6" />
            <polyline points="520,58 560,0 610,14 655,0 700,50 735,0 770,24" fill="none" className="mapa__crista" stroke="#FFFFFF" strokeWidth="1" opacity="0.6" />
            <polygon points="0,560 60,500 120,540 190,470 260,530 330,490 400,545 470,480 540,520 610,470 680,515 770,480 770,640 0,640" className="mapa__banco mapa__banco--1" fill="#D3EAF0" />
            <polygon points="60,500 120,540 0,560" className="mapa__banco mapa__banco--2" fill="#C8E3EB" />
            <polygon points="190,470 260,530 120,540" className="mapa__banco mapa__banco--3" fill="#DCEFF3" />
            <polygon points="330,490 400,545 260,530" className="mapa__banco mapa__banco--2" fill="#C8E3EB" />
            <polygon points="470,480 540,520 400,545" className="mapa__banco mapa__banco--3" fill="#DCEFF3" />
            <polygon points="610,470 680,515 540,520" className="mapa__banco mapa__banco--2" fill="#C8E3EB" />
            <polygon points="770,480 770,560 680,515" className="mapa__banco mapa__banco--3" fill="#DCEFF3" />
            <polygon points="0,600 90,570 170,610 260,575 350,615 440,580 530,612 620,578 700,605 770,585 770,640 0,640" className="mapa__banco mapa__banco--4" fill="#E8F4F7" />
            <ellipse cx="90" cy="610" rx="140" ry="36" className="mapa__bruma" fill="#FFFFFF" opacity="0.85" />
            <ellipse cx="700" cy="620" rx="160" ry="40" className="mapa__bruma" fill="#FFFFFF" opacity="0.85" />
          </svg>

          {CRISTAIS.map((cristal) => (
            <Cristal key={`${cristal.esquerda}-${cristal.topo}`} {...cristal} />
          ))}
          {NUVENS_ATRAS.map((nuvem) => (
            <Nuvem key={nuvem.topo} {...nuvem} />
          ))}

          {itens.map((item, indice) => {
            const { projeto } = item
            const { esquerda, topo } = posicaoDaIlha(indice, itens.length, estreito)
            const { duracao, atraso } = ritmoDaIlha(indice)
            const estilo = {
              left: esquerdaDaIlha(esquerda, estreito),
              top: topo,
              '--flutuar-duracao': `${duracao.toFixed(2)}s`,
              '--flutuar-atraso': `${atraso.toFixed(2)}s`,
            } as CSSProperties
            const classe =
              abrindo === null
                ? 'mapa__ilha'
                : `mapa__ilha ${abrindo === projeto.slug ? 'mapa__ilha--abrindo' : 'mapa__ilha--parada'}`
            return (
              <div key={projeto.slug} className={classe} style={estilo}>
                <button type="button" className="mapa__botao" onClick={() => aoAbrir(projeto.slug)}>
                  <span className="ilha-rotulo">
                    <span className="ilha-rotulo__titulo">
                      <span className="ponto" style={{ background: COR_ATIVIDADE[projeto.ilha.atividade] }} />
                      <span className="ilha-rotulo__nome">{projeto.nome}</span>
                      <span className="ilha-rotulo__seta" aria-hidden="true">›</span>
                    </span>
                    <span className="ilha-rotulo__legenda">{legendaDaIlha(item)}</span>
                    <Etiquetas resumo={item.resumo} />
                  </span>
                  <span className="mapa__desenho">
                    <Island {...propsDaIlha(projeto.ilha, projeto.tipo, { variante: varianteDoProjeto(projeto), agente: agenteTrabalhando(presencas, projeto.id) })} />
                    <OrbitaPresencas projetoId={projeto.id} presencas={presencas} />
                  </span>
                </button>
              </div>
            )
          })}

          {NUVENS_FRENTE.map((nuvem) => (
            <Nuvem key={nuvem.topo} frente {...nuvem} />
          ))}

          {itens.length === 0 && (
            <p className="mapa__vazio">{t("componentes.arquipelago.nenhumProjetoNesteWorkspaceAinda.texto")}</p>
          )}

          <div className="mapa__legenda">
            <span><span className="ponto" style={{ background: 'var(--sk-active)' }} />{t("componentes.arquipelago.ativoEstaSemana.texto")}</span>
            <span><span className="ponto" style={{ background: 'var(--sk-warning)' }} />{t("comum.poucoMovimento.texto")}</span>
            <span><span className="ponto" style={{ background: 'var(--sk-stale)' }} />{t("componentes.arquipelago.paradoNuvens.texto")}</span>
            <span><span className="ponto" style={{ background: 'var(--sk-bug)' }} />{t("componentes.arquipelago.farolBugAberto.texto")}</span>
            <span className="mapa__legenda-larga">{t("componentes.arquipelago.construcoesCrescemComOProgressoDoMarco.texto")}</span>
          </div>
        </div>
      </div>
    </section>
  )
}
