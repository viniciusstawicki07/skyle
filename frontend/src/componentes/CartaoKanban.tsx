// SPDX-License-Identifier: AGPL-3.0-or-later
import { t } from '../i18n/idioma.ts'
import type { Card, Coluna, PresencaAgente } from '../api/tipos.ts'
import { useNomeDoComponente } from '../util/componentes.ts'
import { COLUNAS } from '../util/kanban.ts'
import { tempoRelativo } from '../util/tempo.ts'
import { autorDe } from '../util/autores.ts'
import { LinhaPresenca } from './PresencaAgentes.tsx'
import { PilhaAutores } from './SeloAutor.tsx'
import { ChipComponente } from './VersoesComponentes.tsx'

interface CartaoKanbanProps {
  card: Card
  /** Nome do marco do card, quando houver. */
  marco?: string | null
  presencas?: PresencaAgente[]
  movido?: 'a' | 'b' | null
  arrastando?: boolean
  recolhido?: boolean
  aoAlternarRecolhimento?: () => void
  aoMover?: (coluna: Coluna) => void
  aoDetalhar?: () => void
}

function ultimaMudanca(card: Card): string {
  return card.concluido_em ?? card.em_testes_em ?? card.iniciado_em ?? card.criado_em
}

function nomes(atores: Card['autor'][]): string {
  return atores.map((ator) => autorDe(ator).nome).join(', ')
}

function MarcoDoCard({ nome }: { nome: string }) {
  return (
    <span className="kanban-card__marco" title={t('componentes.cartaoKanban.marco', { nome })}>
      <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
        <path d="M5 21V4M5 4h11l-2 4 2 4H5" />
      </svg>
      <span>{nome}</span>
    </span>
  )
}

