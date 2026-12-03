// SPDX-License-Identifier: AGPL-3.0-or-later
// 1. Gancho (0–4 s): tela escura, o terminal digita "skyle_done(#42)", um rastro laranja
// corta a tela e explode na logo do Skyle.
import { AbsoluteFill } from 'remotion'
import { mola, RAMPA, surgir, sumir, useBatida, useTela, useTextos } from '../anim.ts'
import type { EventoSom } from '../som.ts'
import { Ceu } from '../partes/Ceu.tsx'
import { CORES, Explosao, Rastro, Terminal } from '../partes/Efeitos.tsx'
import { NomeSkyle, Simbolo } from '../partes/Marca.tsx'

const DIGITA = 0.4
const ENTER = 2.6
const RASTRO = 2.9
const EXPLODE = 4.2

export const SONS_GANCHO: EventoSom[] = [
  { batida: DIGITA, som: 'digitacao', volume: 0.8 },
  { batida: ENTER, som: 'clique', volume: 0.9 },
  { batida: RASTRO - 0.3, som: 'riser', volume: 0.45 },
  { batida: RASTRO, som: 'whoosh', volume: 0.9, importante: true },
  { batida: EXPLODE, som: 'explosao', volume: 1, importante: true },
  { batida: 7.3, som: 'whoosh-curto', volume: 0.7 },
]

export function Gancho() {
  const b = useBatida()
  const t = useTextos()
  const { largura, altura, u, vertical } = useTela()
  const comando = t.comandoGancho
  const centro = { x: largura / 2, y: altura / 2 - 40 * u }
  // O terminal some quando o rastro sai dele.
  const terminal = sumir(b, RASTRO + 0.2, 0.6)
  const larguraTerminal = (vertical ? 900 : 760) * u
  const origem = { x: largura / 2 + larguraTerminal * 0.18, y: altura / 2 + 20 * u }
  const ceu = surgir(b, EXPLODE, 1.8)
  const logo = mola(b, EXPLODE + 0.05, 140, 12)
  const nome = mola(b, EXPLODE + 0.6, 160, 16)
  // Na última batida, a logo avança contra a câmera e abre caminho para a próxima cena.
  const avanca = surgir(b, 7.3, 0.7, RAMPA)
  return (
    <AbsoluteFill style={{ background: '#050D16' }}>
      <AbsoluteFill style={{ opacity: ceu }}><Ceu /></AbsoluteFill>
      <AbsoluteFill style={{ alignItems: 'center', justifyContent: 'center', opacity: terminal }}>
        <Terminal
          largura={larguraTerminal}
          tamanho={vertical ? 40 : 38}
          linhas={[{ texto: comando, inicio: DIGITA, ritmo: comando.length / 2 }]}
          estilo={{ transform: `scale(${1 + surgir(b, ENTER, 0.3) * 0.02 - surgir(b, RASTRO, 0.8) * 0.06})` }}
        />
      </AbsoluteFill>
      <Rastro
        de={origem}
        ate={centro}
        inicio={RASTRO}
        duracao={EXPLODE - RASTRO}
        cor={CORES.claude}
        curva={vertical ? -0.9 : -1.1}
        espessura={7}
      />
      <Explosao x={centro.x} y={centro.y} inicio={EXPLODE} cor={CORES.claude} tamanho={1.4} />
      <AbsoluteFill style={{ alignItems: 'center', justifyContent: 'center' }}>
        <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 10 * u, marginTop: -40 * u, transform: `scale(${1 + avanca * 2.4})`, opacity: 1 - avanca, filter: avanca > 0.05 ? `blur(${avanca * 18 * u}px)` : undefined }}>
          <div style={{ transform: `scale(${logo})`, opacity: Math.min(1, logo * 2) }}>
            <Simbolo tamanho={260 * u} />
          </div>
          <div style={{ transform: `translateY(${(1 - nome) * 40 * u}px)`, opacity: Math.min(1, nome * 1.5) }}>
            <NomeSkyle tamanho={150 * u} />
          </div>
        </div>
      </AbsoluteFill>
    </AbsoluteFill>
  )
}
