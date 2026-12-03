// SPDX-License-Identifier: AGPL-3.0-or-later
// 4. Agente trabalhando (16–25 s): tela dividida entre um terminal genérico e o Kanban real
// do projeto. A cada chamada do MCP, um rastro de luz laranja sai do terminal até o card,
// que atravessa as colunas, e a checklist do card vai sendo marcada.
import { AbsoluteFill } from 'remotion'
import { entre, mola, RAMPA, surgir, useBatida, useTela, useTextos } from '../anim.ts'
import type { EventoSom } from '../som.ts'
import { AppReal } from '../app/AppReal.tsx'
import { elementos } from '../app/coreografia.ts'
import { Ceu } from '../partes/Ceu.tsx'
import { CORES, Explosao, Mascara, Particulas, Rastro, Terminal, type LinhaTerminal } from '../partes/Efeitos.tsx'
import { Janela, pontoNaTela, type Pose } from '../partes/Janela.tsx'

/** Cada chamada: batida em que começa a digitar e o que ela faz no card. */
const CHAMADAS = [
  { comando: 'skyle_start(card=4)', inicio: 2.6, coluna: 1, passo: 0 },
  { comando: 'skyle_passo(card=4, n=1)', inicio: 5.6, coluna: 1, passo: 1 },
  { comando: 'skyle_passo(card=4, n=2)', inicio: 8.4, coluna: 1, passo: 2 },
  { comando: 'skyle_done(card=4)', inicio: 11.2, coluna: 2, passo: 2 },
]
const DIGITAR = 1.1
const VOO = 0.8
const chegada = (i: number) => CHAMADAS[i].inicio + DIGITAR + 0.15 + VOO
const SAI = 16.4

export const SONS_AGENTE: EventoSom[] = [
  { batida: 0, som: 'whoosh', volume: 0.6 },
  ...CHAMADAS.flatMap((chamada, i) => [
    { batida: chamada.inicio, som: 'digitacao' as const, volume: 0.55 },
    { batida: chamada.inicio + DIGITAR, som: 'clique' as const, volume: 0.7 },
    { batida: chamada.inicio + DIGITAR + 0.15, som: 'whoosh-curto' as const, volume: 0.7 },
    { batida: chegada(i), som: (i === 3 ? 'brilho' : 'pop') as 'brilho' | 'pop', volume: 0.85, importante: i === 3 },
  ]),
  { batida: SAI, som: 'whoosh', volume: 0.9, importante: true },
]

/** Posição do slot do card em cada coluna, em px do app (medida no Kanban do modo demonstração). */
const SLOTS = [
  { x: 294, y: 424 },
  { x: 697, y: 424 },
  { x: 1101, y: 424 },
]
const LARGURA_CARD = 362
/** Na vertical, o terminal fica em cima e o Kanban embaixo. */
const ALTURA_VERTICAL = 0.42

function passoDoCard(b: number): number {
  return entre(b, [chegada(0) - VOO, chegada(0), chegada(3) - VOO, chegada(3)], [0, 1, 1, 2], RAMPA)
}

function passosMarcados(b: number): number {
  return CHAMADAS.reduce((n, chamada, i) => (b >= chegada(i) ? Math.max(n, chamada.passo) : n), 0)
}

