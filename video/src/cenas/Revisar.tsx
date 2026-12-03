// SPDX-License-Identifier: AGPL-3.0-or-later
// 5. Revisar (25–32 s): a fila da tela Revisar real desliza, "Como testar" aparece passo a
// passo, o cursor clica em Concluir, o check estoura e a ilha cresce até virar cidade.
import { AbsoluteFill } from 'remotion'
import { Island } from '../../../frontend/src/componentes/Island.tsx'
import { entre, mola, RAMPA, surgir, useBatida, useTela, useTextos } from '../anim.ts'
import type { EventoSom } from '../som.ts'
import { AppReal } from '../app/AppReal.tsx'
import { coreografar, elementos } from '../app/coreografia.ts'
import { Ceu } from '../partes/Ceu.tsx'
import { CORES, Cursor, Explosao, Mascara, Particulas } from '../partes/Efeitos.tsx'
import { Janela, pontoNaTela, type Pose } from '../partes/Janela.tsx'

const PASSOS = 2.6
const MARCA = 4
const CURSOR = 4.9
const CLIQUE = 6.6
const CRESCE = [8.4, 10, 11.6]
const SAI = 13

export const SONS_REVISAR: EventoSom[] = [
  { batida: 0, som: 'whoosh', volume: 0.7 },
  { batida: 1.1, som: 'toque', volume: 0.5 },
  { batida: PASSOS, som: 'toque', volume: 0.6 },
  { batida: PASSOS + 0.6, som: 'toque', volume: 0.6 },
  { batida: MARCA, som: 'clique', volume: 0.6 },
  { batida: MARCA + 0.6, som: 'clique', volume: 0.6 },
  { batida: CLIQUE, som: 'clique', volume: 1 },
  { batida: CLIQUE + 0.05, som: 'sino', volume: 0.9, importante: true },
  { batida: CRESCE[0] - 0.4, som: 'whoosh-curto', volume: 0.6 },
  ...CRESCE.map((b, i) => ({ batida: b, som: (i === 2 ? 'brilho' : 'pop') as 'brilho' | 'pop', volume: 0.9 })),
  { batida: SAI, som: 'whoosh', volume: 0.8 },
]

/** Escolhe na fila o card que tem "Como testar" (o #5 do modo demonstração). */
function escolherCardComPassos(raiz: HTMLElement): boolean {
  if (raiz.querySelector('.revisar__passo')) return true
  const itens = elementos(raiz, '.revisar__item')
  const alvo = itens.find((item) => item.textContent?.includes('#5')) ?? itens[1]
  alvo?.click()
  return false
}

/** Botão Concluir na tela Revisar, em px do app (medido no modo demonstração). */
const BOTAO = { x: 720, y: 1018 }

