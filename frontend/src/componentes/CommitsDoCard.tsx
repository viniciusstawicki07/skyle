// SPDX-License-Identifier: AGPL-3.0-or-later
import { t } from '../i18n/idioma.ts'
// Commits que citam o card (`#N` na mensagem), no detalhe do card e do bug.

import { api } from '../api/cliente.ts'
import type { CommitDoCard } from '../api/tipos.ts'
import { useRecurso } from '../api/useRecurso.ts'
import { tempoRelativo } from '../util/tempo.ts'

const buscar = (chave: string, sinal: AbortSignal): Promise<CommitDoCard[]> =>
  api.commitsDoCard(Number(chave), sinal)

export function CommitsDoCard({ cardId }: { cardId: number }) {
  const [recurso] = useRecurso(String(cardId), buscar)

  if (recurso.estado !== 'pronto' || recurso.dados.length === 0) return null
  return (
    <section className="commits-do-card" aria-label={t("componentes.commitsDoCard.commitsLigados.texto")}>
      <div className="rotulo-secao">{t("comum.commits.texto")}</div>
      <ul>
        {recurso.dados.map((commit) => (
          <li key={commit.hash}>
            <span className="mono commits__hash" title={commit.hash}>{commit.hash_curto}</span>
            <span className="commits-do-card__titulo">{commit.titulo}</span>
            <span className="texto-apoio">
              {commit.autor} · {tempoRelativo(commit.em)}
            </span>
          </li>
        ))}
      </ul>
    </section>
  )
}
