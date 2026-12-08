// SPDX-License-Identifier: AGPL-3.0-or-later
import { t, mensagensDinamicas } from '../i18n/idioma.ts'
import type { Card, PresencaAgente } from '../api/tipos.ts'
import { presencaDoCard, presencasDoProjeto } from '../util/presenca.ts'
import { tempoRelativo } from '../util/tempo.ts'

const NOME_AGENTE: Record<PresencaAgente['agente'], string> = mensagensDinamicas(() => ({
  claude: t("comum.claude.texto"),
  codex: t("comum.codex.texto"),
  antigravity: t("comum.antigravity.texto"),
}))

function nomeAgente(agente: PresencaAgente['agente']): string {
  return NOME_AGENTE[agente]
}

const CHAMADA_MCP: Record<string, string> = mensagensDinamicas(() => ({ skyle_start: t("componentes.presencaAgentes.cardIniciado.texto"), skyle_passo: t("componentes.presencaAgentes.passoConcluido.texto") }))

function detalhe(presenca: PresencaAgente): string {
  // Sem hooks, o sinal vem da última chamada MCP do agente no card.
  if (presenca.evento === 'MCP') return t("componentes.presencaAgentes.viaMcp.texto", { p0: CHAMADA_MCP[presenca.ferramenta ?? ''] ?? t('comum.chamada') })
  return [presenca.ferramenta, presenca.arquivo].filter(Boolean).join(' · ')
}

function tempoPresenca(em: string): string {
  const segundos = Math.max(1, Math.floor((Date.now() - Date.parse(em)) / 1_000))
  return segundos < 120 ? t("componentes.presencaAgentes.haS.texto", { p0: segundos }) : tempoRelativo(em)
}

export function LinhaPresenca({ card, presencas }: { card: Card; presencas: PresencaAgente[] }) {
  const sinal = presencaDoCard(card, presencas)
  if (!sinal) return null
  const agente = nomeAgente(sinal.agente)
  const info = detalhe(sinal)
  const semSinal = sinal.evento === ''

  return (
    <div
      className={`kanban-card__presenca kanban-card__presenca--${sinal.agente} kanban-card__presenca--${sinal.ativa ? 'ativa' : 'parada'}`}
      title={info ? `${agente} · ${info}` : `${agente} · ${sinal.ativa ? t('comum.trabalhando') : t('comum.parado')}`}
    >
      <span className="kanban-card__presenca-ponto" aria-hidden="true" />
      <strong>{agente}</strong>
      <span>{sinal.ativa ? t('comum.trabalhando') : t('comum.parado')}</span>
      {semSinal ? (
        <span className="kanban-card__presenca-detalhe">{t("comum.semSinalRecente.texto")}</span>
      ) : (
        <>
          {info && <span className="kanban-card__presenca-detalhe">{info}</span>}
          <time dateTime={sinal.em}>· {tempoPresenca(sinal.em)}</time>
        </>
      )}
    </div>
  )
}

/** Anel low-poly discreto que situa as sessões recentes ao redor da ilha. */
export function OrbitaPresencas({ projetoId, presencas }: { projetoId: number; presencas: PresencaAgente[] }) {
  const itens = presencasDoProjeto(presencas, projetoId)
  if (itens.length === 0) return null

  return (
    <span className="presenca-orbita">
      <svg className="presenca-orbita__anel" viewBox="0 0 220 150" preserveAspectRatio="none" aria-hidden="true">
        <path d="M13 75 28 40 63 19 110 12 157 19 192 40 207 75 192 110 157 131 110 138 63 131 28 110Z" />
      </svg>
      {itens.filter((item) => item.ativa).map((item, indice) => (
        <span
          key={`orbita:${item.projeto_id}:${item.agente}:${indice}`}
          className={`presenca-orbita__trajetoria presenca-orbita__trajetoria--${item.agente}`}
          aria-hidden="true"
        >
          <span className="presenca-orbita__satelite" />
        </span>
      ))}
      {itens.map((item, indice) => (
        <span
          key={`${item.projeto_id}:${item.agente}:${indice}`}
          className={`presenca-orbita__marcador presenca-orbita__marcador--${item.agente} presenca-orbita__marcador--${item.ativa ? 'ativa' : 'parada'}`}
          title={`${nomeAgente(item.agente)} · ${item.ativa ? t('comum.trabalhando') : t('comum.parado')}${detalhe(item) ? ` · ${detalhe(item)}` : ''}`}
        >
          <span className="presenca-orbita__ponto" aria-hidden="true" />
          <span>{nomeAgente(item.agente)} · {item.ativa ? t('comum.trabalhando') : t('comum.parado')}</span>
          {item.ativa && <time dateTime={item.em}>· {tempoPresenca(item.em)}</time>}
        </span>
      ))}
    </span>
  )
}