export function Agente() {
  const b = useBatida()
  const t = useTextos()
  const { largura, altura, u, vertical } = useTela()
  const entra = mola(b, 0, 90, 16)
  const sai = surgir(b, SAI, 1.6, RAMPA)
  const fracao = vertical ? 0.92 : 0.6
  const focoInterno = { x: 880, y: 620 }
  const zoomInterno = vertical ? 1 : 1.5
  const pose: Pose = vertical
    ? { y: 380 * u + (1 - entra) * 1400 * u, rx: 0, zoomInterno, focoInterno, ry: sai * -30, x: -sai * 1600 * u, borrao: (1 - entra) * 10 + sai * 12 }
    : { x: 330 * u + (1 - entra) * 1600 * u - sai * 2400 * u, y: 50 * u, ry: (1 - entra) * -30 + sai * -20, zoomInterno, focoInterno, borrao: (1 - entra) * 10 + sai * 12 }
  const passo = passoDoCard(b)
  const slot = SLOTS[Math.min(2, Math.floor(passo))]
  const proximo = SLOTS[Math.min(2, Math.floor(passo) + 1)]
  const f = passo % 1
  const cardX = slot.x + (proximo.x - slot.x) * f
  const cardY = slot.y - Math.sin(f * Math.PI) * 30
  // Os rastros miram o card na tela (a janela não gira durante as chamadas).
  const alvo = (i: number) => {
    const s = SLOTS[CHAMADAS[i].coluna]
    return pontoNaTela({ x: s.x + LARGURA_CARD / 2, y: s.y + 40 }, pose, { largura, altura, u, vertical }, fracao, ALTURA_VERTICAL)
  }
  const larguraTerminal = vertical ? 960 * u : 600 * u
  const terminalX = vertical ? (largura - larguraTerminal) / 2 : 60 * u - sai * 900 * u
  const terminalY = vertical ? 300 * u : 330 * u
  const linhas: LinhaTerminal[] = CHAMADAS.flatMap((chamada, i) => [
    { texto: chamada.comando, inicio: chamada.inicio, ritmo: chamada.comando.length / DIGITAR },
    { texto: i === 3 ? '✓ card #4 → Em testes' : '✓ ok', inicio: chegada(i), saida: true, cor: i === 3 ? '#79D9A0' : '#5E7182' },
  ])
  const origem = (i: number) => ({ x: terminalX + larguraTerminal * 0.85, y: terminalY + (70 + i * 2 * 46) * u })
  const marcados = passosMarcados(b)

  const quadro = (raiz: HTMLElement) => {
    const original = raiz.querySelector('article[aria-label^="#4 "]')?.closest<HTMLElement>('.kanban__item')
    let clone = raiz.querySelector<HTMLElement>('.video-card')
    if (original && !clone) {
      clone = original.cloneNode(true) as HTMLElement
      clone.classList.add('video-card')
      Object.assign(clone.style, { position: 'absolute', zIndex: '40', width: `${original.offsetWidth}px`, pointerEvents: 'none', transition: 'none' })
      raiz.appendChild(clone)
    }
    if (original) original.style.display = 'none'
    if (!clone) return
    clone.style.left = `${cardX}px`
    clone.style.top = `${cardY}px`
    const brilho = Math.max(...CHAMADAS.map((_, i) => Math.max(0, 1 - Math.abs(b - chegada(i)) / 0.6)))
    const cartao = clone.querySelector<HTMLElement>('.kanban-card')
    if (cartao) cartao.style.boxShadow = `0 0 ${40 * brilho}px rgba(238, 129, 82, ${0.8 * brilho}), 0 12px 30px rgba(0,0,0,0.45)`
    if (cartao) cartao.style.outline = brilho > 0.05 ? `2px solid rgba(238, 129, 82, ${brilho})` : ''
    const contador = clone.querySelector<HTMLElement>('.kanban-card__passos span')
    if (contador) {
      const base = contador.dataset.videoOriginal ?? contador.textContent ?? ''
      contador.dataset.videoOriginal = base
      const novo = base.replace(/^\d+/, String(marcados))
      if (contador.textContent !== novo) contador.textContent = novo
    }
    // Os cards parados abrem espaço quando o #4 passa pela coluna deles.
    const colunas = elementos(raiz, '.kanban__coluna')
    colunas.slice(0, 3).forEach((coluna, c) => {
      const ocupa = Math.max(0, 1 - Math.abs(passo - c))
      const altura = (clone?.offsetHeight ?? 120) + 12
      for (const item of elementos(coluna, '.kanban__item')) item.style.translate = `0 ${ocupa * altura}px`
    })
  }

  return (
    <AbsoluteFill>
      <Ceu camera={{ x: (pose.x ?? 0) * 0.2 }} />
      <Janela pose={pose} largura={fracao} alturaVertical={ALTURA_VERTICAL}>
        <AppReal rota="/projetos/horizonte-studio/kanban" pronto=".kanban__coluna .kanban-card" aoQuadro={quadro} />
      </Janela>
      <div style={{ position: 'absolute', left: terminalX, top: terminalY, opacity: Math.min(1, entra * 1.5), transform: `translateY(${(1 - entra) * 80 * u}px)` }}>
        <Terminal linhas={linhas} largura={larguraTerminal} altura={(vertical ? 560 : 520) * u} tamanho={vertical ? 30 : 26} titulo="agente" />
      </div>
      {CHAMADAS.map((chamada, i) => (
        <Rastro key={i} de={origem(i)} ate={alvo(i)} inicio={chamada.inicio + DIGITAR + 0.15} duracao={VOO} cor={CORES.claude} curva={-0.25} espessura={5} />
      ))}
      {CHAMADAS.map((_, i) => (
        <Explosao key={i} x={alvo(i).x} y={alvo(i).y} inicio={chegada(i)} cor={CORES.claude} tamanho={i === 3 ? 0.7 : 0.35} pedacos={i === 3 ? 16 : 10} />
      ))}
      <AbsoluteFill style={{ alignItems: vertical ? 'center' : 'flex-start', padding: vertical ? `${120 * u}px ${60 * u}px` : `${90 * u}px ${80 * u}px`, opacity: 1 - sai }}>
        <div style={{ display: 'flex', flexDirection: 'column', gap: 4 * u, alignItems: vertical ? 'center' : 'flex-start' }}>
          <Mascara texto={t.agente[0]} entra={0.6} tamanho={vertical ? 78 : 62} alinhar={vertical ? 'center' : 'left'} cor="#B7C6D0" peso={700} />
          <Mascara texto={t.agente[1]} entra={1.0} tamanho={vertical ? 78 : 62} alinhar={vertical ? 'center' : 'left'} destaque={{ palavras: t.agente[1].replace('.', '').split(' ').slice(-1), cor: CORES.claude }} />
        </div>
      </AbsoluteFill>
      <Particulas camera={{ x: (pose.x ?? 0) * 0.4 }} />
    </AbsoluteFill>
  )
}
