// SPDX-License-Identifier: AGPL-3.0-or-later
import { t } from '../i18n/idioma.ts'
import type { Ator, Card } from '../api/tipos.ts'
import { autorDe } from '../util/autores.ts'
import { SeloAutor } from './SeloAutor.tsx'

/** Identifica a autoria original e os agentes que deixaram evidência de trabalho. */
export function AtoresCard({ card, className = '' }: { card: Pick<Card, 'autor' | 'participantes'>; className?: string }) {
  const participantes = [...new Set(card.participantes ?? [])]
  const nomes = participantes.map((ator: Ator) => autorDe(ator).nome)

  return (
    <div
      role="group"
      className={['atores-card', className].filter(Boolean).join(' ')}
      aria-label={t("componentes.atoresCard.criadoPorTrabalharam.texto", { p0: autorDe(card.autor).nome, p1: nomes.join(', ') || t("componentes.atoresCard.semTrabalhoRegistrado.texto") })}
    >
      <div className="atores-card__linha">
        <span className="atores-card__rotulo">{t("componentes.atoresCard.criadoPor.texto")}</span>
        <SeloAutor ator={card.autor} />
      </div>
      <div className="atores-card__linha">
        <span className="atores-card__rotulo">{t("componentes.atoresCard.trabalharam.texto")}</span>
        {participantes.length > 0 ? (
          <span className="atores-card__lista">
            {participantes.map((ator) => <SeloAutor key={ator} ator={ator} />)}
          </span>
        ) : (
          <span className="texto-apoio">{t("componentes.atoresCard.aindaNaoHaTrabalhoDeAgenteRegistrado.texto")}</span>
        )}
      </div>
    </div>
  )
}
