// SPDX-License-Identifier: AGPL-3.0-or-later
// Elementos low poly do céu (docs/mockup/Main.dc.html e App.dc.html). As cores das nuvens e
// dos cristais vêm dos tokens (--sk-nuvem-*, --sk-cristal-*), que mudam no modo noite.

import type { CSSProperties } from 'react'

interface NuvemProps {
  largura: number
  topo: number
  duracao: number
  atraso: number
  opacidade: number
  frente?: boolean
}

/**
 * Nuvem que atravessa o céu da esquerda para a direita. O trilho tem a largura do céu e
 * desliza com transform (em % da própria largura), para o navegador mover a nuvem na placa
 * de vídeo, sem recalcular o layout a cada quadro (#141).
 */
export function Nuvem({ largura, topo, duracao, atraso, opacidade, frente = false }: NuvemProps) {
  const estilo = {
    top: topo,
    opacity: opacidade,
    '--derivar-duracao': `${duracao}s`,
    '--derivar-atraso': `${-atraso}s`,
  } as CSSProperties
  return (
    <div className={`nuvem-trilho${frente ? ' nuvem-trilho--frente' : ''}`} style={estilo} aria-hidden="true">
      <svg
        className={`nuvem${frente ? ' nuvem--frente' : ''}`}
        viewBox="0 0 140 50"
        width={largura}
        height={Math.round((largura * 50) / 140)}
        aria-hidden="true"
      >
        <polygon className="nuvem__face nuvem__face--1" points="0,48 14,30 34,26 46,10 72,6 92,18 112,16 130,32 140,48" fill="#FFFFFF" />
        <polygon className="nuvem__face nuvem__face--2" points="46,10 72,6 60,30" fill="#F1F7F9" />
        <polygon className="nuvem__face nuvem__face--3" points="92,18 112,16 104,36" fill="#EDF5F8" />
        {!frente && <polygon className="nuvem__face nuvem__face--4" points="14,30 34,26 26,48" fill="#F4F9FA" />}
      </svg>
    </div>
  )
}

interface CristalProps {
  esquerda: number
  topo: number
  tamanho: number
  duracao: number
  atraso: number
}

/** Cristal flutuante que oscila e gira de leve. */
export function Cristal({ esquerda, topo, tamanho, duracao, atraso }: CristalProps) {
  const estilo = {
    left: `${esquerda}%`,
    top: topo,
    '--cristal-duracao': `${duracao}s`,
    '--cristal-atraso': `${-atraso}s`,
  } as CSSProperties
  return (
    <svg
      className="cristal"
      viewBox="0 0 20 32"
      width={tamanho}
      height={Math.round(tamanho * 1.6)}
      aria-hidden="true"
      style={estilo}
    >
      <polygon className="cristal__face cristal__face--1" points="10,0 20,12 10,32" fill="#9FDCE6" />
      <polygon className="cristal__face cristal__face--2" points="10,0 0,12 10,32" fill="#C9EEF3" />
      <polygon className="cristal__face cristal__face--3" points="0,12 10,0 20,12 10,16" fill="#E4F7F9" />
    </svg>
  )
}

/** Facetas no rodapé da barra lateral. */
export function FacetasLateral() {
  return (
    <svg className="lateral__facetas" viewBox="0 0 250 260" width="250" height="260" aria-hidden="true">
      <polygon points="0,120 70,170 0,260" fill="#DDF3EF" />
      <polygon points="0,120 90,90 70,170" fill="#EAF7F5" />
      <polygon points="70,170 150,230 0,260" fill="#E6F4F8" />
      <polygon points="70,170 90,90 150,230" fill="#F1F9FA" />
      <polygon points="150,230 250,260 0,260" fill="#E1F0F5" />
      <polygon points="150,230 210,180 250,260" fill="#EEF7F9" />
      <polyline points="0,120 90,90 150,230 210,180 250,200" fill="none" stroke="#CBE7E2" strokeWidth="1" />
      <circle cx="90" cy="90" r="2" fill="#9ED9CF" />
      <circle cx="150" cy="230" r="2" fill="#9ED9CF" />
      <circle cx="210" cy="180" r="2" fill="#9ED9CF" />
    </svg>
  )
}

/** Facetas nos cantos da área principal. */
export function FacetasPrincipal() {
  return (
    <>
      <svg className="principal__facetas principal__facetas--topo" viewBox="0 0 520 300" width="520" height="300" aria-hidden="true">
        <polygon points="520,0 380,0 450,70" fill="#E4F2F5" />
        <polygon points="380,0 300,0 450,70" fill="#ECF6F8" />
        <polygon points="520,0 450,70 520,140" fill="#DDEFF3" />
        <polygon points="450,70 520,140 410,170" fill="#E9F5F7" />
        <polygon points="520,140 410,170 520,260" fill="#E2F1F2" />
        <polyline points="220,0 300,0 450,70 410,170 520,260" fill="none" stroke="#D3E8EC" strokeWidth="1" />
        <polyline points="300,0 360,48 450,70" fill="none" stroke="#D3E8EC" strokeWidth="1" />
        <circle cx="450" cy="70" r="2.5" fill="#A9DCE4" />
        <circle cx="410" cy="170" r="2.5" fill="#A9DCE4" />
        <circle cx="360" cy="48" r="2" fill="#A9DCE4" />
      </svg>
      <svg className="principal__facetas principal__facetas--base" viewBox="0 0 300 180" width="300" height="180" aria-hidden="true">
        <polygon points="0,60 80,120 0,180" fill="#E7F4F1" />
        <polygon points="80,120 170,180 0,180" fill="#EDF6F8" />
        <polygon points="80,120 150,100 170,180" fill="#F2F9F9" />
        <polyline points="0,60 80,120 150,100 230,180" fill="none" stroke="#D3E8EC" strokeWidth="1" />
      </svg>
    </>
  )
}
