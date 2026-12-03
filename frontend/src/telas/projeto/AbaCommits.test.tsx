// SPDX-License-Identifier: AGPL-3.0-or-later
import { fireEvent, render, screen, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { App } from '../../App.tsx'
import type { CommitsProjeto } from '../../api/tipos.ts'
import { entrarEm, instalarApiFalsa, umCard, umCommit, umaListaDeCommits, umProjeto, umResumo } from '../../test/apiFalsa.ts'

function abrir(paginas: CommitsProjeto[], projeto = umProjeto()) {
  const falsa = instalarApiFalsa({ projetos: [projeto], resumos: [umResumo(projeto)], commits: { skyle: paginas } })
  entrarEm('/projetos/skyle/commits')
  render(<App />)
  return falsa
}

const painel = () => screen.getByRole('tabpanel')

describe('Aba Commits', () => {
  it('mostra branch, última tag, versão do manifesto e os commits com cards e tags', async () => {
    abrir([
      umaListaDeCommits({
        divergencia: { referencia: 'origin/main', a_frente: 2, atras: 1 },
        commits: [
          umCommit({ hash: '1'.repeat(40), hash_curto: '1111111', titulo: 'feat: status (#10 #11)', cards: [10, 11] }),
          umCommit({ hash: '2'.repeat(40), hash_curto: '2222222', titulo: 'chore(release): v0.3.0', tags: ['v0.3.0'] }),
          umCommit({ hash: '3'.repeat(40), hash_curto: '3333333', titulo: 'Merge branch x', merge: true }),
        ],
      }),
    ])

    const resumo = await screen.findByRole('region', { name: 'Resumo do repositório' })
    expect(within(resumo).getByText('main')).toBeInTheDocument()
    expect(within(resumo).getByText('v0.3.0')).toBeInTheDocument()
    expect(within(resumo).getByText('0.3.0')).toBeInTheDocument()
    expect(within(resumo).getByText('2 à frente · 1 atrás')).toBeInTheDocument()
    expect(within(resumo).getByText('git local')).toBeInTheDocument()

    const itens = within(painel()).getAllByRole('listitem').filter((item) => item.classList.contains('commits__item'))
    expect(itens).toHaveLength(3)
    expect(itens[0]).toHaveTextContent('1111111')
    expect(within(itens[0]).getByLabelText('Cards ligados')).toHaveTextContent('#10#11')
    expect(itens[0]).toHaveTextContent('Fulano · há 2 h')
    expect(itens[1]).toHaveTextContent('v0.3.0')
    expect(itens[2]).toHaveTextContent('merge')
  })

  it('carrega a próxima página', async () => {
    abrir([
      umaListaDeCommits({ commits: [umCommit({ hash: '1'.repeat(40), titulo: 'primeiro' })], tem_mais: true }),
      umaListaDeCommits({ commits: [umCommit({ hash: '2'.repeat(40), titulo: 'segundo' })], pagina: 2 }),
    ])

    fireEvent.click(await screen.findByRole('button', { name: 'Carregar mais' }))

    expect(await within(painel()).findByText('segundo')).toBeInTheDocument()
    expect(within(painel()).getByText('primeiro')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Carregar mais' })).not.toBeInTheDocument()
  })

  it('explica quando não há commits para mostrar', async () => {
    abrir([umaListaDeCommits({ disponivel: false, motivo: 'a pasta não é um repositório git', fonte: 'local' })])

    expect(await screen.findByText('Sem commits para mostrar: a pasta não é um repositório git.')).toBeInTheDocument()
  })

  it('repositório sem commits', async () => {
    abrir([umaListaDeCommits({ ultima_tag: null })])

    expect(await screen.findByText('O repositório ainda não tem commits.')).toBeInTheDocument()
    expect(within(painel()).getByText('nenhuma')).toBeInTheDocument()
  })

  it('no GitHub, o hash leva ao commit no site', async () => {
    abrir([
      umaListaDeCommits({
        fonte: 'github',
        commits: [umCommit({ hash_curto: 'abc1234', url: 'https://github.com/stawix/skyle/commit/abc1234' })],
      }),
    ])

    expect(await screen.findByRole('link', { name: 'abc1234' })).toHaveAttribute(
      'href',
      'https://github.com/stawix/skyle/commit/abc1234',
    )
    expect(screen.getByText('GitHub')).toBeInTheDocument()
  })
})

describe('Commits no detalhe do card', () => {
  it('lista os commits ligados ao card', async () => {
    const projeto = umProjeto()
    instalarApiFalsa({
      projetos: [projeto],
      resumos: [umResumo(projeto)],
      cards: [umCard({ id: 7, numero: 7, titulo: 'Tela nova' })],
      commitsDosCards: {
        7: [{ hash: 'f'.repeat(40), hash_curto: 'fffffff', titulo: 'feat: tela nova (#7)', autor: 'Fulano', em: new Date().toISOString() }],
      },
    })
    entrarEm('/projetos/skyle/kanban')
    render(<App />)

    fireEvent.click(await screen.findByRole('button', { name: /Abrir detalhes do card #7/ }))

    const commits = await screen.findByRole('region', { name: 'Commits ligados' })
    expect(commits).toHaveTextContent('fffffff')
    expect(commits).toHaveTextContent('feat: tela nova (#7)')
  })
})
