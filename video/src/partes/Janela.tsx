// SPDX-License-Identifier: AGPL-3.0-or-later
// A janela do app flutuando no céu, em perspectiva 3D. O conteúdo é a interface real
// (AppReal) em 1920x1080, reduzida para caber; a câmera gira, aproxima e mergulha num
// ponto da tela. O desfoque de movimento acompanha a velocidade da câmera.
import type { CSSProperties, ReactNode } from 'react'
import { AbsoluteFill } from 'remotion'
import { useTela } from '../anim.ts'

export interface Pose {
  rx?: number
  ry?: number
  rz?: number
  /** Deslocamento em px de tela. */
  x?: number
  y?: number
  z?: number
  /** Aproximação (1 = janela inteira na tela). */
  zoom?: number
  /** Ponto do app (em px de 1920x1080) que a aproximação mergulha. */
  foco?: { x: number; y: number }
  /** Desfoque de movimento em px. */
  borrao?: number
  opacidade?: number
  /** Aproximação só do conteúdo, dentro da moldura da janela, em torno de `focoInterno`. */
  zoomInterno?: number
  focoInterno?: { x: number; y: number }
}

interface Props {
  pose: Pose
  /** Largura da janela na tela, em fração da largura do vídeo. */
  largura?: number
  children: ReactNode
  /** Brilho de borda na cor de um agente, quando ele age. */
  realce?: string | null
  estilo?: CSSProperties
  /** Na vertical, a altura da janela em fração da altura do vídeo. */
  alturaVertical?: number
}

export const APP_L = 1920
export const APP_A = 1080

interface Tela { largura: number; altura: number; u: number; vertical: boolean }

/**
 * Geometria da janela. Na horizontal, o app inteiro cabe na largura. Na vertical, a janela
 * fica alta (recomposta, não cortada): o app aparece em tamanho legível, ajustado à altura,
 * e o foco interno escolhe a parte da tela que aparece.
 */
function geometria(tela: Tela, fracao: number, alturaVertical: number, pose: Pose) {
  const l = tela.largura * (tela.vertical ? 0.94 : fracao)
  const a = tela.vertical ? tela.altura * alturaVertical : (APP_A * l) / APP_L
  const base = tela.vertical ? a / APP_A : l / APP_L
  const zi = pose.zoomInterno ?? 1
  const foco = pose.focoInterno ?? { x: APP_L / 2, y: APP_A / 2 }
  const e = base * zi
  // Mantém o conteúdo cobrindo a moldura, sem mostrar borda vazia.
  const tx = APP_L * e <= l ? (l - APP_L * e) / 2 : Math.min(0, Math.max(l - APP_L * e, l / 2 - foco.x * e))
  const ty = APP_A * e <= a ? (a - APP_A * e) / 2 : Math.min(0, Math.max(a - APP_A * e, a / 2 - foco.y * e))
  const barra = 34 * tela.u
  /** Ponto do app em coordenadas da caixa da janela (com a barra). */
  const naCaixa = (p: { x: number; y: number }) => ({ x: tx + p.x * e, y: barra + ty + p.y * e })
  return { l, a, e, tx, ty, barra, naCaixa }
}

export function Janela({ pose, largura = 0.78, alturaVertical = 0.5, children, realce = null, estilo }: Props) {
  const tela = useTela()
  const { u } = tela
  const { rx = 0, ry = 0, rz = 0, x = 0, y = 0, z = 0, zoom = 1, foco, borrao = 0, opacidade = 1 } = pose
  const { l, a, e, tx, ty, barra, naCaixa } = geometria(tela, largura, alturaVertical, pose)
  // O mergulho: aproxima em torno do ponto de foco, que vai para o centro da tela.
  const f = foco ? naCaixa(foco) : { x: l / 2, y: (a + barra) / 2 }
  const puxa = Math.min(1, Math.max(0, (zoom - 1) / 0.8))
  const dx = (l / 2 - f.x) * puxa
  const dy = ((a + barra) / 2 - f.y) * puxa
  return (
    <AbsoluteFill style={{ perspective: 2400 * u, perspectiveOrigin: '50% 45%', alignItems: 'center', justifyContent: 'center', ...estilo }}>
      <div
        style={{
          width: l,
          height: a + barra,
          transformStyle: 'preserve-3d',
          transform: `translate3d(${x + dx}px, ${y + dy}px, ${z}px) rotateX(${rx}deg) rotateY(${ry}deg) rotateZ(${rz}deg) scale(${zoom})`,
          transformOrigin: `${f.x}px ${f.y}px`,
          opacity: opacidade,
          filter: borrao > 0.3 ? `blur(${borrao}px)` : undefined,
          borderRadius: 18 * u,
          overflow: 'hidden',
          background: '#0B1720',
          border: `${1.5 * u}px solid ${realce ?? '#2A4253'}`,
          boxShadow: [
            `0 ${40 * u}px ${120 * u}px rgba(0, 0, 0, 0.55)`,
            `0 0 ${80 * u}px rgba(43, 183, 168, 0.12)`,
            realce ? `0 0 ${60 * u}px ${realce}66` : '',
          ].filter(Boolean).join(', '),
        }}
      >
        {/* Barra da janela, sem marca de sistema. */}
        <div style={{ height: barra, display: 'flex', alignItems: 'center', gap: 8 * u, padding: `0 ${14 * u}px`, background: '#0E1C27', borderBottom: `${1 * u}px solid #1E3241` }}>
          {[0, 1, 2].map((i) => (
            <span key={i} style={{ width: 11 * u, height: 11 * u, borderRadius: 999, background: '#2A4253' }} />
          ))}
          <span style={{ flex: 1, textAlign: 'center', fontSize: 13 * u, color: '#94A7B4', fontWeight: 600, marginRight: 60 * u }}>Skyle</span>
        </div>
        <div style={{ width: l, height: a, overflow: 'hidden', position: 'relative', background: '#0B1720' }}>
          <div style={{ width: APP_L, height: APP_A, transform: `translate(${tx}px, ${ty}px) scale(${e})`, transformOrigin: '0 0' }}>{children}</div>
        </div>
      </div>
    </AbsoluteFill>
  )
}

/**
 * Onde um ponto do app (px de 1920x1080) aparece na tela, com a janela sem giro: serve para
 * mirar rastros e efeitos que ficam fora da janela.
 */
export function pontoNaTela(
  pontoApp: { x: number; y: number },
  pose: Pose,
  tela: Tela,
  fracaoJanela = 0.78,
  alturaVertical = 0.5,
): { x: number; y: number } {
  const { x = 0, y = 0, zoom = 1, foco } = pose
  const { l, a, barra, naCaixa } = geometria(tela, fracaoJanela, alturaVertical, pose)
  const f = foco ? naCaixa(foco) : { x: l / 2, y: (a + barra) / 2 }
  const puxa = Math.min(1, Math.max(0, (zoom - 1) / 0.8))
  const dx = (l / 2 - f.x) * puxa
  const dy = ((a + barra) / 2 - f.y) * puxa
  const p = naCaixa(pontoApp)
  const esquerda = (tela.largura - l) / 2
  const topo = (tela.altura - (a + barra)) / 2
  return {
    x: esquerda + x + dx + f.x + (p.x - f.x) * zoom,
    y: topo + y + dy + f.y + (p.y - f.y) * zoom,
  }
}
