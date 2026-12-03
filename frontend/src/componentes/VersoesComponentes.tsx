// SPDX-License-Identifier: AGPL-3.0-or-later
import { t } from '../i18n/idioma.ts'
// Versões dos componentes lado a lado (fase 15), com o selo do CHANGELOG de cada um:
// "backend 1.3.0 · frontend 1.2.0". Só aparece em projeto com mais de um componente.

import type { Resumo } from '../api/tipos.ts'
import { SeloChangelog } from './SeloChangelog.tsx'

export function VersoesComponentes({ versoes }: { versoes: Resumo['versoes'] }) {
  if (!versoes || versoes.length < 2) return null
  const texto = versoes.map((item) => `${item.nome} ${item.versao ?? t("comum.semVersao.texto")}`).join(' · ')
  return (
    <section className="painel-branco versoes-componentes" aria-label={t("componentes.versoesComponentes.versoesDosComponentes.texto")}>
      <div className="rotulo-secao">{t("comum.componentes.texto")}</div>
      <p className="versoes-componentes__linha mono">{texto}</p>
      <ul className="versoes-componentes__lista">
        {versoes.map((item) => (
          <li key={item.componente_id}>
            <span className="etiqueta-componente">{item.nome}</span>
            <span className="mono">{item.versao ?? '—'}</span>
            <SeloChangelog selo={item.selo_changelog} />
          </li>
        ))}
      </ul>
    </section>
  )
}

/** Chip do componente de um card ou commit. */
export function ChipComponente({ nome }: { nome: string | null | undefined }) {
  if (!nome) return null
  return <span className="etiqueta-componente" title={t("componentes.versoesComponentes.componente.texto", { p0: nome })}>{nome}</span>
}
