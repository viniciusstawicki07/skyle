// SPDX-License-Identifier: AGPL-3.0-or-later
// 3. Início (10–16 s): a câmera mergulha no mapa de ilhas da tela Início (a interface real,
// no modo demonstração); as ilhas acendem uma a uma, com os rótulos e "aguardando você".
import { AbsoluteFill } from 'remotion'
import { entre, RAMPA, surgir, useBatida, useTela, useTextos, velocidade } from '../anim.ts'
import type { EventoSom } from '../som.ts'
import { AppReal } from '../app/AppReal.tsx'
import { coreografar, elementos } from '../app/coreografia.ts'
import { Ceu } from '../partes/Ceu.tsx'
import { Mascara, Particulas } from '../partes/Efeitos.tsx'
import { Janela, type Pose } from '../partes/Janela.tsx'
import { FOCO_VERTICAL, POSE_FINAL } from './OQueE.tsx'

const MERGULHO = [0, 1.6]
const ACENDE = 2
const INTERVALO_ILHA = 0.75
const SAI = 10.6

export const SONS_INICIO: EventoSom[] = [
  { batida: 0, som: 'whoosh', volume: 1, importante: true },
  ...[0, 1, 2, 3].map((i) => ({ batida: ACENDE + i * INTERVALO_ILHA, som: 'pop' as const, volume: 0.75 })),
  { batida: ACENDE + 4 * INTERVALO_ILHA + 0.4, som: 'brilho', volume: 0.55 },
  { batida: SAI, som: 'whoosh', volume: 0.9, importante: true },
]

/** Ponto do mapa (em px do app) onde a câmera mergulha. */
const FOCO = { x: 860, y: 700 }

function zoomDe(b: number): number {
  return entre(b, MERGULHO, [1, 1.8], RAMPA) + entre(b, [MERGULHO[1], SAI], [0, 0.12])
}

export function poseInicio(b: number, vertical = false): Pose {
  const zoom = vertical ? 1 + (zoomDe(b) - 1) * 0.45 : zoomDe(b)
  const chicote = surgir(b, SAI, 1.4, RAMPA)
  return {
    rx: entre(b, MERGULHO, [POSE_FINAL.rx ?? 0, 0], RAMPA),
    ry: entre(b, MERGULHO, [POSE_FINAL.ry ?? 0, 0], RAMPA) - chicote * 25,
    zoom,
    foco: FOCO,
    x: -chicote * 2200,
    borrao: Math.min(14, velocidade(zoomDe, b) * 260 + chicote * (1 - chicote) * 40),
  }
}

export function Inicio() {
  const b = useBatida()
  const t = useTextos()
  const { u, vertical } = useTela()
  const pose = { ...poseInicio(b, vertical), ...(vertical ? { focoInterno: FOCO_VERTICAL } : {}) }
  const quadro = (raiz: HTMLElement) => {
    // Ilhas apagadas até a câmera chegar; depois acendem uma a uma, cada uma com o rótulo.
    coreografar(raiz, b, [
      { seletor: '.mapa__ilha', inicio: ACENDE, intervalo: INTERVALO_ILHA, efeito: 'acender' },
      { seletor: '.ilha-rotulo', inicio: ACENDE + 0.25, intervalo: INTERVALO_ILHA, efeito: 'subir', distancia: 18 },
      { seletor: '.etiqueta--aguardando, .etiqueta--bug', inicio: ACENDE + 4 * INTERVALO_ILHA, intervalo: 0.3, efeito: 'pop' },
    ])
    for (const el of elementos(raiz, '.mapa__legenda, .mapa__vazio')) el.style.opacity = String(1 - surgir(b, 0, 1))
  }
  return (
    <AbsoluteFill>
      <Ceu camera={{ zoom: 1 + (pose.zoom ?? 1) * 0.08, x: (pose.x ?? 0) * 0.3 }} />
      <Janela pose={pose}>
        <AppReal rota="/" pronto=".mapa .mapa__ilha" aoQuadro={quadro} />
      </Janela>
      <AbsoluteFill style={{
        justifyContent: 'flex-end', alignItems: vertical ? 'center' : 'flex-start',
        padding: vertical ? `0 ${60 * u}px ${260 * u}px` : `0 ${110 * u}px ${110 * u}px`,
        background: 'linear-gradient(0deg, rgba(5, 13, 22, 0.85) 0%, rgba(5, 13, 22, 0) 38%)',
        opacity: surgir(b, 5.5, 0.8) * (1 - surgir(b, SAI, 0.6)),
      }}>
        <Mascara texto={t.ilhas} entra={5.6} sai={SAI - 0.2} tamanho={vertical ? 96 : 104} alinhar={vertical ? 'center' : 'left'} />
      </AbsoluteFill>
      <Particulas camera={{ x: (pose.x ?? 0) * 0.5, y: 0 }} />
    </AbsoluteFill>
  )
}
