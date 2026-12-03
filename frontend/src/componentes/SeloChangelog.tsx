// SPDX-License-Identifier: AGPL-3.0-or-later
import { t, mensagensDinamicas } from '../i18n/idioma.ts'
// Selo da verificação do CHANGELOG: verde (em dia), amarelo (avisos),
// vermelho (erro de versão, formato ou tag) e cinza (sem CHANGELOG).

import type { SeloChangelog as Selo } from '../api/tipos.ts'

const TEXTO_DO_SELO: Record<Selo, string> = mensagensDinamicas(() => ({
  verde: t("comum.changelogEmDia.texto"),
  amarelo: t("componentes.seloChangelog.changelogComAvisos.texto"),
  vermelho: t("componentes.seloChangelog.changelogComErro.texto"),
  cinza: t("componentes.seloChangelog.semChangelog.texto"),
}))

export function SeloChangelog({ selo, grande = false }: { selo: Selo | null | undefined; grande?: boolean }) {
  if (!selo) return null
  return (
    <span className={`selo-changelog selo-changelog--${selo}${grande ? ' selo-changelog--grande' : ''}`}>
      <span className="selo-changelog__ponto" aria-hidden="true" />
      {TEXTO_DO_SELO[selo]}
    </span>
  )
}
