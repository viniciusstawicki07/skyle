// SPDX-License-Identifier: AGPL-3.0-or-later
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { App } from '../App.tsx'
import { api } from '../api/cliente.ts'
import type { Marco } from '../api/tipos.ts'
import { entrarEm, instalarApiFalsa, umCard, umMarco, umProjeto, umResumo } from '../test/apiFalsa.ts'

function abrirKanban(
  cards = [umCard({ id: 4, numero: 4, titulo: 'Meu card', autor: 'voce', passos: [{ texto: 'Um', concluido: true }] })],
  marcos: Marco[] = [],
) {
  const projeto = umProjeto()
  const api = instalarApiFalsa({ projetos: [projeto], resumos: [umResumo(projeto)], cards, marcos })
  entrarEm('/projetos/skyle/kanban')
  render(<App />)
  return api
}

describe('Editar e excluir cards', () => {
  it('mostra a versão-alvo nos marcos abertos e concluídos quando disponível', async () => {
    abrirKanban(undefined, [
      umMarco({ id: 1, nome: 'Preparação', versao_alvo: '1.2.3' }),
      umMarco({ id: 2, nome: 'Pesquisa', versao_alvo: null, ordem: 1 }),
      umMarco({ id: 3, nome: 'Entrega', versao_alvo: '2.0.0', ordem: 2, concluido_em: '2026-10-20T00:00:00.000Z' }),
      umMarco({ id: 4, nome: 'Retrospectiva', versao_alvo: null, ordem: 3, concluido_em: '2026-10-21T00:00:00.000Z' }),
    ])
    fireEvent.click(await screen.findByRole('button', { name: 'Abrir detalhes do card #4' }))

    const seletor = within(await screen.findByRole('dialog')).getByLabelText('Marco do card')
    expect(within(seletor).getByRole('option', { name: '1.2.3 · Preparação' })).toBeInTheDocument()
    expect(within(seletor).getByRole('option', { name: 'Pesquisa' })).toBeInTheDocument()
    expect(within(seletor).getByRole('option', { name: '2.0.0 · Entrega' })).toBeInTheDocument()
    expect(within(seletor).getByRole('option', { name: 'Retrospectiva' })).toBeInTheDocument()
  })

  it('edita título, tipo, descrição e passos pelo detalhe do card', async () => {
    const { chamadas } = abrirKanban()
    fireEvent.click(await screen.findByRole('button', { name: 'Abrir detalhes do card #4' }))
    fireEvent.click(await screen.findByRole('button', { name: 'Editar card' }))
    const formulario = screen.getByRole('form', { name: 'Editar card #4' })
    fireEvent.change(within(formulario).getByLabelText('Título'), { target: { value: 'Título novo' } })
    fireEvent.change(within(formulario).getByLabelText('Tipo'), { target: { value: 'feature' } })
    fireEvent.change(within(formulario).getByLabelText('Descrição'), { target: { value: 'Mais contexto' } })
    fireEvent.change(within(formulario).getByLabelText('Passos (um por linha, opcional)'), { target: { value: 'Um\n\nDois' } })
    expect(within(formulario).getByText('2 de 7 passos; viram a checklist do card.')).toBeInTheDocument()
    fireEvent.click(within(formulario).getByRole('button', { name: 'Salvar card' }))
    await waitFor(() =>
      expect(chamadas).toContainEqual({
        metodo: 'PATCH',
        caminho: '/api/cards/4',
        corpo: { titulo: 'Título novo', tipo: 'feature', descricao: 'Mais contexto', passos: ['Um', 'Dois'] },
      }),
    )
  })

  it('bloqueia mais de 7 passos', async () => {
    abrirKanban()
    fireEvent.click(await screen.findByRole('button', { name: 'Abrir detalhes do card #4' }))
    fireEvent.click(await screen.findByRole('button', { name: 'Editar card' }))
    const formulario = screen.getByRole('form', { name: 'Editar card #4' })
    fireEvent.change(within(formulario).getByLabelText('Passos (um por linha, opcional)'), {
      target: { value: Array.from({ length: 8 }, (_, i) => `P${i}`).join('\n') },
    })
    expect(within(formulario).getByText('Até 7 passos (agora 8).')).toBeInTheDocument()
    expect(within(formulario).getByRole('button', { name: 'Salvar card' })).toBeDisabled()
  })

  it('exclui com confirmação e some do kanban', async () => {
    const confirmar = vi.spyOn(window, 'confirm').mockReturnValue(true)
    const { chamadas } = abrirKanban()
    fireEvent.click(await screen.findByRole('button', { name: 'Abrir detalhes do card #4' }))
    fireEvent.click(await screen.findByRole('button', { name: 'Excluir card' }))
    expect(confirmar).toHaveBeenCalledWith(expect.stringContaining('O número não volta a ser usado'))
    await waitFor(() => expect(chamadas).toContainEqual({ metodo: 'DELETE', caminho: '/api/cards/4', corpo: null }))
    await waitFor(() => expect(screen.queryByRole('article', { name: '#4 Meu card' })).not.toBeInTheDocument())
  })

  it('cancela a exclusão sem chamar a API nem fechar o detalhe', async () => {
    const confirmar = vi.spyOn(window, 'confirm').mockReturnValue(false)
    const { chamadas } = abrirKanban()
    fireEvent.click(await screen.findByRole('button', { name: 'Abrir detalhes do card #4' }))
    fireEvent.click(await screen.findByRole('button', { name: 'Excluir card' }))

    expect(confirmar).toHaveBeenCalledOnce()
    expect(chamadas).not.toContainEqual({ metodo: 'DELETE', caminho: '/api/cards/4', corpo: null })
    expect(screen.getByRole('dialog')).toBeInTheDocument()
    expect(screen.getByRole('article', { name: '#4 Meu card' })).toBeInTheDocument()
  })

  it('mostra erro de API e mantém o card quando a exclusão falha', async () => {
    vi.spyOn(window, 'confirm').mockReturnValue(true)
    vi.spyOn(api, 'excluirCard').mockRejectedValueOnce(new Error('falha ao excluir'))
    abrirKanban()
    fireEvent.click(await screen.findByRole('button', { name: 'Abrir detalhes do card #4' }))
    fireEvent.click(await screen.findByRole('button', { name: 'Excluir card' }))

    expect(await screen.findByRole('alert')).toHaveTextContent('falha ao excluir')
    expect(screen.getByRole('dialog')).toBeInTheDocument()
    expect(screen.getByRole('article', { name: '#4 Meu card' })).toBeInTheDocument()
  })

  it('permite excluir card de agente, mas mantém a edição limitada ao usuário', async () => {
    const confirmar = vi.spyOn(window, 'confirm').mockReturnValue(true)
    const { chamadas } = abrirKanban([umCard({ id: 4, numero: 4, titulo: 'Do agente', autor: 'claude' })])
    fireEvent.click(await screen.findByRole('button', { name: 'Abrir detalhes do card #4' }))
    await screen.findByRole('dialog')
    expect(screen.queryByRole('button', { name: 'Editar card' })).not.toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Excluir card' }))
    expect(confirmar).toHaveBeenCalledWith(expect.stringContaining('Excluir o card #4 (Do agente)?'))
    await waitFor(() => expect(chamadas).toContainEqual({ metodo: 'DELETE', caminho: '/api/cards/4', corpo: null }))
  })

  it('cria card com descrição e passos pelo kanban', async () => {
    const { chamadas } = abrirKanban([])
    const colunas = await screen.findAllByRole('button', { name: '+ Adicionar card' })
    fireEvent.click(colunas[0])
    fireEvent.change(screen.getByLabelText('Título do card'), { target: { value: 'Novo com passos' } })
    fireEvent.change(screen.getByLabelText('Descrição'), { target: { value: 'O que fazer' } })
    fireEvent.change(screen.getByLabelText('Passos (um por linha, opcional)'), { target: { value: 'Primeiro\nSegundo' } })
    fireEvent.click(screen.getByRole('button', { name: 'Adicionar' }))
    await waitFor(() =>
      expect(chamadas).toContainEqual({
        metodo: 'POST',
        caminho: '/api/projetos/skyle/cards',
        corpo: { titulo: 'Novo com passos', tipo: 'tarefa', descricao: 'O que fazer', passos: ['Primeiro', 'Segundo'] },
      }),
    )
  })
})
