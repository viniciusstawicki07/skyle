// SPDX-License-Identifier: AGPL-3.0-or-later
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { App } from '../App.tsx'
import type { Aguardando } from '../api/tipos.ts'
import { instalarApiFalsa, TOKEN, umCard, umProjeto, umResumo } from '../test/apiFalsa.ts'
import { entradasDoChangelog } from '../util/revisar.ts'

const DIA = 24 * 60 * 60_000

function emTestes(id: number, dias: number, campos: Parameters<typeof umCard>[0] = {}, projeto = 'skyle'): Aguardando {
  return {
    card: umCard({ id, numero: id, titulo: `Card ${id}`, coluna: 'testing', em_testes_em: new Date(Date.now() - dias * DIA).toISOString(), agente_atual: 'claude', ...campos }),
    projeto_slug: projeto,
    projeto_nome: projeto === 'skyle' ? 'Skyle' : 'Notas',
    projeto_tipo: 'web',
    commit: null,
  }
}

function abrirRevisar(aguardando: Aguardando[]) {
  const skyle = umProjeto()
  const notas = umProjeto({ id: 2, slug: 'notas', nome: 'Notas' })
  const api = instalarApiFalsa({
    projetos: [skyle, notas],
    resumos: [umResumo(skyle), umResumo(notas)],
    cards: aguardando.map((item) => item.card),
    aguardando,
  })
  localStorage.setItem('skyle.token', TOKEN)
  window.history.replaceState(null, '', '/revisar')
  render(<App />)
  return api
}

const cardAtual = () => screen.getByRole('region', { name: 'Card em revisão' })
const fila = () => screen.getByRole('navigation', { name: 'Fila de revisão' })

