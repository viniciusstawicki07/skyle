// SPDX-License-Identifier: AGPL-3.0-or-later
import { fireEvent, render, screen, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { App } from '../../App.tsx'
import type { EstadoAvisos } from '../../api/tipos.ts'
import { entrarEm, instalarApiFalsa, umWorkspace } from '../../test/apiFalsa.ts'

function abrir(avisos: Partial<EstadoAvisos> = {}) {
  const falsa = instalarApiFalsa({
    workspaces: [umWorkspace(), umWorkspace({ id: 2, nome: 'Trabalho' })],
    avisos,
  })
  entrarEm('/configuracoes/notificacoes')
  render(<App />)
  return falsa
}

const painel = async () => {
  const titulo = await screen.findByRole('heading', { name: 'Notificações', level: 2 })
  return titulo.closest('section') as HTMLElement
}

describe('Configurações › Notificações', () => {
  it('no Docker explica que é recurso do aplicativo desktop', async () => {
    abrir()
    const secao = await painel()
    expect(await within(secao).findByText('Notificações são um recurso do aplicativo desktop.')).toBeInTheDocument()
    expect(within(secao).queryByRole('switch')).not.toBeInTheDocument()
  })

  it('no desktop salva cada chave na hora e o resumo da semana vem desligado', async () => {
    const falsa = abrir({ disponivel: true, sistema: 'windows', em_testes: 18 })
    const secao = await painel()
    expect(await within(secao).findByText('Avisos do Windows pela bandeja do Skyle.')).toBeInTheDocument()
    expect(within(secao).getByRole('switch', { name: 'Resumo da semana' })).toHaveAttribute('aria-checked', 'false')
    expect(within(secao).getByText(/18 cards esperam seu teste/)).toBeInTheDocument()

    fireEvent.click(within(secao).getByRole('switch', { name: 'Um bug é aberto ou corrigido' }))
    await within(secao).findByRole('switch', { name: 'Um bug é aberto ou corrigido', checked: false })
    const chamada = falsa.chamadas.find((item) => item.caminho === '/api/avisos')
    expect(chamada?.corpo).toMatchObject({ bug: false, testes: true })

    fireEvent.click(within(secao).getByRole('checkbox', { name: 'Trabalho' }))
    expect(falsa.chamadas.at(-1)?.corpo).toMatchObject({ workspaces: [1] })
  })

  it('a chave geral desliga o resto e o aviso de teste', async () => {
    abrir({ disponivel: true, sistema: 'linux' })
    const secao = await painel()
    fireEvent.click(await within(secao).findByRole('button', { name: 'Enviar um aviso de teste' }))
    expect(await within(secao).findByText('Aviso enviado.')).toBeInTheDocument()

    fireEvent.click(within(secao).getByRole('switch', { name: 'Receber avisos' }))
    await within(secao).findByRole('switch', { name: 'Receber avisos', checked: false })
    expect(within(secao).getByRole('switch', { name: 'Um card entra em testes' })).toBeDisabled()
    expect(within(secao).getByRole('button', { name: 'Enviar um aviso de teste' })).toBeDisabled()
  })
})
