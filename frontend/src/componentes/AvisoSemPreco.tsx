// SPDX-License-Identifier: AGPL-3.0-or-later
import { t } from '../i18n/idioma.ts'
import type { MouseEvent } from 'react'
// Linha de aviso das Estatísticas (fase 23, #131): os modelos sem preço ficam fora do
// custo, com o atalho para Configurações › Preços.

/** Leva à seção de preços sem recarregar a página (o roteador escuta o popstate). */
function abrirPrecos(evento: MouseEvent<HTMLAnchorElement>) {
  if (evento.button !== 0 || evento.metaKey || evento.ctrlKey || evento.shiftKey || evento.altKey) return
  evento.preventDefault()
  window.history.pushState(null, '', '/configuracoes/precos')
  window.dispatchEvent(new PopStateEvent('popstate'))
}

export function AvisoSemPreco({ modelos }: { modelos: string[] }) {
  if (modelos.length === 0) return null
  return (
    <p className="aviso-sem-preco" role="note">
      {t('estatisticas.modelosSemPreco', { count: modelos.length, modelos: modelos.join(', ') })}{' '}
      <a href="/configuracoes/precos" onClick={abrirPrecos}>{t('estatisticas.cadastrarPrecos')}</a>
    </p>
  )
}
