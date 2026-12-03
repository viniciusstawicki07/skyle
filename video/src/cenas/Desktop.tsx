// SPDX-License-Identifier: AGPL-3.0-or-later
// 8. Desktop (44–50 s): a janela do app vai para a bandeja, chega o aviso nativo, um cadeado
// com "100% local" e o backup girando. Barra, bandeja e aviso são genéricos (sem marca de
// sistema); o ícone da bandeja é o símbolo do Skyle.
import { AbsoluteFill } from 'remotion'
import { entre, mola, RAMPA, surgir, sumir, useBatida, useTela, useTextos } from '../anim.ts'
import type { EventoSom } from '../som.ts'
import { AppReal } from '../app/AppReal.tsx'
import { Ceu } from '../partes/Ceu.tsx'
import { CORES, Explosao, Mascara, Particulas } from '../partes/Efeitos.tsx'
import { Janela, type Pose } from '../partes/Janela.tsx'
import { Simbolo } from '../partes/Marca.tsx'

const VAI = [0.6, 2.2]
const AVISO = 2.8
const CADEADO = 5
const BACKUP = 7.2
const BACKUP_FIM = 10
const SAI = 11.2

export const SONS_DESKTOP: EventoSom[] = [
  { batida: VAI[0], som: 'whoosh', volume: 0.9, importante: true },
  { batida: VAI[1], som: 'pop', volume: 0.8 },
  { batida: AVISO, som: 'toque', volume: 0.9, importante: true },
  { batida: CADEADO, som: 'clique', volume: 0.9 },
  { batida: CADEADO + 0.1, som: 'impacto', volume: 0.35 },
  { batida: BACKUP, som: 'whoosh-curto', volume: 0.5 },
  { batida: BACKUP_FIM, som: 'brilho', volume: 0.8 },
  { batida: SAI, som: 'whoosh', volume: 0.7 },
]

function Cadeado({ tamanho, aberto }: { tamanho: number; aberto: number }) {
  return (
    <svg width={tamanho} height={tamanho} viewBox="0 0 64 64" style={{ display: 'block', overflow: 'visible' }}>
      <path d={`M20 30 V20 a12 12 0 0 1 24 0 V${30 - aberto * 8}`} fill="none" stroke="#5ED3C4" strokeWidth="6" strokeLinecap="round"
        transform={`translate(0 ${-aberto * 6})`} />
      <rect x="12" y="28" width="40" height="30" rx="8" fill="#123935" stroke="#5ED3C4" strokeWidth="3" />
      <circle cx="32" cy="41" r="4" fill="#5ED3C4" />
      <rect x="30" y="42" width="4" height="8" rx="2" fill="#5ED3C4" />
    </svg>
  )
}

function Giro({ tamanho, progresso, feito }: { tamanho: number; progresso: number; feito: number }) {
  const r = 22
  const c = 2 * Math.PI * r
  return (
    <svg width={tamanho} height={tamanho} viewBox="0 0 56 56" style={{ display: 'block' }}>
      <circle cx="28" cy="28" r={r} fill="none" stroke="#1E3241" strokeWidth="5" />
      <circle cx="28" cy="28" r={r} fill="none" stroke={feito > 0 ? CORES.ok : '#5ED3C4'} strokeWidth="5" strokeLinecap="round"
        strokeDasharray={`${c * (feito > 0 ? 1 : 0.28)} ${c}`} transform={`rotate(${progresso * 360 * 3 - 90} 28 28)`} />
      {feito > 0 && <path d="M18 29 l7 7 l13 -15" fill="none" stroke={CORES.ok} strokeWidth="5" strokeLinecap="round" strokeLinejoin="round"
        pathLength={1} strokeDasharray={1} strokeDashoffset={1 - feito} />}
    </svg>
  )
}

