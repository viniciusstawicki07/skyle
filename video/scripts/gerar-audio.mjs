// SPDX-License-Identifier: AGPL-3.0-or-later
// Gera por síntese os efeitos sonoros e a trilha provisória do vídeo, sem amostras nem
// faixas de terceiros. Tudo é determinístico (ruído com semente fixa): rodar de novo dá
// os mesmos arquivos. Saída em video/audio/gerado/ (fora do git).
//
//   node scripts/gerar-audio.mjs
//
// A trilha provisória segue a grade de src/trilha.ts (120 BPM, 116 batidas): intro escura
// no gancho, subida até o mapa, groove nas telas, respiro no bug, subida antes da logo e
// impacto no fim. Ela serve para aprovar o ritmo; a faixa final pode ser trocada.

import { mkdirSync, writeFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'

const TAXA = 48000
const PASTA = join(dirname(fileURLToPath(import.meta.url)), '..', 'audio', 'gerado')
const BPM = 120
const BATIDA = 60 / BPM
const TOTAL_BATIDAS = 116

// ---------- Básico ----------

let semente = 12345
function aleatorio() {
  semente = (semente * 1664525 + 1013904223) >>> 0
  return semente / 4294967296
}
const ruido = () => aleatorio() * 2 - 1

function buffer(segundos) {
  const n = Math.ceil(segundos * TAXA)
  return [new Float32Array(n), new Float32Array(n)]
}

/** Filtro biquad (RBJ). tipo: 'lp', 'hp', 'bp'. Frequência pode variar por amostra. */
function biquad(tipo) {
  let x1 = 0, x2 = 0, y1 = 0, y2 = 0
  return (x, f, q = 0.707) => {
    const w = (2 * Math.PI * Math.min(f, TAXA * 0.45)) / TAXA
    const cs = Math.cos(w), a = Math.sin(w) / (2 * q)
    let b0, b1, b2
    if (tipo === 'lp') { b0 = (1 - cs) / 2; b1 = 1 - cs; b2 = b0 }
    else if (tipo === 'hp') { b0 = (1 + cs) / 2; b1 = -(1 + cs); b2 = b0 }
    else { b0 = a; b1 = 0; b2 = -a }
    const a0 = 1 + a, a1 = -2 * cs, a2 = 1 - a
    const y = (b0 * x + b1 * x1 + b2 * x2 - a1 * y1 - a2 * y2) / a0
    x2 = x1; x1 = x; y2 = y1; y1 = y
    return y
  }
}

function osc(tipo, fase) {
  const p = fase % 1
  if (tipo === 'seno') return Math.sin(2 * Math.PI * p)
  if (tipo === 'serra') return 2 * p - 1
  if (tipo === 'quadrada') return p < 0.5 ? 1 : -1
  return 1 - 4 * Math.abs(p - 0.5) // triângulo
}

/** Envelope ADSR simples (segundos). */
function adsr(t, dur, a, d, s, r) {
  if (t < 0) return 0
  if (t < a) return t / a
  if (t < a + d) return 1 - (1 - s) * ((t - a) / d)
  if (t < dur) return s
  if (t < dur + r) return s * (1 - (t - dur) / r)
  return 0
}

function somar(destino, origem, inicio, ganho = 1, pan = 0) {
  const i0 = Math.round(inicio * TAXA)
  const ge = ganho * Math.cos(((pan + 1) * Math.PI) / 4)
  const gd = ganho * Math.sin(((pan + 1) * Math.PI) / 4)
  const [l, r] = destino
  const [ol, or] = origem
  for (let i = 0; i < ol.length && i0 + i < l.length; i++) {
    if (i0 + i < 0) continue
    l[i0 + i] += ol[i] * ge * Math.SQRT2
    r[i0 + i] += or[i] * gd * Math.SQRT2
  }
}

/** Reverb de Schroeder (4 combs + 2 allpass), devolve só o sinal molhado. */
function reverb([l, r], tamanho = 1, amortece = 0.3) {
  const saida = [new Float32Array(l.length), new Float32Array(l.length)]
  const combs = [1557, 1617, 1491, 1422].map((n) => Math.round(n * tamanho))
  const alls = [225, 556]
  for (const canal of [0, 1]) {
    const entrada = canal === 0 ? l : r
    const desloc = canal === 0 ? 0 : 23
    const acc = new Float32Array(entrada.length)
    for (const c of combs) {
      const linha = new Float32Array(c + desloc)
      let idx = 0, filtro = 0
      for (let i = 0; i < entrada.length; i++) {
        const atraso = linha[idx]
        filtro = atraso * (1 - amortece) + filtro * amortece
        linha[idx] = entrada[i] + filtro * 0.84
        idx = (idx + 1) % linha.length
        acc[i] += atraso
      }
    }
    let sinal = acc
    for (const a of alls) {
      const linha = new Float32Array(a)
      const out = new Float32Array(sinal.length)
      let idx = 0
      for (let i = 0; i < sinal.length; i++) {
        const atraso = linha[idx]
        const v = -sinal[i] + atraso
        linha[idx] = sinal[i] + atraso * 0.5
        idx = (idx + 1) % a
        out[i] = v
      }
      sinal = out
    }
    saida[canal] = sinal.map((v) => v * 0.12)
  }
  return saida
}

function comReverb(sinal, mistura = 0.3, tamanho = 1) {
  const molhado = reverb(sinal, tamanho)
  return [0, 1].map((c) => sinal[c].map((v, i) => v + molhado[c][i] * mistura))
}

function normalizarPico([l, r], picoDb = -1) {
  let pico = 0
  for (let i = 0; i < l.length; i++) pico = Math.max(pico, Math.abs(l[i]), Math.abs(r[i]))
  const alvo = 10 ** (picoDb / 20)
  const g = pico > 0 ? alvo / pico : 1
  return [l.map((v) => v * g), r.map((v) => v * g)]
}

function salvar(nome, [l, r]) {
  const n = l.length
  const dados = Buffer.alloc(44 + n * 4)
  dados.write('RIFF', 0); dados.writeUInt32LE(36 + n * 4, 4); dados.write('WAVE', 8)
  dados.write('fmt ', 12); dados.writeUInt32LE(16, 16); dados.writeUInt16LE(1, 20); dados.writeUInt16LE(2, 22)
  dados.writeUInt32LE(TAXA, 24); dados.writeUInt32LE(TAXA * 4, 28); dados.writeUInt16LE(4, 32); dados.writeUInt16LE(16, 34)
  dados.write('data', 36); dados.writeUInt32LE(n * 4, 40)
  for (let i = 0; i < n; i++) {
    dados.writeInt16LE(Math.round(Math.max(-1, Math.min(1, l[i])) * 32767), 44 + i * 4)
    dados.writeInt16LE(Math.round(Math.max(-1, Math.min(1, r[i])) * 32767), 46 + i * 4)
  }
  writeFileSync(join(PASTA, `${nome}.wav`), dados)
  console.log(`audio/gerado/${nome}.wav  ${(n / TAXA).toFixed(2)} s`)
}

/** Gera um som mono de `dur` segundos a partir de uma função por amostra. */
function mono(dur, fn) {
  const [l, r] = buffer(dur)
  for (let i = 0; i < l.length; i++) {
    const v = fn(i / TAXA, i)
    l[i] = v; r[i] = v
  }
  return [l, r]
}

// ---------- Efeitos ----------

function clique() {
  const hp = biquad('hp')
  return mono(0.05, (t) => {
    const env = Math.exp(-t * 160)
    return (hp(ruido(), 3000) * 0.6 + Math.sin(2 * Math.PI * 2400 * t) * 0.5) * env
  })
}

function toque() {
  return mono(0.12, (t) => Math.sin(2 * Math.PI * (1100 - 400 * t) * t) * Math.exp(-t * 45) * 0.8)
}

function pop() {
  let fase = 0
  return mono(0.14, (t) => {
    const f = 260 + 820 * Math.exp(-t * 38)
    fase += f / TAXA
    return Math.sin(2 * Math.PI * fase) * Math.exp(-t * 26) * 0.9 + (t < 0.004 ? ruido() * 0.3 : 0)
  })
}

function tecla(variacao) {
  const bp = biquad('bp')
  const corpo = 160 + variacao * 25
  return mono(0.07, (t) => {
    const clic = bp(ruido(), 3200 + variacao * 500, 1.4) * Math.exp(-t * 260)
    const baque = Math.sin(2 * Math.PI * corpo * t) * Math.exp(-t * 70) * 0.5
    return (clic * 1.4 + baque) * 0.8
  })
}

/**
 * Transição suave: sopro de ar filtrado que cresce e some devagar, com o som passando de um
 * lado para o outro. `ar` mistura um acorde baixinho (brilho tonal) para as variações não
 * soarem iguais. Nada de ataque seco nem agudo forte: o pico fica abaixo de 3 kHz.
 */
function whoosh(dur, de = 250, ate = 1800, { ar = 0, lado = 1, pico = 0.55 } = {}) {
  const bp = biquad('bp')
  const lp = biquad('lp')
  const hp = biquad('hp')
  const notas = [220, 277.18, 329.63]
  const [l, r] = buffer(dur)
  for (let i = 0; i < l.length; i++) {
    const t = i / TAXA
    const p = t / dur
    // Envelope assimétrico e macio: sobe até `pico` e desce mais devagar.
    const env = p < pico ? Math.sin((Math.PI / 2) * (p / pico)) ** 2 : Math.cos((Math.PI / 2) * ((p - pico) / (1 - pico))) ** 2
    const f = de * (ate / de) ** Math.sin(Math.PI * p)
    let v = lp(hp(bp(ruido(), f, 0.7), 90), 3000) * 1.1
    if (ar > 0) v += notas.reduce((soma, n, k) => soma + Math.sin(2 * Math.PI * n * (1 + 0.5 * p) * t + k) * 0.18, 0) * ar
    v *= env
    // Passa de um lado para o outro (panorâmica de potência constante).
    const pan = lado * (p * 2 - 1) * 0.6
    l[i] = v * Math.cos(((pan + 1) * Math.PI) / 4)
    r[i] = v * Math.sin(((pan + 1) * Math.PI) / 4)
  }
  return comReverb([l, r], 0.35, 1.1)
}

function sino() {
  const parciais = [[1, 1, 1.6], [2.76, 0.45, 1.1], [5.4, 0.25, 0.7], [8.93, 0.12, 0.45]]
  const base = 1318.5 // Mi 6
  const som = mono(2.2, (t) =>
    parciais.reduce((s, [razao, ganho, decai]) => s + Math.sin(2 * Math.PI * base * razao * t) * ganho * Math.exp(-t / decai * 3), 0) *
    Math.min(1, t * 400) * 0.35,
  )
  return comReverb(som, 0.6, 1.1)
}

function brilho() {
  const notas = [1760, 2217.5, 2637, 3520]
  const som = mono(0.9, (t) =>
    notas.reduce((s, f, k) => {
      const tk = t - k * 0.045
      return tk < 0 ? s : s + Math.sin(2 * Math.PI * f * tk) * Math.exp(-tk * 9) * 0.22
    }, 0),
  )
  return comReverb(som, 0.5)
}

function alerta() {
  const lp = biquad('lp')
  return mono(0.5, (t) => {
    const f = t < 0.12 ? 880 : t < 0.24 ? 0 : t < 0.38 ? 660 : 0
    if (!f) return lp(0, 2000)
    const local = t < 0.12 ? t : t - 0.24
    return lp(osc('quadrada', f * t) * Math.exp(-local * 10) * 0.35, 2200)
  })
}

function riser(dur = 2) {
  const bp = biquad('bp')
  let fase = 0
  const som = mono(dur, (t) => {
    const p = t / dur
    const f = 180 * (8 ** p)
    fase += f / TAXA
    const tom = osc('serra', fase) * 0.25 + osc('serra', fase * 1.006) * 0.25
    const sopro = bp(ruido(), 500 + 7000 * p * p, 0.9) * 1.2
    return (tom * 0.5 + sopro) * p ** 1.6
  })
  return comReverb(som, 0.4)
}

function impacto(dur = 2.4) {
  let fase = 0
  const lp = biquad('lp')
  const som = mono(dur, (t) => {
    const f = 42 + 90 * Math.exp(-t * 14)
    fase += f / TAXA
    const boom = Math.sin(2 * Math.PI * fase) * Math.exp(-t * 2.2)
    const estalo = lp(ruido(), 4000 * Math.exp(-t * 6) + 200) * Math.exp(-t * 9) * 0.9
    return Math.tanh((boom * 1.3 + estalo) * 1.4) * 0.9
  })
  return comReverb(som, 0.5, 1.2)
}

function explosao() {
  const base = impacto(2.6)
  const cintila = brilho()
  somar(base, cintila, 0.05, 0.6)
  return base
}

function digitacao(teclas = 14, intervalo = 0.075) {
  const total = buffer(teclas * intervalo + 0.2)
  for (let k = 0; k < teclas; k++) {
    const jitter = (aleatorio() - 0.5) * 0.02
    somar(total, tecla(k % 4), k * intervalo + jitter, 0.7 + aleatorio() * 0.3, (aleatorio() - 0.5) * 0.3)
  }
  return total
}

// ---------- Trilha provisória ----------

const NOTA = (n) => 440 * 2 ** ((n - 69) / 12)
// Lá menor: Am - F - C - G, um acorde por compasso (4 batidas).
const ACORDES = [[57, 60, 64], [53, 57, 60], [48, 52, 55], [55, 59, 62]]
const BAIXOS = [45, 41, 48, 43]

function trilha() {
  const dur = TOTAL_BATIDAS * BATIDA + 3
  const mix = buffer(dur)
  const pads = buffer(dur)
  const baixo = buffer(dur)
  const bateria = buffer(dur)
  const arpejo = buffer(dur)
  const tempo = (b) => b * BATIDA

  // Seções (em batidas).
  const groove = (b) => (b >= 20 && b < 64) || (b >= 74 && b < 98)
  const meiaBatida = (b) => b >= 8 && b < 20
  const respiro = (b) => b >= 64 && b < 74
  const fim = (b) => b >= 100

  // Bumbo.
  const bumbo = mono(0.45, (() => { let f = 0; return (t) => { f += (48 + 110 * Math.exp(-t * 30)) / TAXA; return Math.sin(2 * Math.PI * f) * Math.exp(-t * 7) } })())
  const palma = (() => { const bp = biquad('bp'); return mono(0.25, (t) => bp(ruido(), 1500, 0.8) * (Math.exp(-t * 30) + (t > 0.012 ? Math.exp(-(t - 0.012) * 25) * 0.6 : 0)) * 1.4) })()
  const chimbal = (aberto) => { const hp = biquad('hp'); return mono(aberto ? 0.25 : 0.06, (t) => hp(ruido(), 7500) * Math.exp(-t * (aberto ? 14 : 70)) * 0.5) }
  const chFechado = chimbal(false)
  const chAberto = chimbal(true)

  for (let b = 0; b < TOTAL_BATIDAS; b++) {
    if (groove(b) || (fim(b) && b < 112)) somar(bateria, bumbo, tempo(b), 0.95)
    else if (meiaBatida(b) && b % 2 === 0) somar(bateria, bumbo, tempo(b), 0.85)
    if (groove(b) && b % 2 === 1) somar(bateria, palma, tempo(b), 0.55)
    if (groove(b)) {
      for (let s = 0; s < 4; s++) somar(bateria, s === 2 ? chAberto : chFechado, tempo(b + s / 4), s === 0 ? 0.25 : 0.4, 0.25)
    } else if (meiaBatida(b) || (fim(b) && b < 112)) {
      somar(bateria, chFechado, tempo(b + 0.5), 0.35, 0.25)
    }
  }
  // Rufo de caixa subindo antes do mapa (b16–20) e antes da logo (b96–100).
  for (const [ini, fimR] of [[16, 20], [70, 74], [96, 100]]) {
    for (let b = ini; b < fimR; b += 0.25) {
      const p = (b - ini) / (fimR - ini)
      const passo = p > 0.5 ? 0.125 : 0.25
      somar(bateria, palma, tempo(b), 0.15 + p * 0.45)
      if (p > 0.5) somar(bateria, palma, tempo(b + passo), 0.15 + p * 0.4)
    }
  }

  // Pad (serras desafinadas, filtro passa-baixa).
  for (let compasso = 0; compasso < TOTAL_BATIDAS / 4; compasso++) {
    const b0 = compasso * 4
    const acorde = ACORDES[compasso % 4]
    const abertura = b0 < 8 ? 500 : b0 < 20 ? 500 + (b0 - 8) * 120 : respiro(b0) ? 700 : 2600
    for (const nota of acorde) {
      const lp = biquad('lp')
      const f = NOTA(nota)
      let f1 = 0, f2 = 0
      const som = mono(4 * BATIDA + 0.6, (t) => {
        f1 += f / TAXA; f2 += (f * 1.008) / TAXA
        const env = adsr(t, 4 * BATIDA, 0.25, 0.4, 0.8, 0.6)
        return lp((osc('serra', f1) + osc('serra', f2)) * 0.5, abertura, 0.9) * env * 0.18
      })
      somar(pads, som, tempo(b0), 1, nota % 2 ? -0.35 : 0.35)
    }
  }

  // Baixo (colcheias no groove, semínimas longas no resto).
  for (let b = 8; b < TOTAL_BATIDAS - 2; b += 0.5) {
    const compasso = Math.floor(b / 4)
    const nota = BAIXOS[compasso % 4]
    if (!groove(b) && b % 1 !== 0) continue
    if (respiro(b)) continue
    const lp = biquad('lp')
    let fase = 0
    const curto = groove(b)
    const som = mono(curto ? 0.42 : 1.0, (t) => {
      fase += NOTA(nota - 12) / TAXA
      return lp(osc('serra', fase), 380 + 600 * Math.exp(-t * 12), 1.1) * adsr(t, curto ? 0.3 : 0.85, 0.005, 0.1, 0.7, 0.08) * 0.5
    })
    somar(baixo, som, tempo(b), b % 1 === 0 ? 1 : 0.75)
  }

  // Arpejo nas telas (semicolcheias), com eco.
  for (let b = 20; b < 98; b += 0.25) {
    if (!groove(b)) continue
    const compasso = Math.floor(b / 4)
    const acorde = ACORDES[compasso % 4]
    const passo = Math.round((b % 1) * 4)
    const nota = acorde[passo % 3] + 12 + (passo === 3 ? 12 : 0)
    let fase = 0
    const som = mono(0.22, (t) => { fase += NOTA(nota) / TAXA; return osc('triangulo', fase) * Math.exp(-t * 16) * 0.13 })
    somar(arpejo, som, tempo(b), 1, passo % 2 ? -0.45 : 0.45)
    somar(arpejo, som, tempo(b + 0.75), 0.35, passo % 2 ? 0.45 : -0.45)
  }

  // Sidechain: pad e baixo abaixam a cada bumbo do groove.
  const duck = new Float32Array(mix[0].length).fill(1)
  for (let b = 0; b < TOTAL_BATIDAS; b++) {
    if (!(groove(b) || fim(b))) continue
    const i0 = Math.round(tempo(b) * TAXA)
    for (let i = 0; i < 0.3 * TAXA && i0 + i < duck.length; i++) duck[i0 + i] = Math.min(duck[i0 + i], 0.35 + 0.65 * (i / (0.3 * TAXA)) ** 0.6)
  }
  const padsVerb = comReverb(pads, 0.45, 1.2)
  for (const c of [0, 1]) {
    for (let i = 0; i < mix[c].length; i++) {
      mix[c][i] = padsVerb[c][i] * duck[i] + baixo[c][i] * duck[i] + bateria[c][i] + arpejo[c][i]
    }
  }
  // Drone grave no gancho e no respiro.
  const drone = mono(4.5, (t) => Math.sin(2 * Math.PI * 55 * t) * adsr(t, 3.5, 1.5, 0.5, 0.8, 1) * 0.25)
  somar(mix, drone, 0, 1)
  somar(mix, drone, tempo(64), 0.8)
  // Subidas e impactos da própria trilha.
  somar(mix, riser(tempo(4)), tempo(16), 0.4)
  somar(mix, riser(tempo(4)), tempo(96), 0.5)
  somar(mix, impacto(), tempo(100), 0.55)
  // Saturação leve e pico em -1 dBFS.
  return normalizarPico([mix[0].map((v) => Math.tanh(v * 1.2)), mix[1].map((v) => Math.tanh(v * 1.2))], -1)
}

mkdirSync(PASTA, { recursive: true })
salvar('clique', normalizarPico(clique(), -3))
salvar('toque', normalizarPico(toque(), -3))
salvar('pop', normalizarPico(pop(), -3))
// Transições: quatro variações longas e três curtas, alternadas pelo vídeo.
salvar('whoosh-1', normalizarPico(whoosh(0.8, 220, 1600, { lado: 1 }), -6))
salvar('whoosh-2', normalizarPico(whoosh(0.9, 180, 1200, { lado: -1, ar: 0.5, pico: 0.45 }), -6))
salvar('whoosh-3', normalizarPico(whoosh(0.75, 300, 2200, { lado: 1, ar: 0.25, pico: 0.6 }), -6))
salvar('whoosh-4', normalizarPico(whoosh(1.0, 150, 1000, { lado: -1, ar: 0.7, pico: 0.4 }), -6))
salvar('whoosh-curto-1', normalizarPico(whoosh(0.45, 400, 2400, { lado: 1, pico: 0.5 }), -8))
salvar('whoosh-curto-2', normalizarPico(whoosh(0.5, 300, 1800, { lado: -1, ar: 0.4, pico: 0.45 }), -8))
salvar('whoosh-curto-3', normalizarPico(whoosh(0.4, 500, 2800, { lado: 1, ar: 0.2, pico: 0.55 }), -8))
salvar('sino', normalizarPico(sino(), -3))
salvar('brilho', normalizarPico(brilho(), -3))
salvar('alerta', normalizarPico(alerta(), -3))
salvar('riser', normalizarPico(riser(2), -3))
salvar('impacto', normalizarPico(impacto(), -1))
salvar('explosao', normalizarPico(explosao(), -1))
salvar('digitacao', normalizarPico(digitacao(), -3))
salvar('trilha-provisoria', trilha())
