// SPDX-License-Identifier: AGPL-3.0-or-later
// O vídeo inteiro: as nove cenas nos cortes de src/trilha.ts, os efeitos sonoros de cada
// uma e a música, que abaixa um pouco quando entra um efeito importante.
import type { ComponentType } from 'react'
import { AbsoluteFill, Audio, getStaticFiles, interpolate, Sequence, staticFile } from 'remotion'
import { IdiomaContexto } from './anim.ts'
import { prepararApp } from './app/demo.ts'
import { Agente, SONS_AGENTE } from './cenas/Agente.tsx'
import { Bug, SONS_BUG } from './cenas/Bug.tsx'
import { Desktop, SONS_DESKTOP } from './cenas/Desktop.tsx'
import { Fim, SONS_FIM } from './cenas/Fim.tsx'
import { Gancho, SONS_GANCHO } from './cenas/Gancho.tsx'
import { Inicio, SONS_INICIO } from './cenas/Inicio.tsx'
import { Numeros, SONS_NUMEROS } from './cenas/Numeros.tsx'
import { OQueE, SONS_O_QUE_E } from './cenas/OQueE.tsx'
import { Revisar, SONS_REVISAR } from './cenas/Revisar.tsx'
import { SincronizarCss } from './partes/SincronizarCss.tsx'
import { DURACAO_SOM, type EventoSom } from './som.ts'
import type { Idioma } from './textos.ts'
import { cenas, CORTES, DURACAO_TOTAL, FPS, quadroDaBatida, TRILHA } from './trilha.ts'

export const CENAS: Array<{ nome: string; componente: ComponentType; sons: EventoSom[] }> = [
  { nome: 'Gancho', componente: Gancho, sons: SONS_GANCHO },
  { nome: 'O que é', componente: OQueE, sons: SONS_O_QUE_E },
  { nome: 'Início', componente: Inicio, sons: SONS_INICIO },
  { nome: 'Agente', componente: Agente, sons: SONS_AGENTE },
  { nome: 'Revisar', componente: Revisar, sons: SONS_REVISAR },
  { nome: 'Bug', componente: Bug, sons: SONS_BUG },
  { nome: 'Números', componente: Numeros, sons: SONS_NUMEROS },
  { nome: 'Desktop', componente: Desktop, sons: SONS_DESKTOP },
  { nome: 'Fim', componente: Fim, sons: SONS_FIM },
]

/** Volume geral dos efeitos, abaixo de 1 para a soma com a música não estourar. */
const VOLUME_EFEITOS = 0.75

/** As transições ficam mais baixas que os efeitos de ação, para não cansar o ouvido. */
const TRANSICOES = new Set(['whoosh', 'whoosh-curto'])
const VOLUME_TRANSICOES = 0.6

/** Variações de cada transição: o vídeo alterna entre elas, para nenhuma se repetir seguida. */
const VARIACOES: Partial<Record<string, number>> = { whoosh: 4, 'whoosh-curto': 3 }

function arquivoDoSom(som: string, vez: number): string {
  const total = VARIACOES[som]
  return total ? `${som}-${(vez % total) + 1}` : som
}

/** Todos os efeitos do vídeo, em batidas absolutas. */
export function todosOsSons(): EventoSom[] {
  return CENAS.flatMap((cena, i) => cena.sons.map((som) => ({ ...som, batida: som.batida + CORTES[i] })))
}

function existe(arquivo: string): boolean {
  return getStaticFiles().some((item) => item.name === arquivo || item.name === arquivo.split('/').join(String.fromCharCode(92)))
}

/** Música e efeitos, com a música abaixando sob os efeitos importantes. */
export function Mixagem() {
  const sons = todosOsSons()
  // As transições não abaixam a música: assim a passagem fica contínua, sem buraco no som.
  const importantes = sons.filter((som) => som.importante && !TRANSICOES.has(som.som)).map((som) => ({
    de: quadroDaBatida(som.batida), ate: quadroDaBatida(som.batida) + DURACAO_SOM[som.som] * FPS,
  }))
  const volumeMusica = (quadro: number) => {
    const fim = DURACAO_TOTAL
    let abaixa = 1
    for (const { de, ate } of importantes) {
      const v = interpolate(quadro, [de - 6, de, ate, ate + 18], [1, TRILHA.abaixaEmEfeito, TRILHA.abaixaEmEfeito, 1], {
        extrapolateLeft: 'clamp', extrapolateRight: 'clamp',
      })
      abaixa = Math.min(abaixa, v)
    }
    const saida = interpolate(quadro, [fim - TRILHA.fadeSaida * FPS, fim], [1, 0], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' })
    return TRILHA.volume * abaixa * saida
  }
  return (
    <>
      {TRILHA.arquivo && existe(TRILHA.arquivo) && (
        <Audio src={staticFile(TRILHA.arquivo)} trimBefore={Math.round(TRILHA.inicioNaFaixa * FPS)} volume={volumeMusica} />
      )}
      {sons.map((som, i) => {
        const arquivo = `gerado/${arquivoDoSom(som.som, sons.slice(0, i).filter((outro) => outro.som === som.som).length)}.wav`
        if (!existe(arquivo)) return null
        return (
          <Sequence key={i} from={quadroDaBatida(som.batida)} durationInFrames={Math.ceil((DURACAO_SOM[som.som] + 1) * FPS)} name={`som ${som.som}`} layout="none">
            <Audio src={staticFile(arquivo)} volume={(som.volume ?? 1) * VOLUME_EFEITOS * (TRANSICOES.has(som.som) ? VOLUME_TRANSICOES : 1)} />
          </Sequence>
        )
      })}
    </>
  )
}

export interface VideoProps {
  idioma: Idioma
  [chave: string]: unknown
}

export function Video({ idioma }: VideoProps) {
  prepararApp(idioma)
  return (
    <IdiomaContexto.Provider value={idioma}>
      <AbsoluteFill style={{ background: '#050D16' }}>
        {cenas().map(({ inicio, duracao }, i) => {
          const { componente: Cena, nome } = CENAS[i]
          return (
            <Sequence key={i} from={inicio} durationInFrames={duracao} name={`${i + 1}. ${nome}`}>
              <Cena />
            </Sequence>
          )
        })}
        <Mixagem />
        <SincronizarCss />
      </AbsoluteFill>
    </IdiomaContexto.Provider>
  )
}

/**
 * Teste de 10 s para aprovação: o gancho (0–4 s) e, depois de um corte na batida, a janela
 * subindo e o mergulho no mapa (6–12 s do vídeo).
 */
export function Teste10s({ idioma }: VideoProps) {
  const pulo = quadroDaBatida(12) - quadroDaBatida(8)
  return (
    <AbsoluteFill>
      <Sequence durationInFrames={quadroDaBatida(8)} name="Gancho">
        <Video idioma={idioma} />
      </Sequence>
      <Sequence from={quadroDaBatida(8)} name="Janela e mergulho">
        <Sequence from={-quadroDaBatida(8) - pulo} layout="none">
          <Video idioma={idioma} />
        </Sequence>
      </Sequence>
    </AbsoluteFill>
  )
}
