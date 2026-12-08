// SPDX-License-Identifier: AGPL-3.0-or-later
// Ilha de projeto em SVG, portada 1:1 de docs/mockup/Island.dc.html.
// stage: 1 andaime, 2 prédio, 3 cidade · heat: hot (cachoeira), warm (seca),
// cold (acinzentada, com nuvens) · bug: farol vermelho · kind: cor dos prédios.
// Modo noite (fase 16): luz suave no topo e sombra na base, e o farol mais brilhante.
// Fase 24 (docs/mockup/conforto/Island.dc.html): tipos infra (data center com antena) e
// jogo (castelo com bandeira), três variantes de vegetação e animações só em CSS
// (Island.css), que somem com "reduzir movimento" ou com a chave Animações.
// Desempenho (#141): as cores vêm da paleta em tokens (IlhaPaleta.css), já calculada para
// a noite e para a ilha fria, sem `filter` no elemento. O desenho parado fica num SVG só;
// cada peça animada é uma camada HTML própria (`.ilh-camada`) que gira, desliza ou some
// com transform e opacity na placa de vídeo, sem repintar a ilha a cada quadro.

import { useId, type ReactNode } from 'react'
import type { TipoProjeto } from '../api/tipos.ts'
import type { Calor, Estagio, VarianteIlha } from '../util/ilha.ts'
import { contorno, corDaIlha, pintura } from '../util/paletaIlha.ts'
import './Island.css'
import './IlhaPaleta.css'

export interface IslandProps {
  stage?: Estagio
  heat?: Calor
  bug?: boolean
  kind?: TipoProjeto
  /** 0 pinheiros, 1 árvores redondas e moinho, 2 casinha com chaminé e plantação. */
  variante?: VarianteIlha
  /** Agente trabalhando agora no projeto: faíscas na cor dele. */
  agente?: string | null
}

const PREDIOS: Record<TipoProjeto, [string, string, string]> = {
  web: ['#1E8F84', '#2BB7A8', '#BDEDE6'],
  mobile: ['#2F6BD0', '#4C8DF6', '#CFE0FD'],
  desktop: ['#6A58E0', '#8B7CF6', '#DDD8FD'],
  reverse: ['#3D4A5C', '#5A6B80', '#C9D3DE'],
  infra: ['#2E4A5E', '#3F6680', '#BFD3E0'],
  jogo: ['#A9583A', '#D27650', '#F3D2C2'],
}

const VEGETACAO: Record<Calor, [string, string, string, string]> = {
  hot: ['#86CF6E', '#5FA94F', '#3F9E5A', '#2E7A45'],
  warm: ['#B3D27F', '#8EAE5E', '#6FA35F', '#557F49'],
  cold: ['#C9D1CB', '#A8B2AB', '#9AA6A0', '#7F8B85'],
}

// Pé de cada árvore (x, base). A variante 1 tira as duas da direita (lugar do moinho) e a
// variante 2 as duas da esquerda (lugar da casinha).
const LUGARES: Array<[number, number]> = [[48, 96], [62, 106], [180, 84], [196, 95], [155, 118], [88, 120]]
const SEM_LUGAR: Record<VarianteIlha, number[]> = { 0: [], 1: [2, 3], 2: [0, 1] }

function Pinheiro({ x, base, tree, treeDark }: { x: number; base: number; tree: string; treeDark: string }) {
  return (
    <g data-parte="pinheiro">
      <polygon points={`${x - 7},${base} ${x},${base - 20} ${x + 7},${base}`} style={pintura(tree)} />
      <polygon points={`${x},${base - 20} ${x + 7},${base} ${x},${base}`} style={pintura(treeDark)} />
    </g>
  )
}

function ArvoreRedonda({ x, base, tree, treeDark }: { x: number; base: number; tree: string; treeDark: string }) {
  return (
    <g data-parte="arvore-redonda">
      <rect x={x - 1.2} y={base - 9} width="2.4" height="9" style={pintura('#7A5A3A')} />
      <circle cx={x} cy={base - 14} r="8" style={pintura(tree)} />
      <circle cx={x + 2.5} cy={base - 12} r="5" style={pintura(treeDark)} opacity="0.7" />
    </g>
  )
}

