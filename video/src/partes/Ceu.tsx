// SPDX-License-Identifier: AGPL-3.0-or-later
// Céu noturno do app (Arquipelago.tsx no tema escuro): degradê de #081524 a #143049,
// estrelas paradas, cristas, bancos de nuvem low poly, cristais e nuvens de Decoracao.tsx.
// É o fundo de todas as cenas. A câmera move cada camada numa velocidade (paralaxe).
import type { ReactNode } from 'react'
import { AbsoluteFill } from 'remotion'
import { Cristal, Nuvem } from '../../../frontend/src/componentes/Decoracao.tsx'
import { useTela } from '../anim.ts'

// Mesmas estrelas do app (Arquipelago.tsx).
const ESTRELAS: Array<[number, number, number]> = [
  [378, 246, 1.2], [299, 219, 1], [465, 8, 1.2], [681, 138, 1], [658, 119, 0.8], [311, 160, 1],
  [690, 78, 1.5], [325, 17, 1], [625, 135, 0.8], [165, 20, 1.2], [475, 157, 1], [325, 191, 1],
  [438, 50, 1], [514, 222, 1.5], [666, 94, 1.5], [308, 28, 1], [93, 9, 1.5], [390, 126, 1.2],
  [166, 164, 1], [332, 241, 1.2], [75, 90, 1.2], [753, 12, 1.2], [511, 13, 1.2], [723, 68, 1.2],
  [635, 46, 1.2], [678, 17, 1], [732, 124, 1.2], [386, 22, 1.5], [52, 210, 1.5], [335, 250, 1.5],
  [692, 42, 1], [335, 57, 0.8], [562, 68, 1], [17, 207, 0.8], [124, 30, 1.2], [164, 136, 1],
  [190, 11, 1], [546, 131, 0.8],
]

const CRISTAIS = [
  { esquerda: 8, topo: 0.16, tamanho: 16, duracao: 5, atraso: 1 },
  { esquerda: 90, topo: 0.3, tamanho: 13, duracao: 6, atraso: 3 },
  { esquerda: 22, topo: 0.62, tamanho: 12, duracao: 5.5, atraso: 2 },
  { esquerda: 76, topo: 0.72, tamanho: 11, duracao: 6.5, atraso: 4 },
  { esquerda: 62, topo: 0.1, tamanho: 10, duracao: 5.2, atraso: 0 },
]

const NUVENS = [
  { topo: 0.1, largura: 200, duracao: 60, atraso: 10, opacidade: 0.9 },
  { topo: 0.42, largura: 260, duracao: 80, atraso: 50, opacidade: 0.7 },
  { topo: 0.66, largura: 220, duracao: 70, atraso: 30, opacidade: 0.8 },
]

export interface Camera {
  /** Deslocamento da câmera em px (a camada de perto anda mais). */
  x?: number
  y?: number
  /** Aproximação: 1 é parado, 1.2 é 20% mais perto. */
  zoom?: number
}

function Camada({ fator, camera, children }: { fator: number; camera: Camera; children: ReactNode }) {
  const { x = 0, y = 0, zoom = 1 } = camera
  const escala = 1 + (zoom - 1) * fator
  return (
    <AbsoluteFill style={{ transform: `translate(${-x * fator}px, ${-y * fator}px) scale(${escala})` }}>{children}</AbsoluteFill>
  )
}

