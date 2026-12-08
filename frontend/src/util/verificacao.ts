// SPDX-License-Identifier: AGPL-3.0-or-later
import { t } from '../i18n/idioma.ts'
// Texto pronto para o agente corrigir o CHANGELOG, a partir das verificações.

import type { ResultadoVerificacao, Verificacao } from '../api/tipos.ts'

/** Verificações com aviso ou erro (as que pedem correção). */
export function pendencias(resultado: ResultadoVerificacao): Verificacao[] {
  return resultado.verificacoes.filter((v) => v.estado === 'aviso' || v.estado === 'erro')
}

/** "Corrija o CHANGELOG deste projeto: <itens>. Siga as regras deste repositório." */
export function pedidoParaOAgente(resultado: ResultadoVerificacao): string {
  const itens = pendencias(resultado).map((verificacao) => {
    // Itens informativos (histórico, branch) não pedem correção.
    const detalhes = verificacao.itens.filter((item) => !item.grupo).map((item) => item.texto)
    const mensagem = verificacao.mensagem.replace(/\.$/, '')
    return detalhes.length > 0 ? `${mensagem} (${detalhes.join('; ')})` : mensagem
  })
  return t("comum.verificacao.corrijaOChangelogDesteProjetoSigaAsRegrasDeste.texto", { p0: itens.join('; ') })
}
