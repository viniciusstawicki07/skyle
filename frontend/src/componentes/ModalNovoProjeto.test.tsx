// SPDX-License-Identifier: AGPL-3.0-or-later
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { vi } from 'vitest'
import { App } from '../App.tsx'
import type { Projeto } from '../api/tipos.ts'
import {
  instalarApiFalsa,
  TOKEN,
  umaDeteccao,
  umaListagem,
  umProjeto,
  umResumo,
  umWorkspace,
  type Chamada,
} from '../test/apiFalsa.ts'
import { ModalNovoProjeto } from './ModalNovoProjeto.tsx'

const PASTAS = {
  '': umaListagem('', {
    pastas: [{ nome: 'pessoal', caminho: 'pessoal', git: false, projeto: null }],
  }),
  pessoal: umaListagem('pessoal', {
    pastas: [
      { nome: 'bot-exemplo', caminho: 'pessoal/bot-exemplo', git: true, projeto: null },
      { nome: 'catalogo-livros', caminho: 'pessoal/catalogo-livros', git: true, projeto: 'catalogo-livros' },
      { nome: 'scripts-ad', caminho: 'pessoal/scripts-ad', git: false, projeto: null },
      { nome: 'CatalogoDemo', caminho: 'pessoal/CatalogoDemo', git: false, projeto: null },
    ],
  }),
}

const DETECCOES = {
  'pessoal/bot-exemplo': umaDeteccao('pessoal/bot-exemplo', {
    nome_sugerido: 'Bot Exemplo',
    slug_sugerido: 'bot-exemplo',
    remoto: 'https://github.com/stawix/bot-exemplo',
    stack: 'Python · PySide6',
    tipo: 'desktop',
    versao: '2.1.0',
    manifesto: 'pyproject.toml',
    tag: 'v2.1.0',
    changelog: true,
    changelog_keep: true,
  }),
  'pessoal/CatalogoDemo': umaDeteccao('pessoal/CatalogoDemo', {
    nome_sugerido: 'Catálogo Demo',
    slug_sugerido: 'catalogo-demo',
    git: false,
    remoto: null,
    repositorios: [
      { caminho: 'catalogo-demo-backend', nome_sugerido: 'backend', tipo: 'web', stack: 'Python · Django', versao: '1.3.0', manifesto: 'VERSION', remoto: null, changelog: true, componente_no_skyle: null },
      { caminho: 'catalogo-demo-frontend', nome_sugerido: 'frontend', tipo: 'web', stack: 'Node · Vue', versao: '1.2.0', manifesto: 'package.json', remoto: null, changelog: true, componente_no_skyle: null },
    ],
  }),
  'pessoal/catalogo-livros': umaDeteccao('pessoal/catalogo-livros', {
    projeto: 'catalogo-livros',
    ai_memory: true,
    ai_memory_projeto: 'catalogo-livros',
  }),
}

function abrirModal(opcoes: { promover?: Projeto; falharGravacao?: boolean } = {}) {
  const api = instalarApiFalsa({
    workspaces: [umWorkspace(), umWorkspace({ id: 2, nome: 'Equipe Aurora' })],
    pastas: PASTAS,
    deteccoes: DETECCOES,
    falharGravacao: opcoes.falharGravacao,
    ...(opcoes.promover && {
      projetos: [{ ...umProjeto(), ...opcoes.promover }],
      resumos: [umResumo({ ...umProjeto(), ...opcoes.promover })],
    }),
  })
  localStorage.setItem('skyle.token', TOKEN)
  const aoConcluir = vi.fn()
  const aoFechar = vi.fn()
  render(
    <ModalNovoProjeto
      workspaces={[umWorkspace(), umWorkspace({ id: 2, nome: 'Equipe Aurora' })]}
      workspaceInicial={1}
      promover={opcoes.promover}
      aoFechar={aoFechar}
      aoConcluir={aoConcluir}
    />,
  )
  // A detecção também é um POST, mas não grava nada: fica fora da conta.
  const escritas = (): Chamada[] => api.chamadas.filter((c) => c.caminho !== '/api/pastas/detectar')
  return { ...api, escritas, aoConcluir, aoFechar }
}

const dialogo = () => screen.getByRole('dialog')
const modo = (nome: string) => screen.getByRole('radio', { name: new RegExp(nome) })
const adicionar = () => fireEvent.click(screen.getByRole('button', { name: 'Adicionar ao arquipélago' }))

