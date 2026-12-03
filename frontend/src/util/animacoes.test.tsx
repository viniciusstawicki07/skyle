// SPDX-License-Identifier: AGPL-3.0-or-later
import { fireEvent, render, screen } from '@testing-library/react'
import { SecaoAparencia } from '../telas/configuracoes/SecaoAparencia.tsx'
import { aplicarAnimacoes, CHAVE_ANIMACOES, escolherAnimacoes, OCIOSO_MS, pausarQuandoEscondida, pausarQuandoOcioso } from './animacoes.ts'
import { reduzirMovimento } from './movimento.ts'

describe('chave Animações', () => {
  afterEach(() => {
    localStorage.clear()
    delete document.documentElement.dataset.animacoes
  })

  it('desligada marca a raiz, vale como reduzir movimento e fica no navegador', () => {
    escolherAnimacoes(false)

    expect(document.documentElement.dataset.animacoes).toBe('desligadas')
    expect(localStorage.getItem(CHAVE_ANIMACOES)).toBe('desligadas')
    expect(reduzirMovimento()).toBe(true)

    escolherAnimacoes(true)
    expect(document.documentElement.dataset.animacoes).toBeUndefined()
    expect(localStorage.getItem(CHAVE_ANIMACOES)).toBeNull()
  })

  it('aplica a escolha guardada ao abrir', () => {
    localStorage.setItem(CHAVE_ANIMACOES, 'desligadas')
    aplicarAnimacoes()

    expect(document.documentElement.dataset.animacoes).toBe('desligadas')
  })

  it('aparece em Configurações › Aparência como chave', () => {
    render(<SecaoAparencia />)
    const chave = screen.getByRole('switch', { name: 'Animar as ilhas e o céu' })

    expect(chave).toHaveAttribute('aria-checked', 'true')
    fireEvent.click(chave)
    expect(chave).toHaveAttribute('aria-checked', 'false')
    expect(document.documentElement.dataset.animacoes).toBe('desligadas')
  })
})

describe('pausas das animações (#141)', () => {
  afterEach(() => {
    vi.useRealTimers()
    delete document.documentElement.dataset.oculto
    delete document.documentElement.dataset.ocioso
  })

  it('pausa com a página escondida e retoma ao voltar', () => {
    let estado: DocumentVisibilityState = 'hidden'
    const espiao = vi.spyOn(document, 'visibilityState', 'get').mockImplementation(() => estado)
    const parar = pausarQuandoEscondida()
    expect(document.documentElement.dataset.oculto).toBe('')

    estado = 'visible'
    document.dispatchEvent(new Event('visibilitychange'))
    expect(document.documentElement.dataset.oculto).toBeUndefined()
    parar()
    espiao.mockRestore()
  })

  it('descansa depois de um minuto sem uso e acorda com o mouse ou o teclado', () => {
    vi.useFakeTimers()
    const parar = pausarQuandoOcioso()
    vi.advanceTimersByTime(OCIOSO_MS - 1)
    expect(document.documentElement.dataset.ocioso).toBeUndefined()
    vi.advanceTimersByTime(1)
    expect(document.documentElement.dataset.ocioso).toBe('')

    window.dispatchEvent(new Event('pointermove'))
    expect(document.documentElement.dataset.ocioso).toBeUndefined()
    vi.advanceTimersByTime(OCIOSO_MS)
    expect(document.documentElement.dataset.ocioso).toBe('')
    window.dispatchEvent(new KeyboardEvent('keydown', { key: 'a' }))
    expect(document.documentElement.dataset.ocioso).toBeUndefined()
    parar()
  })
})
