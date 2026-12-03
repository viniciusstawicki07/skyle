// SPDX-License-Identifier: AGPL-3.0-or-later
import { Fragment, type ReactNode } from 'react'
import { partesDaMensagem, useIdioma, type ChaveMensagem } from './idioma.ts'

/** Frase inteira com links, valores em destaque ou código como parâmetros seguros. */
export function Mensagem({ chave, parametros = {} }: {
  chave: ChaveMensagem
  parametros?: Record<string, ReactNode>
}) {
  useIdioma()
  return <>{partesDaMensagem(chave, parametros).map((parte, indice) =>
    <Fragment key={indice}>{parte as ReactNode}</Fragment>)}</>
}