describe('Revisar', () => {
  beforeEach(() => localStorage.removeItem('skyle.revisar.hoje'))

  it('agrupa a fila por projeto, do mais antigo para o mais novo, e só a idade acima de 7 dias fica em destaque', async () => {
    abrirRevisar([
      emTestes(2, 1, {}, 'notas'),
      emTestes(1, 9),
      emTestes(3, 0.5),
    ])

    expect(await screen.findByRole('heading', { name: 'Revisar', level: 1 })).toBeInTheDocument()
    expect(await screen.findByText('3 cards esperando seu teste, do mais antigo para o mais novo')).toBeInTheDocument()
    expect(screen.getByRole('progressbar', { name: 'Revisados hoje' })).toHaveAttribute('aria-valuenow', '0')
    const grupos = within(fila()).getAllByRole('region')
    expect(grupos.map((grupo) => grupo.getAttribute('aria-label'))).toEqual(['Skyle', 'Notas'])
    const itens = within(grupos[0]).getAllByRole('button', { name: /Card \d/ })
    expect(itens.map((item) => item.textContent)).toEqual([expect.stringContaining('Card 1#1Claude'), expect.stringContaining('Card 3#3Claude')])
    expect(within(itens[0]).getByText('há 9 dias')).toHaveClass('revisar__idade--antiga')
    expect(within(itens[1]).getByText('há 12 h')).not.toHaveClass('revisar__idade--antiga')
    expect(within(itens[0]).getByRole('img', { name: 'pendente' })).toBeInTheDocument()
    expect(within(cardAtual()).getByRole('heading', { name: 'Card 1' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Revisar, 3 cards em testes' })).toHaveAttribute('aria-current', 'page')
  })

  it('mostra marco, Como testar, CHANGELOG em lista, commits e anexos, ou o aviso sem passos', async () => {
    const comPassos = emTestes(5, 2, {
      nota_agente: 'Fila pronta.',
      changelog_linha: '- Added: Fila de revisão (#5). - Fixed: idade em dias (#5).',
      testar: ['Abra a fila.', 'Aperte C.'],
    })
    comPassos.marco_nome = '1.5.0 Conforto'
    comPassos.commits = [{ hash_curto: 'abc1234', titulo: 'feat: fila (#5)' }]
    comPassos.anexos = [{ id: 9, card_id: 5, mime: 'image/png', criado_em: new Date().toISOString() }]
    abrirRevisar([comPassos, emTestes(6, 1, { nota_agente: 'Resumo antigo.' })])

    const atual = await screen.findByRole('region', { name: 'Card em revisão' })
    expect(await within(atual).findByText('Fila pronta.')).toBeInTheDocument()
    expect(within(atual).getByText('1.5.0 Conforto')).toBeInTheDocument()
    const testar = within(atual).getByRole('region', { name: 'Como testar' })
    expect(within(testar).getAllByRole('checkbox')).toHaveLength(2)
    const changelog = within(within(atual).getByRole('region', { name: 'No CHANGELOG' })).getAllByRole('listitem')
    expect(changelog.map((linha) => linha.textContent)).toEqual(['AddedFila de revisão (#5).', 'Fixedidade em dias (#5).'])
    const evidencias = within(atual).getByRole('region', { name: 'Commits e anexos' })
    expect(within(evidencias).getByText('abc1234')).toBeInTheDocument()
    expect(evidencias.querySelectorAll('.anexo')).toHaveLength(1)

    fireEvent.keyDown(window, { key: 'ArrowRight' })
    expect(await within(cardAtual()).findByText('Resumo antigo.')).toBeInTheDocument()
    expect(within(cardAtual()).getByText('O agente não deixou passos para este card. Confira pelo resumo e pelo CHANGELOG.')).toBeInTheDocument()
    expect(within(cardAtual()).getByText('Nenhum commit ligado e nenhum anexo.')).toBeInTheDocument()
  })

  it('C conclui, R abre os motivos rápidos e os atalhos não valem enquanto o campo tem foco', async () => {
    const api = abrirRevisar([emTestes(1, 2), emTestes(2, 1)])
    await within(await screen.findByRole('region', { name: 'Card em revisão' })).findByRole('heading', { name: 'Card 1' })

    fireEvent.keyDown(window, { key: 'c' })
    await waitFor(() => expect(api.chamadas).toContainEqual({ metodo: 'POST', caminho: '/api/projetos/skyle/concluir-em-testes', corpo: { cards: [1] } }))
    expect(await within(cardAtual()).findByRole('heading', { name: 'Card 2' })).toBeInTheDocument()
    expect(screen.getByRole('status')).toHaveTextContent('#1 concluído')

    fireEvent.keyDown(window, { key: 'r' })
    const motivos = await screen.findByRole('group', { name: 'Motivos rápidos' })
    expect(within(motivos).getByRole('button', { name: 'Não funciona' })).toHaveFocus()
    fireEvent.click(within(cardAtual()).getByRole('button', { name: 'Reabrir o card' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Marque um motivo ou escreva o que não funcionou antes de reabrir.')

    const detalhes = screen.getByLabelText('Detalhes para o agente')
    detalhes.focus()
    fireEvent.keyDown(detalhes, { key: 'c' })
    expect(api.chamadas.filter((chamada) => chamada.caminho.endsWith('concluir-em-testes'))).toHaveLength(1)

    fireEvent.click(within(motivos).getByRole('button', { name: 'Erro no console' }))
    expect(within(motivos).getByRole('button', { name: 'Erro no console' })).toHaveAttribute('aria-pressed', 'true')
    fireEvent.change(detalhes, { target: { value: 'O atalho não respondeu.' } })
    fireEvent.click(within(cardAtual()).getByRole('button', { name: 'Reabrir o card' }))
    await waitFor(() => expect(api.chamadas).toContainEqual({ metodo: 'POST', caminho: '/api/cards/2/reabrir', corpo: { motivo: 'O atalho não respondeu.', motivos: ['erro_console'] } }))

    expect(await screen.findByRole('heading', { name: 'Tudo revisado' })).toBeInTheDocument()
    expect(screen.getByText('2 de 2')).toBeInTheDocument()
    expect(within(fila()).getByRole('img', { name: 'concluído' })).toBeInTheDocument()
    expect(within(fila()).getByRole('img', { name: 'reaberto' })).toBeInTheDocument()
  })

  it('"Concluir os N" conclui o grupo e Desfazer devolve os cards para a fila', async () => {
    const api = abrirRevisar([emTestes(1, 3), emTestes(2, 2), emTestes(3, 1, {}, 'notas')])
    const grupo = within(await screen.findByRole('navigation', { name: 'Fila de revisão' })).getByRole('region', { name: 'Skyle' })

    fireEvent.click(await within(grupo).findByRole('button', { name: 'Concluir os 2' }))
    await waitFor(() => expect(api.chamadas).toContainEqual({ metodo: 'POST', caminho: '/api/projetos/skyle/concluir-em-testes', corpo: { cards: [1, 2] } }))
    expect(await within(cardAtual()).findByRole('heading', { name: 'Card 3' })).toBeInTheDocument()
    const aviso = screen.getByRole('status')
    expect(aviso).toHaveTextContent('2 cards de Skyle concluídos')

    fireEvent.click(within(aviso).getByRole('button', { name: 'Desfazer' }))
    await waitFor(() => expect(api.chamadas).toContainEqual({ metodo: 'POST', caminho: '/api/projetos/skyle/desfazer-revisao', corpo: { cards: [1, 2] } }))
    expect(await within(cardAtual()).findByRole('heading', { name: 'Card 1' })).toBeInTheDocument()
    expect(screen.queryByRole('status')).not.toBeInTheDocument()
    expect(within(fila()).queryByRole('img', { name: 'concluído' })).not.toBeInTheDocument()
  })

  it('o aviso com Desfazer some sozinho depois de alguns segundos', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    try {
      abrirRevisar([emTestes(1, 2), emTestes(2, 1)])
      await within(await screen.findByRole('region', { name: 'Card em revisão' })).findByRole('heading', { name: 'Card 1' })
      fireEvent.keyDown(window, { key: 'c' })
      expect(await screen.findByRole('status')).toBeInTheDocument()
      await act(async () => { await vi.advanceTimersByTimeAsync(6500) })
      expect(screen.queryByRole('status')).not.toBeInTheDocument()
    } finally {
      vi.useRealTimers()
    }
  })

  it('sem cards em testes, mostra "Tudo revisado"', async () => {
    abrirRevisar([])
    expect(await screen.findByRole('heading', { name: 'Tudo revisado' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Revisar' })).toBeInTheDocument()
  })
})

describe('entradasDoChangelog', () => {
  it('separa entradas coladas na mesma linha depois da referência ao card', () => {
    expect(entradasDoChangelog('- Resumo diário (#15) - Aviso de deploy (#15) - Falha no workflow (#15)')).toEqual([
      { categoria: null, texto: 'Resumo diário (#15)' },
      { categoria: null, texto: 'Aviso de deploy (#15)' },
      { categoria: null, texto: 'Falha no workflow (#15)' },
    ])
  })

  it('usa os títulos ### e o prefixo de categoria, e junta linhas de continuação', () => {
    expect(entradasDoChangelog('### Added\n- Tela nova\n  com fila (#1).\n### Corrigido\n- Idade (#1).\n- Changed: barra (#1).')).toEqual([
      { categoria: 'Added', texto: 'Tela nova com fila (#1).' },
      { categoria: 'Fixed', texto: 'Idade (#1).' },
      { categoria: 'Changed', texto: 'barra (#1).' },
    ])
  })

  it('não separa um hífen que não vem depois de uma referência', () => {
    expect(entradasDoChangelog('Cópia - parte A e parte B (#2)')).toEqual([{ categoria: null, texto: 'Cópia - parte A e parte B (#2)' }])
    expect(entradasDoChangelog(null)).toEqual([])
  })
})

describe('"Concluir os N" com muitos cards (#144)', () => {
  beforeEach(() => localStorage.removeItem('skyle.revisar.hoje'))

  it('com mais de 5 cards pergunta antes; cancelar não conclui nada', async () => {
    const cards = [1, 2, 3, 4, 5, 6].map((id) => emTestes(id, 7 - id))
    const api = abrirRevisar(cards)
    const grupo = within(await screen.findByRole('navigation', { name: 'Fila de revisão' })).getByRole('region', { name: 'Skyle' })

    fireEvent.click(await within(grupo).findByRole('button', { name: 'Concluir os 6' }))
    const pergunta = screen.getByRole('alertdialog')
    expect(pergunta).toHaveTextContent('Concluir os 6 cards em testes de Skyle? Dá para desfazer logo depois.')
    fireEvent.click(within(pergunta).getByRole('button', { name: 'Cancelar' }))
    expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument()
    expect(api.chamadas.some((chamada) => chamada.caminho.endsWith('concluir-em-testes'))).toBe(false)

    fireEvent.click(within(grupo).getByRole('button', { name: 'Concluir os 6' }))
    fireEvent.click(within(screen.getByRole('alertdialog')).getByRole('button', { name: 'Concluir os 6' }))
    await waitFor(() => expect(api.chamadas).toContainEqual({ metodo: 'POST', caminho: '/api/projetos/skyle/concluir-em-testes', corpo: { cards: [1, 2, 3, 4, 5, 6] } }))
    expect(await screen.findByRole('status')).toHaveTextContent('6 cards de Skyle concluídos')
  })

  it('com até 5 cards conclui direto, só com o Desfazer', async () => {
    const api = abrirRevisar([1, 2, 3, 4, 5].map((id) => emTestes(id, 6 - id)))
    const grupo = within(await screen.findByRole('navigation', { name: 'Fila de revisão' })).getByRole('region', { name: 'Skyle' })

    fireEvent.click(await within(grupo).findByRole('button', { name: 'Concluir os 5' }))
    expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument()
    await waitFor(() => expect(api.chamadas.some((chamada) => chamada.caminho.endsWith('concluir-em-testes'))).toBe(true))
  })
})
