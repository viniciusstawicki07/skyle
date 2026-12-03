// SPDX-License-Identifier: AGPL-3.0-or-later
import { act, fireEvent, render, screen, within } from '@testing-library/react'
import { App } from '../../App.tsx'
import type { Bug } from '../../api/tipos.ts'
import { entrarEm, instalarApiFalsa, umBug, umEvento, umProjeto, umResumo } from '../../test/apiFalsa.ts'

function abrirBugs(bugs: Bug[], caminho = '/projetos/skyle/bugs') {
  const projeto = umProjeto()
  const api = instalarApiFalsa({
    projetos: [projeto],
    resumos: [umResumo(projeto, { bugs_abertos: bugs.length })],
    bugs,
    eventos: [
      umEvento({ id: 2, card_id: 25, ator: 'codex', texto: '#25 pego para correção' }),
      umEvento({ id: 1, card_id: 25, ator: 'voce', texto: '#25 criado: Upload falha' }),
    ],
  })
  entrarEm(caminho)
  render(<App />)
  return api
}

const detalhe = () => screen.findByRole('region', { name: /Detalhe do bug/ })

/** Pílulas de situação (Abertos, Em testes, Resolvidos): buscar só ali é bem mais leve que na tela toda. */
const pilulas = async () => within(await screen.findByRole('group', { name: 'Situação dos bugs' }))

/** Cola como o navegador faz; antes, roda os efeitos pendentes (o ouvinte de colar). */
async function colar(arquivos: File[]) {
  await act(async () => {})
  const evento = new Event('paste', { bubbles: true, cancelable: true })
  Object.defineProperty(evento, 'clipboardData', {
    value: {
      items: arquivos.map((arquivo) => ({ kind: 'file', type: arquivo.type, getAsFile: () => arquivo })),
    },
  })
  await act(async () => {
    window.dispatchEvent(evento)
  })
}

const bugEmTestes = () =>
  umBug({
    card: {
      id: 25, numero: 25, titulo: 'Upload falha acima de 5 MB', coluna: 'testing',
      agente_atual: 'codex', participantes: ['claude', 'codex'],
    },
    severidade: 'alta',
    passos: '1. Importar XML\n2. Enviar',
    esperado: 'Nota importada.',
    obtido: 'Erro 413.',
    causa: 'Limite do nginx.',
  })

