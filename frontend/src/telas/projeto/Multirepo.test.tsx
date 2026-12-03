// SPDX-License-Identifier: AGPL-3.0-or-later
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { App } from '../../App.tsx'
import type { Componente } from '../../api/tipos.ts'
import {
  entrarEm,
  instalarApiFalsa,
  umCard,
  umCommit,
  umProjeto,
  umResumo,
  umaListaDeCommits,
  umaVerificacao,
} from '../../test/apiFalsa.ts'

function componente(id: number, nome: string, campos: Partial<Componente> = {}): Componente {
  return {
    id,
    projeto_id: 1,
    nome,
    ordem: id - 1,
    tipo: 'web',
    pasta_container: null,
    pasta_host: `C:/Projetos/CatalogoDemo/catalogo-demo-${nome}`,
    repo_url: null,
    manifesto_versao: null,
    versao: null,
    ...campos,
  }
}

const COMPONENTES = [componente(1, 'backend', { manifesto_versao: 'VERSION' }), componente(2, 'frontend')]

function abrir(caminho: string, extras: Parameters<typeof instalarApiFalsa>[0] = {}) {
  const projeto = umProjeto({ slug: 'catalogo-demo', nome: 'Catálogo de Livros', componentes: COMPONENTES })
  const api = instalarApiFalsa({
    projetos: [projeto],
    resumos: [
      umResumo(projeto, {
        versoes: [
          { componente_id: 1, nome: 'backend', versao: '1.3.0', selo_changelog: 'verde' },
          { componente_id: 2, nome: 'frontend', versao: '1.2.0', selo_changelog: 'amarelo' },
        ],
      }),
    ],
    ...extras,
  })
  entrarEm(caminho)
  render(<App />)
  return api
}