export function Ceu({ camera = {}, brilho = 1 }: { camera?: Camera; brilho?: number }) {
  const { largura, altura, u } = useTela()
  const escala = Math.max(largura / 770, altura / 400) * 1.3
  return (
    <AbsoluteFill style={{ background: 'linear-gradient(180deg, #081524 0%, #0E2236 55%, #143049 100%)', opacity: brilho }}>
      <Camada fator={0.08} camera={camera}>
        <svg
          viewBox="0 0 770 400"
          width={770 * escala}
          height={400 * escala}
          style={{ position: 'absolute', left: (largura - 770 * escala) / 2, top: (altura - 400 * escala) / 2, opacity: 0.85 }}
        >
          {ESTRELAS.map(([x, y, r], i) => (
            <circle key={i} cx={x} cy={y} r={r * 0.8} fill="#FFFFFF" fillOpacity={i % 3 === 0 ? 0.55 : i % 3 === 1 ? 0.8 : 1} />
          ))}
          {ESTRELAS.map(([x, y, r], i) => (
            <circle key={`b${i}`} cx={(x + 385) % 770} cy={(y + 180) % 400} r={r * 0.6} fill="#FFFFFF" fillOpacity={0.5} />
          ))}
        </svg>
      </Camada>
      <Camada fator={0.2} camera={camera}>
        <svg viewBox="0 0 770 640" preserveAspectRatio="none" width={largura * 1.4} height={altura} style={{ position: 'absolute', left: -largura * 0.2, top: 0 }}>
          <polyline points="0,40 90,10 170,55 260,18 350,60 430,22 520,58 610,14 700,50 770,24" fill="none" stroke="#5F7D96" strokeWidth="1.2" opacity="0.7" />
          <polyline points="90,10 130,0 170,55 215,0 260,18 300,0 350,60 390,0 430,22" fill="none" stroke="#5F7D96" strokeWidth="1" opacity="0.5" />
          <polyline points="520,58 560,0 610,14 655,0 700,50 735,0 770,24" fill="none" stroke="#5F7D96" strokeWidth="1" opacity="0.5" />
        </svg>
        {CRISTAIS.map((cristal) => (
          <Cristal key={cristal.esquerda} {...cristal} topo={cristal.topo * altura} tamanho={cristal.tamanho * 1.8 * u} />
        ))}
      </Camada>
      <Camada fator={0.35} camera={camera}>
        <div style={{ position: 'absolute', left: -largura * 0.2, width: largura * 1.4, top: 0, height: altura }}>
          {NUVENS.map((nuvem) => (
            <Nuvem key={nuvem.topo} {...nuvem} topo={nuvem.topo * altura} largura={nuvem.largura * 1.8 * u} />
          ))}
        </div>
      </Camada>
      <Camada fator={0.5} camera={camera}>
        <svg viewBox="0 0 770 640" preserveAspectRatio="none" width={largura * 1.6} height={altura * 1.1} style={{ position: 'absolute', left: -largura * 0.3, top: 0 }}>
          <polygon points="0,560 60,500 120,540 190,470 260,530 330,490 400,545 470,480 540,520 610,470 680,515 770,480 770,640 0,640" fill="#11283B" />
          <polygon points="60,500 120,540 0,560" fill="#0E2335" />
          <polygon points="190,470 260,530 120,540" fill="#152E43" />
          <polygon points="330,490 400,545 260,530" fill="#0E2335" />
          <polygon points="470,480 540,520 400,545" fill="#152E43" />
          <polygon points="610,470 680,515 540,520" fill="#0E2335" />
          <polygon points="0,600 90,570 170,610 260,575 350,615 440,580 530,612 620,578 700,605 770,585 770,640 0,640" fill="#12293C" />
          <ellipse cx="90" cy="610" rx="140" ry="36" fill="#1B3449" opacity="0.85" />
          <ellipse cx="700" cy="620" rx="160" ry="40" fill="#1B3449" opacity="0.85" />
        </svg>
      </Camada>
    </AbsoluteFill>
  )
}

/** Banco de nuvens na frente da janela: a interface sobe por trás dele. */
export function NuvensDaFrente({ camera = {}, subida = 0 }: { camera?: Camera; subida?: number }) {
  const { largura, altura, u } = useTela()
  const alturaBanco = altura * 0.3
  return (
    <Camada fator={1.1} camera={camera}>
      <svg
        viewBox="0 0 770 200"
        preserveAspectRatio="none"
        width={largura * 1.6}
        height={alturaBanco}
        style={{ position: 'absolute', left: -largura * 0.3, top: altura - alturaBanco + (1 - subida) * alturaBanco * 0.9 + 10 * u }}
      >
        <polygon points="0,70 70,40 140,62 220,22 300,58 380,30 450,64 530,26 610,56 690,34 770,70 770,200 0,200" fill="#1A2F41" />
        <polygon points="70,40 140,62 0,70" fill="#22394D" />
        <polygon points="220,22 300,58 140,62" fill="#203649" />
        <polygon points="380,30 450,64 300,58" fill="#22394D" />
        <polygon points="530,26 610,56 450,64" fill="#203649" />
        <polygon points="690,34 770,70 610,56" fill="#22394D" />
        <polygon points="0,110 90,88 180,118 270,92 360,122 450,96 540,120 630,94 770,110 770,200 0,200" fill="#152B3D" />
        <polygon points="0,150 110,132 230,156 350,136 470,158 590,138 770,150 770,200 0,200" fill="#11273A" />
      </svg>
    </Camada>
  )
}
