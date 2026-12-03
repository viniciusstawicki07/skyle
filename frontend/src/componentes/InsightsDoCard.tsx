// SPDX-License-Identifier: AGPL-3.0-or-later
import { t } from '../i18n/idioma.ts'
// Selo no detalhe do card (fase 14): aparece quando o card disparou um insight de uso.

import { api } from '../api/cliente.ts'
import type { Insight } from '../api/tipos.ts'
import { useRecurso } from '../api/useRecurso.ts'
import { SeloSeveridade } from './PainelInsights.tsx'

const buscar = (chave: string, sinal: AbortSignal): Promise<Insight[]> => api.insights({ card_id: Number(chave) }, sinal)

export function InsightsDoCard({ cardId }: { cardId: number }) {
  const [recurso] = useRecurso(String(cardId), buscar)
  if (recurso.estado !== 'pronto' || recurso.dados.length === 0) return null
  return (
    <section className="insights-do-card" aria-label={t("componentes.insightsDoCard.insightsDoCard.texto")}>
      <div className="rotulo-secao">{t("comum.insights.texto")}</div>
      <ul className="insights-do-card__lista">
        {recurso.dados.map((insight) => (
          <li key={insight.id} className="insights-do-card__item" title={insight.explicacao}>
            <SeloSeveridade severidade={insight.severidade} />
            <span className="insights-do-card__titulo">{insight.titulo}</span>
            <span className="mono texto-apoio">{insight.valor}</span>
          </li>
        ))}
      </ul>
    </section>
  )
}
