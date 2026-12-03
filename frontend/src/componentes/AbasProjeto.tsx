// SPDX-License-Identifier: AGPL-3.0-or-later
import { t } from '../i18n/idioma.ts'
// Abas do projeto. O indicador escuro desliza até a aba escolhida (420 ms,
// seção 7 do HANDOFF); a posição é aplicada direto no DOM, medida a cada mudança.

import { useLayoutEffect, useRef, type KeyboardEvent } from 'react'
import { ABAS, idDoPainel, type Aba } from '../rotas.ts'

interface AbasProjetoProps {
  ativa: Aba
  /** Abas visíveis (uma ideia não tem kanban nem pasta); todas, se omitido. */
  visiveis?: readonly Aba[]
  contagens: Partial<Record<Aba, { valor: string; tom: 'neutro' | 'bug' | 'alerta' }>>
  aoEscolher: (aba: Aba) => void
}

export function AbasProjeto({ ativa, visiveis, contagens, aoEscolher }: AbasProjetoProps) {
  const abas = visiveis ? ABAS.filter((aba) => visiveis.includes(aba.id)) : ABAS
  const lista = useRef<HTMLDivElement>(null)
  const indicador = useRef<HTMLSpanElement>(null)

  useLayoutEffect(() => {
    const posicionar = () => {
      const botao = lista.current?.querySelector<HTMLButtonElement>('[aria-selected="true"]')
      const marca = indicador.current
      if (!botao || !marca) return
      marca.style.left = `${botao.offsetLeft}px`
      marca.style.top = `${botao.offsetTop}px`
      marca.style.width = `${botao.offsetWidth}px`
      marca.style.height = `${botao.offsetHeight}px`
      // Só anima depois da primeira posição, para não deslizar ao abrir a tela.
      requestAnimationFrame(() => marca.classList.add('abas-projeto__indicador--pronto'))
    }
    posicionar()
    if (typeof ResizeObserver === 'undefined' || !lista.current) return
    const observador = new ResizeObserver(posicionar)
    observador.observe(lista.current)
    return () => observador.disconnect()
  }, [ativa])

  const aoTeclar = (evento: KeyboardEvent<HTMLDivElement>) => {
    const atual = abas.findIndex((aba) => aba.id === ativa)
    const destinos: Record<string, number> = {
      ArrowRight: (atual + 1) % abas.length,
      ArrowLeft: (atual - 1 + abas.length) % abas.length,
      Home: 0,
      End: abas.length - 1,
    }
    const destino = destinos[evento.key]
    if (destino === undefined) return
    evento.preventDefault()
    aoEscolher(abas[destino].id)
    lista.current?.querySelectorAll<HTMLButtonElement>('[role="tab"]')[destino]?.focus()
  }

  return (
    <div
      ref={lista}
      className="abas-projeto"
      role="tablist"
      aria-label={t("componentes.sProjeto.secoesDoProjeto.texto")}
      onKeyDown={aoTeclar}
    >
      <span ref={indicador} className="abas-projeto__indicador" aria-hidden="true" />
      {abas.map((aba) => {
        const selecionada = aba.id === ativa
        const contagem = contagens[aba.id]
        return (
          <button
            key={aba.id}
            id={`aba-${aba.id}`}
            type="button"
            role="tab"
            aria-selected={selecionada}
            aria-controls={idDoPainel(aba.id)}
            tabIndex={selecionada ? 0 : -1}
            className="abas-projeto__aba"
            onClick={() => aoEscolher(aba.id)}
          >
            {aba.nome}
            {contagem && (
              <span className={`abas-projeto__contagem abas-projeto__contagem--${contagem.tom}`}>
                {contagem.valor}
              </span>
            )}
          </button>
        )
      })}
    </div>
  )
}
