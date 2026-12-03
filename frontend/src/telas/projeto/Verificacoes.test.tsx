// SPDX-License-Identifier: AGPL-3.0-or-later
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { vi } from 'vitest'
import { App } from '../../App.tsx'
import type { Changelog, ResultadoVerificacao } from '../../api/tipos.ts'
import {
  entrarEm,
  instalarApiFalsa,
  TOKEN,
  umaVerificacao,
  umCard,
  umProjeto,
  umResumo,
} from '../../test/apiFalsa.ts'
import { pedidoParaOAgente } from '../../util/verificacao.ts'

const CHANGELOG: Changelog = {
  disponivel: true,
  motivo: null,
  arquivo: 'CHANGELOG.md',
  versoes: [{ nome: 'Unreleased', versao: null, data: null, tag: false, grupos: [] }],
}

const COM_PENDENCIAS: ResultadoVerificacao = umaVerificacao({
  selo: 'amarelo',
  verificacoes: [
    { chave: 'formato', titulo: 'Formato', estado: 'ok', mensagem: 'Formato Keep a Changelog válido', itens: [] },
    { chave: 'versao', titulo: 'Versão', estado: 'ok', mensagem: 'CHANGELOG, backend/pyproject.toml, tag conferem (1.4.2)', itens: [] },
    {
      chave: 'tags',
      titulo: 'Tags',
      estado: 'aviso',
      mensagem: '1 seção publicada sem tag: falta rodar o git tag',
      itens: [{ texto: '[1.4.2] sem tag', card: null, hash: null }],
    },
    {
      chave: 'atraso',
      titulo: 'Atraso',
      estado: 'aviso',
      mensagem: '1 commit em código depois da última alteração do CHANGELOG',
      itens: [{ texto: 'abc1234 feat: tela nova', card: null, hash: 'abc1234' + '0'.repeat(33) }],
    },
    {
      chave: 'cards',
      titulo: 'Cards',
      estado: 'aviso',
      mensagem: '1 card em testes ou concluído sem entrada',
      itens: [{ texto: '#25 em testes: sem entrada no CHANGELOG', card: 25, hash: null }],
    },
    { chave: 'pendente', titulo: 'Pendente de commit', estado: 'indisponivel', mensagem: 'indisponível sem pasta local', itens: [] },
  ],
})

function abrir(caminho: string, verificacao: ResultadoVerificacao, campos = {}) {
  const projeto = umProjeto({ selo_changelog: verificacao.selo, ...campos })
  const api = instalarApiFalsa({
    projetos: [projeto],
    resumos: [umResumo(projeto)],
    changelogs: { skyle: CHANGELOG },
    verificacoes: { skyle: verificacao },
    cards: [umCard({ id: 25, titulo: 'XML acima de 5 MB', tipo: 'bug', coluna: 'testing' })],
  })
  localStorage.setItem('skyle.token', TOKEN)
  entrarEm(caminho)
  render(<App />)
  return api
}