export function Desktop() {
  const b = useBatida()
  const t = useTextos()
  const { largura, altura, u, vertical } = useTela()
  const barra = 64 * u
  const bandeja = { x: largura - 200 * u, y: altura - barra / 2 }
  const vai = entre(b, VAI, [0, 1], RAMPA)
  // A janela encolhe e voa até o ícone da bandeja.
  const pose: Pose = {
    x: (bandeja.x - largura / 2) * vai,
    y: (bandeja.y - altura / 2) * vai - (1 - mola(b, -0.4, 90, 16)) * -600 * u,
    zoom: 1 - vai * 0.97,
    rx: vai * 20,
    borrao: Math.sin(vai * Math.PI) * 10,
    opacidade: 1 - surgir(b, VAI[1] - 0.25, 0.25),
  }
  const barraSobe = mola(b, 0.3, 120, 18)
  const pulo = mola(b, VAI[1], 300, 9)
  const aviso = mola(b, AVISO, 140, 16) * sumir(b, SAI - 0.6, 0.6)
  const cadeado = mola(b, CADEADO, 200, 12)
  const backup = surgir(b, BACKUP, 0.6)
  const feito = surgir(b, BACKUP_FIM, 0.6)
  const sai = surgir(b, SAI, 0.8, RAMPA)
  return (
    <AbsoluteFill>
      <Ceu camera={{ y: vai * 60 }} />
      {b < VAI[1] + 0.2 && (
        <Janela pose={pose} largura={0.66}>
          <AppReal rota="/" pronto=".mapa .mapa__ilha" />
        </Janela>
      )}
      {/* Barra de tarefas genérica com a bandeja. */}
      <div style={{
        position: 'absolute', left: 0, right: 0, bottom: 0, height: barra, transform: `translateY(${(1 - barraSobe) * barra * 1.5 + sai * barra * 1.5}px)`,
        background: 'rgba(8, 18, 27, 0.92)', borderTop: `${1.5 * u}px solid #1E3241`, display: 'flex', alignItems: 'center', justifyContent: 'flex-end',
        gap: 22 * u, padding: `0 ${40 * u}px`,
      }}>
        {[0, 1, 2].map((i) => <span key={i} style={{ width: 22 * u, height: 22 * u, borderRadius: 6 * u, background: '#22394D' }} />)}
        <div style={{ padding: 7 * u, borderRadius: 10 * u, background: '#123935', transform: `scale(${1 + Math.max(0, pulo - 1) * 0 + (b > VAI[1] ? 0.25 * Math.max(0, 1 - (b - VAI[1]) / 0.8) : 0)})`,
          boxShadow: `0 0 ${30 * u * (b > VAI[1] ? 1 : 0)}px rgba(43, 183, 168, 0.6)` }}>
          <Simbolo tamanho={36 * u} />
        </div>
        <span style={{ fontSize: 24 * u, fontWeight: 600, color: '#B7C6D0', fontVariantNumeric: 'tabular-nums' }}>15:00</span>
      </div>
      <Explosao x={bandeja.x + 70 * u} y={bandeja.y} inicio={VAI[1]} cor={CORES.turquesa} tamanho={0.35} pedacos={10} />
      {/* Aviso nativo genérico. */}
      <div style={{
        position: 'absolute', right: 30 * u, bottom: barra + 24 * u, width: (vertical ? 860 : 560) * u, padding: 22 * u, boxSizing: 'border-box',
        borderRadius: 16 * u, background: '#1C3140', border: `${1.5 * u}px solid #334E60`, boxShadow: '0 18px 40px rgba(0,0,0,0.5)',
        display: 'flex', gap: 18 * u, alignItems: 'center', opacity: Math.min(1, aviso * 1.5), transform: `translateX(${(1 - aviso) * 640 * u}px)`,
      }}>
        <Simbolo tamanho={64 * u} />
        <div style={{ display: 'flex', flexDirection: 'column', gap: 4 * u }}>
          <span style={{ fontSize: 20 * u, fontWeight: 600, color: '#94A7B4' }}>Skyle</span>
          <span style={{ fontFamily: 'var(--sk-font-display)', fontWeight: 700, fontSize: 30 * u, color: '#E6EEF2' }}>{t.aviso.titulo}</span>
          <span style={{ fontSize: 22 * u, color: '#B7C6D0' }}>{t.aviso.texto}</span>
        </div>
      </div>
      {/* Cadeado e "100% local". */}
      <AbsoluteFill style={{ alignItems: 'center', justifyContent: 'center', opacity: 1 - sai, paddingBottom: 80 * u }}>
        <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 20 * u }}>
          <div style={{ transform: `scale(${cadeado})`, opacity: Math.min(1, cadeado * 2), filter: `drop-shadow(0 0 ${30 * u}px rgba(94, 211, 196, 0.5))` }}>
            <Cadeado tamanho={150 * u} aberto={1 - surgir(b, CADEADO + 0.2, 0.4)} />
          </div>
          <Mascara texto={t.local} entra={CADEADO + 0.3} tamanho={vertical ? 170 : 190} intervalo={0.12} />
          <Mascara texto={t.localSub} entra={CADEADO + 1.1} tamanho={vertical ? 46 : 44} peso={600} cor="#B7C6D0" intervalo={0.06} />
          <div style={{ display: 'flex', alignItems: 'center', gap: 16 * u, marginTop: 20 * u, opacity: backup, transform: `translateY(${(1 - backup) * 20 * u}px)`,
            padding: `${12 * u}px ${24 * u}px`, borderRadius: 999, background: feito > 0 ? '#14372A' : '#12212C', border: `${1.5 * u}px solid ${feito > 0 ? '#2E6B4A' : '#243A4A'}` }}>
            <Giro tamanho={48 * u} progresso={entre(b, [BACKUP, BACKUP_FIM], [0, 1])} feito={feito} />
            <span style={{ fontWeight: 700, fontSize: 30 * u, color: feito > 0 ? '#79D9A0' : '#E6EEF2' }}>{t.backup}</span>
          </div>
        </div>
      </AbsoluteFill>
      <Particulas />
    </AbsoluteFill>
  )
}
