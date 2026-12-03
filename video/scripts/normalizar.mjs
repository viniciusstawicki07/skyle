// SPDX-License-Identifier: AGPL-3.0-or-later
// Normaliza o volume de um vídeo renderizado para cerca de -14 LUFS, com pico real abaixo de
// -1 dBTP (loudnorm do ffmpeg em duas passadas). O vídeo é copiado sem recodificar.
//
//   node scripts/normalizar.mjs out/skyle-pt.mp4
//
// Usa o ffmpeg que vem com o Remotion (npx remotion ffmpeg), sem instalar nada.

import { spawnSync } from 'node:child_process'
import { renameSync } from 'node:fs'

const ALVO = { I: -14, TP: -1.5, LRA: 11 }

function ffmpeg(argumentos) {
  const r = spawnSync('npx', ['remotion', 'ffmpeg', ...argumentos], { encoding: 'utf8', shell: process.platform === 'win32' })
  if (r.status !== 0) {
    console.error(r.stderr)
    process.exit(r.status ?? 1)
  }
  return r.stderr
}

for (const arquivo of process.argv.slice(2)) {
  const filtro = `loudnorm=I=${ALVO.I}:TP=${ALVO.TP}:LRA=${ALVO.LRA}`
  const saida1 = ffmpeg(['-hide_banner', '-nostats', '-i', arquivo, '-vn', '-af', `${filtro}:print_format=json`, '-f', 'null', '-'])
  const medida = JSON.parse(saida1.slice(saida1.lastIndexOf('{'), saida1.lastIndexOf('}') + 1))
  const segunda = `${filtro}:measured_I=${medida.input_i}:measured_TP=${medida.input_tp}:measured_LRA=${medida.input_lra}:measured_thresh=${medida.input_thresh}:offset=${medida.target_offset}:linear=true`
  const temporario = arquivo.replace(/(\.\w+)$/, '.normalizando$1')
  ffmpeg(['-hide_banner', '-nostats', '-y', '-i', arquivo, '-af', segunda, '-c:v', 'copy', '-c:a', 'aac', '-b:a', '256k', '-ar', '48000', temporario])
  renameSync(temporario, arquivo)
  const conferido = ffmpeg(['-hide_banner', '-nostats', '-i', arquivo, '-vn', '-af', `${filtro}:print_format=json`, '-f', 'null', '-'])
  const final = JSON.parse(conferido.slice(conferido.lastIndexOf('{'), conferido.lastIndexOf('}') + 1))
  console.log(`${arquivo}: antes ${medida.input_i} LUFS / ${medida.input_tp} dBTP, depois ${final.input_i} LUFS / ${final.input_tp} dBTP`)
}
