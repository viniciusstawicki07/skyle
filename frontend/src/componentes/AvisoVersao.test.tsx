// SPDX-License-Identifier: AGPL-3.0-or-later
import { fireEvent, render, screen } from '@testing-library/react'
import { instalarApiFalsa, TOKEN } from '../test/apiFalsa.ts'
import { AvisoVersao } from './AvisoVersao.tsx'

const DISPONIVEL = {
  estado: 'disponivel',
  versao_nova: '1.4.0',
  resumo: '### Added\n- Algo novo',
  url_release: 'https://github.com/exemplo/skyle/releases/tag/v1.4.0',
}

describe('aviso de versão nova', () => {
  beforeEach(() => {
    localStorage.clear()
    localStorage.setItem('skyle.token', TOKEN)
  })

  it('não aparece quando já está na versão mais recente', async () => {
    instalarApiFalsa()
    const { container } = render(<AvisoVersao />)
    await new Promise((resolver) => setTimeout(resolver, 50))
    expect(container).toBeEmptyDOMElement()
  })

  it('no desktop, mostra a versão, as novidades e o botão Atualizar', async () => {
    instalarApiFalsa({ modo: 'desktop', versao: { ...DISPONIVEL, modo: 'desktop', pode_atualizar: true } })
    render(<AvisoVersao />)
    expect(await screen.findByRole('heading', { name: 'Skyle 1.4.0 disponível' })).toBeInTheDocument()
    expect(screen.getByText('Novidades desta versão')).toBeInTheDocument()
    expect(screen.getByText(/Nada é baixado nem instalado sem o seu clique/)).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Atualizar' }))
    expect(await screen.findByText('Baixando e conferindo o instalador…')).toBeInTheDocument()
  })

  it('no Docker, mostra os comandos da imagem em vez do botão', async () => {
    instalarApiFalsa({ versao: DISPONIVEL })
    render(<AvisoVersao />)
    expect(await screen.findByText(/docker compose up -d --build/)).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Atualizar' })).not.toBeInTheDocument()
  })

  it('mostra o erro de uma atualização que falhou', async () => {
    instalarApiFalsa({
      modo: 'desktop',
      versao: { ...DISPONIVEL, modo: 'desktop', pode_atualizar: true, progresso: { fase: 'erro', versao: '1.4.0', erro: 'o SHA-256 do instalador não confere; o arquivo foi apagado', instrucoes: null, arquivo: null } },
    })
    render(<AvisoVersao />)
    expect(await screen.findByRole('alert')).toHaveTextContent('SHA-256')
  })

  it('"Agora não" esconde o aviso desta versão', async () => {
    instalarApiFalsa({ versao: DISPONIVEL })
    render(<AvisoVersao />)
    fireEvent.click(await screen.findByRole('button', { name: 'Agora não' }))
    expect(screen.queryByRole('heading', { name: 'Skyle 1.4.0 disponível' })).not.toBeInTheDocument()
    expect(localStorage.getItem('skyle.versaoDispensada')).toBe('1.4.0')
  })
})
