// SPDX-License-Identifier: AGPL-3.0-or-later
import { t } from '../i18n/idioma.ts'
// Pastas no backup (#124): depois de importar ou restaurar no desktop, o pacote pode
// sugerir as pastas de Configurações › Pastas do Skyle de origem. O servidor já tirou as
// que não existem neste computador e as que não mudariam nada; aqui a pessoa confirma
// antes de qualquer coisa ser gravada.

import { useState } from 'react'
import { api } from '../api/cliente.ts'
import type { PastasDesktop } from '../api/tipos.ts'
import { CAMPOS_PASTAS, esperarReinicio, rotuloDaPasta } from '../util/pastasDesktop.ts'

const VAZIO: PastasDesktop = { raiz_projetos: '', fonte_claude: '', fonte_codex: '', fonte_ai_memory: '', pasta_backup: '' }

interface ConfirmarPastasProps {
  sugeridas: Partial<PastasDesktop>
  /** Chamado depois de usar as pastas (e reiniciar o servidor) ou de recusar. */
  aoTerminar: (usou: boolean) => void
}

export function ConfirmarPastas({ sugeridas, aoTerminar }: ConfirmarPastasProps) {
  const [ocupado, setOcupado] = useState(false)
  const [erro, setErro] = useState<string | null>(null)
  const campos = CAMPOS_PASTAS.filter((campo) => sugeridas[campo])

  const usar = async () => {
    setOcupado(true)
    setErro(null)
    try {
      const estado = await api.desktop()
      const novas = { ...VAZIO, ...(estado.pastas ?? {}), ...sugeridas }
      const salvo = await api.salvarPastasDesktop(novas)
      if (salvo.reiniciar_necessario && salvo.pode_reiniciar) {
        await api.reiniciarDesktop()
        await esperarReinicio()
      }
      aoTerminar(true)
    } catch (motivo) {
      setErro(motivo instanceof Error ? motivo.message : t('confirmarPastas.falhou'))
      setOcupado(false)
    }
  }

  return (
    <section className="confirmar-pastas" aria-labelledby="confirmar-pastas-titulo">
      <h3 id="confirmar-pastas-titulo" className="confirmar-pastas__titulo">{t('confirmarPastas.titulo')}</h3>
      <p className="texto-apoio">{t('confirmarPastas.explicacao', { count: campos.length })}</p>
      <dl className="confirmar-pastas__lista">
        {campos.map((campo) => (
          <div key={campo}>
            <dt>{rotuloDaPasta(campo)}</dt>
            <dd className="mono">{sugeridas[campo]}</dd>
          </div>
        ))}
      </dl>
      {erro && <p className="aviso-erro" role="alert">{erro}</p>}
      <div className="confirmar-pastas__botoes">
        <button type="button" className="botao-escuro" disabled={ocupado} onClick={() => void usar()}>
          {ocupado ? t('confirmarPastas.aplicando') : t('confirmarPastas.usar', { count: campos.length })}
        </button>
        <button type="button" className="botao-claro" disabled={ocupado} onClick={() => aoTerminar(false)}>{t('confirmarPastas.agoraNao')}</button>
      </div>
    </section>
  )
}