describe('Bugs', () => {
  it('abre um bug específico pelo id da URL, mesmo quando está em outra situação', async () => {
    abrirBugs([bugEmTestes(), umBug({ card: { id: 28, numero: 28, titulo: 'Data em UTC' } })], '/projetos/skyle/bugs?card_id=25')

    expect(await screen.findByRole('heading', { name: 'Upload falha acima de 5 MB' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Em testes 1' })).toHaveAttribute('aria-pressed', 'true')
    expect(window.location.search).toBe('?card_id=25')
  })

  it('mostra lista por situação e o detalhe com passos, esperado, obtido, causa e histórico', async () => {
    abrirBugs([bugEmTestes(), umBug({ card: { id: 28, numero: 28, titulo: 'Data em UTC' }, severidade: 'baixa' })])

    const situacao = await pilulas()
    expect(await situacao.findByRole('button', { name: 'Abertos 1' })).toHaveAttribute('aria-pressed', 'true')
    const lista = screen.getByRole('region', { name: 'Lista de bugs' })
    expect(within(lista).getByText('Data em UTC')).toBeInTheDocument()
    expect(within(lista).getByText('#28 · Livre para pegar')).toBeInTheDocument()

    fireEvent.click(situacao.getByRole('button', { name: 'Em testes 1' }))
    const painel = await detalhe()
    expect(within(painel).getByRole('heading', { name: 'Upload falha acima de 5 MB' })).toBeInTheDocument()
    expect(within(painel).getByText('Alta')).toBeInTheDocument()
    expect(within(painel).getByText('Em testes · Codex')).toBeInTheDocument()
    expect(within(painel).getByText(/Importar XML/)).toBeInTheDocument()
    expect(within(painel).getByText('Nota importada.')).toBeInTheDocument()
    expect(within(painel).getByText('Erro 413.')).toBeInTheDocument()
    expect(within(painel).getByText('Limite do nginx.')).toBeInTheDocument()
    expect(within(painel).getByText('Criado por')).toBeInTheDocument()
    expect(within(painel).getByText('Trabalharam')).toBeInTheDocument()
    expect(await within(painel).findByText('#25 pego para correção')).toBeInTheDocument()
    const historico = within(painel).getAllByText(/#25 (criado|pego)/).map((item) => item.textContent)
    expect(historico).toEqual(['#25 criado: Upload falha', '#25 pego para correção'])
  })

  it('"Testei, concluir" conclui e "Reabrir" devolve para A fazer', async () => {
    const { chamadas } = abrirBugs([bugEmTestes()])
    const situacao = await pilulas()
    fireEvent.click(await situacao.findByRole('button', { name: 'Em testes 1' }))

    fireEvent.click(await within(await detalhe()).findByRole('button', { name: 'Testei, concluir' }))
    expect(await situacao.findByRole('button', { name: 'Resolvidos 1' })).toBeInTheDocument()
    expect(chamadas).toContainEqual({ metodo: 'PATCH', caminho: '/api/cards/25', corpo: { coluna: 'done' } })

    fireEvent.click(situacao.getByRole('button', { name: 'Resolvidos 1' }))
    fireEvent.click(await within(await detalhe()).findByRole('button', { name: 'Reabrir' }))
    expect(await situacao.findByRole('button', { name: 'Abertos 1' })).toBeInTheDocument()
    expect(chamadas).toContainEqual({ metodo: 'PATCH', caminho: '/api/cards/25', corpo: { coluna: 'todo' } })
  })

  it('print colado com Ctrl+V vira anexo do bug', async () => {
    const { chamadas } = abrirBugs([umBug({ card: { id: 25, numero: 25, titulo: 'Tela branca' } })])
    await detalhe()

    await colar([new File(['png'], 'print.png', { type: 'image/png' })])

    const envio = chamadas.find((chamada) => chamada.caminho === '/api/cards/25/anexos')
    expect(envio?.metodo).toBe('POST')
    expect(envio?.corpo).toBeInstanceOf(FormData)
    expect((envio?.corpo as FormData).get('arquivo')).toBeInstanceOf(File)
  })

  it('colar texto não envia nada', async () => {
    const { chamadas } = abrirBugs([umBug({ card: { id: 25, numero: 25, titulo: 'Tela branca' } })])
    await detalhe()

    await colar([])

    expect(chamadas.some((chamada) => chamada.caminho.endsWith('/anexos'))).toBe(false)
  })

  it('reporta um bug novo', async () => {
    const { chamadas } = abrirBugs([])

    fireEvent.click(await screen.findByRole('button', { name: '+ Reportar bug' }))
    const formulario = screen.getByRole('form', { name: 'Reportar bug' })
    fireEvent.change(within(formulario).getByLabelText('Título'), { target: { value: 'Botão some' } })
    fireEvent.change(within(formulario).getByLabelText('Severidade'), { target: { value: 'alta' } })
    fireEvent.click(within(formulario).getByRole('button', { name: 'Reportar' }))

    expect(await within(await detalhe()).findByRole('heading', { name: 'Botão some' })).toBeInTheDocument()
    expect(chamadas[0]).toMatchObject({
      metodo: 'POST',
      caminho: '/api/projetos/skyle/bugs',
      corpo: { titulo: 'Botão some', severidade: 'alta' },
    })
  })

  it('edita os detalhes do bug', async () => {
    const { chamadas } = abrirBugs([bugEmTestes()])
    fireEvent.click(await screen.findByRole('button', { name: 'Em testes 1' }))

    fireEvent.click(await screen.findByRole('button', { name: 'Editar' }))
    fireEvent.change(screen.getByLabelText('Causa'), { target: { value: 'Timeout do proxy.' } })
    fireEvent.click(screen.getByRole('button', { name: 'Salvar' }))

    expect(await screen.findByText(/Timeout do proxy\./, { selector: '.bug-detalhe__causa' })).toBeInTheDocument()
    expect(chamadas[0]).toMatchObject({ metodo: 'PATCH', caminho: '/api/bugs/25', corpo: { causa: 'Timeout do proxy.' } })
  })
})
