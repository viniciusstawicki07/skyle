// SPDX-License-Identifier: AGPL-3.0-or-later
import { fireEvent, render, screen, within } from '@testing-library/react'
import { App } from '../../App.tsx'
import { AbaKanban } from './AbaKanban.tsx'
import type { Card, Marco } from '../../api/tipos.ts'
import { entrarEm, instalarApiFalsa, umCard, umEvento, umMarco, umProjeto, umResumo } from '../../test/apiFalsa.ts'

const DIA = 24 * 60 * 60_000

function abrirKanban(
  cards: Card[],
  limite = 3,
  visiveisConcluido = 5,
  marcos: Marco[] = [umMarco({ id: 1, nome: 'v1' }), umMarco({ id: 2, nome: 'v2', ordem: 1 })],
) {
  const projeto = umProjeto({ limite_em_andamento: limite, visiveis_concluido: visiveisConcluido })
  const api = instalarApiFalsa({
    projetos: [projeto],
    resumos: [umResumo(projeto)],
    cards,
    marcos,
  })
  entrarEm('/projetos/skyle/kanban')
  render(<App />)
  return api
}

const coluna = (nome: string) => screen.findByRole('region', { name: nome })

describe('Kanban', () => {
  it('mostra só os últimos concluídos, com "Mostrar tudo (N)" e "Mostrar menos"', async () => {
    const agora = Date.now()
    abrirKanban(
      Array.from({ length: 4 }, (_, indice) =>
        umCard({
          id: 30 + indice,
          titulo: `Feito ${indice + 1}`,
          coluna: 'done',
          posicao: indice,
          concluido_em: new Date(agora - (4 - indice) * 60_000).toISOString(),
        }),
      ),
      3,
      2,
    )

    const concluido = await coluna('Concluído')
    expect(within(concluido).getByText('Feito 4')).toBeInTheDocument()
    expect(within(concluido).getByText('Feito 3')).toBeInTheDocument()
    expect(within(concluido).queryByText('Feito 2')).not.toBeInTheDocument()

    fireEvent.click(within(concluido).getByRole('button', { name: 'Mostrar tudo (4)' }))
    expect(within(concluido).getByText('Feito 1')).toBeInTheDocument()

    fireEvent.click(within(concluido).getByRole('button', { name: 'Mostrar menos' }))
    expect(within(concluido).queryByText('Feito 1')).not.toBeInTheDocument()
  })


  it('mostra os cards nas colunas com tipo, autor, nota do agente e CHANGELOG', async () => {
    abrirKanban([
      umCard({ id: 1, titulo: 'Exportar PDF', tipo: 'feature' }),
      umCard({
        id: 2,
        titulo: 'Fila offline',
        coluna: 'testing',
        autor: 'claude',
        nota_agente: 'Como testar: sincronize offline.',
        changelog_linha: '- Fila offline (#2)',
      }),
    ])

    const aFazer = await coluna('A fazer')
    expect(within(aFazer).getByText('Exportar PDF')).toBeInTheDocument()
    expect(within(aFazer).getByText('feature')).toBeInTheDocument()
    expect(within(aFazer).getByRole('img', { name: 'Criado por Você' })).toBeInTheDocument()
    const emTestes = await coluna('Em testes')
    expect(within(emTestes).getByText('#2')).toBeInTheDocument()
    expect(within(emTestes).getByRole('img', { name: 'Criado por Claude' })).toBeInTheDocument()
    expect(within(emTestes).getByText('Como testar: sincronize offline.')).toBeInTheDocument()
    expect(within(emTestes).getByText('- Fila offline (#2)')).toBeInTheDocument()
    expect(within(emTestes).getByText('aguardando você')).toBeInTheDocument()
  })

  it('recolhe um card sem esconder identidade ou ações e mantém o estado ao mover', async () => {
    abrirKanban([
      umCard({
        id: 1,
        titulo: 'Exportar PDF',
        tipo: 'feature',
        descricao: 'Descrição que some ao recolher.',
        nota_agente: 'Nota de implementação.',
        passos: [{ texto: 'Validar exportação', concluido: false }],
        changelog_linha: '- Exportação disponível (#1)',
      }),
    ])

    const aFazer = await coluna('A fazer')
    const card = within(aFazer).getByRole('article', { name: '#1 Exportar PDF' })
    expect(within(card).getByText('Descrição que some ao recolher.')).toBeInTheDocument()
    expect(within(card).getByRole('button', { name: 'Recolher card #1' })).toHaveAttribute('aria-expanded', 'true')

    fireEvent.keyDown(within(card).getByRole('button', { name: 'Recolher card #1' }), { key: 'Enter' })
    expect(card).not.toHaveClass('kanban-card--arrastando')
    fireEvent.click(within(card).getByRole('button', { name: 'Recolher card #1' }))

    expect(within(card).getByText('#1')).toBeInTheDocument()
    expect(within(card).getByText('feature')).toBeInTheDocument()
    expect(within(card).getByText('Exportar PDF')).toBeInTheDocument()
    expect(within(card).queryByText('Descrição que some ao recolher.')).not.toBeInTheDocument()
    expect(within(card).queryByText('Nota de implementação.')).not.toBeInTheDocument()
    expect(within(card).queryByText('Validar exportação')).not.toBeInTheDocument()
    expect(within(card).getByRole('button', { name: 'Abrir detalhes do card #1' })).toBeInTheDocument()

    fireEvent.click(within(card).getByRole('button', { name: 'Mover #1 para Em andamento' }))
    const emAndamento = await coluna('Em andamento')
    const movido = within(emAndamento).getByRole('article', { name: '#1 Exportar PDF' })
    expect(within(movido).getByRole('button', { name: 'Expandir card #1' })).toHaveAttribute('aria-expanded', 'false')
    expect(within(movido).queryByText('Descrição que some ao recolher.')).not.toBeInTheDocument()

    fireEvent.click(within(movido).getByRole('button', { name: 'Abrir detalhes do card #1' }))
    expect(await screen.findByRole('dialog', { name: 'Exportar PDF' })).toBeInTheDocument()
  })

  it('recolhe o quadro completo, respeita exceções individuais em filtros e cards concluídos ocultos', async () => {
    const agora = Date.now()
    abrirKanban([
      umCard({ id: 1, numero: 1, titulo: 'Bug do Codex', tipo: 'bug', autor: 'codex', descricao: 'Detalhe do bug.' }),
      umCard({ id: 2, numero: 2, titulo: 'Feature minha', tipo: 'feature', descricao: 'Detalhe da feature.' }),
      umCard({ id: 3, numero: 3, titulo: 'Concluído recente', coluna: 'done', concluido_em: new Date(agora - 60_000).toISOString(), descricao: 'Resumo recente.' }),
      umCard({ id: 4, numero: 4, titulo: 'Concluído antigo', coluna: 'done', concluido_em: new Date(agora - 10 * DIA).toISOString(), descricao: 'Resumo antigo.' }),
    ], 3, 1)

    expect(await screen.findByText('Detalhe do bug.')).toBeInTheDocument()
    expect(screen.queryByText('Concluído antigo')).not.toBeInTheDocument()
    fireEvent.click(screen.getByLabelText('Ocultar concluídos há mais de 7 dias'))
    fireEvent.click(screen.getByRole('button', { name: 'Recolher todos' }))
    expect(screen.queryByText('Detalhe do bug.')).not.toBeInTheDocument()

    fireEvent.change(screen.getByLabelText('Filtrar por tipo'), { target: { value: 'bug' } })
    const bug = await coluna('A fazer')
    fireEvent.click(within(bug).getByRole('button', { name: 'Expandir card #1' }))
    expect(within(bug).getByText('Detalhe do bug.')).toBeInTheDocument()

    fireEvent.change(screen.getByLabelText('Filtrar por tipo'), { target: { value: 'todos' } })
    expect(screen.getByText('Detalhe do bug.')).toBeInTheDocument()
    expect(screen.queryByText('Detalhe da feature.')).not.toBeInTheDocument()

    const concluido = await coluna('Concluído')
    fireEvent.click(within(concluido).getByRole('button', { name: 'Mostrar tudo (2)' }))
    const antigo = within(concluido).getByRole('article', { name: '#4 Concluído antigo' })
    expect(within(antigo).getByRole('button', { name: 'Expandir card #4' })).toHaveAttribute('aria-expanded', 'false')
    expect(within(antigo).queryByText('Resumo antigo.')).not.toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: 'Expandir todos' }))
    expect(screen.getByText('Detalhe da feature.')).toBeInTheDocument()
    expect(screen.getByText('Resumo antigo.')).toBeInTheDocument()
  })

  it('mantém recolhimento após recarga por evento e separa projetos com slug especial', async () => {
    const projeto = umProjeto({ slug: 'constructor' })
    const card = umCard({ id: 4, numero: 4, titulo: 'Revisar versão', descricao: 'Versão inicial.' })
    const fake = instalarApiFalsa({
      projetos: [projeto],
      resumos: [umResumo(projeto)],
      cards: [card],
      marcos: [],
    })
    entrarEm('/projetos/constructor/kanban')
    const renderizado = render(<AbaKanban projeto={projeto} aoMudar={() => {}} />)
    const controle = await screen.findByRole('button', { name: 'Recolher card #4' })
    fireEvent.click(controle)

    fake.banco.cards[0] = { ...fake.banco.cards[0], coluna: 'doing', descricao: 'Versão atualizada.' }
    renderizado.rerender(
      <AbaKanban
        projeto={projeto}
        eventosNovos={[umEvento({ ator: 'claude', tipo: 'card_movido', card_id: 4, projeto_slug: 'constructor', texto: '#4 movido para Em andamento' })]}
        aoMudar={() => {}}
      />,
    )

    const emAndamento = await coluna('Em andamento')
    const atualizado = await within(emAndamento).findByRole('article', { name: '#4 Revisar versão' })
    expect(within(atualizado).getByRole('button', { name: 'Expandir card #4' })).toHaveAttribute('aria-expanded', 'false')
    expect(within(atualizado).queryByText('Versão atualizada.')).not.toBeInTheDocument()

    const outroProjeto = umProjeto({ id: 9, slug: 'teclado', nome: 'Teclado' })
    fake.banco.cards[0] = umCard({ id: 4, numero: 4, projeto_id: outroProjeto.id, titulo: 'Card do teclado' })
    renderizado.rerender(<AbaKanban projeto={outroProjeto} aoMudar={() => {}} />)
    expect(await screen.findByRole('button', { name: 'Recolher card #4' })).toHaveAttribute('aria-expanded', 'true')

    fake.banco.cards[0] = { ...fake.banco.cards[0], projeto_id: projeto.id, titulo: 'Revisar versão' }
    renderizado.rerender(<AbaKanban projeto={projeto} aoMudar={() => {}} />)
    expect(await screen.findByRole('button', { name: 'Expandir card #4' })).toHaveAttribute('aria-expanded', 'false')
  })

  it('move o card para a próxima coluna, salva a posição na API e destaca o card', async () => {
    const { chamadas } = abrirKanban([
      umCard({ id: 1, titulo: 'Exportar PDF' }),
      umCard({ id: 2, titulo: 'Em curso', coluna: 'doing' }),
    ])

    fireEvent.click(await screen.findByRole('button', { name: 'Mover #1 para Em andamento' }))

    const emAndamento = await coluna('Em andamento')
    expect(within(emAndamento).getByText('Exportar PDF')).toBeInTheDocument()
    expect(within(await coluna('A fazer')).queryByText('Exportar PDF')).not.toBeInTheDocument()
    expect(chamadas).toContainEqual({ metodo: 'PATCH', caminho: '/api/cards/1', corpo: { coluna: 'doing', posicao: 1 } })
    expect(within(emAndamento).getByText('Exportar PDF').closest('.kanban-card')?.className).toMatch(
      /kanban-card--movido-/,
    )
  })

  it('o usuário pode concluir pela interface', async () => {
    const { chamadas } = abrirKanban([umCard({ id: 7, titulo: 'Pronto', coluna: 'testing' })])

    fireEvent.click(await screen.findByRole('button', { name: 'Mover #7 para Concluído' }))

    expect(within(await coluna('Concluído')).getByText('Pronto')).toBeInTheDocument()
    expect(chamadas).toContainEqual({ metodo: 'PATCH', caminho: '/api/cards/7', corpo: { coluna: 'done', posicao: 0 } })
  })

  it('avisa quando "Em andamento" passa do limite do projeto', async () => {
    abrirKanban(
      [1, 2, 3].map((id) => umCard({ id, coluna: 'doing', posicao: id })),
      2,
    )

    expect(await screen.findByText('"Em andamento" tem 3 cards, acima do limite de 2.')).toHaveAttribute(
      'role',
      'status',
    )
    const emAndamento = await coluna('Em andamento')
    expect(emAndamento).toHaveClass('kanban__coluna--estourada')
    expect(within(emAndamento).getByText('3/2')).toBeInTheDocument()
  })

  it('dentro do limite mostra só o máximo', async () => {
    abrirKanban([umCard({ id: 1, coluna: 'doing' })])

    const emAndamento = await coluna('Em andamento')
    expect(within(emAndamento).getByText('máx. 3')).toBeInTheDocument()
    expect(emAndamento).not.toHaveClass('kanban__coluna--estourada')
    expect(screen.queryByText(/acima do limite de/)).not.toBeInTheDocument()
  })

  it('filtra por tipo, autor e marco, e oculta concluídos antigos', async () => {
    abrirKanban([
      umCard({ id: 1, titulo: 'Bug do Codex', tipo: 'bug', autor: 'codex', marco_id: 2 }),
      umCard({ id: 2, titulo: 'Feature minha', tipo: 'feature', marco_id: 1 }),
      umCard({
        id: 3,
        titulo: 'Concluído antigo',
        coluna: 'done',
        concluido_em: new Date(Date.now() - 10 * DIA).toISOString(),
      }),
    ])
    await screen.findByText('Bug do Codex')
    expect(screen.queryByText('Concluído antigo')).not.toBeInTheDocument()

    fireEvent.change(screen.getByLabelText('Filtrar por tipo'), { target: { value: 'bug' } })
    expect(screen.queryByText('Feature minha')).not.toBeInTheDocument()
    expect(screen.getByText('Bug do Codex')).toBeInTheDocument()

    fireEvent.change(screen.getByLabelText('Filtrar por tipo'), { target: { value: 'todos' } })
    fireEvent.change(screen.getByLabelText('Filtrar por autor'), { target: { value: 'voce' } })
    expect(screen.queryByText('Bug do Codex')).not.toBeInTheDocument()
    expect(screen.getByText('Feature minha')).toBeInTheDocument()

    fireEvent.change(screen.getByLabelText('Filtrar por autor'), { target: { value: 'todos' } })
    fireEvent.change(await screen.findByLabelText('Filtrar por marco'), { target: { value: '2' } })
    expect(screen.queryByText('Feature minha')).not.toBeInTheDocument()
    expect(screen.getByText('Bug do Codex')).toBeInTheDocument()

    fireEvent.change(screen.getByLabelText('Filtrar por marco'), { target: { value: 'todos' } })
    fireEvent.click(screen.getByLabelText('Ocultar concluídos há mais de 7 dias'))
    expect(screen.getByText('Concluído antigo')).toBeInTheDocument()
  })

  it('mostra a versão-alvo nos filtros dos marcos quando disponível', async () => {
    abrirKanban([], 3, 5, [
      umMarco({ id: 1, nome: 'Preparação', versao_alvo: '1.2.3' }),
      umMarco({ id: 2, nome: 'Pesquisa', versao_alvo: null, ordem: 1 }),
    ])

    const filtro = within(await screen.findByLabelText('Filtrar por marco'))
    expect(filtro.getByRole('option', { name: '1.2.3 · Preparação' })).toBeInTheDocument()
    expect(filtro.getByRole('option', { name: 'Pesquisa' })).toBeInTheDocument()
  })

  it('adiciona um card em "A fazer"', async () => {
    const { chamadas } = abrirKanban([])

    fireEvent.click(await screen.findByRole('button', { name: '+ Adicionar card' }))
    fireEvent.change(screen.getByLabelText('Título do card'), { target: { value: 'Nova ideia' } })
    fireEvent.change(screen.getByLabelText('Tipo do card'), { target: { value: 'feature' } })
    fireEvent.click(screen.getByRole('button', { name: 'Adicionar' }))

    expect(await within(await coluna('A fazer')).findByText('Nova ideia')).toBeInTheDocument()
    expect(chamadas).toContainEqual({
      metodo: 'POST',
      caminho: '/api/projetos/skyle/cards',
      corpo: { titulo: 'Nova ideia', tipo: 'feature' },
    })
  })

  it('permite desvincular o card do marco pelo detalhe acessível', async () => {
    const card = umCard({ id: 4, titulo: 'Revisar versão', marco_id: 1 })
    const { chamadas } = abrirKanban([card])
    const abrir = await screen.findByRole('button', { name: 'Abrir detalhes do card #4' })

    abrir.focus()
    fireEvent.click(abrir)

    const dialogo = await screen.findByRole('dialog', { name: 'Revisar versão' })
    const seletor = within(dialogo).getByLabelText('Marco do card')
    expect(within(dialogo).getByRole('option', { name: 'Sem marco' })).toBeInTheDocument()
    fireEvent.change(seletor, { target: { value: '' } })
    fireEvent.click(within(dialogo).getByRole('button', { name: 'Salvar marco' }))

    expect(await within(dialogo).findByRole('status')).toHaveTextContent('Marco atualizado.')
    expect(chamadas).toContainEqual({ metodo: 'PATCH', caminho: '/api/cards/4', corpo: { marco_id: null } })
    fireEvent.click(within(dialogo).getByRole('button', { name: 'Fechar' }))
    expect(abrir).toHaveFocus()
  })

  it('atualiza o detalhe aberto após evento externo e preserva a seleção local pendente', async () => {
    const projeto = umProjeto()
    const fake = instalarApiFalsa({
      projetos: [projeto],
      resumos: [umResumo(projeto)],
      cards: [umCard({ id: 4, titulo: 'Revisar versão', marco_id: 1 })],
      marcos: [1, 2, 3].map((id) => umMarco({ id, nome: `v${id}`, ordem: id - 1 })),
    })
    entrarEm('/projetos/skyle/kanban')
    const renderizado = render(<AbaKanban projeto={projeto} aoMudar={() => {}} />)
    fireEvent.click(await screen.findByRole('button', { name: 'Abrir detalhes do card #4' }))
    const dialogo = await screen.findByRole('dialog', { name: 'Revisar versão' })
    const seletor = within(dialogo).getByLabelText('Marco do card')
    fireEvent.change(seletor, { target: { value: '2' } })

    fake.banco.cards[0] = umCard({
      id: 4,
      titulo: 'Revisar versão',
      descricao: 'Atualização feita pelo agente.',
      coluna: 'testing',
      marco_id: 3,
    })
    renderizado.rerender(
      <AbaKanban
        projeto={projeto}
        eventosNovos={[umEvento({ ator: 'claude', tipo: 'card_movido', card_id: 4, texto: '#4 movido para Em testes' })]}
        aoMudar={() => {}}
      />,
    )

    expect(await within(dialogo).findByText('Atualização feita pelo agente.')).toBeInTheDocument()
    expect(within(dialogo).getByText('Em testes')).toBeInTheDocument()
    expect(within(dialogo).getByLabelText('Marco do card')).toHaveValue('2')
    expect(within(dialogo).getByRole('button', { name: 'Salvar marco' })).toBeEnabled()
  })
})
