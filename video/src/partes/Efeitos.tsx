// SPDX-License-Identifier: AGPL-3.0-or-later
// Peças de motion design: terminal genérico, rastro de luz dos agentes, explosão, partículas
// na frente da câmera, cursor e tipografia cinética com máscara. Sem marcas de terceiros.
import type { CSSProperties, ReactNode } from 'react'
import { AbsoluteFill, useCurrentFrame } from 'remotion'
import { EASE, mola, onda, surgir, sumir, useBatida, useTela } from '../anim.ts'
import { FPS } from '../trilha.ts'

export const CORES = {
  claude: '#EE8152',
  codex: '#6097F2',
  outro: '#2BB7A8',
  turquesa: '#2BB7A8',
  bug: '#F2676C',
  ok: '#3FBF74',
}

export const AVATAR: Record<string, { cor: string; fundo: string; texto: string; inicial: string }> = {
  claude: { cor: CORES.claude, fundo: '#3D2418', texto: '#F7A27A', inicial: 'C' },
  codex: { cor: CORES.codex, fundo: '#1A2D52', texto: '#93B9FF', inicial: 'X' },
  outro: { cor: CORES.outro, fundo: '#123935', texto: '#6FDCCE', inicial: '+' },
}

// ---------- Terminal ----------

export interface LinhaTerminal {
  texto: string
  /** Batida em que começa a digitar. */
  inicio: number
  /** Caracteres por batida. */
  ritmo?: number
  cor?: string
  /** Resposta (aparece inteira, sem digitar). */
  saida?: boolean
}

/** Quantos caracteres da linha já foram digitados na batida `b`. */
export function digitados(linha: LinhaTerminal, b: number): number {
  if (b < linha.inicio) return 0
  if (linha.saida) return linha.texto.length
  return Math.min(linha.texto.length, Math.floor((b - linha.inicio) * (linha.ritmo ?? 7)))
}

export function Terminal({ linhas, largura, altura, titulo = 'terminal', estilo, tamanho = 30 }: {
  linhas: LinhaTerminal[]
  largura: number
  altura?: number
  titulo?: string
  estilo?: CSSProperties
  tamanho?: number
}) {
  const b = useBatida()
  const { u } = useTela()
  const visiveis = linhas.filter((linha) => b >= linha.inicio)
  const ultima = visiveis[visiveis.length - 1]
  const piscando = Math.floor(b * 2) % 2 === 0
  return (
    <div
      style={{
        width: largura,
        height: altura,
        borderRadius: 16 * u,
        background: 'rgba(7, 16, 24, 0.94)',
        border: `${1.5 * u}px solid #243A4A`,
        boxShadow: `0 ${30 * u}px ${80 * u}px rgba(0, 0, 0, 0.5)`,
        overflow: 'hidden',
        fontFamily: "'JetBrains Mono', monospace",
        ...estilo,
      }}
    >
      <div style={{ height: 36 * u, display: 'flex', alignItems: 'center', gap: 8 * u, padding: `0 ${16 * u}px`, borderBottom: `${1 * u}px solid #1E3241` }}>
        {[0, 1, 2].map((i) => <span key={i} style={{ width: 11 * u, height: 11 * u, borderRadius: 999, background: '#2A4253' }} />)}
        <span style={{ marginLeft: 10 * u, fontSize: 14 * u, color: '#5E7182' }}>{titulo}</span>
      </div>
      <div style={{ padding: 24 * u, display: 'flex', flexDirection: 'column', gap: 10 * u, fontSize: tamanho * u, lineHeight: 1.35 }}>
        {visiveis.map((linha, i) => {
          const n = digitados(linha, b)
          const cursor = linha === ultima && piscando
          return (
            <div key={i} style={{ color: linha.cor ?? '#E6EEF2', whiteSpace: 'pre' }}>
              {!linha.saida && <span style={{ color: '#2BB7A8' }}>❯ </span>}
              {linha.texto.slice(0, n)}
              {cursor && <span style={{ display: 'inline-block', width: '0.6em', height: '1.1em', verticalAlign: '-0.15em', background: '#E6EEF2', marginLeft: 2 * u }} />}
            </div>
          )
        })}
      </div>
    </div>
  )
}

