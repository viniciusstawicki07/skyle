// SPDX-License-Identifier: AGPL-3.0-or-later
import { api, tokenValido } from './cliente.ts'
import { encerrarModoDemo, iniciarModoDemo, modoDemoAtivo } from './demo.ts'

describe('cliente de demonstração', () => {
  it('mantém leituras e escritas na memória e não chama a rede', async () => {
    const fetchReal = vi.fn()
    vi.stubGlobal('fetch', fetchReal)
    localStorage.setItem('skyle.token', 'token-real-preservado')
    localStorage.setItem('skyle.workspace', '84')
    iniciarModoDemo()

    const [workspace] = await api.workspaces()
    const horizonte = await api.resumo('horizonte-studio')
    const busca = await api.buscar('convidarr')
    expect(busca.itens).toEqual(expect.arrayContaining([
      expect.objectContaining({ tipo: 'card', projeto_slug: 'horizonte-studio', titulo: 'Convidar uma pessoa para a equipe', numero: 4 }),
    ]))
    const tarefasConcluidas = await api.feedAtividade({ workspace_id: workspace.id, tipo: 'skyle_done', dias: 30, limite: 30 })
    expect(tarefasConcluidas.eventos[0]?.comando_commit).toContain('git commit -m')
    const marcoHorizonte = (await api.marcos('horizonte-studio'))[0]
    expect(marcoHorizonte.cards_total).toBe(4)
    expect(marcoHorizonte.cards_concluidos).toBe(1)
    expect(horizonte.ilha.progresso).toBe(marcoHorizonte.progresso)
    expect(horizonte.ilha.progresso).toBe(0.25)

    const rotaClara = await api.resumo('rota-clara')
    expect(rotaClara.marco_atual?.cards_total).toBe(2)
    expect(rotaClara.marco_atual?.progresso).toBe(0.5)
    expect(rotaClara.ilha.progresso).toBe(rotaClara.marco_atual?.progresso)

    const jardim = await api.resumo('jardim-de-ideias')
    expect(jardim.marco_atual).toBeNull()
    expect(jardim.ilha.estagio).toBe(1)

    const criado = await api.criarProjeto({ workspace_id: workspace.id, slug: 'rascunho-demo', nome: 'Rascunho fictício', modo: 'repo' })
    const card = await api.criarCard(criado.slug, { titulo: 'Etapa criada na demonstração', tipo: 'tarefa' })
    await api.criarMarco(criado.slug, { nome: '0.1.0' })
    await api.criarMarco(criado.slug, { nome: '0.2.0' })
    const marcosCriados = await api.marcos(criado.slug)
    expect(marcosCriados.map((marco) => marco.nome)).toEqual(['0.2.0', '0.1.0'])
    expect(marcosCriados.map((marco) => marco.atual)).toEqual([false, true])
    await api.editarMarco(marcosCriados[0].id, { atual: true })
    const cardSeguinte = await api.criarCard(criado.slug, { titulo: 'Vinculado ao atual', tipo: 'tarefa' })
    expect(cardSeguinte.marco_id).toBe(marcosCriados[0].id)
    expect(card.marco_id).toBeNull()
    await api.editarCard(card.id, { coluna: 'doing' })
    await api.criarBug('horizonte-studio', { titulo: 'Falha fictícia', severidade: 'baixa', passos: '', esperado: '', obtido: '' })
    await api.anexar(card.id, new Blob(['imagem fictícia'], { type: 'image/png' }), 'print-demo.png')
    const gravacao = await api.gravar({ caminho: 'pasta-ficticia', slug: 'rascunho-demo', nome: 'Rascunho', arquivos: ['CHANGELOG.md'] })
    await expect(api.criarCard('jardim-de-ideias', { titulo: 'Card impossível' })).rejects.toMatchObject({
      status: 409,
      message: 'projeto em modo ideia não tem kanban',
    })
    await expect(api.criarBug('jardim-de-ideias', { titulo: 'Bug impossível' })).rejects.toMatchObject({
      status: 409,
      message: 'projeto em modo ideia não tem kanban',
    })
    expect((await api.cards(criado.slug))[0].coluna).toBe('doing')
    expect(gravacao.git_iniciado).toBe(false)
    expect(gravacao.arquivos[0].conteudo).toContain('demonstração')
    expect(await tokenValido('token-qualquer')).toBe(false)

    expect(modoDemoAtivo()).toBe(true)
    expect(fetchReal).not.toHaveBeenCalled()
    expect(localStorage.getItem('skyle.token')).toBe('token-real-preservado')
    expect(localStorage.getItem('skyle.workspace')).toBe('84')

    encerrarModoDemo()
    expect(modoDemoAtivo()).toBe(false)
  })

  it('descarta os dados ao reiniciar a demonstração', async () => {
    iniciarModoDemo()
    const [workspace] = await api.workspaces()
    await api.criarWorkspace({ nome: 'Só nesta visita', cor: '#2BB7A8' })
    expect(await api.workspaces()).toHaveLength(3)

    encerrarModoDemo()
    iniciarModoDemo()
    const workspacesNovos = await api.workspaces()
    expect(workspacesNovos).toHaveLength(2)
    expect(workspacesNovos[0].id).toBe(workspace.id)
    encerrarModoDemo()
  })

  it('exclui card na demonstração, preserva o evento e não reutiliza o último número', async () => {
    iniciarModoDemo()
    const [workspace] = await api.workspaces()
    const card = (await api.cards('horizonte-studio')).find((item) => item.id === 7304)!

    await api.editarCard(card.id, { coluna: 'doing' })
    await api.excluirCard(card.id)

    expect((await api.cards('horizonte-studio')).some((item) => item.id === card.id)).toBe(false)
    expect((await api.bugs('horizonte-studio')).some((item) => item.card.id === card.id)).toBe(false)
    expect((await api.criarCard('horizonte-studio', { titulo: 'Novo depois da exclusão', tipo: 'tarefa' })).numero).toBe(9)
    const feed = await api.feedAtividade({ workspace_id: workspace.id })
    expect(feed.eventos).toEqual(expect.arrayContaining([
      expect.objectContaining({ tipo: 'card_movido', card_id: null, texto: expect.stringContaining('#7') }),
      expect.objectContaining({ tipo: 'card_excluido', card_id: null, texto: expect.stringContaining('#7') }),
    ]))
    encerrarModoDemo()
  })
})
