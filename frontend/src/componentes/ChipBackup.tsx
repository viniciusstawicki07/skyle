// SPDX-License-Identifier: AGPL-3.0-or-later
import { Mensagem } from '../i18n/Mensagem.tsx'
import { t } from '../i18n/idioma.ts'
// Aviso discreto na home quando o último backup falhou ou tem mais de 48 h.

import { api } from '../api/cliente.ts'
import type { EstadoBackup } from '../api/tipos.ts'
import { useRecurso } from '../api/useRecurso.ts'

const buscar = (_chave: string, sinal: AbortSignal): Promise<EstadoBackup> => api.backup(sinal)

export function ChipBackup({ aoAbrir }: { aoAbrir: () => void }) {
  const [recurso] = useRecurso('backup', buscar)
  if (recurso.estado !== 'pronto' || !recurso.dados.alerta) return null
  return (
    <button type="button" className="chip-backup" onClick={aoAbrir} title={t("comum.abrirConfiguracoesBackup.texto")}><Mensagem chave="frases.chipBackup.backup" parametros={{ destaque: <span aria-hidden="true">!</span>, alerta: recurso.dados.alerta }} /></button>
  )
}
