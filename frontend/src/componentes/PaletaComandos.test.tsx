// SPDX-License-Identifier: AGPL-3.0-or-later
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { useEffect, useState } from 'react'
import type { EventoAtividade, ItemBusca, ProjetoComIlha, Workspace } from '../api/tipos.ts'
import type { Rota } from '../rotas.ts'

vi.mock('../api/cliente.ts', () => ({
  api: {
    buscar: vi.fn(),
    feedAtividade: vi.fn(),
    projetos: vi.fn(),
    pastas: vi.fn(),
  },
}))

// O setup dos testes já importou a paleta (carregada sob demanda no app) com o cliente de
// verdade; aqui ela é importada de novo, depois do mock, para usar o cliente falso.
vi.resetModules()
const { api } = await import('../api/cliente.ts')
const { PaletaComandos } = await import('./PaletaComandos.tsx')

const workspaces: Workspace[] = [
  { id: 1, nome: 'Pessoal', cor: '#2BB7A8', ordem: 0 },
  { id: 2, nome: 'Trabalho', cor: '#7C6CF2', ordem: 1 },
]

const projeto: ProjetoComIlha = {
  id: 1,
  workspace_id: 1,
  slug: 'skyle',
  nome: 'Skyle',
  descricao: 'Painel de projetos',
  tipo: 'web',
  modo: 'repo',
  pasta_container: null,
  pasta_host: null,
  repo_url: null,
  wiki_url: null,
  versao: '0.7.0',
  onde_parei_resumo: null,
  onde_parei_proximo: null,
  onde_parei_autor: null,
  onde_parei_em: null,
  ultima_atividade_em: null,
  limite_em_andamento: 3,
  visiveis_concluido: 5,
  criado_em: '2026-10-13T12:00:00Z',
  ilha: { atividade: 'ativo', estagio: 2, progresso: 0.5, farol_bug: false, aguardando_voce: false, marco_atual_id: 1 },
}

function itemBusca(campos: Partial<ItemBusca> = {}): ItemBusca {
  return {
    tipo: 'card',
    id: 42,
    titulo: 'Preparar painel',
    descricao: 'Ajustar comandos globais',
    projeto_slug: 'skyle',
    projeto_nome: 'Skyle',
    numero: 12,
    url: '/projetos/skyle/kanban?card_id=42',
    ...campos,
  }
}

function Harness({
  aoNavegar = vi.fn(),
  aoTrocarWorkspace = vi.fn(),
  aoAcaoProjeto = vi.fn(),
  aoAtualizar = vi.fn(async () => {}),
  projetoAtual = null,
  demo = true,
}: {
  aoNavegar?: (rota: Rota) => void
  aoTrocarWorkspace?: (id: number) => void
  aoAcaoProjeto?: (acao: 'novo-card' | 'reportar-bug') => void
  aoAtualizar?: () => Promise<void>
  projetoAtual?: ProjetoComIlha | null
  demo?: boolean
}) {
  const [aberto, setAberto] = useState(false)
  return (
    <>
      <button type="button" onClick={() => setAberto(true)}>Abrir paleta</button>
      <PaletaComandos
        aberto={aberto}
        demo={demo}
        projetoAtual={projetoAtual}
        workspaceAtual={workspaces[0]}
        workspaces={workspaces}
        aoFechar={() => setAberto(false)}
        aoNavegar={aoNavegar}
        aoTrocarWorkspace={aoTrocarWorkspace}
        aoAcaoProjeto={aoAcaoProjeto}
        aoAtualizar={aoAtualizar}
      />
    </>
  )
}

function HarnessComDetalheAberto() {
  const [detalheAberto, setDetalheAberto] = useState(true)
  const [paletaAberta, setPaletaAberta] = useState(false)
  useEffect(() => {
    const aoTeclar = (evento: KeyboardEvent) => {
      if (evento.key === 'Escape') setDetalheAberto(false)
    }
    window.addEventListener('keydown', aoTeclar)
    return () => window.removeEventListener('keydown', aoTeclar)
  }, [])
  return (
    <>
      {detalheAberto && <div role="dialog" aria-label="Detalhe do card">Detalhe aberto</div>}
      <button type="button" onClick={() => setPaletaAberta(true)}>Abrir paleta</button>
      <PaletaComandos
        aberto={paletaAberta}
        demo
        projetoAtual={null}
        workspaceAtual={workspaces[0]}
        workspaces={workspaces}
        aoFechar={() => setPaletaAberta(false)}
        aoNavegar={vi.fn()}
        aoTrocarWorkspace={vi.fn()}
        aoAcaoProjeto={vi.fn()}
        aoAtualizar={vi.fn(async () => {})}
      />
    </>
  )
}

