// SPDX-License-Identifier: AGPL-3.0-or-later
import { t, mensagensDinamicas } from '../i18n/idioma.ts'
import type { Card, Coluna, Severidade } from '../api/tipos.ts'
import { autorDe } from './autores.ts'

export const NOME_SEVERIDADE: Record<Severidade, string> = mensagensDinamicas(() => ({
  alta: t("comum.bugs.alta.texto"),
  media: t("comum.bugs.media.texto"),
  baixa: t("comum.bugs.baixa.texto"),
}))

export type GrupoDeBugs = 'abertos' | 'testes' | 'resolvidos'

const GRUPO_DA_COLUNA: Record<Coluna, GrupoDeBugs> = mensagensDinamicas(() => ({
  todo: 'abertos',
  doing: 'abertos',
  testing: 'testes',
  done: 'resolvidos',
}))

export function grupoDoBug(card: Card): GrupoDeBugs {
  return GRUPO_DA_COLUNA[card.coluna]
}

/** Imagens de uma colagem (Ctrl+V), como arquivos. */
export function imagensDaAreaDeTransferencia(dados: DataTransfer | null): File[] {
  if (!dados) return []
  return [...dados.items]
    .filter((item) => item.kind === 'file' && item.type.startsWith('image/'))
    .map((item) => item.getAsFile())
    .filter((arquivo): arquivo is File => arquivo !== null)
}

/** Situação do bug em uma linha: quem está com ele e em que ponto. */
export function statusDoBug(card: Card): string {
  const agente = card.agente_atual ? ` · ${autorDe(card.agente_atual).nome}` : ''
  switch (card.coluna) {
    case 'todo':
      return t("comum.bugs.livreParaPegar.texto")
    case 'doing':
      return t("comum.bugs.emAndamento.texto", { p0: agente })
    case 'testing':
      return t("comum.bugs.emTestes.texto", { p0: agente })
    default:
      return t("comum.concluido.texto")
  }
}
