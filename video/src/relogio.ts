// SPDX-License-Identifier: AGPL-3.0-or-later
// Relógio parado: o app mostra tempos relativos ("há 1 s", "MCP há 3 min") e presenças que
// dependem da hora. O Remotion fotografa os quadros em várias abas ao mesmo tempo, então,
// com o relógio de verdade, cada aba via uma hora diferente e esses textos piscavam entre
// os quadros. Aqui a hora fica fixa durante todo o vídeo; os tempos do vídeo vêm do quadro.

const AGORA = new Date('2026-11-26T15:00:00-03:00').getTime()
const DataReal = Date

class DataDoVideo extends DataReal {
  constructor(...argumentos: unknown[]) {
    if (argumentos.length === 0) super(AGORA)
    else super(...(argumentos as [string | number | Date]))
  }

  static now(): number {
    return AGORA
  }
}

globalThis.Date = DataDoVideo as DateConstructor