const apiMock = vi.mocked(api)

describe('Paleta de comandos', () => {
  beforeEach(() => {
    apiMock.buscar.mockReset()
    apiMock.feedAtividade.mockReset()
    apiMock.projetos.mockReset()
    apiMock.pastas.mockReset()
    apiMock.buscar.mockResolvedValue({ itens: [], consulta: '' })
    apiMock.feedAtividade.mockResolvedValue({ eventos: [], proximo_cursor: null })
    apiMock.projetos.mockImplementation(async (workspaceId) => workspaceId === 1 ? [projeto] : [])
  })

  it('foca a busca ao abrir e devolve o foco ao acionador ao fechar com Esc', async () => {
    render(<Harness />)
    const acionador = screen.getByRole('button', { name: 'Abrir paleta' })
    acionador.focus()
    fireEvent.click(acionador)

    const busca = await screen.findByRole('combobox', { name: /Buscar projetos/ })
    await waitFor(() => expect(document.activeElement).toBe(busca))
    fireEvent.keyDown(busca, { key: 'Escape' })

    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    expect(document.activeElement).toBe(acionador)
  })

  it('mantém Tab dentro do diálogo', async () => {
    render(<Harness />)
    fireEvent.click(screen.getByRole('button', { name: 'Abrir paleta' }))
    const busca = await screen.findByRole('combobox')
    await waitFor(() => expect(document.activeElement).toBe(busca))
    const fechar = screen.getByRole('button', { name: 'Fechar busca' })

    fireEvent.keyDown(busca, { key: 'Tab' })
    expect(document.activeElement).toBe(fechar)
    fireEvent.keyDown(fechar, { key: 'Tab' })
    expect(document.activeElement).toBe(busca)
  })

  it('fecha só a paleta ao pressionar Esc sobre um detalhe aberto', async () => {
    render(<HarnessComDetalheAberto />)
    fireEvent.click(screen.getByRole('button', { name: 'Abrir paleta' }))
    fireEvent.keyDown(await screen.findByRole('combobox'), { key: 'Escape' })

    expect(screen.queryByRole('dialog', { name: 'O que você quer fazer?' })).not.toBeInTheDocument()
    expect(screen.getByRole('dialog', { name: 'Detalhe do card' })).toBeInTheDocument()
  })

  it('busca com debounce, realça como texto seguro e abre o deep link do card', async () => {
    apiMock.buscar.mockResolvedValue({ itens: [itemBusca({ titulo: 'XSS <img src=x onerror=alert(1)>' })], consulta: 'xss' })
    const aoNavegar = vi.fn()
    render(<Harness aoNavegar={aoNavegar} />)
    fireEvent.click(screen.getByRole('button', { name: 'Abrir paleta' }))
    const busca = await screen.findByRole('combobox')
    fireEvent.change(busca, { target: { value: 'xss' } })

    const resultado = await screen.findByRole('option', { name: /XSS/ })
    expect(resultado.querySelector('mark')).toHaveTextContent('XSS')
    expect(resultado.querySelector('img')).toBeNull()
    await waitFor(() => expect(apiMock.buscar).toHaveBeenCalledWith('xss', 20, expect.any(AbortSignal)))

    fireEvent.keyDown(busca, { key: 'Enter', ctrlKey: false, metaKey: false })
    expect(aoNavegar).toHaveBeenCalledWith({ tela: 'projeto', slug: 'skyle', aba: 'kanban', card_id: 42 })
  })

  it('não seleciona opções enquanto uma composição IME está ativa', async () => {
    apiMock.buscar.mockResolvedValue({ itens: [itemBusca()], consulta: 'Preparar' })
    const aoNavegar = vi.fn()
    render(<Harness aoNavegar={aoNavegar} />)
    fireEvent.click(screen.getByRole('button', { name: 'Abrir paleta' }))
    const busca = await screen.findByRole('combobox')
    fireEvent.change(busca, { target: { value: 'Preparar' } })
    await screen.findByRole('option', { name: /Preparar painel/ })
    fireEvent.keyDown(busca, { key: 'Enter', isComposing: true })
    expect(aoNavegar).not.toHaveBeenCalled()
    expect(screen.getByRole('dialog')).toBeInTheDocument()
  })

  it('oferece abas pesquisáveis e Ctrl+Enter abre o projeto pela visão geral', async () => {
    apiMock.buscar.mockResolvedValue({ itens: [itemBusca({ tipo: 'projeto', id: 1, titulo: 'Skyle', numero: null, url: '/projetos/skyle' })], consulta: 'skyle' })
    const aoNavegar = vi.fn()
    render(<Harness aoNavegar={aoNavegar} />)
    fireEvent.click(screen.getByRole('button', { name: 'Abrir paleta' }))
    const busca = await screen.findByRole('combobox')
    fireEvent.change(busca, { target: { value: 'skyle' } })
    await waitFor(() => expect(screen.getByRole('option', { name: /Projeto · Ajustar comandos globais/ })).toBeInTheDocument())
    const setaDireita = new KeyboardEvent('keydown', { key: 'ArrowRight', bubbles: true, cancelable: true })
    fireEvent(busca, setaDireita)
    expect(setaDireita.defaultPrevented).toBe(false)
    expect(await screen.findByRole('option', { name: /Skyle · Kanban/ })).toBeInTheDocument()

    fireEvent.keyDown(busca, { key: 'Home' })
    fireEvent.keyDown(busca, { key: 'Enter', ctrlKey: true })
    expect(aoNavegar).toHaveBeenCalledWith({ tela: 'projeto', slug: 'skyle', aba: 'visao-geral' })
  })

  it('encontra abas de qualquer projeto por nome e aceita typo no nome da aba', async () => {
    const outroProjeto = { ...projeto, id: 2, workspace_id: 2, slug: 'horizonte-studio', nome: 'Horizonte Studio' }
    apiMock.projetos.mockImplementation(async (workspaceId) => workspaceId === 1 ? [projeto] : [outroProjeto])
    apiMock.buscar.mockResolvedValue({ itens: [], consulta: 'Horizonte Studio Kanbam' })
    const aoNavegar = vi.fn()
    const aoTrocarWorkspace = vi.fn()
    render(<Harness aoNavegar={aoNavegar} aoTrocarWorkspace={aoTrocarWorkspace} />)
    fireEvent.click(screen.getByRole('button', { name: 'Abrir paleta' }))
    const busca = await screen.findByRole('combobox')
    fireEvent.change(busca, { target: { value: 'Horizonte Studio Kanbam' } })

    const aba = await screen.findByRole('option', { name: /Horizonte Studio · Kanban/ })
    expect([...aba.querySelector('.paleta__titulo')!.querySelectorAll('mark')].map((item) => item.textContent)).toEqual(['Horizonte', 'Studio', 'Kanban'])
    expect(busca).toHaveAttribute('aria-activedescendant', aba.id)
    fireEvent.keyDown(busca, { key: 'Enter', ctrlKey: false, metaKey: false })
    expect(aoTrocarWorkspace).toHaveBeenCalledWith(2)
    expect(aoNavegar).toHaveBeenCalledWith({ tela: 'projeto', slug: 'horizonte-studio', aba: 'kanban' })
  })

  it('busca páginas e seções com tolerância a typo', async () => {
    render(<Harness />)
    fireEvent.click(screen.getByRole('button', { name: 'Abrir paleta' }))
    const busca = await screen.findByRole('combobox')
    fireEvent.change(busca, { target: { value: 'Abrir Atvidade' } })
    expect(await screen.findByRole('option', { name: /Abrir Atividade/ })).toBeInTheDocument()
    fireEvent.change(busca, { target: { value: 'Estatisticas Skyle' } })
    expect(await screen.findByRole('option', { name: /Estatísticas do Skyle inteiro/ })).toBeInTheDocument()
    fireEvent.change(busca, { target: { value: 'Configuacoes Uso' } })
    expect(await screen.findByRole('option', { name: /Configurações › Fontes de uso/ })).toBeInTheDocument()
    fireEvent.change(busca, { target: { value: 'Configuacoes Precos' } })
    expect(await screen.findByRole('option', { name: /Configurações › Preços/ })).toBeInTheDocument()
  })

  it('limita o comando de commit ao projeto aberto e procura sem prazo artificial', async () => {
    const evento = {
      id: 90, projeto_id: 1, card_id: 42, ator: 'codex', tipo: 'skyle_done', texto: 'Card concluído',
      em: '2022-01-01T10:00:00Z', projeto_slug: 'skyle', projeto_nome: 'Skyle', url: null,
      comando_commit: 'git add -A\ngit commit -m "fix(skyle): #12 · Preparar painel"',
    } satisfies EventoAtividade
    apiMock.feedAtividade.mockResolvedValue({ eventos: [evento], proximo_cursor: null })
    const aoNavegar = vi.fn()
    render(<Harness projetoAtual={projeto} aoNavegar={aoNavegar} />)
    fireEvent.click(screen.getByRole('button', { name: 'Abrir paleta' }))

    await waitFor(() => expect(apiMock.feedAtividade).toHaveBeenCalledWith(
      { projeto: 'skyle', tipo: 'skyle_done', desde: '1970-01-01T00:00:00Z', limite: 1 },
      expect.any(AbortSignal),
    ))
    expect(await screen.findByRole('option', { name: /Copiar comando de commit/ })).toBeInTheDocument()
  })

  it('não oferece abas Kanban para projetos em modo ideia', async () => {
    const jardim = { ...projeto, modo: 'ideia' as const, slug: 'jardim-de-ideias', nome: 'Jardim de Ideias' }
    apiMock.projetos.mockImplementation(async (workspaceId) => workspaceId === 1 ? [jardim] : [])
    render(<Harness />)
    fireEvent.click(screen.getByRole('button', { name: 'Abrir paleta' }))
    fireEvent.change(await screen.findByRole('combobox'), { target: { value: 'Jardim de Ideias Kanban' } })
    await waitFor(() => expect(apiMock.buscar).toHaveBeenCalled())
    expect(screen.queryByRole('option', { name: /Jardim de Ideias · Kanban/ })).not.toBeInTheDocument()
    fireEvent.change(screen.getByRole('combobox'), { target: { value: 'Jardim de Ideias' } })
    expect(await screen.findByRole('option', { name: /Jardim de Ideias · Configurações/ })).toBeInTheDocument()
  })

  it('mantém os recentes de demonstração apenas na memória e Esc fecha o seletor de workspace', async () => {
    apiMock.buscar.mockResolvedValue({ itens: [itemBusca()], consulta: 'Preparar' })
    render(<Harness />)
    fireEvent.click(screen.getByRole('button', { name: 'Abrir paleta' }))
    let busca = await screen.findByRole('combobox')
    fireEvent.change(busca, { target: { value: 'Preparar' } })
    await screen.findByRole('option', { name: /Preparar painel/ })
    fireEvent.keyDown(busca, { key: 'Enter' })
    expect(localStorage.getItem('skyle.busca.recentes.demo')).toBeNull()

    fireEvent.click(screen.getByRole('button', { name: 'Abrir paleta' }))
    busca = await screen.findByRole('combobox')
    expect(screen.getByRole('option', { name: /Preparar painel/ })).toBeInTheDocument()
    fireEvent.change(busca, { target: { value: 'Trocar workspace' } })
    fireEvent.click(await screen.findByRole('option', { name: /Trocar workspace/ }))
    const seletor = await screen.findByRole('combobox')
    expect(seletor).toHaveAttribute('placeholder', 'Escolha um workspace…')
    fireEvent.keyDown(seletor, { key: 'Escape' })
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  })

  it('encaminha as ações de card e bug para os formulários existentes', async () => {
    const aoAcaoProjeto = vi.fn()
    render(<Harness projetoAtual={projeto} aoAcaoProjeto={aoAcaoProjeto} />)
    fireEvent.click(screen.getByRole('button', { name: 'Abrir paleta' }))
    const busca = await screen.findByRole('combobox')

    fireEvent.change(busca, { target: { value: 'Criar novo card' } })
    fireEvent.keyDown(busca, { key: 'Enter' })
    expect(aoAcaoProjeto).toHaveBeenCalledWith('novo-card')
    fireEvent.click(screen.getByRole('button', { name: 'Abrir paleta' }))
    const segundaBusca = await screen.findByRole('combobox')
    fireEvent.change(segundaBusca, { target: { value: 'Reportar bug' } })
    fireEvent.keyDown(segundaBusca, { key: 'Enter' })
    expect(aoAcaoProjeto).toHaveBeenCalledWith('reportar-bug')
  })

  it('troca workspace pelo seletor interno e mantém o workspace de demonstração separado', async () => {
    const aoTrocarWorkspace = vi.fn()
    render(<Harness aoTrocarWorkspace={aoTrocarWorkspace} />)
    fireEvent.click(screen.getByRole('button', { name: 'Abrir paleta' }))
    const busca = await screen.findByRole('combobox')
    fireEvent.change(busca, { target: { value: 'Trocar workspace' } })
    fireEvent.click(await screen.findByRole('option', { name: /Trocar workspace/ }))

    const entradaWorkspace = await screen.findByRole('combobox', { name: /Buscar projetos/ })
    expect(entradaWorkspace).toHaveAttribute('placeholder', 'Escolha um workspace…')
    fireEvent.change(entradaWorkspace, { target: { value: 'Trabaho' } })
    expect(await screen.findByRole('option', { name: /Trabalho/ })).toBeInTheDocument()
    fireEvent.keyDown(entradaWorkspace, { key: 'Enter' })
    expect(aoTrocarWorkspace).toHaveBeenCalledWith(2)
    expect(localStorage.getItem('skyle.workspace')).toBeNull()
  })

  it('aborta a busca anterior e ignora uma resposta atrasada', async () => {
    let resolverAntiga: ((valor: { itens: ItemBusca[]; consulta: string }) => void) | undefined
    let sinalAntigo: AbortSignal | undefined
    apiMock.buscar.mockImplementation((consulta, _limite, sinal) => {
      if (consulta === 'antigo') {
        sinalAntigo = sinal
        return new Promise((resolver) => { resolverAntiga = resolver })
      }
      return Promise.resolve({ itens: [itemBusca({ titulo: 'Novo resultado' })], consulta })
    })
    render(<Harness />)
    fireEvent.click(screen.getByRole('button', { name: 'Abrir paleta' }))
    const busca = await screen.findByRole('combobox')
    fireEvent.change(busca, { target: { value: 'antigo' } })
    await waitFor(() => expect(apiMock.buscar).toHaveBeenCalledWith('antigo', 20, expect.any(AbortSignal)))
    fireEvent.change(busca, { target: { value: 'novo' } })
    expect(sinalAntigo?.aborted).toBe(true)
    await screen.findByRole('option', { name: /Novo resultado/ })
    await act(async () => {
      resolverAntiga?.({ itens: [itemBusca({ titulo: 'Resposta velha' })], consulta: 'antigo' })
    })
    expect(screen.queryByText('Resposta velha')).not.toBeInTheDocument()
    expect(screen.getByRole('option', { name: /Novo resultado/ })).toBeInTheDocument()
  })
})

describe('Paleta de comandos: tema', () => {
  beforeEach(() => {
    apiMock.buscar.mockResolvedValue({ itens: [], consulta: '' })
    apiMock.feedAtividade.mockResolvedValue({ eventos: [], proximo_cursor: null })
    apiMock.projetos.mockResolvedValue([])
  })
  afterEach(() => {
    delete document.documentElement.dataset.tema
  })

  it('"Alternar tema" troca entre claro e escuro e guarda a escolha', async () => {
    document.documentElement.dataset.tema = 'claro'
    render(<Harness />)
    fireEvent.click(screen.getByRole('button', { name: 'Abrir paleta' }))
    const busca = await screen.findByRole('combobox')
    fireEvent.change(busca, { target: { value: 'tema' } })
    fireEvent.click(await screen.findByRole('option', { name: /Alternar tema/ }))

    expect(document.documentElement.dataset.tema).toBe('escuro')
    expect(localStorage.getItem('skyle.tema')).toBe('escuro')
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
  })
})
