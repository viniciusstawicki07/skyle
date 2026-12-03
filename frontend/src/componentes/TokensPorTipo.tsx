// SPDX-License-Identifier: AGPL-3.0-or-later
import { t } from '../i18n/idioma.ts'
// Tokens de um grupo por tipo (entrada nova, saída, raciocínio, cache lido, cache
// criado) e o custo equivalente em API. Nunca mostra um "total" misturado.

import type { TokensUso } from '../api/tipos.ts'
import { TIPOS_TABELA, custoEmDolares, tokensCompletos, tokensCurtos } from '../util/uso.ts'

interface TokensPorTipoProps {
  tokens: TokensUso
  rotulo: string
}

export function TokensPorTipo({ tokens, rotulo }: TokensPorTipoProps) {
  return (
    <dl className="tokens-por-tipo" aria-label={rotulo}>
      {TIPOS_TABELA.map((tipo) => (
        <div key={tipo.campo}>
          <dt>{tipo.nome}</dt>
          <dd title={tokensCompletos(tokens[tipo.campo])}>{tokensCurtos(tokens[tipo.campo])}</dd>
        </div>
      ))}
      <div>
        <dt>{t("comum.custoEquivalenteEmApi.texto")}</dt>
        <dd>
          {tokens.mensagens === 0 ? '—' : custoEmDolares(tokens.custo)}
          {tokens.tokens_sem_preco > 0 && (
            <span className="tokens-por-tipo__nota">{t("frases.tokensPorTipo.tokensSemPrecoForaDoCusto", { tokensCurtostokenssempreco: tokensCurtos(tokens.tokens_sem_preco), valor: tokens.modelos_sem_preco.join(', ') })}</span>
          )}
        </dd>
      </div>
    </dl>
  )
}

/** Aviso fixo junto de todo custo. */
export function AvisoCusto() {
  return (
    <p className="texto-apoio aviso-custo">
      {t("componentes.tokensPorTipo.custoEquivalenteEmApiPelaTabelaDePrecosOficial.texto")}</p>
  )
}
