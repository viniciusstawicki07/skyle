// SPDX-License-Identifier: AGPL-3.0-or-later
// 9. Fim (50–58 s): "Claude Code, Codex e outros agentes pelo MCP"; os avatares C, X e +
// viram luz e se juntam na logo do Skyle; "Open source · AGPL-3.0", o repositório
// (src/config.ts) e stawix.dev.
import { AbsoluteFill, useCurrentFrame } from 'remotion'
import { mola, onda, RAMPA, surgir, sumir, useBatida, useTela, useTextos } from '../anim.ts'
import type { EventoSom } from '../som.ts'
import { REPOSITORIO, SITE } from '../config.ts'
import { Ceu } from '../partes/Ceu.tsx'
import { Avatar, AVATAR, Explosao, Mascara, Particulas, Rastro } from '../partes/Efeitos.tsx'
import { NomeSkyle, Simbolo } from '../partes/Marca.tsx'

const AGENTES = ['claude', 'codex', 'outro'] as const
const ENTRAM = [1, 1.5, 2]
const JUNTAM = 4.8
const LOGO = 6

export const SONS_FIM: EventoSom[] = [
  ...ENTRAM.map((b) => ({ batida: b, som: 'pop' as const, volume: 0.7 })),
  { batida: JUNTAM - 1.6, som: 'riser', volume: 0.8 },
  { batida: JUNTAM, som: 'whoosh', volume: 0.8 },
  { batida: LOGO, som: 'explosao', volume: 1, importante: true },
  { batida: LOGO + 1.2, som: 'toque', volume: 0.5 },
  { batida: 14.6, som: 'impacto', volume: 0.6, importante: true },
]

export function Fim() {
  const b = useBatida()
  const quadro = useCurrentFrame()
  const t = useTextos()
  const { largura, altura, u, vertical } = useTela()
  const centro = { x: largura / 2, y: altura * (vertical ? 0.42 : 0.4) }
  const posicoes = vertical
    ? [{ x: 0.2, y: 0.62 }, { x: 0.8, y: 0.62 }, { x: 0.5, y: 0.75 }]
    : [{ x: 0.25, y: 0.62 }, { x: 0.75, y: 0.62 }, { x: 0.5, y: 0.78 }]
  const junta = surgir(b, JUNTAM, LOGO - JUNTAM, RAMPA)
  const logo = mola(b, LOGO, 130, 12)
  const texto = sumir(b, JUNTAM - 0.4, 0.6)
  const final = surgir(b, 14.6, 0.3)
  return (
    <AbsoluteFill>
      <Ceu camera={{ zoom: 1 + b * 0.006 }} />
      <AbsoluteFill style={{ alignItems: 'center', justifyContent: 'flex-start', paddingTop: (vertical ? 260 : 150) * u, opacity: texto }}>
        <Mascara texto={t.agentes} entra={0.1} tamanho={vertical ? 84 : 86} intervalo={0.08} estilo={{ maxWidth: (vertical ? 960 : 1500) * u }}
          destaque={{ palavras: ['MCP'], cor: '#5ED3C4' }} />
      </AbsoluteFill>
      {AGENTES.map((agente, i) => {
        const p = posicoes[i]
        const de = { x: p.x * largura, y: p.y * altura }
        const entra = mola(b, ENTRAM[i], 200, 13)
        const x = de.x + (centro.x - de.x) * junta
        const y = de.y + (centro.y - de.y) * junta + onda(quadro, 3.5, i * 0.3) * 10 * u * (1 - junta)
        return (
          <div key={agente} style={{ position: 'absolute', left: x - 60 * u, top: y - 60 * u, opacity: Math.min(1, entra * 2) * (1 - surgir(b, LOGO - 0.15, 0.2)),
            transform: `scale(${entra * (1 - junta * 0.6)})` }}>
            <div style={{ position: 'absolute', inset: -70 * u, borderRadius: '50%', background: `radial-gradient(circle, ${AVATAR[agente].cor}66 0%, transparent 65%)` }} />
            <Avatar agente={agente} tamanho={120} brilho={1} />
          </div>
        )
      })}
      {AGENTES.map((agente, i) => (
        <Rastro key={agente} de={{ x: posicoes[i].x * largura, y: posicoes[i].y * altura }} ate={centro} inicio={JUNTAM} duracao={LOGO - JUNTAM}
          cor={AVATAR[agente].cor} curva={[0.3, -0.3, 0][i]} espessura={5} />
      ))}
      <Explosao x={centro.x} y={centro.y} inicio={LOGO} cor="#5ED3C4" tamanho={1.5} pedacos={22} />
      <AbsoluteFill style={{ alignItems: 'center', justifyContent: 'flex-start', paddingTop: centro.y - (vertical ? 190 : 120) * u }}>
        <div style={{ display: 'flex', flexDirection: vertical ? 'column' : 'row', alignItems: 'center', gap: 34 * u,
          transform: `scale(${logo * (1 + final * 0.04)}) translateY(${onda(quadro, 6, 0) * 5 * u}px)`, opacity: Math.min(1, logo * 2) }}>
          <Simbolo tamanho={(vertical ? 230 : 210) * u} />
          <NomeSkyle tamanho={(vertical ? 180 : 190) * u} />
        </div>
        <div style={{ height: (vertical ? 60 : 50) * u }} />
        <Mascara texto={t.licenca} entra={LOGO + 1.2} tamanho={vertical ? 60 : 56} peso={700} intervalo={0.1} />
        <div style={{ height: 22 * u }} />
        <Mascara texto={REPOSITORIO} entra={LOGO + 2.2} tamanho={vertical ? 42 : 40} peso={600} cor="#5ED3C4" intervalo={0} />
        <div style={{ height: 14 * u }} />
        <Mascara texto={SITE} entra={LOGO + 2.8} tamanho={vertical ? 38 : 34} peso={600} cor="#B7C6D0" intervalo={0} />
      </AbsoluteFill>
      <Particulas />
    </AbsoluteFill>
  )
}