/** Cartão do kanban: conteúdo, nota do agente, CHANGELOG, marco, autoria e participantes. */
export function CartaoKanban({
  card,
  marco = null,
  presencas,
  movido = null,
  arrastando = false,
  recolhido = false,
  aoAlternarRecolhimento,
  aoMover,
  aoDetalhar,
}: CartaoKanbanProps) {
  const indice = COLUNAS.findIndex((coluna) => coluna.id === card.coluna)
  const anterior = COLUNAS[indice - 1]
  const proxima = COLUNAS[indice + 1]
  const componente = useNomeDoComponente(card.componente_id)
  const classes = ['kanban-card']
  if (movido) classes.push(`kanban-card--movido-${movido}`)
  if (arrastando) classes.push('kanban-card--arrastando')
  if (recolhido) classes.push('kanban-card--recolhido')
  const participantes = [...new Set(card.participantes ?? [])]
  const quem = [...new Set([card.autor, ...participantes])]
  const quando = <time className="kanban-card__quando" dateTime={ultimaMudanca(card)}>{tempoRelativo(ultimaMudanca(card))}</time>

  return (
    <article className={classes.join(' ')} aria-label={`#${card.numero} ${card.titulo}`}>
      <div className="kanban-card__topo">
        <span className="mono kanban-card__numero">#{card.numero}</span>
        <span className={`etiqueta-tipo etiqueta-tipo--${card.tipo}`}>{card.tipo}</span>
        {!recolhido && card.changelog_linha && <span className="etiqueta etiqueta--ok">CHANGELOG</span>}
        {!recolhido && <ChipComponente nome={componente} />}
        {!recolhido && marco && <MarcoDoCard nome={marco} />}
        {aoAlternarRecolhimento && (
          <button
            type="button"
            className="kanban-card__recolher"
            aria-label={t("componentes.cartaoKanban.card.texto", { p0: recolhido ? t("componentes.cartaoKanban.expandir.texto") : t("componentes.cartaoKanban.recolher.texto"), p1: card.numero })}
            aria-expanded={!recolhido}
            title={t("componentes.cartaoKanban.card.comValores", { p0: recolhido ? t("componentes.cartaoKanban.expandir.texto") : t("componentes.cartaoKanban.recolher.texto") })}
            onPointerDown={(evento) => evento.stopPropagation()}
            onKeyDown={(evento) => {
              if (evento.key === ' ' || evento.key === 'Enter') evento.stopPropagation()
            }}
            onClick={(evento) => {
              evento.stopPropagation()
              aoAlternarRecolhimento()
            }}
          >
            <svg width="16" height="16" viewBox="0 0 16 16" fill="none" aria-hidden="true">
              <path d="m4 6 4 4 4-4" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" />
            </svg>
          </button>
        )}
      </div>
      <div className="kanban-card__titulo">{card.titulo}</div>
      {!recolhido && card.descricao && <div className="kanban-card__descricao">{card.descricao}</div>}
      {!recolhido && card.nota_agente && <div className="kanban-card__nota">{card.nota_agente}</div>}
      {!recolhido && card.passos.length > 0 && (
        <div className="kanban-card__passos" aria-label={t("componentes.cartaoKanban.dePassosConcluidos.texto", { p0: card.passos.filter((passo) => passo.concluido).length, p1: card.passos.length })}>
          <svg width="14" height="14" viewBox="0 0 16 16" fill="none" aria-hidden="true">
            <path d="m3 8 3.2 3.2L13 4.5" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
          <span>{t("frases.cartaoKanban.passos", { length: card.passos.filter((passo) => passo.concluido).length, length2: card.passos.length })}</span>
        </div>
      )}
      {!recolhido && presencas && <LinhaPresenca card={card} presencas={presencas} />}
      {!recolhido && card.changelog_linha && <code className="kanban-card__changelog">{card.changelog_linha}</code>}
      {!recolhido && (
        <div className="kanban-card__autoria">
          <span className="kanban-card__autoria-parte">
            <span className="kanban-card__rotulo">{t('componentes.atoresCard.criadoPor.texto')}</span>
            <PilhaAutores atores={[card.autor]} rotulo={t('componentes.cartaoKanban.criadoPor', { nome: autorDe(card.autor).nome })} />
          </span>
          <span className="kanban-card__autoria-parte">
            <span className="kanban-card__rotulo">{t('componentes.atoresCard.trabalharam.texto')}</span>
            {participantes.length > 0
              ? <PilhaAutores atores={participantes} rotulo={t('componentes.cartaoKanban.trabalharam', { nomes: nomes(participantes) })} />
              : <span>{t('componentes.cartaoKanban.ninguemAinda')}</span>}
          </span>
        </div>
      )}
      <div className="kanban-card__rodape">
        {!recolhido && quando}
        {recolhido && (
          <span className="kanban-card__resumo">
            {marco && <MarcoDoCard nome={marco} />}
            <PilhaAutores
              atores={quem}
              rotulo={participantes.length > 0
                ? t('componentes.cartaoKanban.criadoPorETrabalharam', { nome: autorDe(card.autor).nome, nomes: nomes(participantes) })
                : t('componentes.cartaoKanban.criadoPor', { nome: autorDe(card.autor).nome })}
            />
            {quando}
          </span>
        )}
        {(aoDetalhar || aoMover) && (
          <span className="kanban-card__acoes">
            {aoDetalhar && (
              <button
                type="button"
                className="kanban-card__detalhe"
                aria-label={t("componentes.cartaoKanban.abrirDetalhesDoCard.texto", { p0: card.numero })}
                onPointerDown={(evento) => evento.stopPropagation()}
                onKeyDown={(evento) => {
                  if (evento.key === ' ' || evento.key === 'Enter') evento.stopPropagation()
                }}
                onClick={aoDetalhar}
              >
                {t("componentes.cartaoKanban.detalhes.texto")}</button>
            )}
            {aoMover && (
              <span className="kanban-card__setas">
                {anterior && (
                  <button
                    type="button"
                    className="kanban-card__seta"
                    aria-label={t("componentes.cartaoKanban.moverPara.texto", { p0: card.numero, p1: anterior.nome })}
                    onPointerDown={(evento) => evento.stopPropagation()}
                    onClick={() => aoMover(anterior.id)}
                  >
                    ‹
                  </button>
                )}
                {proxima && (
                  <button
                    type="button"
                    className="kanban-card__seta kanban-card__seta--proxima"
                    aria-label={t("componentes.cartaoKanban.moverPara.texto", { p0: card.numero, p1: proxima.nome })}
                    onPointerDown={(evento) => evento.stopPropagation()}
                    onClick={() => aoMover(proxima.id)}
                  >
                    ›
                  </button>
                )}
              </span>
            )}
          </span>
        )}
      </div>
    </article>
  )
}
