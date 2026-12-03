// SPDX-License-Identifier: AGPL-3.0-or-later
import { act, fireEvent, render, screen, within } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { escolherIdioma, detectarIdioma, idiomaAtual, lerPreferenciaIdioma, numero, t, useIdioma } from './idioma.ts'
import { dataCurta } from '../util/tempo.ts'
import { custoEmDolares, tokensCompletos } from '../util/uso.ts'
import { duracao } from '../util/tempoTarefas.ts'
import { OPCOES_TEMA } from '../util/tema.ts'
import { SecaoAparencia } from '../telas/configuracoes/SecaoAparencia.tsx'
import { EdicaoConfiguracoes } from '../telas/configuracoes/EdicaoConfiguracoes.tsx'

function Exemplo() {
  useIdioma()
  return <p>{t("comum.configuracoes.texto")}</p>
}

describe('idioma da interface', () => {
  it('detecta os idiomas suportados e usa pt-BR como fallback', () => {
    expect(detectarIdioma(['en-US'])).toBe('en')
    expect(detectarIdioma(['pt-PT', 'en'])).toBe('pt-BR')
    expect(detectarIdioma(['fr', 'en-GB'])).toBe('en')
    expect(detectarIdioma(['ja'])).toBe('pt-BR')
    expect(detectarIdioma([])).toBe('pt-BR')
  })

  it('prioriza a escolha persistida e volta a acompanhar o navegador', () => {
    render(<Exemplo />)
    expect(screen.getByText('Configurações')).toBeInTheDocument()
    act(() => escolherIdioma('en'))
    expect(screen.getByText('Settings')).toBeInTheDocument()
    expect(document.documentElement.lang).toBe('en')
    expect(localStorage.getItem('skyle.idioma')).toBe('en')
    expect(OPCOES_TEMA[1].nome).toBe('Light')
    act(() => escolherIdioma('sistema'))
    expect(lerPreferenciaIdioma()).toBe('sistema')
    expect(idiomaAtual()).toBe('pt-BR')
    expect(OPCOES_TEMA[1].nome).toBe('Claro')
  })

  it('responde a mudanças em outra aba e ao idioma do navegador', () => {
    render(<Exemplo />)
    act(() => {
      localStorage.setItem('skyle.idioma', 'en')
      window.dispatchEvent(new StorageEvent('storage', { key: 'skyle.idioma' }))
    })
    expect(screen.getByText('Settings')).toBeInTheDocument()
    act(() => escolherIdioma('sistema'))
    const idiomas = vi.spyOn(navigator, 'languages', 'get').mockReturnValue(['en-US'])
    act(() => window.dispatchEvent(new Event('languagechange')))
    expect(screen.getByText('Settings')).toBeInTheDocument()
    idiomas.mockRestore()
  })

  it('aplica idioma ao clicar, preserva nomes nativos e mostra o detectado', () => {
    render(<EdicaoConfiguracoes><SecaoAparencia /></EdicaoConfiguracoes>)
    const grupo = screen.getByRole('radiogroup', { name: 'Idioma' })
    expect(within(grupo).getByText('agora: Português (Brasil)')).toBeInTheDocument()
    fireEvent.click(within(grupo).getByRole('radio', { name: 'English' }))
    expect(lerPreferenciaIdioma()).toBe('en')
    expect(document.documentElement.lang).toBe('en')
    const ingles = screen.getByRole('radiogroup', { name: 'Language' })
    expect(within(ingles).getByRole('radio', { name: 'English' })).toBeChecked()
    expect(within(ingles).getByRole('radio', { name: 'Português (Brasil)' })).toBeInTheDocument()
    expect(screen.queryByRole('combobox')).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Save changes' })).not.toBeInTheDocument()
    fireEvent.keyDown(within(ingles).getByRole('radio', { name: 'English' }), { key: 'ArrowRight' })
    expect(lerPreferenciaIdioma()).toBe('sistema')
    expect(within(screen.getByRole('radiogroup', { name: 'Idioma' })).getByRole('radio', { name: 'Sistema' })).toHaveFocus()
  })

  it('formata números, custos, datas e durações no idioma escolhido', () => {
    escolherIdioma('pt-BR')
    expect(tokensCompletos(1234567)).toBe('1.234.567')
    expect(dataCurta('2026-11-05')).toBe('05/11/2026')
    expect(duracao(3601)).toBe('1 h 00 min')
    escolherIdioma('en')
    expect(tokensCompletos(1234567)).toBe('1,234,567')
    expect(numero(1.5)).toBe('1.5')
    expect(custoEmDolares(12.5)).toBe(new Intl.NumberFormat('en', { style: 'currency', currency: 'USD' }).format(12.5))
    expect(dataCurta('2026-11-05')).toBe('11/05/2026')
    expect(duracao(75)).toBe('1 min')
    expect(t("comum.tempoTarefas.aprovacao.texto")).toBe('approval')
  })

  it('continua funcionando com armazenamento indisponível', () => {
    const salvar = vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => { throw new Error('bloqueado') })
    escolherIdioma('en')
    expect(idiomaAtual()).toBe('en')
    salvar.mockRestore()
    escolherIdioma('sistema')
  })
})
