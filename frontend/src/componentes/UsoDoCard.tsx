// SPDX-License-Identifier: AGPL-3.0-or-later
import { t } from '../i18n/idioma.ts'
// Tokens do card (todo o histórico) por tipo e por agente, com o custo equivalente
// em API, e o tempo do card nas quatro partes (fase 15), no detalhe do card e do bug.
// Some quando o card ainda não tem uso nem tempo.

import { api } from '../api/cliente.ts'
import type { UsoDoCard as Uso } from '../api/tipos.ts'
import { useRecurso } from '../api/useRecurso.ts'
import { NOME_AGENTE } from '../util/uso.ts'
import { BarraTempo, FerramentasTempo, TempoPorComponente } from './BarraTempo.tsx'
import { AvisoCusto, TokensPorTipo } from './TokensPorTipo.tsx'

const buscar = (chave: string, sinal: AbortSignal): Promise<Uso> => api.usoDoCard(Number(chave), sinal)

export function UsoDoCard({ cardId }: { cardId: number }) {
  const [recurso] = useRecurso(String(cardId), buscar)

  if (recurso.estado !== 'pronto') return null
  const { total, por_agente: porAgente, tempo } = recurso.dados
  const temTempo = tempo !== undefined && tempo.partes.ativo + tempo.partes.pausa > 0
  if (total.mensagens === 0 && !temTempo) return null
  const agentes = Object.entries(porAgente)
  const agentesTempo = tempo ? Object.entries(tempo.por_agente) : []
  return (
    <div className="uso-do-card__grupo">
      {temTempo && tempo && (
        <section className="uso-do-card" aria-label={t("componentes.usoDoCard.tempoDoCard.texto")}>
          <div className="rotulo-secao">{t("comum.tempo.texto")}</div>
          <BarraTempo partes={tempo.partes} relogio={tempo.relogio} rotulo={t("componentes.usoDoCard.tempoDoCard.texto")} />
          {agentesTempo.length > 1 &&
            agentesTempo.map(([agente, partes]) => (
              <div key={agente} className="uso-do-card__agente">
                <div className="uso-do-card__nome">{NOME_AGENTE[agente] ?? agente}</div>
                <BarraTempo partes={partes} rotulo={t("componentes.usoDoCard.tempoDoCardPor.texto", { p0: NOME_AGENTE[agente] ?? agente })} />
              </div>
            ))}
          {(tempo.por_componente?.length ?? 0) > 0 && (
            <div className="uso-do-card__agente">
              <div className="uso-do-card__nome">{t("componentes.usoDoCard.porComponente.texto")}</div>
              <TempoPorComponente itens={tempo.por_componente} rotulo={t("componentes.usoDoCard.tempoDoCardPorComponente.texto")} />
            </div>
          )}
          {tempo.ferramentas.length > 0 && (
            <div className="uso-do-card__agente">
              <div className="uso-do-card__nome">{t("componentes.usoDoCard.ferramentasQueMaisTomaramTempo.texto")}</div>
              <FerramentasTempo ferramentas={tempo.ferramentas} rotulo={t("componentes.usoDoCard.ferramentasDoCardPorTempo.texto")} />
            </div>
          )}
        </section>
      )}
      {total.mensagens > 0 && (
        <section className="uso-do-card" aria-label={t("componentes.usoDoCard.tokensDoCard.texto")}>
          <div className="rotulo-secao">{t("componentes.usoDoCard.tokens.texto")}</div>
          <TokensPorTipo tokens={total} rotulo={t("componentes.usoDoCard.tokensDoCardPorTipo.texto")} />
          {agentes.length > 1 &&
            agentes.map(([agente, tokens]) => (
              <div key={agente} className="uso-do-card__agente">
                <div className="uso-do-card__nome">{NOME_AGENTE[agente] ?? agente}</div>
                <TokensPorTipo tokens={tokens} rotulo={t("componentes.usoDoCard.tokensDoCardPor.texto", { p0: NOME_AGENTE[agente] ?? agente })} />
              </div>
            ))}
          {agentes.length === 1 && (
            <p className="texto-apoio">{t("frases.usoDoCard.todoOUsoEDe", { valor: NOME_AGENTE[agentes[0][0]] ?? agentes[0][0] })}</p>
          )}
          <AvisoCusto />
        </section>
      )}
    </div>
  )
}