/**
 * Peça animada numa camada própria, do tamanho da ilha, com o mesmo viewBox. A animação
 * fica num div (o SVG por dentro só desenha): assim o navegador a roda na placa de vídeo,
 * sem pedir um quadro à thread principal a cada passo.
 */
function Camada({ classe, parte, children }: { classe: string; parte?: string; children: ReactNode }) {
  return (
    <div className={`ilh-camada ${classe}`} data-parte={parte} aria-hidden="true">
      <svg viewBox="0 0 240 230" width="100%" height="100%">{children}</svg>
    </div>
  )
}

export function Island({
  stage = 2,
  heat = 'hot',
  bug = false,
  kind = 'web',
  variante = 0,
  agente = null,
}: IslandProps) {
  const [bL, bR, bT] = PREDIOS[kind] ?? PREDIOS.web
  const [grass, grassDark, tree, treeDark] = VEGETACAO[heat]
  const s1 = stage === 1 ? 1 : 0
  const s2 = stage >= 2 ? 1 : 0
  const s3 = stage >= 3 ? 1 : 0
  const water = heat === 'hot' ? 1 : 0
  const fria = heat === 'cold'
  const uid = useId().replace(/:/g, '')
  const luz = `ilha-luz-${uid}`
  const v: VarianteIlha = variante === 1 || variante === 2 ? variante : 0
  const lugares = LUGARES.filter((_, indice) => !SEM_LUGAR[v].includes(indice))
  const predioClassico = kind !== 'infra' && kind !== 'jogo'
  const faisca = agente ? `ilh-faiscas--${agente === 'claude' || agente === 'codex' || agente === 'antigravity' ? agente : 'outro'}` : null

  return (
    <div
      className="ilha"
      data-stage={stage}
      data-heat={heat}
      data-kind={kind}
      data-variante={v}
    >
      <svg className="ilha__desenho" viewBox="0 0 240 230" width="100%" height="100%" aria-hidden="true">
        <defs>
          <linearGradient id={luz} x1="0" y1="0" x2="0" y2="1">
            <stop offset="0" style={{ stopColor: corDaIlha('#FFFFFF') }} stopOpacity="0.22" />
            <stop offset="0.3" style={{ stopColor: corDaIlha('#FFFFFF') }} stopOpacity="0" />
            <stop offset="0.55" style={{ stopColor: corDaIlha('#000000') }} stopOpacity="0" />
            <stop offset="1" style={{ stopColor: corDaIlha('#000000') }} stopOpacity="0.5" />
          </linearGradient>
        </defs>

        <ellipse cx="120" cy="222" rx="70" ry="6" style={pintura('#0F1E2A')} opacity="0.07" />
        <polygon points="20,90 120,140 80,150" style={pintura('#8E99A7')} />
        <polygon points="20,90 80,150 34,132" style={pintura('#7F8A99')} />
        <polygon points="34,132 80,150 72,182" style={pintura('#99A4B1')} />
        <polygon points="80,150 120,140 118,215" style={pintura('#8794A2')} />
        <polygon points="80,150 118,215 72,182" style={pintura('#A3ADB9')} />
        <polygon points="120,140 220,90 165,150" style={pintura('#AEB8C3')} />
        <polygon points="220,90 206,136 165,150" style={pintura('#BCC5CE')} />
        <polygon points="206,136 166,186 165,150" style={pintura('#A4AFBB')} />
        <polygon points="165,150 166,186 118,215" style={pintura('#B5BEC8')} />
        <polygon points="120,140 165,150 118,215" style={pintura('#C3CBD3')} />
        <polygon points="20,90 120,140 220,90 220,97 120,147 20,97" style={pintura(grassDark)} />
        <polygon data-parte="grama" data-cor={grass} points="20,90 120,40 220,90 120,140" style={pintura(grass)} />
        <polygon points="20,90 120,40 100,82" style={pintura('#FFFFFF')} opacity="0.12" />
        <polygon points="120,40 220,90 150,78" style={pintura('#FFFFFF')} opacity="0.06" />
        <polygon points="20,90 100,82 120,140" style={pintura('#000000')} opacity="0.04" />
        <polygon points="150,78 220,90 120,140" style={pintura('#000000')} opacity="0.06" />
        <polyline
          points="20,90 100,82 120,140 150,78 220,90"
          fill="none"
          style={contorno('#FFFFFF')}
          strokeWidth="0.8"
          opacity="0.25"
        />
        <polygon
          className="ilha__luz"
          data-parte="luz"
          points="20,90 120,40 220,90 206,136 166,186 118,215 72,182 34,132"
          fill={`url(#${luz})`}
        />

        <g data-parte="cachoeira" opacity={water}>
          <polygon points="160,96 182,108 176,112 154,100" style={pintura('#9FDDF2')} />
          <rect x="172" y="113" width="9" height="84" rx="3" style={pintura('#9FDDF2')} />
          <ellipse cx="176" cy="199" rx="12" ry="4" style={pintura('#DDF4FB')} />
        </g>

        {v === 2 && stage < 3 && (
          <g data-parte="plantacao" fill="none" style={contorno(grassDark)} strokeWidth="2" strokeLinecap="round" opacity="0.9">
            <line x1="128" y1="118" x2="150" y2="107" />
            <line x1="133" y1="123" x2="155" y2="112" />
            <line x1="138" y1="128" x2="160" y2="117" />
          </g>
        )}

        {lugares.map(([x, base]) =>
          v === 1 ? (
            <ArvoreRedonda key={x} x={x} base={base} tree={tree} treeDark={treeDark} />
          ) : (
            <Pinheiro key={x} x={x} base={base} tree={tree} treeDark={treeDark} />
          ),
        )}

        {v === 2 && (
          <g data-parte="casinha">
            <polygon points="36,92 48,98 48,110 36,104" style={pintura('#E9DCC5')} />
            <polygon points="48,98 62,91 62,103 48,110" style={pintura('#D7C6A8')} />
            <polygon points="34,93 47,86 50,99 36,105" style={pintura('#B4553A')} />
            <polygon points="47,86 61,79 64,92 50,99" style={pintura('#C9694A')} />
            <rect x="55" y="78" width="4" height="9" style={pintura('#8A7F68')} />
          </g>
        )}

        {v === 1 && (
          <g data-parte="moinho">
            <polygon points="182,98 187,66 192,98" style={pintura('#ECE4D4')} />
            <polygon points="187,66 192,98 187,98" style={pintura('#D5CBB7')} />
          </g>
        )}

        <g data-parte="andaime" opacity={s1}>
          <polygon points="90,100 110,90 130,100 110,110" style={pintura('#D8CFB8')} />
          <polygon
            points="90,70 110,80 110,110 90,100"
            fill="none"
            style={contorno('#8A7F68')}
            strokeWidth="1.5"
            strokeDasharray="3 3"
          />
          <polygon
            points="110,80 130,70 130,100 110,110"
            fill="none"
            style={contorno('#8A7F68')}
            strokeWidth="1.5"
            strokeDasharray="3 3"
          />
          <line x1="136" y1="98" x2="136" y2="38" style={contorno('#E0A33A')} strokeWidth="2.5" />
        </g>

        <g data-parte="cidade" opacity={s3}>
          <polygon points="68,42 80,48 80,118 68,112" style={pintura(bL)} />
          <polygon points="80,48 92,42 92,112 80,118" style={pintura(bR)} />
          <polygon points="68,42 80,36 92,42 80,48" style={pintura(bT)} />
        </g>
        {predioClassico && (
          <g data-parte="predio" opacity={s2}>
            <polygon points="90,50 110,60 110,110 90,100" style={pintura(bL)} />
            <polygon data-parte="predio-face" data-cor={bR} points="110,60 130,50 130,100 110,110" style={pintura(bR)} />
            <polygon points="90,50 110,40 130,50 110,60" style={pintura(bT)} />
          </g>
        )}
        {kind === 'infra' && (
          <g data-parte="datacenter" opacity={s2}>
            <polygon points="84,80 104,90 104,112 84,102" style={pintura(bL)} />
            <polygon data-parte="predio-face" data-cor={bR} points="104,90 124,80 124,102 104,112" style={pintura(bR)} />
            <polygon points="84,80 104,70 124,80 104,90" style={pintura(bT)} />
            <line x1="136" y1="96" x2="136" y2="68" style={contorno('#5B6573')} strokeWidth="2" />
          </g>
        )}
        {kind === 'jogo' && (
          <g data-parte="castelo" opacity={s2}>
            <polygon points="90,62 110,72 110,110 90,100" style={pintura(bL)} />
            <polygon data-parte="predio-face" data-cor={bR} points="110,72 130,62 130,100 110,110" style={pintura(bR)} />
            <polygon points="90,62 110,52 130,62 110,72" style={pintura(bT)} />
            <polygon points="90,56 95,58.5 95,64.5 90,62" style={pintura(bL)} />
            <polygon points="100,61 105,63.5 105,69.5 100,67" style={pintura(bL)} />
            <polygon points="115,63.5 120,61 120,67 115,69.5" style={pintura(bR)} />
            <polygon points="125,58.5 130,56 130,62 125,64.5" style={pintura(bR)} />
            <path d="M106 110 L106 98 A4 4 0 0 1 114 98 L114 106 Z" style={pintura('#3A2418')} />
            <line x1="110" y1="52" x2="110" y2="28" style={contorno('#8A7F68')} strokeWidth="1.6" />
          </g>
        )}
        <g data-parte="cidade" opacity={s3}>
          <polygon points="135,98 150,105 150,125 135,118" style={pintura(bL)} />
          <polygon points="150,105 165,98 165,118 150,125" style={pintura(bR)} />
          <polygon points="135,98 150,90 165,98 150,105" style={pintura(bT)} />
        </g>
      </svg>

      {/* Peças animadas, cada uma na sua camada, na ordem em que aparecem por cima. */}
      {water === 1 && (
        // A água corre por translateY de traços com período 16, recortada pelo filete.
        <div className="ilh-agua-recorte" aria-hidden="true">
          <div className="ilh-camada ilh-agua">
            <svg viewBox="172 81 9 116" preserveAspectRatio="none" width="100%" height="100%">
              <line x1="175" y1="81" x2="175" y2="197" style={contorno('#E6F7FC')} strokeLinecap="round" strokeWidth="1.4" strokeDasharray="6 10" />
            </svg>
          </div>
          <div className="ilh-camada ilh-agua ilh-agua--2">
            <svg viewBox="172 81 9 116" preserveAspectRatio="none" width="100%" height="100%">
              <line x1="178.5" y1="81" x2="178.5" y2="197" style={contorno('#E6F7FC')} strokeLinecap="round" strokeWidth="1" strokeDasharray="4 12" />
            </svg>
          </div>
        </div>
      )}

      {!fria && (
        <Camada classe="ilh-passaro" parte="passaros">
          <g fill="none" style={contorno('#C9D6DE')} strokeWidth="1.4" strokeLinecap="round">
            <path d="M150 18 l5 4 l5 -4" />
            <path d="M166 10 l4 3 l4 -3" />
          </g>
        </Camada>
      )}

      {v === 2 && (
        <>
          <Camada classe="ilh-fumaca"><circle cx="57" cy="74" r="3" style={pintura('#D9E3E8')} /></Camada>
          <Camada classe="ilh-fumaca ilh-fumaca--2"><circle cx="58" cy="70" r="3.6" style={pintura('#D9E3E8')} /></Camada>
          <Camada classe="ilh-fumaca ilh-fumaca--3"><circle cx="59" cy="66" r="4" style={pintura('#D9E3E8')} /></Camada>
        </>
      )}

      {v === 1 && (
        <>
          <Camada classe="ilh-moinho" parte="pas">
            <polygon points="186,66 188,66 188,46 186,46" style={pintura('#8A7F68')} />
            <polygon points="186,66 188,66 188,86 186,86" style={pintura('#8A7F68')} />
            <polygon points="187,65 187,67 167,67 167,65" style={pintura('#8A7F68')} />
            <polygon points="187,65 187,67 207,67 207,65" style={pintura('#8A7F68')} />
          </Camada>
          <Camada classe="ilh-estatica"><circle cx="187" cy="66" r="2" style={pintura('#5B6573')} /></Camada>
        </>
      )}

      {s1 === 1 && (
        <Camada classe="ilh-guindaste" parte="braco">
          <line x1="136" y1="40" x2="104" y2="40" style={contorno('#E0A33A')} strokeWidth="2.5" />
          <line x1="108" y1="40" x2="108" y2="62" style={contorno('#5B6573')} strokeWidth="1" />
        </Camada>
      )}

      {s3 === 1 && (
        <>
          <Camada classe="ilh-janela ilh-janela--noite"><polygon points="83,60 89,57 89,60 83,63" style={pintura('#FFF4C9')} /></Camada>
          <Camada classe="ilh-janela ilh-janela--noite ilh-janela--2"><polygon points="83,76 89,73 89,76 83,79" style={pintura('#FFF4C9')} /></Camada>
        </>
      )}
      {predioClassico && s2 === 1 && (
        <>
          <Camada classe="ilh-janela"><polygon points="114,70 126,64 126,68 114,74" style={pintura('#FFFFFF')} /></Camada>
          <Camada classe="ilh-janela ilh-janela--2"><polygon points="114,82 126,76 126,80 114,86" style={pintura('#FFFFFF')} /></Camada>
          <Camada classe="ilh-janela ilh-janela--3"><polygon points="114,94 126,88 126,92 114,98" style={pintura('#FFFFFF')} /></Camada>
        </>
      )}
      {kind === 'infra' && s2 === 1 && (
        <>
          <Camada classe="ilh-led"><circle cx="109" cy="94" r="1.6" style={pintura('#3FBF74')} /></Camada>
          <Camada classe="ilh-led ilh-led--2"><circle cx="114" cy="91.5" r="1.6" style={pintura('#3FBF74')} /></Camada>
          <Camada classe="ilh-led ilh-led--3"><circle cx="119" cy="89" r="1.6" style={pintura('#E9A43A')} /></Camada>
          <Camada classe="ilh-antena" parte="antena"><ellipse cx="136" cy="64" rx="11" ry="6" style={pintura('#DCE6EC')} /></Camada>
        </>
      )}
      {kind === 'jogo' && s2 === 1 && (
        <Camada classe="ilh-bandeira" parte="bandeira"><polygon points="110,28 126,32 110,37" style={pintura('#F2676C')} /></Camada>
      )}

      {faisca && (
        <>
          <Camada classe={`ilh-faisca ${faisca}`} parte="faiscas"><polygon points="104,34 107,30 110,34 107,38" /></Camada>
          <Camada classe={`ilh-faisca ilh-faisca--2 ${faisca}`}><polygon points="114,30 116.5,27 119,30 116.5,33" /></Camada>
          <Camada classe={`ilh-faisca ilh-faisca--3 ${faisca}`}><polygon points="96,30 98,27.5 100,30 98,32.5" /></Camada>
        </>
      )}

      {bug && (
        <Camada classe="ilh-farol">
          <circle className="ilha__farol-halo" cx="60" cy="40" r="26" style={pintura('#E5484D')} />
        </Camada>
      )}
      <svg className="ilh-camada ilh-estatica" viewBox="0 0 240 230" width="100%" height="100%" aria-hidden="true">
        <g data-parte="farol" opacity={bug ? 1 : 0}>
          <circle className="ilha__farol-brilho" cx="60" cy="40" r="13" style={pintura('#E5484D')} />
          <line x1="60" y1="90" x2="60" y2="44" style={contorno('#5B6573')} strokeWidth="2" />
          <circle cx="60" cy="40" r="5" style={pintura('#E5484D')} />
        </g>
      </svg>

      <div className={`ilh-camada ${fria ? 'ilh-nuvens' : 'ilh-estatica'}`} aria-hidden="true">
      <svg
        className="ilha__nuvens"
        data-parte="nuvens"
        opacity={fria ? 1 : 0}
        viewBox="0 0 240 230"
        width="100%"
        height="100%"
      >
        {/* A cor vem de --sk-ilha-nuvem: branca de dia, escura e translúcida à noite. */}
        <ellipse cx="70" cy="170" rx="62" ry="22" />
        <ellipse cx="172" cy="182" rx="58" ry="20" />
        <ellipse cx="120" cy="198" rx="72" ry="18" />
        <ellipse cx="186" cy="66" rx="34" ry="13" opacity="0.9" />
        <ellipse cx="44" cy="74" rx="28" ry="11" opacity="0.85" />
      </svg>
      </div>
    </div>
  )
}