/** No modo "pasta existente", clicar na linha escolhe a pasta; o botão › entra nela. */
async function entrarEmPessoal() {
  fireEvent.click(await screen.findByRole('button', { name: 'Abrir a pasta pessoal' }))
  return screen.findByRole('button', { name: /^bot-exemplo/ })
}

describe('Modal Adicionar projeto', () => {
  it('navega na pasta raiz e marca as pastas já cadastradas', async () => {
    abrirModal()

    expect(dialogo()).toHaveAccessibleName('Adicionar projeto')
    expect(modo('Pasta existente')).toHaveAttribute('aria-checked', 'true')
    await entrarEmPessoal()

    const lista = screen.getByRole('list', { name: 'Pastas' })
    expect(within(lista).getByRole('button', { name: /^bot-exemplo/ })).toHaveTextContent('git · novo')
    expect(within(lista).getByRole('button', { name: /^catalogo-livros/ })).toHaveTextContent('cadastrado')
    expect(within(lista).getByRole('button', { name: /^scripts-ad/ })).toHaveTextContent('sem git')

    fireEvent.click(within(screen.getByRole('navigation', { name: 'Caminho' })).getByRole('button', { name: 'C:/Projetos' }))
    expect(await screen.findByRole('button', { name: /^pessoal/ })).toBeInTheDocument()
  })

  it('mostra o que detectou, deixa desmarcar arquivos e grava só os marcados', async () => {
    const { escritas, aoConcluir } = abrirModal()
    fireEvent.click(await entrarEmPessoal())

    const detectado = await screen.findByRole('list', { name: 'Detectado' })
    expect(detectado).toHaveTextContent('https://github.com/stawix/bot-exemplo')
    expect(detectado).toHaveTextContent('Python · PySide6 → ilha desktop')
    expect(detectado).toHaveTextContent('2.1.0 (pyproject.toml) · tag v2.1.0')
    expect(detectado).not.toHaveTextContent('memória não cadastrada')
    expect(screen.getByLabelText('Nome')).toHaveValue('Bot Exemplo')
    expect(screen.getByLabelText('Slug')).toHaveValue('bot-exemplo')
    expect(screen.getByLabelText('Tipo da ilha')).toHaveValue('desktop')

    expect(screen.queryByRole('note')).not.toBeInTheDocument()
    const changelog = screen.getByRole('checkbox', { name: /CHANGELOG\.md/ })
    expect(changelog).toBeDisabled()
    expect(changelog).not.toBeChecked()
    fireEvent.click(screen.getByRole('checkbox', { name: /CLAUDE\.md/ }))

    adicionar()

    expect(await screen.findByRole('heading', { name: 'Bot Exemplo adicionado ao arquipélago' })).toBeInTheDocument()
    const chamadas = escritas()
    expect(chamadas.map((c) => `${c.metodo} ${c.caminho}`)).toEqual([
      'POST /api/pastas/gravar',
      'POST /api/projetos',
      'POST /api/pastas/gravar',
    ])
    expect(chamadas[0].corpo).toMatchObject({ simular: true })
    expect(chamadas[1].corpo).toMatchObject({
      workspace_id: 1,
      slug: 'bot-exemplo',
      nome: 'Bot Exemplo',
      tipo: 'desktop',
      modo: 'pasta',
      pasta_container: '/projetos/pessoal/bot-exemplo',
      pasta_host: 'C:\\Projetos\\pessoal\\bot-exemplo',
      repo_url: 'https://github.com/stawix/bot-exemplo',
      versao: '2.1.0',
    })
    expect(chamadas[2].corpo).toEqual({
      caminho: 'pessoal/bot-exemplo',
      slug: 'bot-exemplo',
      nome: 'Bot Exemplo',
      arquivos: ['.skyle.toml', 'AGENTS.md'],
    })
    expect(dialogo()).toHaveTextContent('git add .skyle.toml AGENTS.md')
    expect(dialogo()).toHaveTextContent('Nenhum commit foi feito')

    fireEvent.click(screen.getByRole('button', { name: 'Abrir projeto' }))
    expect(aoConcluir).toHaveBeenCalledWith('bot-exemplo', true)
  })

  it('não deixa cadastrar de novo uma pasta já cadastrada', async () => {
    const { escritas } = abrirModal()
    await entrarEmPessoal()
    fireEvent.click(screen.getByRole('button', { name: /^catalogo-livros/ }))
    expect(await screen.findByRole('list', { name: 'Detectado' })).toHaveTextContent('já cadastrada como catalogo-livros')
    expect(screen.queryByRole('note')).not.toBeInTheDocument()

    adicionar()

    expect(await screen.findByRole('alert')).toHaveTextContent('já está cadastrada no projeto catalogo-livros')
    expect(escritas()).toEqual([])
  })

  it('desfaz o cadastro se a gravação dos arquivos falhar', async () => {
    const { escritas } = abrirModal({ falharGravacao: true })
    fireEvent.click(await entrarEmPessoal())
    await screen.findByRole('list', { name: 'Detectado' })

    adicionar()

    expect(await screen.findByRole('alert')).toHaveTextContent('Permission denied')
    expect(escritas().map((c) => `${c.metodo} ${c.caminho}`)).toEqual([
      'POST /api/pastas/gravar',
      'POST /api/projetos',
      'POST /api/pastas/gravar',
      'DELETE /api/projetos/bot-exemplo',
    ])
  })

  it('cria uma nova pasta com git init e os arquivos', async () => {
    const { chamadas } = abrirModal()
    fireEvent.click(modo('Criar nova pasta'))
    fireEvent.click(await screen.findByRole('button', { name: /^pessoal/ }))
    await screen.findByRole('button', { name: /^bot-exemplo/ })

    fireEvent.change(screen.getByLabelText('Nome'), { target: { value: 'Radar de Oportunidades' } })
    expect(screen.getByLabelText('Slug')).toHaveValue('radar-de-oportunidades')
    expect(screen.getByLabelText('Nome da pasta')).toHaveValue('radar-de-oportunidades')
    fireEvent.change(screen.getByLabelText('Workspace'), { target: { value: '2' } })
    expect(screen.getByRole('checkbox', { name: /git init/ })).toBeChecked()
    expect(screen.queryByRole('note')).not.toBeInTheDocument()

    adicionar()

    expect(await screen.findByRole('heading', { name: /adicionado ao arquipélago/ })).toBeInTheDocument()
    expect(chamadas[1].corpo).toMatchObject({ workspace_id: 2, modo: 'pasta', pasta_container: '/projetos/pessoal/radar-de-oportunidades' })
    expect(chamadas[2].corpo).toEqual({
      caminho: 'pessoal',
      nova_pasta: 'radar-de-oportunidades',
      git_init: true,
      slug: 'radar-de-oportunidades',
      nome: 'Radar de Oportunidades',
      arquivos: ['.skyle.toml', 'AGENTS.md', 'CLAUDE.md', 'CHANGELOG.md'],
    })
    expect(dialogo()).toHaveTextContent('git init feito (sem commit)')
  })

  it('só repositório guarda a URL e sugere o nome', async () => {
    const { chamadas, aoConcluir } = abrirModal()
    fireEvent.click(modo('Só repositório'))
    fireEvent.change(screen.getByLabelText('Endereço do repositório'), {
      target: { value: 'https://gitlab.com/grupo/controle-ativos.git' },
    })
    expect(screen.getByLabelText('Nome')).toHaveValue('Controle Ativos')

    adicionar()

    await waitFor(() => expect(aoConcluir).toHaveBeenCalledWith('controle-ativos', true))
    expect(chamadas).toEqual([
      {
        metodo: 'POST',
        caminho: '/api/projetos',
        corpo: {
          workspace_id: 1,
          slug: 'controle-ativos',
          nome: 'Controle Ativos',
          modo: 'repo',
          tipo: 'web',
          repo_url: 'https://gitlab.com/grupo/controle-ativos.git',
        },
      },
    ])
  })

  it('ideia é cadastrada sem pasta nem arquivos', async () => {
    const { chamadas, aoConcluir } = abrirModal()
    fireEvent.click(modo('Ideia'))
    fireEvent.change(screen.getByLabelText('Nome'), { target: { value: 'App de Receitas' } })
    fireEvent.change(screen.getByLabelText('Descrição'), { target: { value: 'Talvez um dia.' } })

    adicionar()

    await waitFor(() => expect(aoConcluir).toHaveBeenCalledWith('app-de-receitas', true))
    expect(chamadas).toHaveLength(1)
    expect(chamadas[0].corpo).toMatchObject({ modo: 'ideia', descricao: 'Talvez um dia.', slug: 'app-de-receitas' })
  })

  it('valida antes de enviar', async () => {
    const { chamadas } = abrirModal()
    adicionar()
    expect(await screen.findByRole('alert')).toHaveTextContent('Dê um nome ao projeto.')

    fireEvent.click(modo('Só repositório'))
    fireEvent.change(screen.getByLabelText('Nome'), { target: { value: 'X' } })
    adicionar()
    expect(await screen.findByRole('alert')).toHaveTextContent('endereço https')
    expect(chamadas).toEqual([])
  })

  it('promove uma ideia para pasta existente sem criar outro projeto', async () => {
    const ideia = umProjeto({ slug: 'bot-exemplo', nome: 'Bot Exemplo', modo: 'ideia' })
    const { escritas } = abrirModal({ promover: ideia })

    expect(dialogo()).toHaveAccessibleName('Promover Bot Exemplo')
    expect(screen.queryByRole('radio', { name: /Ideia/ })).not.toBeInTheDocument()
    fireEvent.click(await entrarEmPessoal())
    await screen.findByRole('list', { name: 'Detectado' })
    expect(screen.getByLabelText('Slug')).toHaveAttribute('readonly')

    fireEvent.click(screen.getByRole('button', { name: 'Promover' }))

    expect(await screen.findByRole('heading', { name: 'Bot Exemplo promovido' })).toBeInTheDocument()
    expect(escritas()[1]).toMatchObject({
      metodo: 'PATCH',
      caminho: '/api/projetos/bot-exemplo',
      corpo: { modo: 'pasta', pasta_container: '/projetos/pessoal/bot-exemplo' },
    })
  })

  it('fecha com Esc', () => {
    const { aoFechar } = abrirModal()
    fireEvent.keyDown(document, { key: 'Escape' })
    expect(aoFechar).toHaveBeenCalled()
  })
})

