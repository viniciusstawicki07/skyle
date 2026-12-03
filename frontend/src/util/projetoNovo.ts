// SPDX-License-Identifier: AGPL-3.0-or-later
// Textos e sugestões do modal "Adicionar projeto" (mesmas regras do backend:
// skyle/deteccao.py e skyle/arquivos.py).

import type { NomeArquivo } from '../api/tipos.ts'

export const PADRAO_SLUG = /^[a-z0-9]+(?:-[a-z0-9]+)*$/

/** `Bot Exemplo (v2)` → `bot-exemplo-v2`. */
export function slugificar(texto: string): string {
  return texto
    .normalize('NFKD')
    .replace(/\p{M}/gu, '')
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '')
    .slice(0, 64)
    .replace(/-+$/, '')
}

/** `bot-exemplo` → `Bot Exemplo`; nomes com maiúsculas ficam como estão. */
export function nomeDePasta(pasta: string): string {
  const nome = pasta.replace(/[-_]+/g, ' ').trim() || pasta
  if (nome !== nome.toLowerCase()) return nome
  return nome.replace(/(^|\s)\p{L}/gu, (letra) => letra.toUpperCase())
}

/** `https://github.com/stawix/bot-exemplo.git` → `bot-exemplo`. */
export function nomeDoRepositorio(url: string): string {
  const partes = url.trim().replace(/\.git\/?$/, '').replace(/\/+$/, '').split(/[/:]/)
  return partes[partes.length - 1] ?? ''
}

export function urlDeRepositorioValida(url: string): boolean {
  return /^https?:\/\/[^/\s]+\/\S+$/.test(url.trim())
}

/** Comandos de commit dos arquivos gravados (o Skyle nunca faz commit). */
export function comandosDeCommit(arquivos: NomeArquivo[]): string {
  return `git add ${arquivos.join(' ')}\ngit commit -m "chore: liga o projeto ao Skyle"`
}
