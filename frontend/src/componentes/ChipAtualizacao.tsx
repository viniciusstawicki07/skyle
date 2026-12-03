// SPDX-License-Identifier: AGPL-3.0-or-later
import { t } from '../i18n/idioma.ts'
// Chip "Atualizado há X" com o botão de atualizar, no cabeçalho das telas.

import { useEffect, useState } from 'react'
import { pedirAtualizacao, useEstadoAtualizacao } from '../api/atualizacao.ts'
import { textoAtualizacao } from '../util/tempo.ts'

interface ChipAtualizacaoProps {
  /** Pedido extra antes de reler a tela (na tela de projeto, a varredura de git e CHANGELOG). */
  antes?: () => Promise<void>
}

/** Relógio do chip: a cada segundo no primeiro minuto, depois a cada 15 s. */
function useAgora(ultimoSucesso: number | null): number {
  const [agora, setAgora] = useState(() => Date.now())
  useEffect(() => {
    let temporizador: number | undefined
    const passo = () => {
      const atual = Date.now()
      setAgora(atual)
      const recente = ultimoSucesso !== null && atual - ultimoSucesso < 60_000
      temporizador = window.setTimeout(passo, recente ? 1_000 : 15_000)
    }
    passo()
    return () => window.clearTimeout(temporizador)
  }, [ultimoSucesso])
  return agora
}

export function ChipAtualizacao({ antes }: ChipAtualizacaoProps) {
  const { ultimoSucesso, falhou } = useEstadoAtualizacao()
  const agora = useAgora(ultimoSucesso)
  const [atualizando, setAtualizando] = useState(false)

  const atualizar = async () => {
    if (atualizando) return
    setAtualizando(true)
    try {
      await antes?.().catch(() => {
        // Varredura recusada (feita há pouco) ou indisponível: relê a tela mesmo assim.
      })
      await pedirAtualizacao()
    } finally {
      setAtualizando(false)
    }
  }

  const texto = falhou ? t("componentes.chipAtualizacao.semConexaoTentandoDeNovo.texto") : textoAtualizacao(ultimoSucesso, agora)
  return (
    <div className={`chip-atualizacao${falhou ? ' chip-atualizacao--falha' : ''}`}>
      <span className="chip-atualizacao__texto" role="status">
        {texto}
      </span>
      <button
        type="button"
        className="chip-atualizacao__botao"
        onClick={() => void atualizar()}
        disabled={atualizando}
        aria-label={atualizando ? t("componentes.chipAtualizacao.atualizando.texto") : t("comum.atualizarAgora.texto")}
        title={t("comum.atualizarAgora.texto")}
      >
        <svg
          className={`chip-atualizacao__icone${atualizando ? ' chip-atualizacao__icone--girando' : ''}`}
          viewBox="0 0 16 16"
          width="14"
          height="14"
          aria-hidden="true"
        >
          <path
            d="M13.5 8a5.5 5.5 0 1 1-1.61-3.89M13.5 2.5v3h-3"
            fill="none"
            stroke="currentColor"
            strokeWidth="1.6"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
        </svg>
      </button>
    </div>
  )
}
