// SPDX-License-Identifier: AGPL-3.0-or-later
// As ilhas, nuvens e cristais do app se mexem com animações CSS. O Remotion fotografa um
// quadro por vez, então o relógio dessas animações é preso ao quadro atual: cada animação
// fica pausada e recebe o tempo exato do quadro. Assim o movimento é o mesmo do app (1.4.0)
// e cada renderização sai idêntica.
import { useLayoutEffect } from 'react'
import { useCurrentFrame } from 'remotion'
import { FPS } from '../trilha.ts'

export function SincronizarCss() {
  const quadro = useCurrentFrame()
  useLayoutEffect(() => {
    const tempo = (quadro / FPS) * 1000
    for (const animacao of document.getAnimations()) {
      animacao.pause()
      animacao.currentTime = tempo
    }
  })
  return null
}
