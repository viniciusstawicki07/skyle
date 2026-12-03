// SPDX-License-Identifier: AGPL-3.0-or-later
import { t } from '../i18n/idioma.ts'
// Faixa da linha do tempo de uma sessão nas quatro partes (fase 15): cada trecho com
// largura proporcional à duração; as pausas (acima de 30 min) ganham uma largura fixa
// e curta, para que uma conversa retomada dias depois não esmague o resto.

import type { TrechoTempo } from '../api/tipos.ts'
import { type BlocoFaixa, blocosDaFaixa, duracao } from '../util/tempoTarefas.ts'

export function FaixaTempo({ trechos }: { trechos: TrechoTempo[] }) {
  const blocos = blocosDaFaixa(trechos)
  if (blocos.length === 0) return <p className="texto-apoio">{t("componentes.faixaTempo.semTrechosDeTempoNestaSessao.texto")}</p>
  const ativos = blocos.filter((bloco) => bloco.parte !== 'pausa').reduce((soma, bloco) => soma + bloco.segundos, 0)
  const pausas = blocos.filter((bloco) => bloco.parte === 'pausa').length
  // Cada pausa ocupa 2% da faixa; o resto se divide pelo tempo ativo.
  const espacoPausas = Math.min(pausas * 2, 30)
  const largura = (bloco: BlocoFaixa) =>
    bloco.parte === 'pausa' ? espacoPausas / pausas : ativos > 0 ? (bloco.segundos / ativos) * (100 - espacoPausas) : 0
  return (
    <div
      className="faixa-tempo"
      role="img"
      aria-label={t("componentes.faixaTempo.linhaDoTempoEmBlocosAtivosEPausasDe.texto", { p0: blocos.length, p1: duracao(ativos), p2: pausas })}
    >
      {blocos.map((bloco, indice) => (
        <span
          key={indice}
          className={`faixa-tempo__bloco tempo-${bloco.parte}`}
          style={{ width: `${largura(bloco)}%` }}
          title={bloco.titulo}
        />
      ))}
    </div>
  )
}
