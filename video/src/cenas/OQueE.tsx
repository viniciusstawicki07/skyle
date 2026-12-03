// SPDX-License-Identifier: AGPL-3.0-or-later
// 2. O que é (4–10 s): "Seus agentes de IA trabalham. O Skyle mostra onde cada projeto
// parou." A janela do app sobe das nuvens e gira para a frente.
import { AbsoluteFill } from 'remotion'
import { entre, mola, useBatida, useTela, useTextos } from '../anim.ts'
import type { EventoSom } from '../som.ts'
import { AppReal } from '../app/AppReal.tsx'
import { Ceu, NuvensDaFrente } from '../partes/Ceu.tsx'
import { CORES, Mascara, Particulas } from '../partes/Efeitos.tsx'
import { Janela, type Pose } from '../partes/Janela.tsx'

const SOBE = 5
/** Na vertical, a janela alta mostra o mapa do Início. */
export const FOCO_VERTICAL = { x: 860, y: 640 }

export const SONS_O_QUE_E: EventoSom[] = [
  { batida: 0.3, som: 'toque', volume: 0.5 },
  { batida: 2.3, som: 'toque', volume: 0.5 },
  { batida: SOBE - 0.2, som: 'whoosh', volume: 0.9, importante: true },
  { batida: SOBE + 2.2, som: 'clique', volume: 0.4 },
]

/** Pose da janela ao fim da cena: a cena seguinte começa daqui. */
export const POSE_FINAL: Pose = { rx: 6, ry: -4, y: 0, zoom: 1 }

export function poseOQueE(b: number): Pose {
  const m = mola(b, SOBE, 60, 14)
  return {
    rx: 58 - (58 - (POSE_FINAL.rx ?? 0)) * m + entre(b, [SOBE + 3, 12], [0, 0]),
    ry: -28 - (-28 - (POSE_FINAL.ry ?? 0)) * m,
    rz: -6 * (1 - m),
    y: 1100 * (1 - Math.min(1, m * 1.15)),
    z: -500 * (1 - m),
    zoom: 1,
  }
}

export function OQueE() {
  const b = useBatida()
  const t = useTextos()
  const { u, vertical } = useTela()
  const pose = { ...poseOQueE(b), ...(vertical ? { focoInterno: FOCO_VERTICAL } : {}) }
  const sobeTexto = entre(b, [SOBE - 0.3, SOBE + 1.2], [0, 1])
  return (
    <AbsoluteFill>
      <Ceu camera={{ y: -200 + sobeTexto * 200 }} />
      <Janela pose={pose}>
        <AppReal rota="/" pronto=".mapa .mapa__ilha" />
      </Janela>
      <NuvensDaFrente subida={1} camera={{ y: (1 - sobeTexto) * -60 }} />
      <AbsoluteFill style={{ alignItems: 'center', justifyContent: 'center', padding: `0 ${80 * u}px`, transform: `translateY(${-sobeTexto * (vertical ? 760 : 420) * u}px) scale(${1 - sobeTexto * 0.42})` }}>
        <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 26 * u, maxWidth: (vertical ? 980 : 1600) * u }}>
          <Mascara texto={t.linha1} entra={0.3} sai={SOBE + 3.4} tamanho={vertical ? 104 : 118} />
          <Mascara texto={t.linha2} entra={2.3} sai={SOBE + 3.5} tamanho={vertical ? 58 : 60} peso={700} cor="#B7C6D0" intervalo={0.1}
            destaque={{ palavras: ['Skyle'], cor: CORES.turquesa }} />
        </div>
      </AbsoluteFill>
      <Particulas camera={{ y: -sobeTexto * 120 }} />
    </AbsoluteFill>
  )
}
