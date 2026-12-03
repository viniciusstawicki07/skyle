// SPDX-License-Identifier: AGPL-3.0-or-later
import { readFileSync, writeFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { ajustarCor, cssDaPaleta, NOITE, pintura } from './paletaIlha.ts'

// O Vitest roda a partir de frontend/.
const ilha = resolve('src/componentes/Island.tsx')
const paleta = resolve('src/componentes/IlhaPaleta.css')
const tokens = resolve('../docs/marca/tokens.css')

function coresDoDesenho(): string[] {
  return readFileSync(ilha, 'utf8').match(/#[0-9A-Fa-f]{6}\b/g) ?? []
}

describe('paleta das ilhas', () => {
  it('IlhaPaleta.css está em dia com as cores de Island.tsx', () => {
    const esperado = cssDaPaleta(coresDoDesenho())
    // GERAR_PALETA=1 npx vitest run src/util/paletaIlha.test.ts regrava o arquivo.
    if (process.env.GERAR_PALETA === '1') writeFileSync(paleta, esperado)
    expect(readFileSync(paleta, 'utf8').replace(/\r\n/g, '\n')).toBe(esperado)
  })

  it('reproduz os filtros antigos: noite, ilha fria e fria à noite', () => {
    expect(ajustarCor('#FFFFFF', 'dia')).toBe('#FFFFFF')
    // brightness(0.84): 255 × 0,84 = 214; o cinza não muda com saturate.
    expect(ajustarCor('#FFFFFF', 'noite')).toBe('#D6D6D6')
    // Valores conferidos no Edge, pintando um quadrado com o filtro antigo e lendo o pixel.
    expect(ajustarCor('#86CF6E', 'noite')).toBe('#74AC61')
    expect(ajustarCor('#E5484D', 'noite')).toBe('#B83F43')
    expect(ajustarCor('#86CF6E', 'fria')).toBe('#ADC8A5')
    expect(ajustarCor('#86CF6E', 'fria-noite')).toBe('#93A78C')
    expect(ajustarCor('#2BB7A8', 'fria-noite')).toBe('#668E89')
  })

  it('usa os parâmetros da noite registrados nos tokens da marca', () => {
    const css = readFileSync(tokens, 'utf8')
    expect(css).toContain(`--sk-ilha-noite-brilho: ${NOITE.brilho};`)
    expect(css).toContain(`--sk-ilha-noite-saturacao: ${NOITE.saturacao};`)
  })

  it('pinta pelo token, com a cor de dia como reserva', () => {
    expect(pintura('#86CF6E')).toEqual({ fill: 'var(--sk-ilha-c-86cf6e, #86CF6E)' })
  })
})
