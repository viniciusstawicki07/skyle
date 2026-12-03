// SPDX-License-Identifier: AGPL-3.0-or-later
// 6. Bug (32–37 s): no mapa real, o farol vermelho da ilha acende com pulso e a tela treme de
// leve; o Codex manda um rastro azul, corrige, e o farol apaga.
import { AbsoluteFill, useCurrentFrame } from 'remotion'
import { entre, mola, RAMPA, surgir, sumir, useBatida, useTela, useTextos } from '../anim.ts'
import type { EventoSom } from '../som.ts'
import { AppReal } from '../app/AppReal.tsx'
import { coreografar, elementos } from '../app/coreografia.ts'
import { Ceu } from '../partes/Ceu.tsx'
import { Avatar, CORES, Explosao, Mascara, Particulas, Rastro } from '../partes/Efeitos.tsx'
import { Janela, pontoNaTela, type Pose } from '../partes/Janela.tsx'

const ACENDE = 1.2
const RASTRO = 4.2
const VOO = 0.9
const APAGA = 5.6
const SAI = 9

export const SONS_BUG: EventoSom[] = [
  { batida: 0, som: 'whoosh', volume: 0.7 },
  { batida: ACENDE, som: 'alerta', volume: 0.9, importante: true },
  { batida: ACENDE + 1, som: 'alerta', volume: 0.6 },
  { batida: RASTRO, som: 'whoosh-curto', volume: 0.8 },
  { batida: RASTRO + VOO, som: 'pop', volume: 0.8 },
  { batida: APAGA, som: 'brilho', volume: 0.9, importante: true },
  { batida: SAI, som: 'whoosh', volume: 0.8 },
]

/** Farol da ilha Horizonte Studio no mapa, em px do app (medido no modo demonstração). */
const FAROL = { x: 362, y: 487 }
const FOCO = { x: 417, y: 540 }

export function Bug() {
  const b = useBatida()
  const quadro = useCurrentFrame()
  const t = useTextos()
  const { largura, altura, u, vertical } = useTela()
  const entra = mola(b, 0, 90, 16)
  const sai = surgir(b, SAI, 1, RAMPA)
  // Tremor curto quando o farol acende.
  const tremor = Math.max(0, 1 - Math.abs(b - ACENDE - 0.2) / 0.6) * 9 * u
  const tx = Math.sin(quadro * 2.1) * tremor
  const ty = Math.cos(quadro * 2.7) * tremor
  const zoomBase = entre(b, [0, 1.2], [2.3, 2.9], RAMPA) + b * 0.025
  // Na vertical, a aproximação acontece dentro da janela alta, sem mostrar a borda dela.
  const pose: Pose = {
    ...(vertical ? { zoomInterno: 0.9 + (zoomBase - 1) * 0.55, focoInterno: FOCO } : { zoom: zoomBase, foco: FOCO }),
    x: tx - sai * 2000 * u,
    y: ty + (1 - entra) * 900 * u,
    rx: (1 - entra) * 30,
    borrao: (1 - entra) * 12 + sai * 12,
  }
  const farol = pontoNaTela(FAROL, pose, { largura, altura, u, vertical })
  const aceso = b >= ACENDE && b < APAGA
  const pulso = aceso ? 0.6 + 0.4 * Math.abs(Math.sin((b - ACENDE) * Math.PI)) : 0
  const luz = surgir(b, ACENDE, 0.3) * sumir(b, APAGA, 0.5)
  const quadroApp = (raiz: HTMLElement) => {
    const ilha = raiz.querySelector<HTMLElement>('.mapa__ilha')
    if (!ilha) return
    for (const el of elementos(ilha, '[data-parte="farol"], .ilh-farol')) el.style.opacity = aceso ? '1' : '0'
    coreografar(raiz, b, [{ seletor: '.etiqueta--bug', inicio: ACENDE + 0.3, efeito: 'pop' }])
    for (const el of elementos(raiz, '.etiqueta--bug')) if (b >= APAGA) el.style.opacity = String(1 - surgir(b, APAGA, 0.5))
  }
  const origem = vertical ? { x: largura * 0.15, y: altura * 0.82 } : { x: 120 * u, y: altura - 150 * u }
  return (
    <AbsoluteFill>
      <Ceu camera={{ x: (pose.x ?? 0) * 0.2, y: (pose.y ?? 0) * 0.2 }} />
      <Janela pose={pose}>
        <AppReal rota="/" pronto=".mapa .mapa__ilha" aoQuadro={quadroApp} />
      </Janela>
      {/* Clarão vermelho do farol, por cima da interface. */}
      <div style={{
        position: 'absolute', left: farol.x - 420 * u, top: farol.y - 420 * u, width: 840 * u, height: 840 * u, borderRadius: '50%',
        background: 'radial-gradient(circle, rgba(242, 103, 108, 0.55) 0%, rgba(242, 103, 108, 0.16) 30%, transparent 65%)',
        opacity: luz * pulso, mixBlendMode: 'screen',
      }} />
      <AbsoluteFill style={{ boxShadow: `inset 0 0 ${220 * u}px rgba(229, 72, 77, ${0.45 * luz * pulso})`, pointerEvents: 'none' }} />
      <div style={{ position: 'absolute', left: origem.x - 40 * u, top: origem.y - 40 * u, opacity: surgir(b, RASTRO - 0.6, 0.4) * sumir(b, APAGA + 1, 0.6) }}>
        <Avatar agente="codex" tamanho={80} brilho={1} />
      </div>
      <Rastro de={origem} ate={farol} inicio={RASTRO} duracao={VOO} cor={CORES.codex} curva={0.3} espessura={6} />
      <Explosao x={farol.x} y={farol.y} inicio={RASTRO + VOO} cor={CORES.codex} tamanho={0.6} pedacos={12} />
      <Explosao x={farol.x} y={farol.y} inicio={APAGA} cor={CORES.ok} tamanho={0.8} />
      <AbsoluteFill style={{
        justifyContent: vertical ? 'flex-start' : 'flex-end', alignItems: vertical ? 'center' : 'flex-end',
        padding: vertical ? `${170 * u}px ${60 * u}px` : `0 ${110 * u}px ${110 * u}px`, opacity: 1 - sai,
      }}>
        <div style={{ position: 'relative' }}>
          <Mascara texto={t.bug} entra={0.5} sai={APAGA - 0.4} tamanho={vertical ? 92 : 96} alinhar={vertical ? 'center' : 'left'}
            destaque={{ palavras: [t.bug.split(' ').slice(-1)[0].replace('.', '')], cor: CORES.bug }} />
          <div style={{ position: 'absolute', inset: 0, display: 'flex', alignItems: 'flex-end', justifyContent: vertical ? 'center' : 'flex-end' }}>
            <Mascara texto={t.corrigido} entra={APAGA + 0.1} tamanho={vertical ? 120 : 130} cor={CORES.ok} />
          </div>
        </div>
      </AbsoluteFill>
      <Particulas camera={{ x: (pose.x ?? 0) * 0.5 }} />
    </AbsoluteFill>
  )
}
