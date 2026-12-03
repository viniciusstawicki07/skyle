// SPDX-License-Identifier: AGPL-3.0-or-later
import { t } from '../i18n/idioma.ts'
// Descrição e passos de um card, usados ao criar (kanban) e ao editar (detalhe do card).
// Os passos vão um por linha: até 7, cada um com até 120 caracteres, como no MCP.

import { useId } from 'react'
import { LIMITE_PASSOS, LIMITE_TEXTO_PASSO, passosDoTexto } from '../util/kanban.ts'

interface CamposDoCardProps {
  descricao: string
  passos: string
  aoMudarDescricao: (valor: string) => void
  aoMudarPassos: (valor: string) => void
}

/** Descrição e checklist; avisa quando os passos passam do limite. */
export function CamposDoCard({ descricao, passos, aoMudarDescricao, aoMudarPassos }: CamposDoCardProps) {
  const ajuda = useId()
  const lista = passosDoTexto(passos)
  const longos = lista.filter((passo) => passo.length > LIMITE_TEXTO_PASSO).length
  const problema =
    lista.length > LIMITE_PASSOS
      ? t("componentes.camposDoCard.atePassosAgora.texto", { p0: LIMITE_PASSOS, p1: lista.length })
      : longos > 0
        ? t("componentes.camposDoCard.cadaPassoTemAteCaracteres.texto", { p0: LIMITE_TEXTO_PASSO })
        : null
  return (
    <>
      <label className="campos-card__campo">
        {t("comum.descricao.texto")}<textarea rows={3} value={descricao} onChange={(evento) => aoMudarDescricao(evento.target.value)} />
      </label>
      <label className="campos-card__campo">
        {t("componentes.camposDoCard.passosUmPorLinhaOpcional.texto")}<textarea rows={3} aria-describedby={ajuda} value={passos} onChange={(evento) => aoMudarPassos(evento.target.value)} />
      </label>
      <p id={ajuda} className={problema ? 'aviso-erro' : 'texto-apoio'}>
        {problema ?? t("componentes.camposDoCard.dePassosViramAChecklistDoCard.texto", { p0: lista.length, p1: LIMITE_PASSOS })}
      </p>
    </>
  )
}
