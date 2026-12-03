// SPDX-License-Identifier: AGPL-3.0-or-later
import { Mensagem } from '../i18n/Mensagem.tsx'
import { t } from '../i18n/idioma.ts'
// Barra horizontal das quatro partes do tempo (fase 15): modelo pensando, ferramentas e
// esperando você somam o tempo ativo; a pausa (acima de 30 min) aparece à parte.

import type { FerramentaTempo, TempoComponente, TempoPartes } from '../api/tipos.ts'
import { PARTES_ATIVAS, duracao, fracaoDaParte, motivosDaEspera, nomeDaFerramenta } from '../util/tempoTarefas.ts'

interface BarraTempoProps {
  partes: TempoPartes
  rotulo: string
  /** Tempo de relógio (iniciado → em testes), quando faz sentido. */
  relogio?: number | null
}

export function BarraTempo({ partes, rotulo, relogio }: BarraTempoProps) {
  const descricao = PARTES_ATIVAS.map(
    (parte) => `${parte.nome} ${duracao(partes[parte.campo])} (${Math.round(fracaoDaParte(partes, parte.campo) * 100)}%)`,
  ).join(', ')
  const motivos = motivosDaEspera(partes)
  return (
    <div className="barra-tempo">
      <div className="barra-tempo__totais">
        {relogio !== undefined && (
          <span><Mensagem chave="frases.barraTempo.relogio" parametros={{ destaque: <strong>{duracao(relogio)}</strong> }} /></span>
        )}
        <span><Mensagem chave="frases.barraTempo.ativo" parametros={{ destaque: <strong>{duracao(partes.ativo)}</strong> }} /></span>
        {partes.pausa > 0 && (
          <span className="texto-apoio">{t("frases.barraTempo.pausasForaDoAtivo", { duracaopausa: duracao(partes.pausa) })}</span>
        )}
      </div>
      <div className="barra-tempo__trilho" role="img" aria-label={`${rotulo}: ${descricao}`}>
        {PARTES_ATIVAS.map((parte) => {
          const fracao = fracaoDaParte(partes, parte.campo)
          return fracao > 0 ? (
            <span key={parte.campo} className={`barra-tempo__parte ${parte.classe}`} style={{ width: `${fracao * 100}%` }} />
          ) : null
        })}
      </div>
      <dl className="barra-tempo__legenda">
        {PARTES_ATIVAS.map((parte) => (
          <div key={parte.campo}>
            <dt>
              <span className={`barra-tempo__marca ${parte.classe}`} aria-hidden="true" />
              {parte.nome}
            </dt>
            <dd>
              {duracao(partes[parte.campo])} · {Math.round(fracaoDaParte(partes, parte.campo) * 100)}%
            </dd>
          </div>
        ))}
      </dl>
      {motivos && <p className="texto-apoio barra-tempo__motivos">{t("frases.barraTempo.esperandoVoce", { motivos: motivos })}</p>}
    </div>
  )
}

/** Ferramentas (e executáveis) que mais somaram tempo. */
export function FerramentasTempo({ ferramentas, rotulo }: { ferramentas: FerramentaTempo[]; rotulo: string }) {
  if (ferramentas.length === 0) return null
  return (
    <ol className="ferramentas-tempo" aria-label={rotulo}>
      {ferramentas.map((item) => (
        <li key={`${item.ferramenta}-${item.executavel}`}>
          <span className="ferramentas-tempo__nome">{nomeDaFerramenta(item.ferramenta, item.executavel)}</span>
          <span className="ferramentas-tempo__valor">
            {duracao(item.segundos)} · {item.vezes}×
          </span>
        </li>
      ))}
    </ol>
  )
}

/** Tempo ativo por componente (multirepo), com a parte do modelo. */
export function TempoPorComponente({ itens, rotulo }: { itens: TempoComponente[] | undefined; rotulo: string }) {
  if (!itens || itens.length === 0) return null
  return (
    <ul className="ferramentas-tempo" aria-label={rotulo}>
      {itens.map((item) => (
        <li key={item.componente_id ?? 'sem'}>
          <span className="ferramentas-tempo__nome">
            <span className="etiqueta-componente">{item.nome}</span>
          </span>
          <span className="ferramentas-tempo__valor">{t("frases.barraTempo.modelo", { duracaoativo: duracao(item.partes.ativo), valor: Math.round(fracaoDaParte(item.partes, 'modelo') * 100) })}</span>
        </li>
      ))}
    </ul>
  )
}