describe('Botão Novo projeto', () => {
  it('abre o modal a partir do início', async () => {
    instalarApiFalsa({ pastas: PASTAS })
    localStorage.setItem('skyle.token', TOKEN)
    render(<App />)

    fireEvent.click(await screen.findByRole('button', { name: '+ Novo projeto' }))

    expect(screen.getByRole('dialog', { name: 'Adicionar projeto' })).toBeInTheDocument()
    expect(await screen.findByRole('button', { name: /^pessoal/ })).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Cancelar' }))
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  })

  it('sugere cadastrar os repositórios de uma pasta comum como componentes', async () => {
    const { escritas } = abrirModal()
    await entrarEmPessoal()
    fireEvent.click(screen.getByRole('button', { name: /^CatalogoDemo/ }))

    const grupo = await screen.findByRole('group', { name: 'Repositórios detectados' })
    expect(grupo).toHaveTextContent('Detectei 2 repositórios: cadastrar como componentes deste projeto?')
    expect(grupo).toHaveTextContent('catalogo-demo-backend · 1.3.0 (VERSION) · CHANGELOG')
    fireEvent.change(within(grupo).getByLabelText('Nome do componente de catalogo-demo-frontend'), { target: { value: 'web' } })
    expect(screen.getByText('3 · Arquivos que serão criados em cada componente')).toBeInTheDocument()

    adicionar()

    expect(await screen.findByRole('heading', { name: 'Catálogo Demo adicionado ao arquipélago' })).toBeInTheDocument()
    const chamadas = escritas()
    expect(chamadas.map((c) => `${c.metodo} ${c.caminho}`)).toEqual([
      'POST /api/pastas/gravar',
      'POST /api/pastas/gravar',
      'POST /api/projetos',
      'POST /api/pastas/gravar',
      'POST /api/pastas/gravar',
    ])
    expect(chamadas[2].corpo).toMatchObject({
      slug: 'catalogo-demo',
      componentes: [
        { nome: 'backend', manifesto_versao: 'VERSION', versao: '1.3.0', pasta_container: '/projetos/pessoal/CatalogoDemo/catalogo-demo-backend' },
        { nome: 'web', manifesto_versao: 'package.json' },
      ],
    })
    expect(chamadas[3].corpo).toMatchObject({ caminho: 'pessoal/CatalogoDemo/catalogo-demo-backend', componente: 'backend' })
    expect((chamadas[3].corpo as { arquivos: string[] }).arquivos).not.toContain('CHANGELOG.md')
    expect(screen.getByText('catalogo-demo-frontend')).toBeInTheDocument()
  })
})
