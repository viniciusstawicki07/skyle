// SPDX-License-Identifier: AGPL-3.0-or-later
import { describe, expect, it, vi } from 'vitest'
import { recarregarSeFaltarArquivo } from './recarregar.ts'

function janelaFalsa() {
  const alvo = new EventTarget()
  const armazenado = new Map<string, string>()
  const reload = vi.fn()
  const janela = {
    addEventListener: alvo.addEventListener.bind(alvo),
    dispatchEvent: alvo.dispatchEvent.bind(alvo),
    setTimeout: () => 0,
    location: { reload },
    sessionStorage: {
      getItem: (chave: string) => armazenado.get(chave) ?? null,
      setItem: (chave: string, valor: string) => armazenado.set(chave, valor),
      removeItem: (chave: string) => armazenado.delete(chave),
    },
  } as unknown as Window
  return { janela, reload, disparar: () => janela.dispatchEvent(new Event('vite:preloadError', { cancelable: true })) }
}

describe('recarregar quando falta um arquivo da versão anterior', () => {
  it('recarrega uma vez só, sem laço', () => {
    const { janela, reload, disparar } = janelaFalsa()
    recarregarSeFaltarArquivo(janela)
    disparar()
    disparar()
    expect(reload).toHaveBeenCalledTimes(1)
  })
})
