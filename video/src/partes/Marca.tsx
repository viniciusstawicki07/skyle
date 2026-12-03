// SPDX-License-Identifier: AGPL-3.0-or-later
// Símbolo real do Skyle (docs/marca/skyle-mark.svg) e o nome "skyle" em Bricolage 800.
import simbolo from '../../../docs/marca/skyle-mark.svg'
import { Img } from 'remotion'

export function Simbolo({ tamanho }: { tamanho: number }) {
  return <Img src={simbolo} width={tamanho} height={tamanho} style={{ display: 'block' }} />
}

export function NomeSkyle({ tamanho }: { tamanho: number }) {
  return (
    <span
      style={{
        fontFamily: 'var(--sk-font-display)',
        fontWeight: 800,
        fontSize: tamanho,
        letterSpacing: '-0.03em',
        lineHeight: 1,
        color: 'var(--sk-texto)',
      }}
    >
      skyle
    </span>
  )
}
