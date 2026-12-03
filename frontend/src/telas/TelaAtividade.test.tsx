// SPDX-License-Identifier: AGPL-3.0-or-later
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { api } from '../api/cliente.ts'
import type { EventoAtividade } from '../api/tipos.ts'
import { TelaAtividade } from './TelaAtividade.tsx'
import { umEvento, umProjeto, umWorkspace } from '../test/apiFalsa.ts'

function evento(id: number, texto: string, campos: Partial<EventoAtividade> = {}): EventoAtividade {
  return {
    ...umEvento({ id, texto, em: new Date(Date.now() - id * 60_000).toISOString() }),
    url: `/projetos/skyle/kanban?card_id=${id}`,
    card_numero: id,
    ...campos,
  }
}

describe('TelaAtividade', () => {
  afterEach(() => {
    vi.restoreAllMocks()
    Object.defineProperty(window, 'scrollY', { configurable: true, value: 0 })
  })

  it('filtra por tipo e conserva escopo e período ao carregar a próxima página', async () => {
    const primeira = evento(30, 'Card recente')
    const antiga = evento(29, 'Card anterior')
    const feed = vi.spyOn(api, 'feedAtividade').mockImplementation(async (consulta) => consulta.cursor
      ? { eventos: [antiga], proximo_cursor: null }
      : { eventos: [primeira], proximo_cursor: 'cursor-opaco' })
    vi.spyOn(api, 'projetos').mockResolvedValue([umProjeto()])

    render(<TelaAtividade workspaces={[umWorkspace()]} workspaceAtivo={umWorkspace()} eventosNovos={[]} />)

    expect(await screen.findByText('Card recente')).toBeInTheDocument()
    expect(feed).toHaveBeenCalledWith({ workspace_id: 1, dias: 7, limite: 30, selos: false }, expect.any(AbortSignal))
    fireEvent.change(screen.getByLabelText('Tipo'), { target: { value: 'card_movido' } })
    await waitFor(() => expect(feed).toHaveBeenLastCalledWith(
      { workspace_id: 1, tipo: 'card_movido', dias: 7, limite: 30, selos: false },
      expect.any(AbortSignal),
    ))
    fireEvent.click(await screen.findByRole('button', { name: 'Carregar mais' }))
    expect(await screen.findByText('Card anterior')).toBeInTheDocument()
    expect(feed).toHaveBeenLastCalledWith(
      { workspace_id: 1, tipo: 'card_movido', dias: 7, limite: 30, selos: false, cursor: 'cursor-opaco' },
      expect.any(AbortSignal),
    )
  })

  it('reconcilia mais de 30 eventos no refresh manual e mantém o cursor depois da borda histórica', async () => {
    const topoAntigo = evento(2, 'Histórico recente', { em: new Date(Date.now() - 5 * 86_400_000).toISOString() })
    const fundoAntigo = evento(1, 'Histórico carregado', { em: new Date(Date.now() - 6 * 86_400_000).toISOString() })
    const loteNovo = Array.from({ length: 50 }, (_, indice) => evento(
      1_000 - indice,
      `Evento novo ${indice + 1}`,
      { em: new Date(Date.now() - indice * 60_000).toISOString() },
    ))
    const feed = vi.spyOn(api, 'feedAtividade').mockImplementation(async (consulta) => {
      if (consulta.cursor === 'cursor-inicial') return { eventos: [fundoAntigo], proximo_cursor: 'cursor-inicial-2' }
      if (consulta.cursor === 'cursor-reconciliar') return { eventos: [...loteNovo.slice(30), topoAntigo, fundoAntigo], proximo_cursor: 'cursor-reconciliar-3' }
      if (consulta.cursor === 'cursor-reconciliar-3') return { eventos: [evento(0, 'Histórico seguinte')], proximo_cursor: null }
      if (consulta.cursor === 'cursor-inicial-2') return { eventos: [evento(0, 'Histórico seguinte')], proximo_cursor: null }
      if (feed.mock.calls.filter(([item]) => !item.cursor).length > 1) {
        return { eventos: loteNovo.slice(0, 30), proximo_cursor: 'cursor-reconciliar' }
      }
      return { eventos: [topoAntigo], proximo_cursor: 'cursor-inicial' }
    })
    vi.spyOn(api, 'projetos').mockResolvedValue([umProjeto()])

    render(<TelaAtividade workspaces={[umWorkspace()]} workspaceAtivo={umWorkspace()} eventosNovos={[]} />)
    expect(await screen.findByText('Histórico recente')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Carregar mais' }))
    expect(await screen.findByText('Histórico carregado')).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: 'Atualizar agora' }))
    expect(await screen.findByText('Evento novo 50')).toBeInTheDocument()
    expect(screen.getByText('Evento novo 1')).toBeInTheDocument()
    expect(screen.getByText('Histórico carregado')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Carregar mais' }))
    expect(await screen.findByText('Histórico seguinte')).toBeInTheDocument()
    expect(feed).toHaveBeenLastCalledWith(
      { workspace_id: 1, dias: 7, limite: 30, selos: false, cursor: 'cursor-reconciliar-3' },
      expect.any(AbortSignal),
    )
  })

  it('mescla o lote incremental diretamente, inclusive commit retroativo, sem perder o cursor das páginas abertas', async () => {
    vi.spyOn(window, 'scrollTo').mockImplementation(() => undefined)
    const agora = Date.now()
    const topo = evento(100, 'Topo da atividade', { em: new Date(agora - 20 * 60_000).toISOString() })
    const antigo = evento(50, 'Atividade antiga', { em: new Date(agora - 2 * 86_400_000).toISOString() })
    const lote = Array.from({ length: 50 }, (_, indice) => evento(
      1_000 + indice,
      indice === 25 ? 'Commit retroativo' : `Incremental ${indice + 1}`,
      indice === 25
        ? { tipo: 'commit_ligado', em: new Date(agora - 75 * 60_000).toISOString(), url: '/projetos/skyle/commits' }
        : { em: new Date(agora - (indice + 1) * 60_000).toISOString() },
    ))
    const feed = vi.spyOn(api, 'feedAtividade').mockImplementation(async (consulta) => consulta.cursor
      ? { eventos: [antigo], proximo_cursor: 'cursor-2' }
      : { eventos: [topo], proximo_cursor: 'cursor-1' })
    vi.spyOn(api, 'projetos').mockResolvedValue([umProjeto()])
    const props = { workspaces: [umWorkspace()], workspaceAtivo: umWorkspace(), eventosNovos: [] }
    const tela = render(<TelaAtividade {...props} />)
    expect(await screen.findByText('Topo da atividade')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Carregar mais' }))
    expect(await screen.findByText('Atividade antiga')).toBeInTheDocument()
    const chamadasAteAqui = feed.mock.calls.length
    Object.defineProperty(window, 'scrollY', { configurable: true, value: 300 })

    tela.rerender(<TelaAtividade {...props} eventosNovos={lote} />)

    await waitFor(() => expect(document.querySelector('.atividade-feed__novas')).toHaveTextContent(/50 novas atividades disponíveis/))
    expect(feed).toHaveBeenCalledTimes(chamadasAteAqui)
    fireEvent.click(screen.getByRole('button', { name: 'Ver novas atividades' }))
    // Busca por texto, não por papel: com 50 eventos na tela, cada nova tentativa de um
    // findByRole calculava o nome acessível de todos os elementos, a maior parte do tempo.
    const retroativo = await screen.findByText('Commit retroativo', { exact: false })
    expect(retroativo.closest('a')).toHaveAttribute('href', '/projetos/skyle/commits')
    fireEvent.click(screen.getByRole('button', { name: 'Carregar mais' }))
    expect(feed).toHaveBeenLastCalledWith(
      { workspace_id: 1, dias: 7, limite: 30, selos: false, cursor: 'cursor-2' },
      expect.any(AbortSignal),
    )
  })

  it('aponta o evento para o destino de card fornecido pelo servidor', async () => {
    const item = evento(50, 'Abriu o card', { card_numero: 7, url: '/projetos/skyle/kanban?card=50' })
    vi.spyOn(api, 'feedAtividade').mockResolvedValue({ eventos: [item], proximo_cursor: null })
    vi.spyOn(api, 'projetos').mockResolvedValue([umProjeto()])
    const aoNavegar = vi.fn()

    render(<TelaAtividade workspaces={[umWorkspace()]} workspaceAtivo={umWorkspace()} eventosNovos={[]} aoNavegar={aoNavegar} />)

    const link = await screen.findByRole('link', { name: /Abriu o card/ })
    expect(link).toHaveAttribute(
      'href',
      '/projetos/skyle/kanban?card_id=50',
    )
    fireEvent.click(link)
    expect(aoNavegar).toHaveBeenCalledWith('/projetos/skyle/kanban?card_id=50')
    expect(aoNavegar).toHaveBeenCalledTimes(1)
  })

  it('oculta as mudanças do selo por padrão, conta as ocultas e agrupa os eventos do card', async () => {
    const criado = evento(3, '#13 criado: Formulário', { tipo: 'card_criado', card_id: 13, card_numero: 13, card_titulo: 'Formulário' })
    const testes = evento(2, '#13 em testes: pronto', { tipo: 'skyle_done', card_id: 13, card_numero: 13, card_titulo: 'Formulário' })
    const selo = evento(1, 'Selo do CHANGELOG mudou de verde para amarelo', { tipo: 'selo_alterado', card_id: null, card_numero: null })
    const feed = vi.spyOn(api, 'feedAtividade').mockImplementation(async (consulta) => consulta.selos === false
      ? { eventos: [criado, testes], proximo_cursor: null, selos_ocultos_semana: 12 }
      : { eventos: [criado, testes, selo], proximo_cursor: null })
    vi.spyOn(api, 'projetos').mockResolvedValue([umProjeto()])

    render(<TelaAtividade workspaces={[umWorkspace()]} workspaceAtivo={umWorkspace()} eventosNovos={[]} />)

    expect(await screen.findByText('12 mudanças de selo ocultas nesta semana')).toBeInTheDocument()
    expect(screen.getByRole('switch', { name: 'Mudanças do selo do CHANGELOG' })).toHaveAttribute('aria-checked', 'false')
    expect(screen.getByRole('switch', { name: 'Agrupar por card' })).toHaveAttribute('aria-checked', 'true')
    const linha = screen.getByText('#13 Formulário').closest('a') as HTMLElement
    expect(linha).toHaveTextContent(/criado \d{2}:\d{2}/)
    expect(linha).toHaveTextContent(/em testes \d{2}:\d{2}/)

    fireEvent.click(screen.getByRole('switch', { name: 'Agrupar por card' }))
    expect(screen.getByText('#13 criado: Formulário')).toBeInTheDocument()
    expect(screen.getByText('#13 em testes: pronto')).toBeInTheDocument()

    fireEvent.click(screen.getByRole('switch', { name: 'Mudanças do selo do CHANGELOG' }))
    expect(await screen.findByText('Selo do CHANGELOG mudou de verde para amarelo')).toBeInTheDocument()
    expect(feed).toHaveBeenLastCalledWith({ workspace_id: 1, dias: 7, limite: 30 }, expect.any(AbortSignal))
    expect(screen.queryByText(/ocultas nesta semana/)).not.toBeInTheDocument()
  })
})