export function Revisar() {
  const b = useBatida()
  const t = useTextos()
  const { largura, altura, u, vertical } = useTela()
  const entra = mola(b, 0, 80, 15)
  const abre = entre(b, [CRESCE[0] - 0.6, CRESCE[0] + 0.6], [0, 1], RAMPA)
  const sai = surgir(b, SAI, 1, RAMPA)
  const fracao = vertical ? 0.92 : 0.72
  const pose: Pose = vertical
    ? { y: -230 * u + (1 - entra) * 1300 * u - sai * 1600 * u, ry: (1 - entra) * 25, focoInterno: { x: 880, y: 640 }, borrao: (1 - entra) * 12 + sai * 10 }
    : { x: (1 - entra) * 2200 * u - abre * 250 * u - sai * 1400 * u, y: 50 * u, ry: (1 - entra) * 28 + abre * 8, z: -abre * 160, borrao: (1 - entra) * 12 + sai * 10, zoomInterno: 1.3, focoInterno: { x: 1000, y: 640 } }
  const botao = pontoNaTela(BOTAO, { ...pose, ry: 0, z: 0 }, { largura, altura, u, vertical }, fracao)
  const inicioCursor = { x: largura * 0.92, y: altura * 0.95 }
  const vai = entre(b, [CURSOR, CLIQUE - 0.25], [0, 1], RAMPA)
  const cursor = { x: inicioCursor.x + (botao.x - inicioCursor.x) * vai, y: inicioCursor.y + (botao.y - inicioCursor.y) * vai }
  const clique = b >= CLIQUE ? Math.min(1, (b - CLIQUE) / 0.8) : 0
  const estagio = b >= CRESCE[2] ? 3 : b >= CRESCE[1] ? 2 : 1
  const pulo = Math.max(...CRESCE.map((c) => mola(b, c, 300, 9) * Math.max(0, 1 - (b - c) / 1.2)))
  const ilha = mola(b, CRESCE[0], 120, 14)
  const quadro = (raiz: HTMLElement) => {
    coreografar(raiz, b, [
      { seletor: '.revisar__item', inicio: 0.9, intervalo: 0.3, efeito: 'deslizar', distancia: -60 },
      { seletor: '.revisar__passo', inicio: PASSOS, intervalo: 0.6, efeito: 'subir', distancia: 30 },
      { seletor: '.revisar__changelog', inicio: PASSOS + 1.4, efeito: 'subir' },
    ])
    // Os passos de "Como testar" vão sendo marcados antes do Concluir.
    elementos(raiz, '.revisar__passo input[type="checkbox"]').forEach((caixa, i) => {
      ;(caixa as HTMLInputElement).checked = b >= MARCA + i * 0.6
    })
    const concluir = raiz.querySelector<HTMLElement>('.botao-verde.revisar__botao')
    if (concluir) {
      const aperto = b >= CLIQUE && b < CLIQUE + 0.3 ? 0.93 : 1
      concluir.style.scale = String(aperto)
      concluir.style.boxShadow = b >= CLIQUE ? `0 0 ${50 * Math.max(0, 1 - (b - CLIQUE) / 2)}px rgba(63, 191, 116, 0.9)` : ''
    }
  }
  const tamanhoIlha = (vertical ? 470 : 470) * u
  return (
    <AbsoluteFill>
      <Ceu camera={{ x: (pose.x ?? 0) * 0.2 }} />
      <Janela pose={pose} largura={fracao}>
        <AppReal rota="/revisar" pronto=".revisar__item" preparar={escolherCardComPassos} aoQuadro={quadro} />
      </Janela>
      <Cursor x={cursor.x} y={cursor.y} clique={clique} visivel={surgir(b, CURSOR - 0.3, 0.4) * (1 - surgir(b, CLIQUE + 1, 0.6))} />
      <Explosao x={botao.x + 10 * u} y={botao.y} inicio={CLIQUE} cor={CORES.ok} tamanho={0.9} />
      {/* A ilha do projeto cresce: andaime, prédio, cidade (o próprio Island.tsx). */}
      <div style={{
        position: 'absolute', width: tamanhoIlha, height: tamanhoIlha * 230 / 240,
        left: vertical ? (largura - tamanhoIlha) / 2 : largura - tamanhoIlha - 70 * u,
        top: vertical ? altura - tamanhoIlha - 130 * u : altura / 2 - tamanhoIlha * 0.3,
        transform: `translateY(${(1 - ilha) * 700 * u + sai * 900 * u}px) scale(${1 + pulo * 0.12})`,
        opacity: Math.min(1, ilha * 2),
        filter: `drop-shadow(0 0 ${40 * pulo * u}px rgba(94, 211, 196, 0.8))`,
      }}>
        <Island stage={estagio} heat="hot" kind="web" variante={0} agente={null} />
      </div>
      {CRESCE.map((c, i) => (
        <Explosao key={i} x={vertical ? largura / 2 : largura - tamanhoIlha / 2 - 70 * u} y={vertical ? altura - tamanhoIlha * 0.75 - 130 * u : altura / 2 - tamanhoIlha * 0.05} inicio={c} cor={i === 2 ? CORES.turquesa : '#86CF6E'} tamanho={0.45} pedacos={12} />
      ))}
      <AbsoluteFill style={{ padding: vertical ? `${140 * u}px ${60 * u}px` : `${70 * u}px ${90 * u}px`, alignItems: vertical ? 'center' : 'flex-start', opacity: 1 - sai }}>
        <Mascara texto={t.revisar} entra={0.7} tamanho={vertical ? 96 : 84} alinhar={vertical ? 'center' : 'left'}
          destaque={{ palavras: [t.revisar.split(' ').slice(-1)[0].replace('.', '')], cor: CORES.ok }} />
      </AbsoluteFill>
      <Particulas />
    </AbsoluteFill>
  )
}