// ---------- Rastro de luz ----------

interface Ponto { x: number; y: number }

function bezier(a: Ponto, c: Ponto, d: Ponto, t: number): Ponto {
  const s = 1 - t
  return { x: s * s * a.x + 2 * s * t * c.x + t * t * d.x, y: s * s * a.y + 2 * s * t * c.y + t * t * d.y }
}

/**
 * Rastro de luz de `de` até `ate` (px da tela), entre as batidas `inicio` e `inicio +
 * duracao`. A cabeça brilha, a cauda some, e faíscas ficam para trás.
 */
export function Rastro({ de, ate, inicio, duracao = 1, cor, curva = 0.35, espessura = 6 }: {
  de: Ponto
  ate: Ponto
  inicio: number
  duracao?: number
  cor: string
  curva?: number
  espessura?: number
}) {
  const b = useBatida()
  const { largura, altura, u } = useTela()
  const p = surgir(b, inicio, duracao, EASE)
  const apaga = sumir(b, inicio + duracao, 0.6)
  if (b < inicio || apaga <= 0) return null
  const meio = { x: (de.x + ate.x) / 2, y: (de.y + ate.y) / 2 }
  const normal = { x: -(ate.y - de.y), y: ate.x - de.x }
  const controle = { x: meio.x + normal.x * curva, y: meio.y + normal.y * curva }
  const caminho = `M ${de.x} ${de.y} Q ${controle.x} ${controle.y} ${ate.x} ${ate.y}`
  const cauda = 0.45
  const cabeca = bezier(de, controle, ate, p)
  const faiscas = Array.from({ length: 12 }, (_, i) => {
    const t = Math.max(0, p - (i + 1) * 0.035)
    const pt = bezier(de, controle, ate, t)
    const deriva = (i % 2 ? 1 : -1) * (i * 1.7) * u
    return { x: pt.x + deriva, y: pt.y + deriva * 0.6 + i * 1.2 * u, o: (1 - i / 12) * apaga, r: (3.5 - i * 0.2) * u }
  })
  return (
    <AbsoluteFill style={{ pointerEvents: 'none' }}>
      <svg width={largura} height={altura} style={{ position: 'absolute', inset: 0, overflow: 'visible' }}>
        <path d={caminho} pathLength={1} fill="none" stroke={cor} strokeWidth={espessura * 3.2 * u} strokeLinecap="round"
          strokeDasharray={`${cauda} 2`} strokeDashoffset={-(p - cauda)} opacity={0.28 * apaga} style={{ filter: `blur(${10 * u}px)` }} />
        <path d={caminho} pathLength={1} fill="none" stroke={cor} strokeWidth={espessura * u} strokeLinecap="round"
          strokeDasharray={`${cauda} 2`} strokeDashoffset={-(p - cauda)} opacity={0.95 * apaga} />
        <path d={caminho} pathLength={1} fill="none" stroke="#FFF6EE" strokeWidth={espessura * 0.35 * u} strokeLinecap="round"
          strokeDasharray={`${cauda * 0.5} 2`} strokeDashoffset={-(p - cauda * 0.5)} opacity={0.9 * apaga} />
        {faiscas.map((f, i) => <rect key={i} x={f.x - f.r} y={f.y - f.r} width={f.r * 2} height={f.r * 2} fill={cor} opacity={f.o} transform={`rotate(45 ${f.x} ${f.y})`} />)}
        <circle cx={cabeca.x} cy={cabeca.y} r={18 * u} fill={cor} opacity={0.35 * apaga} style={{ filter: `blur(${8 * u}px)` }} />
        <circle cx={cabeca.x} cy={cabeca.y} r={6 * u} fill="#FFFFFF" opacity={apaga * (p < 1 ? 1 : 0.6)} />
      </svg>
    </AbsoluteFill>
  )
}

// ---------- Explosão ----------

