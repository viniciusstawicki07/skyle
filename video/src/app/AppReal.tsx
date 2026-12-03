// SPDX-License-Identifier: AGPL-3.0-or-later
// A interface real do Skyle dentro do vídeo: o próprio App do frontend, no modo
// demonstração (dados fictícios, só em memória, sem fetch). Cada instância abre numa rota
// e o quadro só é fotografado depois que a tela carregou.
import { useLayoutEffect, useRef, useState, type CSSProperties, type ReactNode } from 'react'
import { continueRender, delayRender, useCurrentFrame } from 'remotion'
import { App } from '../../../frontend/src/App.tsx'

interface Props {
  /** Rota do app, como "/", "/revisar" ou "/projetos/horizonte-studio/kanban". */
  rota: string
  /** Seletor que indica que a tela terminou de carregar. */
  pronto: string
  largura?: number
  altura?: number
  estilo?: CSSProperties
  /** Chamado a cada quadro com a raiz do app, para a coreografia. */
  aoQuadro?: (raiz: HTMLElement) => void
  /**
   * Deixa a tela no estado da cena antes de fotografar (por exemplo, escolhe um card).
   * Devolve true quando está pronta; senão age e espera a próxima mudança.
   */
  preparar?: (raiz: HTMLElement) => boolean
  /** Camadas por cima da interface (cursor, rastros), no mesmo plano da janela. */
  children?: ReactNode
}

/** O endereço que o app mostra seria o do servidor do Remotion; no vídeo, o do Skyle. */
function trocarEndereco(raiz: HTMLElement) {
  const caminho = document.createTreeWalker(raiz, NodeFilter.SHOW_TEXT)
  for (let no = caminho.nextNode(); no; no = caminho.nextNode()) {
    if (no.nodeValue && /localhost:\d+/.test(no.nodeValue)) no.nodeValue = no.nodeValue.replace(/localhost:\d+/g, '127.0.0.1:8420')
  }
}

export function AppReal({ rota, pronto, largura = 1920, altura = 1080, estilo, aoQuadro, preparar, children }: Props) {
  useCurrentFrame()
  const caixa = useRef<HTMLDivElement>(null)
  const coreografia = useRef(aoQuadro)
  coreografia.current = aoQuadro
  // A rota precisa estar na URL antes de o App montar (ele lê a URL ao nascer).
  const [original] = useState(() => {
    const atual = `${window.location.pathname}${window.location.search}${window.location.hash}`
    window.history.replaceState(window.history.state, '', rota)
    return atual
  })
  const [espera] = useState(() => delayRender(`Abrindo ${rota} no modo demonstração`, { timeoutInMilliseconds: 60000 }))

  useLayoutEffect(() => {
    window.history.replaceState(window.history.state, '', original)
    let feito = false
    const conferir = () => {
      if (caixa.current) {
        trocarEndereco(caixa.current)
        coreografia.current?.(caixa.current)
      }
      if (feito) return
      const raiz = caixa.current
      if (raiz && raiz.querySelector(pronto) && !raiz.querySelector('.carregando, [aria-busy="true"]') && (!preparar || preparar(raiz))) {
        feito = true
        // Um quadro a mais para as imagens e as fontes assentarem.
        requestAnimationFrame(() => requestAnimationFrame(() => continueRender(espera)))
      }
    }
    const observador = new MutationObserver(conferir)
    if (caixa.current) observador.observe(caixa.current, { childList: true, subtree: true })
    conferir()
    return () => {
      observador.disconnect()
      if (!feito) continueRender(espera)
    }
  }, [espera, original, pronto, preparar])

  useLayoutEffect(() => {
    if (caixa.current && aoQuadro) aoQuadro(caixa.current)
  })

  return (
    <div ref={caixa} className="app-real" style={{ width: largura, height: altura, overflow: 'hidden', position: 'relative', ...estilo }}>
      <App />
      {children}
    </div>
  )
}
