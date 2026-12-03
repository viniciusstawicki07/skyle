// SPDX-License-Identifier: AGPL-3.0-or-later
import { t, mensagensDinamicas } from '../i18n/idioma.ts'
// Cores de identificação dos workspaces, tiradas dos tokens de docs/marca/.

export const CORES_WORKSPACE = mensagensDinamicas(() => ([
  { nome: t("comum.workspaces.turquesa.texto"), valor: '#2BB7A8' },
  { nome: t("comum.workspaces.verde.texto"), valor: '#86CF6E' },
  { nome: t("comum.workspaces.ceu.texto"), valor: '#DDEFF4' },
  { nome: t("comum.workspaces.turquesaProfundo.texto"), valor: '#0F3F3A' },
  { nome: t("comum.workspaces.pedra.texto"), valor: '#8E99A7' },
] as const))