export function Explosao({ x, y, inicio, cor, tamanho = 1, pedacos = 18 }: { x: number; y: number; inicio: number; cor: string; tamanho?: number; pedacos?: number }) {
  const b = useBatida()
  const { u } = useTela()
  const t = b - inicio
  if (t < 0 || t > 3) return null
  const anel = surgir(b, inicio, 1.4)
  const clarao = Math.max(0, 1 - t / 0.9)
  return (
    <AbsoluteFill style={{ pointerEvents: 'none' }}>
      <div style={{ position: 'absolute', left: x, top: y, width: 0, height: 0 }}>
        <div style={{
          position: 'absolute', left: -260 * u * tamanho, top: -260 * u * tamanho, width: 520 * u * tamanho, height: 520 * u * tamanho,
          borderRadius: '50%', background: `radial-gradient(circle, #FFFFFF ${0}%, ${cor} 18%, transparent 62%)`,
          opacity: clarao * 0.9, transform: `scale(${0.4 + anel * 1.2})`,
        }} />
        <div style={{
          position: 'absolute', left: -200 * u * tamanho, top: -200 * u * tamanho, width: 400 * u * tamanho, height: 400 * u * tamanho,
          borderRadius: '50%', border: `${3 * u}px solid ${cor}`, opacity: (1 - anel) * 0.9, transform: `scale(${0.2 + anel * 1.6})`,
        }} />
        {Array.from({ length: pedacos }, (_, i) => {
          const angulo = (i / pedacos) * Math.PI * 2 + (i % 3) * 0.2
          const alcance = (260 + (i % 4) * 70) * u * tamanho
          const d = alcance * (1 - (1 - Math.min(1, t / 1.6)) ** 3)
          const lado = (6 + (i % 3) * 4) * u
          return (
            <div key={i} style={{
              position: 'absolute', left: Math.cos(angulo) * d - lado / 2, top: Math.sin(angulo) * d - lado / 2, width: lado, height: lado,
              background: i % 4 === 0 ? '#FFFFFF' : cor, transform: `rotate(${45 + t * 90}deg)`, opacity: Math.max(0, 1 - t / 1.8),
              boxShadow: `0 0 ${lado * 2}px ${cor}`,
            }} />
          )
        })}
      </div>
    </AbsoluteFill>
  )
}

// ---------- Partículas na frente ----------

export function Particulas({ camera = { x: 0, y: 0 }, quantidade = 26, opacidade = 1 }: { camera?: { x?: number; y?: number }; quantidade?: number; opacidade?: number }) {
  const quadro = useCurrentFrame()
  const { largura, altura, u } = useTela()
  return (
    <AbsoluteFill style={{ pointerEvents: 'none', opacity: opacidade }}>
      {Array.from({ length: quantidade }, (_, i) => {
        const semente = (i * 7919) % 1000 / 1000
        const profundidade = 0.6 + ((i * 37) % 10) / 10
        const subida = ((quadro / FPS) * 18 * profundidade * u + semente * altura) % (altura + 100 * u)
        const x = ((semente * 1.7 + i * 0.137) % 1) * largura - (camera.x ?? 0) * profundidade * 1.4 + onda(quadro, 5 + (i % 4), semente) * 20 * u
        const y = altura - subida - (camera.y ?? 0) * profundidade * 1.4
        const lado = (3 + profundidade * 5) * u
        return (
          <div key={i} style={{
            position: 'absolute', left: ((x % largura) + largura) % largura, top: y, width: lado, height: lado,
            background: i % 5 === 0 ? '#9FDCE6' : '#FFFFFF', opacity: 0.12 + 0.25 * (profundidade - 0.6),
            transform: 'rotate(45deg)', filter: `blur(${profundidade > 1.2 ? 2.5 * u : 0.5 * u}px)`,
          }} />
        )
      })}
    </AbsoluteFill>
  )
}

// ---------- Cursor ----------

