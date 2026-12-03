// SPDX-License-Identifier: AGPL-3.0-or-later
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { App } from '../../App.tsx'
import { entrarEm, instalarApiFalsa, umEvento, umMarco, umProjeto, umResumo } from '../../test/apiFalsa.ts'
import { VisaoGeral } from './VisaoGeral.tsx'

function abrirVisaoGeral() {
  const projeto = umProjeto({ onde_parei_resumo: 'MCP pronto.', onde_parei_proximo: 'Interface.' })
  const api = instalarApiFalsa({
    projetos: [projeto],
    resumos: [umResumo(projeto)],
    marcos: [
      umMarco({ id: 1, nome: 'Base', ordem: 0, atual: true, cards_concluidos: 2, cards_total: 4 }),
      umMarco({ id: 2, nome: 'Trabalho', ordem: 1, atual: false, cards_total: 0, cards_concluidos: 0, progresso: 0 }),
    ],
  })
  entrarEm('/projetos/skyle')
  render(<App />)
  return api
}

const marcos = () => screen.findByRole('region', { name: 'Marcos' })

describe('Visão geral', () => {
  it('edita o "Onde parei" pela interface', async () => {
    const { chamadas } = abrirVisaoGeral()

    fireEvent.click(await screen.findByRole('button', { name: 'Editar' }))
    const formulario = screen.getByRole('form', { name: 'Editar Onde parei' })
    fireEvent.change(within(formulario).getByLabelText('Próximo passo'), { target: { value: 'Fase 6.' } })
    fireEvent.click(within(formulario).getByRole('button', { name: 'Salvar' }))

    expect(await screen.findByText(/Fase 6\./, { selector: '.onde-parei__proximo' })).toBeInTheDocument()
    expect(chamadas).toContainEqual({
      metodo: 'PATCH',
      caminho: '/api/projetos/skyle',
      corpo: { onde_parei_resumo: 'MCP pronto.', onde_parei_proximo: 'Fase 6.' },
    })
  })

  it('lista os marcos com o atual destacado e o progresso', async () => {
    abrirVisaoGeral()

    const lista = await marcos()
    expect(await within(lista).findByText('2 de 4')).toBeInTheDocument()
    expect(within(lista).getByText('Atual').closest('li')).toHaveTextContent('Base')
    expect(within(lista).getByText('Planejado').closest('li')).toHaveTextContent('Trabalho')
  })

  it('define outro marco como atual e atualiza as etiquetas', async () => {
    const { chamadas } = abrirVisaoGeral()
    const lista = await marcos()

    fireEvent.click(await within(lista).findByRole('button', { name: 'Definir como atual' }))

    await waitFor(() => {
      expect(within(lista).getByText('Atual').closest('li')).toHaveTextContent('Trabalho')
      expect(within(lista).getByText('Planejado').closest('li')).toHaveTextContent('Base')
    })
    expect(chamadas).toContainEqual({ metodo: 'PATCH', caminho: '/api/marcos/2', corpo: { atual: true } })
  })

  it('mostra erro de seleção sem remover o estado planejado', async () => {
    const fake = abrirVisaoGeral()
    const lista = await marcos()
    const botao = await within(lista).findByRole('button', { name: 'Definir como atual' })
    fake.fetch.mockRejectedValueOnce(new Error('falha de rede'))

    fireEvent.click(botao)

    expect(await screen.findByRole('alert')).toHaveTextContent('falha de rede')
    expect(within(lista).getByText('Planejado').closest('li')).toHaveTextContent('Trabalho')
    expect(within(lista).getByRole('button', { name: 'Definir como atual' })).toBeEnabled()
  })

  it('atualiza o progresso do marco quando um evento altera os cards vinculados', async () => {
    const projeto = umProjeto()
    const fake = instalarApiFalsa({
      projetos: [projeto],
      resumos: [umResumo(projeto)],
      marcos: [umMarco({ id: 1, nome: 'Base', cards_concluidos: 2, cards_total: 4, progresso: 0.5 })],
    })
    entrarEm('/projetos/skyle')
    const resumo = umResumo(projeto)
    const renderizado = render(
      <VisaoGeral resumo={resumo} aoIrAoKanban={() => {}} aoMudar={() => {}} />,
    )
    const lista = await marcos()
    expect(within(lista).getByText('2 de 4')).toBeInTheDocument()

    Object.assign(fake.banco.marcos[0], { cards_concluidos: 3, progresso: 0.75 })
    renderizado.rerender(
      <VisaoGeral
        resumo={resumo}
        eventosNovos={[umEvento({ tipo: 'card_movido', projeto_slug: 'skyle' })]}
        aoIrAoKanban={() => {}}
        aoMudar={() => {}}
      />,
    )

    expect(await within(lista).findByText('3 de 4')).toBeInTheDocument()
  })

  it('cria, reordena e conclui marcos', async () => {
    const { chamadas } = abrirVisaoGeral()
    const lista = await marcos()

    fireEvent.click(within(lista).getByRole('button', { name: '+ Novo marco' }))
    fireEvent.change(within(lista).getByLabelText('Nome do marco'), { target: { value: 'Polimento' } })
    fireEvent.change(within(lista).getByLabelText('Versão-alvo'), { target: { value: 'v1.1' } })
    fireEvent.click(within(lista).getByRole('button', { name: 'Salvar' }))
    expect(await within(lista).findByText('Polimento')).toBeInTheDocument()
    expect(chamadas).toContainEqual({
      metodo: 'POST',
      caminho: '/api/projetos/skyle/marcos',
      corpo: { nome: 'Polimento', versao_alvo: 'v1.1' },
    })

    // O marco novo entra no topo da lista.
    expect(within(lista).getByRole('button', { name: 'Subir Polimento' })).toBeDisabled()

    fireEvent.click(within(lista).getByRole('button', { name: 'Descer Base' }))
    await within(lista).findByText('Polimento')
    expect(chamadas).toContainEqual({ metodo: 'PATCH', caminho: '/api/marcos/2', corpo: { ordem: 1 } })
    expect(chamadas).toContainEqual({ metodo: 'PATCH', caminho: '/api/marcos/1', corpo: { ordem: 2 } })

    fireEvent.click(within(lista).getAllByRole('button', { name: 'Concluir' })[0])
    expect(await within(lista).findByText('Concluído')).toBeInTheDocument()
    expect(chamadas.at(-1)).toMatchObject({ metodo: 'PATCH', corpo: { concluido: true } })
  })
})
