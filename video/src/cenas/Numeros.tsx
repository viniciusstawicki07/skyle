// SPDX-License-Identifier: AGPL-3.0-or-later
// 7. Números (37–44 s): "Tokens. Tempo. Custo." ocupam a tela, uma palavra por batida;
// depois a tela Estatísticas real entra, com os números contando, as barras crescendo e o
// duelo Claude × Codex.
import { AbsoluteFill } from 'remotion'
import { entre, mola, RAMPA, surgir, sumir, useBatida, useTela, useTextos, velocidade } from '../anim.ts'
import type { EventoSom } from '../som.ts'
import { AppReal } from '../app/AppReal.tsx'
import { contar, coreografar, elementos } from '../app/coreografia.ts'
import { Ceu } from '../partes/Ceu.tsx'
import { Avatar, CORES, Mascara, Particulas } from '../partes/Efeitos.tsx'
import { Janela, type Pose } from '../partes/Janela.tsx'

const PALAVRAS = [0, 0.9, 1.8]
const JANELA = 2.8
const KPIS = 4
const BARRAS = 5.2
const DUELO = 8
const SAI = 12.9

export const SONS_NUMEROS: EventoSom[] = [
  ...PALAVRAS.map((b) => ({ batida: b, som: 'whoosh-curto' as const, volume: 0.75 })),
  { batida: JANELA, som: 'whoosh', volume: 0.9, importante: true },
  ...[0, 1, 2, 3].map((i) => ({ batida: KPIS + i * 0.3, som: 'pop' as const, volume: 0.55 })),
  { batida: DUELO - 0.2, som: 'whoosh-curto', volume: 0.7 },
  { batida: DUELO + 0.5, som: 'impacto', volume: 0.5, importante: true },
  { batida: SAI, som: 'whoosh', volume: 0.8 },
]

/** Estatísticas do Skyle inteiro, nos últimos 30 dias: há cards dos dois agentes para o duelo. */
function periodoComDuelo(raiz: HTMLElement): boolean {
  if (raiz.querySelector('.resumo-estat__duelo')) return true
  const botao = elementos(raiz, 'button').find((el) => /^30\b/.test(el.textContent?.trim() ?? ''))
  if (botao && botao.getAttribute('aria-pressed') !== 'true' && !botao.dataset.videoClicado) {
    botao.dataset.videoClicado = '1'
    botao.click()
    return false
  }
  return Boolean(botao?.dataset.videoClicado)
}

/** Onde fica o duelo na tela, em px do app (medido no modo demonstração). */
const FOCO_DUELO = { x: 714, y: 940 }

function zoomDe(b: number): number {
  return entre(b, [DUELO - 0.2, DUELO + 0.9], [1.05, 1.75], RAMPA)
}

export function Numeros() {
  const b = useBatida()
  const t = useTextos()
  const { u, vertical } = useTela()
  const entra = mola(b, JANELA, 90, 15)
  const sai = surgir(b, SAI, 1.1, RAMPA)
  const zoomInterno = vertical ? 0.8 + (zoomDe(b) - 1) * 0.8 : zoomDe(b)
  const foco = { x: entre(b, [DUELO - 0.2, DUELO + 0.9], [960, FOCO_DUELO.x], RAMPA), y: entre(b, [DUELO - 0.2, DUELO + 0.9], [420, FOCO_DUELO.y], RAMPA) }
  const pose: Pose = {
    y: (1 - entra) * 1300 * u + sai * -1500 * u + (vertical ? 120 * u : 30 * u),
    rx: (1 - entra) * 40,
    zoomInterno,
    focoInterno: foco,
    borrao: (1 - entra) * 14 + Math.min(8, velocidade(zoomDe, b) * 160) + sai * 10,
    opacidade: Math.min(1, entra * 2),
  }
  const quadro = (raiz: HTMLElement) => {
    coreografar(raiz, b, [
      { seletor: '.resumo-estat__kpi', inicio: KPIS, intervalo: 0.3, efeito: 'pop' },
      { seletor: '.resumo-estat__duelo, .resumo-estat__tempo, .resumo-estat__modelo', inicio: BARRAS, intervalo: 0.2, efeito: 'subir' },
    ])
    contar(raiz, '.resumo-estat__kpi strong', b, KPIS + 0.2, 2.6, 0.3)
    elementos(raiz, '.resumo-estat__trilho i, .resumo-estat__partes span').forEach((barra, i) => {
      const p = mola(b, BARRAS + 0.3 + i * 0.12, 120, 16)
      barra.style.transformOrigin = 'left center'
      barra.style.transform = `scaleX(${Math.max(0, p)})`
    })
  }
  const duelo = surgir(b, DUELO + 0.4, 0.8) * sumir(b, SAI - 0.3, 0.6)
  return (
    <AbsoluteFill>
      <Ceu camera={{ y: (pose.y ?? 0) * 0.2 }} brilho={surgir(b, JANELA - 0.5, 1)} />
      {/* Palavras que ocupam a tela, uma por batida. */}
      {PALAVRAS.map((inicio, i) => {
        const fim = i < 2 ? PALAVRAS[i + 1] : JANELA
        if (b < inicio - 0.1 || b > fim + 0.6) return null
        return (
          <AbsoluteFill key={i} style={{ alignItems: 'center', justifyContent: 'center', background: i === 2 ? undefined : undefined }}>
            <Mascara texto={t.numeros[i]} entra={inicio} sai={fim - 0.15} intervalo={0} tamanho={vertical ? 230 : 330}
              cor={['#4C8DF6', '#00A294', '#E0703F'][i]} />
          </AbsoluteFill>
        )
      })}
      {b >= JANELA - 0.2 && (
        <Janela pose={pose} largura={0.8}>
          <AppReal rota="/estatisticas?escopo=todos" pronto=".resumo-estat__kpi" preparar={periodoComDuelo} aoQuadro={quadro} />
        </Janela>
      )}
      {/* Duelo: os dois agentes frente a frente. */}
      <AbsoluteFill style={{ alignItems: 'center', justifyContent: vertical ? 'flex-start' : 'flex-start', paddingTop: (vertical ? 150 : 60) * u, opacity: duelo }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 34 * u, transform: `scale(${0.8 + 0.2 * mola(b, DUELO + 0.4, 200, 12)})` }}>
          <Avatar agente="claude" tamanho={92} brilho={1} estilo={{ transform: `translateX(${(1 - surgir(b, DUELO + 0.4, 0.7)) * -200 * u}px)` }} />
          <div style={{ fontFamily: 'var(--sk-font-display)', fontWeight: 800, fontSize: (vertical ? 84 : 92) * u, letterSpacing: '-0.03em', color: '#E6EEF2' }}>
            <span style={{ color: CORES.claude }}>Claude</span> <span style={{ color: '#5E7182' }}>×</span> <span style={{ color: CORES.codex }}>Codex</span>
          </div>
          <Avatar agente="codex" tamanho={92} brilho={1} estilo={{ transform: `translateX(${(1 - surgir(b, DUELO + 0.4, 0.7)) * 200 * u}px)` }} />
        </div>
      </AbsoluteFill>
      <Particulas />
    </AbsoluteFill>
  )
}