export function Cursor({ x, y, clique = 0, visivel = 1 }: { x: number; y: number; clique?: number; visivel?: number }) {
  const { u } = useTela()
  const anel = clique > 0 && clique < 1
  return (
    <div style={{ position: 'absolute', left: x, top: y, opacity: visivel, pointerEvents: 'none', zIndex: 50 }}>
      {anel && (
        <div style={{
          position: 'absolute', left: -30 * u * (0.3 + clique), top: -30 * u * (0.3 + clique), width: 60 * u * (0.3 + clique), height: 60 * u * (0.3 + clique),
          borderRadius: '50%', border: `${3 * u}px solid #5ED3C4`, opacity: 1 - clique,
        }} />
      )}
      <svg width={34 * u} height={34 * u} viewBox="0 0 24 24" style={{ transform: `scale(${clique > 0 && clique < 0.4 ? 0.85 : 1})`, transformOrigin: '0 0', filter: 'drop-shadow(0 3px 6px rgba(0,0,0,0.5))' }}>
        <path d="M3 2l7.5 19 2.6-7.6L21 10.8z" fill="#FFFFFF" stroke="#0B1720" strokeWidth="1.4" strokeLinejoin="round" />
      </svg>
    </div>
  )
}

// ---------- Tipografia cinética ----------

/** Palavras que entram por máscara, uma depois da outra, e saem para cima. */
export function Mascara({ texto, entra, sai = Infinity, tamanho = 96, intervalo = 0.18, cor = '#E6EEF2', peso = 800, alinhar = 'center', estilo, destaque }: {
  texto: string
  entra: number
  sai?: number
  tamanho?: number
  intervalo?: number
  cor?: string
  peso?: number
  alinhar?: 'center' | 'left'
  estilo?: CSSProperties
  /** Palavras pintadas na cor de destaque. */
  destaque?: { palavras: string[]; cor: string }
}) {
  const b = useBatida()
  const { u } = useTela()
  const palavras = texto.split(' ')
  return (
    <div style={{
      display: 'flex', flexWrap: 'wrap', justifyContent: alinhar === 'center' ? 'center' : 'flex-start', columnGap: tamanho * 0.26 * u,
      fontFamily: 'var(--sk-font-display)', fontWeight: peso, fontSize: tamanho * u, lineHeight: 1.04, letterSpacing: '-0.035em', color: cor, ...estilo,
    }}>
      {palavras.map((palavra, i) => {
        const p = mola(b, entra + i * intervalo, 210, 20)
        const s = Number.isFinite(sai) ? surgir(b, sai + i * intervalo * 0.5, 0.5) : 0
        const pintada = destaque?.palavras.includes(palavra.replace(/[.,]/g, ''))
        return (
          <span key={i} style={{ display: 'inline-block', overflow: 'hidden', paddingBottom: '0.08em', marginBottom: '-0.08em' }}>
            <span style={{ display: 'inline-block', transform: `translateY(${(1 - p) * 110 - s * 110}%)`, color: pintada ? destaque?.cor : undefined }}>{palavra}</span>
          </span>
        )
      })}
    </div>
  )
}

export function Avatar({ agente, tamanho = 56, brilho = 0, estilo }: { agente: string; tamanho?: number; brilho?: number; estilo?: CSSProperties }) {
  const { u } = useTela()
  const cor = AVATAR[agente] ?? AVATAR.outro
  const lado = tamanho * u
  return (
    <div style={{
      width: lado, height: lado, borderRadius: lado * 0.29, background: cor.fundo, color: cor.texto, border: `${2 * u}px solid ${cor.cor}`,
      display: 'flex', alignItems: 'center', justifyContent: 'center', fontFamily: 'var(--sk-font-display)', fontWeight: 800, fontSize: lado * 0.5,
      boxShadow: brilho > 0 ? `0 0 ${lado * 0.7 * brilho}px ${cor.cor}aa` : 'none', flex: 'none', ...estilo,
    }}>
      {cor.inicial}
    </div>
  )
}

export function Centro({ children, estilo }: { children: ReactNode; estilo?: CSSProperties }) {
  return <AbsoluteFill style={{ alignItems: 'center', justifyContent: 'center', ...estilo }}>{children}</AbsoluteFill>
}
