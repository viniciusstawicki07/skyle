// SPDX-License-Identifier: AGPL-3.0-or-later
// Composições: vídeo horizontal 1920x1080 e vertical 1080x1920 a 60 fps, em português e em
// inglês, o teste de 10 s e o GIF das ilhas.
import { Composition, continueRender, delayRender } from 'remotion'
import './appCss.ts'
import { Teste10s, Video } from './Video.tsx'
import { DURACAO_TOTAL, FPS, quadroDaBatida } from './trilha.ts'

// Cada quadro só é fotografado depois que as fontes da marca carregam.
const fontes = delayRender('Carregando as fontes da marca')
Promise.all(
  ['600 20px "Bricolage Grotesque"', '700 20px "Bricolage Grotesque"', '800 20px "Bricolage Grotesque"',
    '400 20px "DM Sans"', '500 20px "DM Sans"', '600 20px "DM Sans"', '500 20px "JetBrains Mono"'].map((fonte) => document.fonts.load(fonte)),
).then(() => continueRender(fontes))

const comum = { component: Video, durationInFrames: DURACAO_TOTAL, fps: FPS }

export function Raiz() {
  return (
    <>
      <Composition id="SkylePT" {...comum} width={1920} height={1080} defaultProps={{ idioma: 'pt' as const }} />
      <Composition id="SkyleEN" {...comum} width={1920} height={1080} defaultProps={{ idioma: 'en' as const }} />
      <Composition id="SkylePTVertical" {...comum} width={1080} height={1920} defaultProps={{ idioma: 'pt' as const }} />
      <Composition id="SkyleENVertical" {...comum} width={1080} height={1920} defaultProps={{ idioma: 'en' as const }} />
      <Composition id="Teste10sPT" component={Teste10s} durationInFrames={quadroDaBatida(20)} fps={FPS} width={1920} height={1080} defaultProps={{ idioma: 'pt' as const }} />
    </>
  )
}