describe('Projeto multirepo', () => {
  it('a visão geral mostra as versões lado a lado com os selos', async () => {
    abrir('/projetos/catalogo-demo')
    const secao = await screen.findByRole('region', { name: 'Versões dos componentes' })
    expect(within(secao).getByText('backend 1.3.0 · frontend 1.2.0')).toBeInTheDocument()
    expect(within(secao).getByText('CHANGELOG com avisos')).toBeInTheDocument()
  })

  it('a aba Commits junta os repositórios e filtra por componente', async () => {
    abrir('/projetos/catalogo-demo/commits', {
      commits: {
        'catalogo-demo': [
          umaListaDeCommits({
            commits: [
              umCommit({ hash: 'b'.repeat(40), titulo: 'feat: api', componente_id: 1, componente: 'backend' }),
              umCommit({ hash: 'c'.repeat(40), titulo: 'feat: tela', componente_id: 2, componente: 'frontend' }),
            ],
            componentes: [
              { componente_id: 1, nome: 'backend', disponivel: true, motivo: null, fonte: 'local', branch: 'main', ultima_tag: 'v1.3.0', versao_manifesto: '1.3.0', manifesto: 'VERSION', divergencia: null },
              { componente_id: 2, nome: 'frontend', disponivel: true, motivo: null, fonte: 'local', branch: 'main', ultima_tag: 'v1.2.0', versao_manifesto: '1.2.0', manifesto: 'package.json', divergencia: null },
            ],
          }),
        ],
        'catalogo-demo#2': [
          umaListaDeCommits({
            commits: [umCommit({ hash: 'c'.repeat(40), titulo: 'feat: tela', componente_id: 2, componente: 'frontend' })],
          }),
        ],
      },
    })
    const repositorios = await screen.findByRole('region', { name: 'Repositórios dos componentes' })
    expect(repositorios).toHaveTextContent('main · v1.3.0 · 1.3.0')
    expect(screen.getByText('feat: api').closest('li')).toHaveTextContent('backend')
    fireEvent.click(screen.getByRole('button', { name: 'frontend' }))
    await waitFor(() => expect(screen.queryByText('feat: api')).not.toBeInTheDocument())
    expect(screen.getByText('feat: tela')).toBeInTheDocument()
  })

  it('a aba Changelog troca de componente e mostra o selo do projeto', async () => {
    const verificacao = umaVerificacao({
      selo: 'amarelo',
      componentes: [
        umaVerificacao({ componente_id: 1, componente: 'backend', selo: 'verde' }),
        umaVerificacao({ componente_id: 2, componente: 'frontend', selo: 'amarelo', versoes: { ...umaVerificacao().versoes, manifesto: '1.2.0' } }),
      ],
    })
    const versao = (nome: string) => ({ nome, versao: nome, data: '2026-10-01', tag: true, grupos: [] })
    abrir('/projetos/catalogo-demo/changelog', {
      verificacoes: { 'catalogo-demo': verificacao },
      changelogs: {
        'catalogo-demo#1': { disponivel: true, motivo: null, arquivo: 'CHANGELOG.md', versoes: [versao('1.3.0')] },
        'catalogo-demo#2': { disponivel: true, motivo: null, arquivo: 'CHANGELOG.md', versoes: [versao('1.2.0')] },
      },
    })
    expect(await screen.findByRole('article', { name: '1.3.0' })).toBeInTheDocument()
    expect(screen.getByText(/Selo do projeto/)).toHaveTextContent('CHANGELOG com avisos')
    fireEvent.click(screen.getByRole('button', { name: /frontend/ }))
    expect(await screen.findByRole('article', { name: '1.2.0' })).toBeInTheDocument()
  })

  it('as Configurações adicionam, ordenam e removem componentes', async () => {
    const confirmar = vi.spyOn(window, 'confirm').mockReturnValue(true)
    const { chamadas } = abrir('/projetos/catalogo-demo/configuracoes')
    const secao = await screen.findByRole('region', { name: 'Componentes' })
    fireEvent.click(within(secao).getByRole('button', { name: 'Adicionar componente' }))
    const formulario = within(secao).getByRole('form', { name: 'Novo componente' })
    fireEvent.change(within(formulario).getByLabelText('Nome'), { target: { value: 'docs' } })
    fireEvent.click(within(formulario).getByRole('button', { name: 'Salvar componente' }))
    await waitFor(() =>
      expect(chamadas).toContainEqual(
        expect.objectContaining({ metodo: 'POST', caminho: '/api/projetos/catalogo-demo/componentes' }),
      ),
    )
    fireEvent.click(within(secao).getByRole('button', { name: 'Descer backend' }))
    await waitFor(() =>
      expect(chamadas).toContainEqual({ metodo: 'PUT', caminho: '/api/projetos/catalogo-demo/componentes/ordem', corpo: { ids: [2, 1] } }),
    )
    fireEvent.click(within(secao).getAllByRole('button', { name: 'Remover' })[0])
    await waitFor(() =>
      expect(chamadas.some((chamada) => chamada.metodo === 'DELETE' && chamada.caminho.startsWith('/api/componentes/'))).toBe(true),
    )
    expect(confirmar).toHaveBeenCalledWith(expect.stringContaining('Nada é apagado do disco'))
  })

  it('o kanban mostra o chip do componente e filtra por ele', async () => {
    abrir('/projetos/catalogo-demo/kanban', {
      cards: [
        umCard({ id: 1, titulo: 'Exportar notas', componente_id: 1 }),
        umCard({ id: 2, titulo: 'Tela de busca', componente_id: 2 }),
      ],
    })
    const cartao = await screen.findByRole('article', { name: '#1 Exportar notas' })
    expect(within(cartao).getByTitle('Componente backend')).toBeInTheDocument()
    fireEvent.change(screen.getByLabelText('Filtrar por componente'), { target: { value: '2' } })
    await waitFor(() => expect(screen.queryByRole('article', { name: '#1 Exportar notas' })).not.toBeInTheDocument())
    expect(screen.getByRole('article', { name: '#2 Tela de busca' })).toBeInTheDocument()
  })
})
