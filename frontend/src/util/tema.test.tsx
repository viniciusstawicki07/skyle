// SPDX-License-Identifier: AGPL-3.0-or-later
// Tema da interface (fase 16): preferência no navegador, Sistema seguindo o computador e a seção Aparência.

import { act, fireEvent, render, screen, within } from '@testing-library/react'
import indexHtml from '../../index.html?raw'
import { SecaoAparencia } from '../telas/configuracoes/SecaoAparencia.tsx'
import { EdicaoConfiguracoes } from '../telas/configuracoes/EdicaoConfiguracoes.tsx'
import { alternarTema, aplicarTema, CHAVE_TEMA, escolherTema, lerPreferencia, resolverTema } from './tema.ts'

function simularSistema(escuro: boolean) {
  const ouvintes = new Set<() => void>()
  const consulta = {
    matches: escuro,
    addEventListener: (_tipo: string, ouvinte: () => void) => ouvintes.add(ouvinte),
    removeEventListener: (_tipo: string, ouvinte: () => void) => ouvintes.delete(ouvinte),
  }
  vi.stubGlobal('matchMedia', vi.fn(() => consulta))
  return {
    mudar(valor: boolean) {
      consulta.matches = valor
      for (const ouvinte of ouvintes) ouvinte()
    },
  }
}

afterEach(() => {
  delete document.documentElement.dataset.tema
})

describe('tema', () => {
  it('usa o Sistema por padrão e segue o prefers-color-scheme', () => {
    simularSistema(true)
    expect(lerPreferencia()).toBe('sistema')
    expect(resolverTema('sistema')).toBe('escuro')
    aplicarTema()
    expect(document.documentElement.dataset.tema).toBe('escuro')
  })

  it('guarda Claro ou Escuro no navegador e esquece ao voltar para o Sistema', () => {
    simularSistema(false)
    escolherTema('escuro')
    expect(localStorage.getItem(CHAVE_TEMA)).toBe('escuro')
    expect(document.documentElement.dataset.tema).toBe('escuro')
    escolherTema('sistema')
    expect(localStorage.getItem(CHAVE_TEMA)).toBeNull()
    expect(document.documentElement.dataset.tema).toBe('claro')
  })

  it('ignora um valor desconhecido guardado', () => {
    localStorage.setItem(CHAVE_TEMA, 'sepia')
    expect(lerPreferencia()).toBe('sistema')
  })

  it('alterna a partir do tema em uso', () => {
    simularSistema(true)
    aplicarTema()
    expect(alternarTema()).toBe('claro')
    expect(localStorage.getItem(CHAVE_TEMA)).toBe('claro')
    expect(alternarTema()).toBe('escuro')
  })

  it('o index.html aplica o tema antes da primeira pintura, com a mesma chave', () => {
    expect(indexHtml).toContain(`localStorage.getItem('${CHAVE_TEMA}')`)
    expect(indexHtml).toContain('prefers-color-scheme: dark')
    expect(indexHtml.indexOf('dataset.tema')).toBeLessThan(indexHtml.indexOf('src="/src/main.tsx"'))
  })
})

describe('Configurações › Aparência', () => {
  it('aplica imediatamente e continua acompanhando o Sistema', () => {
    const sistema = simularSistema(false)
    render(<EdicaoConfiguracoes><SecaoAparencia /></EdicaoConfiguracoes>)
    const grupo = screen.getByRole('radiogroup', { name: 'Tema' })
    expect(within(grupo).getByRole('radio', { name: 'Sistema' })).toBeChecked()
    expect(within(grupo).getByText('agora: Claro')).toBeInTheDocument()
    act(() => sistema.mudar(true))
    expect(within(grupo).getByText('agora: Escuro')).toBeInTheDocument()
    fireEvent.click(within(grupo).getByRole('radio', { name: 'Claro' }))
    expect(document.documentElement.dataset.tema).toBe('claro')
    expect(localStorage.getItem(CHAVE_TEMA)).toBe('claro')
    expect(screen.queryByRole('button', { name: 'Salvar alterações' })).not.toBeInTheDocument()
    fireEvent.click(within(grupo).getByRole('radio', { name: 'Sistema' }))
    expect(document.documentElement.dataset.tema).toBe('escuro')
  })

  it('setas, Home e End mudam escolha e foco, com retorno circular', () => {
    simularSistema(false)
    render(<SecaoAparencia />)
    const grupo = screen.getByRole('radiogroup', { name: 'Tema' })
    const radios = within(grupo).getAllByRole('radio')
    radios[0].focus()
    fireEvent.keyDown(radios[0], { key: 'ArrowLeft' })
    expect(radios[2]).toBeChecked()
    expect(radios[2]).toHaveFocus()
    expect(radios[2]).toHaveAttribute('tabindex', '0')
    fireEvent.keyDown(radios[2], { key: 'Home' })
    expect(radios[0]).toBeChecked()
    fireEvent.keyDown(radios[0], { key: 'ArrowDown' })
    expect(radios[1]).toBeChecked()
    fireEvent.keyDown(radios[1], { key: 'End' })
    expect(radios[2]).toBeChecked()
  })
})
