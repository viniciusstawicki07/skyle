// SPDX-License-Identifier: AGPL-3.0-or-later
import { t } from '../i18n/idioma.ts'
// Filtro de período das estatísticas: 7, 14 ou 30 dias, desde o início (nas telas que
// aceitam) ou um intervalo personalizado por data inicial e final (no fuso do navegador).

import { dataLocal, type EscolhaPeriodo } from '../util/uso.ts'

const OPCOES = [7, 14, 30] as const

interface FiltroPeriodoProps {
  escolha: EscolhaPeriodo
  aoMudar: (escolha: EscolhaPeriodo) => void
  /** Mostra "Desde o início" (do primeiro registro até agora). */
  permitirTodo?: boolean
}

export function FiltroPeriodo({ escolha, aoMudar, permitirTodo = false }: FiltroPeriodoProps) {
  const hoje = dataLocal(new Date())
  const personalizado = escolha.tipo === 'personalizado'

  const abrirPersonalizado = () => {
    if (personalizado) return
    const inicio = new Date()
    inicio.setDate(inicio.getDate() - 13)
    aoMudar({ tipo: 'personalizado', de: dataLocal(inicio), ate: hoje })
  }

  return (
    <div className="filtro-periodo">
      <div role="group" aria-label={t("componentes.filtroPeriodo.periodo.texto")} className="filtro-periodo__opcoes">
        {OPCOES.map((dias) => (
          <button
            key={dias}
            type="button"
            aria-pressed={escolha.tipo === 'dias' && escolha.dias === dias}
            onClick={() => aoMudar({ tipo: 'dias', dias })}
          >{t("frases.filtroPeriodo.dias", { dias: dias })}</button>
        ))}
        {permitirTodo && (
          <button type="button" aria-pressed={escolha.tipo === 'todo'} onClick={() => aoMudar({ tipo: 'todo' })}>
            {t("componentes.filtroPeriodo.desdeOInicio.texto")}</button>
        )}
        <button type="button" aria-pressed={personalizado} onClick={abrirPersonalizado}>
          {t("componentes.filtroPeriodo.personalizado.texto")}</button>
      </div>
      {personalizado && (
        <div className="filtro-periodo__datas">
          <label>
            {t("componentes.filtroPeriodo.de.texto")}<input
              type="date"
              value={escolha.de}
              max={hoje}
              onChange={(evento) => aoMudar({ ...escolha, de: evento.target.value })}
            />
          </label>
          <label>
            {t("componentes.filtroPeriodo.ate.texto")}<input
              type="date"
              value={escolha.ate}
              max={hoje}
              onChange={(evento) => aoMudar({ ...escolha, ate: evento.target.value })}
            />
          </label>
        </div>
      )}
    </div>
  )
}