describe('Verificações do CHANGELOG', () => {
  it('mostra as seis verificações acima da linha do tempo, com selo e estado', async () => {
    abrir('/projetos/skyle/changelog', COM_PENDENCIAS)

    const painel = await screen.findByRole('region', { name: 'Verificações' })
    // Recolhido por padrão: só o selo e o resumo aparecem.
    const alternar = within(painel).getByRole('button', { name: 'Verificações' })
    expect(alternar).toHaveAttribute('aria-expanded', 'false')
    expect(painel).toHaveTextContent('2 ok, 3 avisos e 1 indisponível')
    expect(within(painel).queryAllByRole('listitem')).toHaveLength(0)
    fireEvent.click(alternar)
    expect(alternar).toHaveAttribute('aria-expanded', 'true')
    const linhas = within(painel).getAllByRole('listitem').filter((item) => item.classList.contains('verificacao'))
    expect(linhas.map((linha) => linha.querySelector('strong')?.textContent)).toEqual([
      'Formato',
      'Versão',
      'Tags',
      'Atraso',
      'Cards',
      'Pendente de commit',
    ])
    expect(linhas[2]).toHaveTextContent('(aviso)')
    expect(linhas[5]).toHaveTextContent('indisponível sem pasta local')
    expect(within(painel).getByText('CHANGELOG com avisos')).toBeInTheDocument()
    // O painel vem antes da linha do tempo.
    const linhaDoTempo = await screen.findByRole('region', { name: 'CHANGELOG.md' })
    expect(painel.compareDocumentPosition(linhaDoTempo) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    expect(screen.getByRole('region', { name: 'Versões' })).toHaveTextContent('v1.4.2')
  })

  it('cards e commits envolvidos são clicáveis', async () => {
    abrir('/projetos/skyle/changelog', COM_PENDENCIAS)

    fireEvent.click(await screen.findByRole('button', { name: 'Verificações' }))
    fireEvent.click(screen.getByRole('button', { name: '#25 em testes: sem entrada no CHANGELOG' }))
    expect(window.location.pathname).toBe('/projetos/skyle/bugs')

    fireEvent.click(screen.getByRole('tab', { name: 'Changelog' }))
    fireEvent.click(await screen.findByRole('button', { name: 'Verificações' }))
    fireEvent.click(screen.getByRole('button', { name: 'abc1234 feat: tela nova' }))
    expect(window.location.pathname).toBe('/projetos/skyle/commits')
  })

  it('copia o pedido pronto para o agente', async () => {
    const escrever = vi.fn().mockResolvedValue(undefined)
    Object.defineProperty(navigator, 'clipboard', { value: { writeText: escrever }, configurable: true })
    abrir('/projetos/skyle/changelog', COM_PENDENCIAS)

    fireEvent.click(await screen.findByRole('button', { name: 'Copiar pedido para o agente' }))

    expect(await screen.findByRole('button', { name: 'Pedido copiado' })).toBeInTheDocument()
    expect(escrever).toHaveBeenCalledWith(
      'Corrija o CHANGELOG deste projeto: 1 seção publicada sem tag: falta rodar o git tag ([1.4.2] sem tag); ' +
        '1 commit em código depois da última alteração do CHANGELOG (abc1234 feat: tela nova); ' +
        '1 card em testes ou concluído sem entrada (#25 em testes: sem entrada no CHANGELOG). ' +
        'Siga as regras deste repositório.',
    )
  })

  it('sem pendências não oferece o pedido', async () => {
    abrir('/projetos/skyle/changelog', umaVerificacao())

    expect(await screen.findByText('CHANGELOG em dia')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Copiar pedido para o agente' })).not.toBeInTheDocument()
    expect(pedidoParaOAgente(COM_PENDENCIAS)).toContain('Siga as regras deste repositório.')
  })

  it('projeto só com repositório mostra as verificações sem a linha do tempo', async () => {
    const projeto = umProjeto({ modo: 'repo' })
    instalarApiFalsa({
      projetos: [projeto],
      resumos: [umResumo(projeto)],
      changelogs: { skyle: { disponivel: false, motivo: 'projeto sem pasta local', arquivo: null, versoes: [] } },
      verificacoes: { skyle: { ...COM_PENDENCIAS, fonte: 'github' } },
    })
    localStorage.setItem('skyle.token', TOKEN)
    entrarEm('/projetos/skyle/changelog')
    render(<App />)

    expect(await screen.findByText('A linha do tempo precisa da pasta local: projeto sem pasta local.')).toBeInTheDocument()
    expect(screen.getByRole('region', { name: 'Verificações' })).toBeInTheDocument()
  })

  it('mostra o selo na Visão geral e leva às verificações', async () => {
    abrir('/projetos/skyle', COM_PENDENCIAS)

    const resumo = await screen.findByRole('button', { name: /^Verificações do CHANGELOG/ })
    expect(resumo).toHaveTextContent('CHANGELOG com avisos')
    expect(resumo).toHaveTextContent('1 seção publicada sem tag: falta rodar o git tag')
    fireEvent.click(resumo)
    expect(window.location.pathname).toBe('/projetos/skyle/changelog')
  })

  it('mostra o selo na lista de projetos da home', async () => {
    abrir('/', umaVerificacao({ selo: 'vermelho' }))

    fireEvent.click(await screen.findByRole('button', { name: 'Lista' }))
    const linha = await waitFor(() => {
      const encontrada = document.querySelector('.lista-projetos__linha')
      expect(encontrada).not.toBeNull()
      return encontrada as HTMLElement
    })
    expect(await within(linha).findByText('CHANGELOG com erro')).toBeInTheDocument()
  })
})

describe('CHANGELOG no detalhe do card', () => {
  function abrirCard(campos: Parameters<typeof umCard>[0]) {
    const projeto = umProjeto()
    const api = instalarApiFalsa({
      projetos: [projeto],
      resumos: [umResumo(projeto)],
      cards: [umCard({ id: 4, titulo: 'Revisar versão', coluna: 'testing', ...campos })],
    })
    localStorage.setItem('skyle.token', TOKEN)
    entrarEm('/projetos/skyle/kanban')
    render(<App />)
    return api
  }

  it('mostra a linha pendente de commit', async () => {
    abrirCard({ changelog_linha: '- Revisão da versão (#4)', changelog_confirmado: false })
    fireEvent.click(await screen.findByRole('button', { name: 'Abrir detalhes do card #4' }))
    const secao = await screen.findByRole('region', { name: 'CHANGELOG do card' })
    expect(secao).toHaveTextContent('pendente de commit')
    expect(secao).toHaveTextContent('- Revisão da versão (#4)')
  })

  it('mostra confirmado quando a linha chegou ao HEAD', async () => {
    abrirCard({ changelog_linha: '- Revisão da versão (#4)', changelog_confirmado: true })
    fireEvent.click(await screen.findByRole('button', { name: 'Abrir detalhes do card #4' }))
    expect(await screen.findByRole('region', { name: 'CHANGELOG do card' })).toHaveTextContent('confirmado')
  })

  it('"não precisa de entrada" tira o card da verificação', async () => {
    const { chamadas } = abrirCard({})
    fireEvent.click(await screen.findByRole('button', { name: 'Abrir detalhes do card #4' }))
    const secao = await screen.findByRole('region', { name: 'CHANGELOG do card' })
    fireEvent.click(within(secao).getByRole('checkbox', { name: /Não precisa de entrada/ }))

    expect(await within(secao).findByText('não precisa de entrada')).toBeInTheDocument()
    expect(chamadas).toContainEqual({ metodo: 'PATCH', caminho: '/api/cards/4', corpo: { changelog_dispensado: true } })
  })
})

describe('Manifesto de versão nas configurações', () => {
  it('sugere o detectado e envia o escolhido', async () => {
    const { chamadas } = abrir('/projetos/skyle/configuracoes', umaVerificacao())

    const campo = await screen.findByLabelText(/^Manifesto de versão/)
    expect(await screen.findByText(/Encontrados: backend\/pyproject\.toml \(1\.4\.2\), frontend\/package\.json/)).toBeInTheDocument()
    expect(campo).toHaveAttribute('placeholder', 'Automático: backend/pyproject.toml')
    fireEvent.change(campo, { target: { value: 'frontend/package.json' } })
    fireEvent.click(screen.getByRole('button', { name: 'Salvar alterações' }))

    expect(await screen.findByText('Alterações salvas.')).toBeInTheDocument()
    expect(chamadas).toEqual([
      { metodo: 'PATCH', caminho: '/api/projetos/skyle', corpo: { manifesto_versao: 'frontend/package.json' } },
    ])
  })
})

describe('Prefixo dos cards nas configurações', () => {
  it('mostra o exemplo da citação e envia o prefixo em maiúsculas, sem o hífen', async () => {
    const { chamadas } = abrir('/projetos/skyle/configuracoes', umaVerificacao())

    const campo = await screen.findByLabelText(/^Prefixo dos cards/)
    expect(screen.getByText(/citam os cards: #24\./)).toBeInTheDocument()
    fireEvent.change(campo, { target: { value: 'sk-' } })
    expect(screen.getByText(/citam os cards: SK-24\./)).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Salvar alterações' }))

    expect(await screen.findByText('Alterações salvas.')).toBeInTheDocument()
    expect(chamadas).toEqual([
      { metodo: 'PATCH', caminho: '/api/projetos/skyle', corpo: { prefixo_cards: 'SK' } },
    ])
  })
})
