// SPDX-License-Identifier: AGPL-3.0-or-later
// API de demonstração: os dados vivem apenas nesta aba e nunca usam fetch.
import type {
  ConfigAvisos,
  Aguardando,
  Anexo,
  Bug,
  Card,
  Changelog,
  Deteccao,
  EventoAtividade,
  EventoDoWorkspace,
  ItemBusca,
  ListagemPastas,
  Marco,
  Projeto,
  ProjetoComIlha,
  PresencaAgente,
  ResultadoVerificacao,
  SecaoExportacaoEstatisticas,
  SessaoDetalhe,
  Resumo,
  Verificacao,
  Workspace,
} from './tipos.ts'
import { estatisticasDemo, insightsDemo, usoSemanaDemo } from './demoUso.ts'
import { criarSessoesDemo, estatisticasGeraisDemo, exportarEstatisticasGeraisDemo } from './demoEstatisticasGerais.ts'

type Metodo = 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE'
type OpcoesDemo = { corpo?: unknown; formulario?: FormData; sinal?: AbortSignal }

interface BancoDemo {
  opcionais: { ai_memory: boolean }
  agentes: { id: string; nome: string; presenca: boolean; uso: boolean }[]
  workspaces: Workspace[]
  projetos: ProjetoComIlha[]
  marcos: Marco[]
  cards: Card[]
  bugs: Bug[]
  eventos: EventoDoWorkspace[]
  presencas: PresencaAgente[]
  sessoes: SessaoDetalhe[]
  anexos: Map<number, Blob>
  proximosNumeros: Map<number, number>
  proximoId: number
  ancora: string
}

let ativo = false
let banco: BancoDemo | null = null

const dataRelativa = (dias: number, referencia = Date.now()) => new Date(referencia - dias * 86_400_000).toISOString()

function novoBanco(ancora = new Date()): BancoDemo {
  const instante = ancora.getTime()
  const data = (dias: number) => dataRelativa(dias, instante)
  const workspaces: Workspace[] = [
    { id: 7001, nome: 'Demonstração', cor: '#2BB7A8', ordem: 0 },
    { id: 7002, nome: 'Oficina do Vale', cor: '#86CF6E', ordem: 1 },
  ]
  const projeto = (
    id: number,
    slug: string,
    nome: string,
    tipo: ProjetoComIlha['tipo'],
    modo: ProjetoComIlha['modo'],
    versao: string,
    resumo: string,
    proximo: string,
    ilha: ProjetoComIlha['ilha'],
    dias: number,
    workspaceId = workspaces[0].id,
  ): ProjetoComIlha => ({
    id,
    workspace_id: workspaceId,
    slug,
    nome,
    descricao: resumo,
    tipo,
    modo,
    pasta_container: null,
    pasta_host: null,
    repo_url: null,
    wiki_url: null,
    versao,
    onde_parei_resumo: resumo,
    onde_parei_proximo: proximo,
    onde_parei_autor: dias === 0 ? 'claude' : 'codex',
    onde_parei_em: data(dias),
    ultima_atividade_em: data(dias),
    limite_em_andamento: 3, visiveis_concluido: 5,
    manifesto_versao: null,
    criado_em: data(50),
    ilha,
    selo_changelog: modo === 'pasta' ? 'amarelo' : modo === 'repo' ? 'verde' : null,
  })
  const projetos: ProjetoComIlha[] = [
    projeto(7101, 'horizonte-studio', 'Horizonte Studio', 'web', 'repo', '0.8.0', 'Site de uma pequena editora fictícia.', 'Revisar o convite para colaboradores.', {
      atividade: 'ativo', estagio: 2, progresso: 0.43, farol_bug: true, aguardando_voce: true, marco_atual_id: 7201,
    }, 0),
    projeto(7102, 'rota-clara', 'Rota Clara', 'mobile', 'pasta', '1.3.0', 'Planejador de trilhas urbanas fictício.', 'Validar o mapa offline no Android.', {
      atividade: 'pouco_movimento', estagio: 1, progresso: 0.2, farol_bug: false, aguardando_voce: false, marco_atual_id: 7202,
    }, 12, workspaces[1].id),
    projeto(7103, 'jardim-de-ideias', 'Jardim de Ideias', 'desktop', 'ideia', '', 'Conceito de biblioteca pessoal de referências.', 'Definir a primeira coleção de teste.', {
      atividade: 'parado', estagio: 3, progresso: null, farol_bug: false, aguardando_voce: false, marco_atual_id: null,
    }, 45),
  ]
  const marcos: Marco[] = [
    { id: 7201, projeto_id: 7101, nome: 'v0.9 · Convites', versao_alvo: '0.9.0', ordem: 0, concluido_em: null, atual: true, cards_total: 7, cards_concluidos: 3, progresso: 3 / 7 },
    { id: 7202, projeto_id: 7102, nome: 'v1.4 · Mapas offline', versao_alvo: '1.4.0', ordem: 0, concluido_em: null, atual: true, cards_total: 5, cards_concluidos: 1, progresso: 0.2 },
  ]
  const card = (
    id: number,
    projetoId: number,
    numero: number,
    tipo: Card['tipo'],
    titulo: string,
    coluna: Card['coluna'],
    marcoId: number | null,
    autor: Card['autor'],
    dias: number,
  ): Card => ({
    id, projeto_id: projetoId, numero, marco_id: marcoId, tipo, titulo,
    descricao: '', coluna, posicao: numero, autor,
    agente_atual: coluna === 'doing' ? autor : null,
    participantes: coluna === 'doing' && (autor === 'claude' || autor === 'codex') ? [autor] : [],
    nota_agente: coluna === 'doing' ? 'Ajustando a próxima etapa.' : null,
    changelog_linha: null, changelog_confirmado: false,
    passos: id === 7301
      ? [{ texto: 'Atualizar o convite no servidor fictício', concluido: true }, { texto: 'Confirmar a mensagem de boas-vindas', concluido: false }]
      : [],
    criado_em: data(dias + 4),
    iniciado_em: coluna === 'doing' || coluna === 'testing' || coluna === 'done' ? data(dias + 2) : null,
    em_testes_em: coluna === 'testing' ? data(dias) : coluna === 'done' ? data(dias + 1) : null,
    concluido_em: coluna === 'done' ? data(dias) : null,
    reaberto_vezes: 0,
  })
  const cards: Card[] = [
    card(7301, 7101, 4, 'feature', 'Convidar uma pessoa para a equipe', 'doing', 7201, 'claude', 0),
    card(7302, 7101, 5, 'tarefa', 'Ajustar o resumo da página inicial', 'testing', 7201, 'codex', 1),
    card(7303, 7101, 6, 'feature', 'Criar componentes de leitura', 'done', 7201, 'voce', 3),
    card(7304, 7101, 7, 'bug', 'Busca não encontra títulos com acento', 'todo', 7201, 'voce', 2),
    card(7311, 7102, 2, 'feature', 'Guardar o último mapa consultado', 'todo', 7202, 'voce', 12),
    card(7312, 7102, 3, 'tarefa', 'Revisar instruções de navegação', 'done', 7202, 'codex', 14),
    card(7305, 7101, 8, 'feature', 'Exportar a lista de leitura em CSV', 'testing', null, 'claude', 9),
  ]
  // Entregas em testes com o que a tela Revisar mostra: resumo, "Como testar" e CHANGELOG.
  Object.assign(cards[1], {
    participantes: ['codex'],
    nota_agente: 'O resumo da página inicial passa a mostrar os três últimos convites aceitos.',
    testar: ['Abra a página inicial: o resumo lista os três últimos convites aceitos.', 'Aceite um convite novo: ele entra no topo do resumo.'],
    changelog_linha: '### Changed\n- Resumo da página inicial com os três últimos convites aceitos (#5).',
  })
  Object.assign(cards[6], {
    participantes: ['claude', 'codex'],
    nota_agente: 'Botão "Exportar CSV" na lista de leitura, com título, autor e data de cada item.',
    changelog_linha: '- Added: Exportar a lista de leitura em CSV (#8). - Fixed: datas da lista no fuso local (#8).',
  })
  // Uma coorte maior permite demonstrar medianas com amostra mínima; os cards
  // não pertencem a marcos para preservar os exemplos de progresso existentes.
  for (let indice = 0; indice < 12; indice += 1) {
    const agente = indice < 7 ? 'claude' : 'codex'
    const dias = indice < 7 ? indice : 10 + indice - 7
    const tipo: Card['tipo'] = indice % 3 === 0 ? 'bug' : indice % 3 === 1 ? 'feature' : 'tarefa'
    cards.push(card(
      7320 + indice,
      7102,
      4 + indice,
      tipo,
      `Melhoria demonstrativa ${indice + 1}`,
      'done',
      null,
      agente,
      dias,
    ))
  }
  const bugs: Bug[] = [
    {
      card: cards[3], severidade: 'media',
      passos: '1. Abra a busca.\n2. Digite “café”.\n3. Compare com “cafe”.',
      esperado: 'Os dois títulos aparecem.', obtido: 'Só o título sem acento aparece.', causa: null, anexos: [],
    },
    ...cards.filter((item) => item.id >= 7320 && item.tipo === 'bug').slice(0, 2).map((item) => ({
      card: item, severidade: 'baixa' as const,
      passos: '1. Abra a tela demonstrativa.\n2. Confira a informação fictícia.',
      esperado: 'A informação aparece corretamente.', obtido: 'A demonstração registra uma correção fictícia.', causa: null, anexos: [],
    })),
  ]
  const projeto1 = projetos[0]
  const eventos: EventoDoWorkspace[] = [
    { id: 7404, projeto_id: null, card_id: null, ator: 'sistema', tipo: 'token_trocado', texto: 'Token de acesso trocado', em: data(0.2), projeto_slug: null, projeto_nome: null },
    { id: 7403, projeto_id: projeto1.id, card_id: 7301, ator: 'claude', tipo: 'skyle_start', texto: '#4 em andamento', em: data(0), projeto_slug: projeto1.slug, projeto_nome: projeto1.nome },
    { id: 7402, projeto_id: projeto1.id, card_id: 7302, ator: 'codex', tipo: 'card_movido', texto: '#5 movido para Em testes', em: data(1), projeto_slug: projeto1.slug, projeto_nome: projeto1.nome },
    { id: 7401, projeto_id: projetos[1].id, card_id: 7312, ator: 'voce', tipo: 'card_movido', texto: '#3 movido para Concluído', em: data(14), projeto_slug: projetos[1].slug, projeto_nome: projetos[1].nome },
    { id: 7400, projeto_id: projeto1.id, card_id: 7303, ator: 'codex', tipo: 'skyle_done', texto: '#6 em testes', em: data(3), projeto_slug: projeto1.slug, projeto_nome: projeto1.nome },
  ]
  const presencas: PresencaAgente[] = [
    { projeto_id: 7101, projeto_slug: 'horizonte-studio', agente: 'claude', card_id: 7301, evento: 'PostToolUse', ferramenta: 'Edit', arquivo: 'convites.ts', em: data(0), ativa: true },
    { projeto_id: 7101, projeto_slug: 'horizonte-studio', agente: 'codex', card_id: null, evento: 'SessionEnd', ferramenta: null, arquivo: null, em: data(0.02), ativa: false },
  ]
  const proximosNumeros = new Map(
    projetos.map((item) => [
      item.id,
      Math.max(0, ...cards.filter((card) => card.projeto_id === item.id).map((card) => card.numero)) + 1,
    ]),
  )
  const sessoes = criarSessoesDemo(projetos, cards, ancora)
  const banco: BancoDemo = { opcionais: { ai_memory: false }, agentes: [
    { id: "claude", nome: "Claude Code", presenca: true, uso: true },
    { id: "codex", nome: "Codex", presenca: true, uso: true },
  ], workspaces, projetos, marcos, cards, bugs, eventos, presencas, sessoes, anexos: new Map(), proximosNumeros, proximoId: 7500, ancora: ancora.toISOString() }
  projetos.forEach((item) => recalcular(item, banco))
  return banco
}

// Estado dos cards antes de concluir ou reabrir na tela Revisar, para o Desfazer.
const revisadosDemo = new Map<number, Card>()

const MOTIVOS_DEMO: Record<string, string> = {
  nao_funciona: 'Não funciona', visual_quebrado: 'Visual quebrado', faltou_parte: 'Faltou parte do pedido', erro_console: 'Erro no console',
}

function textoDaReabertura(motivo: string, motivos: string[]): string {
  const rotulos = [...new Set(motivos.filter((codigo) => codigo in MOTIVOS_DEMO).map((codigo) => MOTIVOS_DEMO[codigo]))]
  return [rotulos.length ? `motivos: ${rotulos.join(', ')}` : '', motivo.trim()].filter(Boolean).join('\n')
}

export function iniciarModoDemo(agora?: Date): void {
  revisadosDemo.clear()
  banco = novoBanco(agora ?? new Date())
  ativo = true
}

export function encerrarModoDemo(): void {
  ativo = false
  banco = null
}

/** Sinaliza ao restante da interface que deve usar o cliente em memória. */
export function modoDemoAtivo(): boolean {
  return ativo
}

let avisosDemo: ConfigAvisos = {
  ligado: true, testes: true, bug: true, versao: true, alertas: true, semana: false,
  silencio: false, silencio_de: '19:00', silencio_ate: '08:00', foco: true, workspaces: null,
}

function dados(): BancoDemo {
  if (!banco) banco = novoBanco()
  return banco
}

function resposta(valor: unknown, status = 200): Response {
  return Response.json(valor, { status })
}

function naoExiste(): Response {
  return resposta({ detail: 'não existe nos dados de demonstração' }, 404)
}

function clonar<T>(valor: T): T {
  return JSON.parse(JSON.stringify(valor)) as T
}

function registrar(projeto: ProjetoComIlha, ator: EventoDoWorkspace['ator'], tipo: string, texto: string, cardId: number | null = null): void {
  const db = dados()
  db.eventos.unshift({
    id: db.proximoId++, projeto_id: projeto.id, card_id: cardId, ator, tipo, texto,
    em: new Date().toISOString(), projeto_slug: projeto.slug, projeto_nome: projeto.nome,
  })
  projeto.ultima_atividade_em = new Date().toISOString()
}

function projetoPorSlug(slug: string): ProjetoComIlha | undefined {
  return dados().projetos.find((projeto) => projeto.slug === slug)
}

function normalizarBusca(texto: string): string {
  return texto.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLocaleLowerCase('pt-BR')
}

function correspondeBusca(texto: string, termo: string): boolean {
  const alvo = normalizarBusca(texto)
  if (alvo.includes(termo)) return true
  if (termo.length < 4) return false
  const distanciaUm = (a: string, b: string): boolean => {
    if (Math.abs(a.length - b.length) > 1) return false
    let i = 0
    let j = 0
    let diferencas = 0
    while (i < a.length && j < b.length) {
      if (a[i] === b[j]) { i += 1; j += 1; continue }
      diferencas += 1
      if (diferencas > 1) return false
      if (a.length > b.length) i += 1
      else if (b.length > a.length) j += 1
      else { i += 1; j += 1 }
    }
    return diferencas + Number(i < a.length || j < b.length) <= 1
  }
  const palavras = alvo.split(/[^\p{L}\p{N}]+/u).filter(Boolean)
  return palavras.some((palavra) => distanciaUm(palavra, termo))
}

function recalcular(projeto: ProjetoComIlha, db: BancoDemo = dados()): Resumo {
  const cards = db.cards.filter((card) => card.projeto_id === projeto.id)
  const marcos = db.marcos.filter((marco) => marco.projeto_id === projeto.id).sort((a, b) => a.ordem - b.ordem)
  for (const marco of marcos) {
    const vinculados = cards.filter((card) => card.marco_id === marco.id)
    marco.cards_total = vinculados.length
    marco.cards_concluidos = vinculados.filter((card) => card.coluna === 'done').length
    marco.cards_em_testes = vinculados.filter((card) => card.coluna === 'testing').length
    marco.progresso = vinculados.length ? marco.cards_concluidos / vinculados.length : 0
  }
  const marcoAtual = marcos.find((marco) => !marco.concluido_em && marco.atual)
    ?? marcos.find((marco) => !marco.concluido_em)
    ?? null
  marcos.forEach((marco) => { marco.atual = marco === marcoAtual })
  const colunaCount = { todo: 0, doing: 0, testing: 0, done: 0 }
  cards.forEach((card) => { colunaCount[card.coluna] += 1 })
  const bugsAbertos = db.bugs.filter((bug) => bug.card.projeto_id === projeto.id && bug.card.coluna !== 'done').length
  const progresso = marcoAtual?.progresso ?? null
  projeto.ilha = {
    atividade: projeto.ilha.atividade,
    estagio: progresso === null ? 1 : progresso < 0.25 ? 1 : progresso <= 0.7 ? 2 : 3,
    progresso,
    farol_bug: bugsAbertos > 0,
    aguardando_voce: colunaCount.testing > 0,
    marco_atual_id: marcoAtual?.id ?? null,
  }
  return {
    projeto: projeto as Projeto,
    ilha: projeto.ilha,
    marco_atual: marcoAtual,
    colunas: colunaCount,
    bugs_abertos: bugsAbertos,
  }
}

function novoCard(projeto: ProjetoComIlha, campos: Partial<Card> & { titulo: string; tipo?: Card['tipo'] }): Card {
  const db = dados()
  const cardsDoProjeto = db.cards.filter((card) => card.projeto_id === projeto.id)
  const numero = db.proximosNumeros.get(projeto.id)
    ?? Math.max(0, ...cardsDoProjeto.map((card) => card.numero)) + 1
  db.proximosNumeros.set(projeto.id, numero + 1)
  const card: Card = {
    id: db.proximoId++, projeto_id: projeto.id, numero, marco_id: projeto.ilha.marco_atual_id,
    tipo: campos.tipo ?? 'tarefa', titulo: campos.titulo, descricao: campos.descricao ?? '',
    coluna: campos.coluna ?? 'todo', posicao: campos.posicao ?? cardsDoProjeto.length,
    autor: 'voce', agente_atual: null, participantes: [], nota_agente: null, changelog_linha: campos.changelog_linha ?? null,
    changelog_confirmado: false, passos: [], criado_em: new Date().toISOString(), iniciado_em: null,
    em_testes_em: null, concluido_em: null, reaberto_vezes: 0,
  }
  db.cards.push(card)
  registrar(projeto, 'voce', 'card_criado', `#${card.numero} criado: ${card.titulo}`, card.id)
  recalcular(projeto)
  return card
}

function listaDePastas(caminho: string): ListagemPastas {
  const demo = dados().projetos.filter((projeto) => projeto.workspace_id === dados().workspaces[0]?.id)
  return {
    caminho,
    caminho_host: null,
    trilha: [{ nome: 'Demonstração', caminho: '' }, ...(caminho ? [{ nome: caminho.split('/').at(-1) ?? caminho, caminho }] : [])],
    pastas: caminho ? [] : demo.filter((projeto) => projeto.modo === 'pasta').map((projeto) => ({ nome: projeto.nome, caminho: projeto.slug, git: true, projeto: projeto.slug })),
    somente_leitura: true,
  }
}

function detectar(caminho: string): Deteccao {
  const pasta = caminho.split('/').filter(Boolean).at(-1) ?? 'projeto-ficticio'
  return {
    pasta, nome_sugerido: pasta, slug_sugerido: pasta.toLowerCase().replace(/[^a-z0-9-]+/g, '-'),
    git: true, remoto: null, stack: 'Projeto de demonstração', tipo: 'web', versao: null,
    manifesto: null, tag: null, changelog: false, changelog_keep: false, changelog_versao: null,
    agents: false, agents_slug: null, claude: false, claude_importa: false, ai_memory: false,
    ai_memory_workspace: null, ai_memory_projeto: null, skyle_slug: null,
    arquivos: [
      { arquivo: '.skyle.toml', acao: 'criar', motivo: 'prévia fictícia para demonstração' },
      { arquivo: 'AGENTS.md', acao: 'criar', motivo: 'prévia fictícia para demonstração' },
      { arquivo: 'CLAUDE.md', acao: 'criar', motivo: 'prévia fictícia para demonstração' },
      { arquivo: 'CHANGELOG.md', acao: 'criar', motivo: 'prévia fictícia para demonstração' },
    ],
    caminho, pasta_container: `/projetos-demo/${caminho}`, pasta_host: null, projeto: null, somente_leitura: true,
  }
}

/** Roteia as chamadas do cliente para dados falsos, sem interceptar o fetch global. */
/** Verificação fictícia: pasta com um aviso, repositório em dia, ideia sem CHANGELOG. */
function verificacaoDemo(projeto: ProjetoComIlha, cards: Card[]): ResultadoVerificacao {
  const agora = new Date().toISOString()
  const versao = projeto.versao?.replace(/^v/, '') ?? null
  if (projeto.modo === 'ideia') {
    return {
      selo: 'cinza', disponivel: false, motivo: 'projeto sem pasta nem repositório', fonte: null, arquivo: null,
      versoes: { changelog: null, manifesto: null, manifesto_arquivo: null, tag: null, manifestos: [], manifesto_sugerido: null },
      verificacoes: [], verificado_em: agora,
    }
  }
  const local = projeto.modo === 'pasta'
  const emTestes = cards.find((card) => card.coluna === 'testing')
  const ok = (chave: Verificacao['chave'], titulo: string, mensagem: string): Verificacao => ({ chave, titulo, estado: 'ok', mensagem, itens: [] })
  const semPasta = (chave: Verificacao['chave'], titulo: string): Verificacao => ({
    chave, titulo, estado: 'indisponivel', mensagem: 'indisponível sem pasta local', itens: [],
  })
  const verificacoes: Verificacao[] = [
    ok('formato', 'Formato', 'Formato Keep a Changelog válido'),
    ok('versao', 'Versão', `CHANGELOG, package.json, tag conferem (${versao ?? '—'})`),
    ok('tags', 'Tags', 'Toda tag tem uma seção correspondente'),
    local
      ? {
          chave: 'atraso', titulo: 'Atraso', estado: 'aviso', mensagem: '1 commit em código depois da última alteração do CHANGELOG',
          itens: [{ texto: 'd3m0001 feat: tela de exemplo', card: null, hash: 'd3m0000000000000000000000000000000000001' }],
        }
      : semPasta('atraso', 'Atraso'),
    local && emTestes
      ? {
          chave: 'cards', titulo: 'Cards', estado: 'aviso', mensagem: '1 card em testes ou concluído sem entrada',
          itens: [{ texto: `#${emTestes.numero} em testes: sem entrada no CHANGELOG`, card: emTestes.numero, hash: null }],
        }
      : ok('cards', 'Cards', 'Todo card em testes ou concluído tem entrada'),
    local ? ok('pendente', 'Pendente de commit', 'Nenhuma linha aguardando commit') : semPasta('pendente', 'Pendente de commit'),
  ]
  return {
    selo: local ? 'amarelo' : 'verde', disponivel: true, motivo: null, fonte: local ? 'local' : 'github', arquivo: 'CHANGELOG.md',
    versoes: {
      changelog: versao, manifesto: local ? versao : null, manifesto_arquivo: local ? 'package.json' : null,
      tag: versao ? `v${versao}` : null, manifestos: local && versao ? [{ arquivo: 'package.json', versao }] : [],
      manifesto_sugerido: local ? 'package.json' : null,
    },
    verificacoes, verificado_em: agora,
  }
}

export async function atenderDemo(metodo: Metodo, caminho: string, opcoes: OpcoesDemo = {}): Promise<Response> {
  if (!ativo) return naoExiste()
  if (opcoes.sinal?.aborted) throw new DOMException('A operação foi cancelada.', 'AbortError')
  const db = dados()
  const url = new URL(caminho, 'http://skyle.local')
  const partes = url.pathname.split('/').filter(Boolean).map(decodeURIComponent)
  const corpo = (opcoes.corpo ?? {}) as Record<string, unknown>

  if (url.pathname === '/api/opcionais') {
    if (metodo === 'PUT') db.opcionais.ai_memory = corpo.ai_memory === true
    return resposta({ ...db.opcionais })
  }
  if (url.pathname === '/api/agentes') {
    if (metodo === 'POST') {
      const nome = String(corpo.nome ?? '').trim()
      const id = nome.normalize('NFKD').replace(/\p{M}/gu, '').toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '').slice(0, 57)
      if (!nome || ['voce', 'sistema'].includes(id)) return Response.json({ detail: 'Nome de agente inválido' }, { status: 422 })
      if (db.agentes.some((agente) => agente.id === id)) return Response.json({ detail: 'Agente já cadastrado' }, { status: 409 })
      const agente = { id, nome, presenca: false, uso: false }
      db.agentes.push(agente)
      return resposta(agente, 201)
    }
    return resposta(clonar(db.agentes))
  }
  if (url.pathname === '/api/workspaces' && metodo === 'GET') return resposta(clonar(db.workspaces))
  if (url.pathname === '/api/busca' && metodo === 'GET') {
    const consulta = (url.searchParams.get('q') ?? '').trim()
    const termo = normalizarBusca(consulta)
    const itens: ItemBusca[] = []
    if (termo) {
      for (const projeto of db.projetos) {
        const textoProjeto = normalizarBusca(`${projeto.nome} ${projeto.slug} ${projeto.descricao}`)
        if (correspondeBusca(textoProjeto, termo)) {
          itens.push({ tipo: 'projeto', id: projeto.id, titulo: projeto.nome, descricao: projeto.descricao, projeto_slug: projeto.slug, projeto_nome: projeto.nome, numero: null, url: `/projetos/${encodeURIComponent(projeto.slug)}` })
        }
      }
      for (const card of db.cards) {
        const projeto = db.projetos.find((item) => item.id === card.projeto_id)
        if (!projeto) continue
        const textoCard = normalizarBusca(`#${card.numero} ${card.titulo} ${card.descricao} ${projeto.nome} ${projeto.slug}`)
        if (!correspondeBusca(textoCard, termo)) continue
        const tipo = card.tipo === 'bug' ? 'bug' : 'card'
        const aba = tipo === 'bug' ? 'bugs' : 'kanban'
        itens.push({ tipo, id: card.id, titulo: card.titulo, descricao: card.descricao, projeto_slug: projeto.slug, projeto_nome: projeto.nome, numero: card.numero, url: `/projetos/${encodeURIComponent(projeto.slug)}/${aba}?card_id=${card.id}` })
      }
    }
    const ordenados = itens.sort((a, b) => {
      const aExato = normalizarBusca(a.titulo) === termo ? 0 : 1
      const bExato = normalizarBusca(b.titulo) === termo ? 0 : 1
      return aExato - bExato || a.titulo.localeCompare(b.titulo, 'pt-BR')
    })
    const limite = Math.max(1, Math.min(50, Number(url.searchParams.get('limite') ?? 20)))
    return resposta({ itens: ordenados.slice(0, limite), consulta })
  }
  if (url.pathname === '/api/atividade' && metodo === 'GET') {
    const globalId = Math.max(0, ...db.eventos.map((evento) => evento.id)) + 1
    const eventosDoFeed: EventoDoWorkspace[] = db.eventos.some((evento) => evento.tipo === 'token_trocado' && evento.projeto_id === null)
      ? db.eventos
      : [...db.eventos, {
          id: globalId,
          projeto_id: null,
          card_id: null,
          ator: 'sistema',
          tipo: 'token_trocado',
          texto: 'Token de acesso trocado (evento fictício)',
          em: new Date().toISOString(),
          projeto_slug: null,
          projeto_nome: null,
        }]
    const serializar = (evento: EventoDoWorkspace): EventoAtividade => {
      const card = evento.card_id === null ? undefined : db.cards.find((item) => item.id === evento.card_id)
      const tituloSeguro = card?.titulo.replace(/[^\p{L}\p{N} ._-]/gu, ' ').replace(/\s+/g, ' ').trim() ?? ''
      return {
      ...evento,
      comando_commit: evento.tipo === 'skyle_done' && evento.card_id !== null
        ? `git add -A\ngit commit -m "feat: ${evento.projeto_slug} #${card?.numero ?? ''} ${tituloSeguro}"`
        : null,
      url: evento.projeto_slug
        ? evento.tipo === 'commit_ligado'
          ? `/projetos/${encodeURIComponent(evento.projeto_slug)}/commits`
          : evento.card_id !== null
            ? `/projetos/${encodeURIComponent(evento.projeto_slug)}/${evento.tipo.startsWith('bug') ? 'bugs' : 'kanban'}?card_id=${evento.card_id}`
            : `/projetos/${encodeURIComponent(evento.projeto_slug)}`
        : null,
      }
    }
    if (url.searchParams.get('semente_cursor') === 'true') {
      return resposta({ eventos: [], proximo_cursor: String(Math.max(0, ...eventosDoFeed.map((evento) => evento.id))) })
    }
    if (url.searchParams.has('apos_id')) {
      const aposId = Number(url.searchParams.get('apos_id'))
      const eventos = eventosDoFeed
        .filter((evento) => evento.id > aposId)
        .sort((a, b) => a.id - b.id)
        .slice(0, Number(url.searchParams.get('limite') ?? 200))
        .map(serializar)
      return resposta({ eventos, proximo_cursor: eventos.length ? String(eventos[eventos.length - 1].id) : null })
    }

    const workspaceId = url.searchParams.get('workspace_id')
    const projeto = url.searchParams.get('projeto')
    const ator = url.searchParams.get('ator')
    const tipo = url.searchParams.get('tipo')
    const dias = Number(url.searchParams.get('dias'))
    const desde = url.searchParams.get('desde')
    const ate = url.searchParams.get('ate')
    let eventos = eventosDoFeed.filter((evento) => {
      const projetoEvento = evento.projeto_slug ? projetoPorSlug(evento.projeto_slug) : undefined
      if (workspaceId && projetoEvento?.workspace_id !== Number(workspaceId)) return false
      if (projeto && evento.projeto_slug !== projeto) return false
      if (ator && evento.ator !== ator) return false
      if (tipo && evento.tipo !== tipo) return false
      if (url.searchParams.get('selos') === 'false' && seloOculto(evento)) return false
      const em = new Date(evento.em).getTime()
      if (dias && em < Date.now() - dias * 86_400_000) return false
      if (desde && em < new Date(desde).getTime()) return false
      if (ate && em >= new Date(ate).getTime()) return false
      return true
    })
    eventos.sort((a, b) => b.em.localeCompare(a.em) || b.id - a.id)
    const cursor = url.searchParams.get('cursor')
    if (cursor) {
      const [emCursor, idCursor] = cursor.split('|')
      eventos = eventos.filter((evento) => evento.em.localeCompare(emCursor) < 0 || (evento.em === emCursor && evento.id < Number(idCursor)))
    }
    const limite = Math.min(100, Number(url.searchParams.get('limite') ?? 30))
    const pagina = eventos.slice(0, limite)
    const proximo = eventos.length > limite ? pagina[pagina.length - 1] : undefined
    const semSelos = url.searchParams.get('selos') === 'false' && !cursor
    return resposta({
      eventos: pagina.map(serializar),
      proximo_cursor: proximo ? `${proximo.em}|${proximo.id}` : null,
      selos_ocultos_semana: semSelos
        ? eventosDoFeed.filter((evento) => seloOculto(evento) && new Date(evento.em).getTime() >= Date.now() - 7 * 86_400_000).length
        : null,
    })
  }
  if (url.pathname === '/api/workspaces' && metodo === 'POST') {
    const workspace: Workspace = { id: db.proximoId++, nome: String(corpo.nome ?? 'Meu workspace'), cor: String(corpo.cor ?? '#2BB7A8'), ordem: db.workspaces.length }
    db.workspaces.push(workspace)
    return resposta(clonar(workspace), 201)
  }
  if (partes[1] === 'workspaces' && partes[2] && partes[3] === undefined && metodo === 'PATCH') {
    const workspace = db.workspaces.find((item) => item.id === Number(partes[2]))
    if (!workspace) return naoExiste()
    Object.assign(workspace, corpo)
    return resposta(clonar(workspace))
  }
  if (url.pathname === '/api/integracoes' && metodo === 'GET') {
    return resposta({
      github: { configurado: false, final: null, url: null },
      gitlab: { configurado: false, final: null, url: 'https://gitlab.com' },
    })
  }
  if (partes[1] === 'integracoes') return resposta({ detail: 'indisponível na demonstração' }, 409)
  if (url.pathname === '/api/uso/fontes' && metodo === 'GET') {
    const desligada = (fonte: string, nome: string, variavel: string) => ({
      fonte, nome, ligada: false, motivo: `defina ${variavel} no .env`, lido_em: null, ultimo_arquivo: null,
      arquivos: 0, sessoes: 0, mensagens: 0, erro: null, tokens_disponiveis: fonte !== 'ai-memory',
    })
    return resposta({
      coletando: false,
      fontes: [
        desligada('claude', 'Claude Code', 'SKYLE_FONTE_CLAUDE'),
        desligada('codex', 'Codex', 'SKYLE_FONTE_CODEX'),
        desligada('ai-memory', 'ai-memory', 'SKYLE_FONTE_AI_MEMORY'),
      ],
      dias: 7,
      por_agente: [],
    })
  }
  if (url.pathname === '/api/uso/precos' && metodo === 'GET') return resposta([])
  if (url.pathname === '/api/uso/precos/consulta' && metodo === 'GET') return resposta({ consultado_em: null, fontes: [] })
  if (partes[1] === 'uso') return resposta({ detail: 'indisponível na demonstração' }, 409)
  // Insights e estatísticas de uso: números fictícios e determinísticos (demoUso.ts).
  if (url.pathname === '/api/insights' && metodo === 'GET') {
    return resposta(insightsDemo(db.projetos, db.cards, url.searchParams))
  }
  if (url.pathname === '/api/estatisticas-gerais' && metodo === 'GET') {
    return resposta(estatisticasGeraisDemo({
      workspaces: db.workspaces,
      projetos: db.projetos,
      cards: db.cards,
      bugs: db.bugs,
      sessoes: db.sessoes,
      insights: insightsDemo(db.projetos, db.cards, new URLSearchParams()),
      consulta: url.searchParams,
      ancora: new Date(db.ancora),
    }))
  }
  if (url.pathname === '/api/estatisticas-gerais/exportar' && metodo === 'GET') {
    const secao = url.searchParams.get('secao')
    const formato = url.searchParams.get('formato')
    const secoes = ['totais', 'projetos', 'workspaces', 'benchmarks', 'entrega', 'saude']
    const csvInvalido = formato === 'csv' && (!secao || !secoes.includes(secao))
    const zipInvalido = formato === 'zip' && secao !== null
    if (csvInvalido || zipInvalido || !['csv', 'zip'].includes(formato ?? '')) {
      return resposta({ detail: 'secao ou formato de exportação inválido' }, 422)
    }
    const secaoInterna = (secao ?? 'totais') as SecaoExportacaoEstatisticas
    const dados = estatisticasGeraisDemo({
      workspaces: db.workspaces,
      projetos: db.projetos,
      cards: db.cards,
      bugs: db.bugs,
      sessoes: db.sessoes,
      insights: insightsDemo(db.projetos, db.cards, new URLSearchParams()),
      consulta: url.searchParams,
      ancora: new Date(db.ancora),
    })
    return exportarEstatisticasGeraisDemo(dados, secaoInterna, formato as 'csv' | 'zip')
  }
  if (partes[1] === 'sessoes' && partes[2] && metodo === 'GET') {
    const sessao = db.sessoes.find((item) => item.sessao_hash === partes[2])
    return sessao ? resposta(clonar(sessao)) : naoExiste()
  }
  if (url.pathname === '/api/insights/ignorados' && metodo === 'GET') return resposta([])
  if (partes[1] === 'insights' || partes[1] === 'sessoes') return resposta({ detail: 'indisponível na demonstração' }, 409)
  if (partes[1] === 'projetos' && partes[3] === 'estatisticas' && metodo === 'GET') {
    const projeto = db.projetos.find((item) => item.slug === partes[2])
    if (!projeto) return naoExiste()
    const cardsDoProjeto = db.cards.filter((card) => card.projeto_id === projeto.id)
    return resposta(estatisticasDemo(projeto, cardsDoProjeto, url.searchParams))
  }
  if (partes[1] === 'workspaces' && partes[3] === 'uso-semana' && metodo === 'GET') {
    return resposta(usoSemanaDemo(db.projetos.filter((projeto) => projeto.workspace_id === Number(partes[2]))))
  }
  if (['estatisticas', 'uso', 'uso-semana'].includes(partes[3])) {
    return resposta({ detail: 'indisponível na demonstração' }, 409)
  }
  // Backup local: a demonstração mostra a seção, mas não grava pacotes.
  if (url.pathname === '/api/backup' && metodo === 'GET') {
    const base = new Date(db.ancora).getTime()
    return resposta({
      modo: 'excluir', horario: '03:00', fuso: 'UTC', tem_senha: false, automatico: true,
      destino: '/backups', mesmo_lugar_dos_dados: false,
      ultimo: { em: dataRelativa(0.4, base), ok: true, motivo: 'diario', nome: 'skyle-demo-diario.zip', tamanho: 524_288, erro: null },
      ultimo_ok: { em: dataRelativa(0.4, base), ok: true, motivo: 'diario', nome: 'skyle-demo-diario.zip', tamanho: 524_288, erro: null },
      alerta: null,
      pacotes: [],
      backups_antigos: [], backups_antigos_erro: null,
    })
  }
  if (partes[1] === 'backup') return resposta({ detail: 'indisponível na demonstração' }, 409)
  if (url.pathname === '/api/atualizacao' && metodo === 'GET') {
    return resposta({
      estado: 'atualizado', ativa: true, prerelease: false, repositorio: '', repositorio_oficial: '',
      versao_atual: '0.0.0-demo', versao_nova: null, nome: null, resumo: null, url_release: null,
      publicada_em: null, verificado_em: null, proxima_em: null, motivo: null, modo: 'servidor',
      pode_atualizar: false, comandos_docker: [],
      progresso: { fase: 'parado', versao: null, erro: null, instrucoes: null, arquivo: null },
    })
  }
  if (partes[1] === 'atualizacao') return resposta({ detail: 'indisponível na demonstração' }, 409)
  if (url.pathname === '/api/avisos' && (metodo === 'GET' || metodo === 'PUT')) {
    // A demonstração roda no navegador: avisos do sistema são só do aplicativo desktop.
    if (metodo === 'PUT') avisosDemo = clonar(corpo) as unknown as ConfigAvisos
    return resposta({
      config: avisosDemo,
      disponivel: false,
      sistema: null,
      em_testes: db.cards.filter((card) => card.coluna === 'testing').length,
    })
  }
  if (partes[1] === 'avisos') return resposta({ detail: 'indisponível na demonstração' }, 409)
  if (url.pathname === '/api/sobre' && metodo === 'GET') {
    return resposta({ versao: '0.0.0-demo', raiz_container: '/projetos-demo', raiz_host: null, banco: 'só na memória do navegador', readme: '/README.md' })
  }
  if (partes[1] === 'workspaces' && partes[3] === 'eventos') {
    const id = Number(partes[2])
    const eventos = db.eventos.filter((evento) => db.projetos.find((projeto) => projeto.id === evento.projeto_id)?.workspace_id === id)
    if (url.searchParams.has('desde')) return resposta(clonar(eventos.filter((evento) => evento.id > Number(url.searchParams.get('desde'))).reverse()))
    return resposta(clonar(eventos.slice(0, Number(url.searchParams.get('limite') ?? 50))))
  }
  if (partes[1] === 'workspaces' && partes[3] === 'presencas' && metodo === 'GET') {
    return resposta(clonar(db.presencas.filter((item) => item.projeto_slug)))
  }
  if (url.pathname === '/api/agentes/status' && metodo === 'GET') {
    const minutos = (n: number) => new Date(Date.now() - n * 60_000).toISOString()
    return resposta({
      agora: new Date().toISOString(),
      agentes: [
        { agente: 'claude', mcp_em: minutos(3), hooks_em: minutos(1) },
        { agente: 'codex', mcp_em: minutos(26 * 60), hooks_em: null },
        { agente: 'antigravity', mcp_em: null, hooks_em: null },
      ],
    })
  }
  if (partes[1] === 'workspaces' && partes[3] === 'versoes-recentes' && metodo === 'GET') return resposta([])
  if (partes[1] === 'cards' && partes[3] === 'reabrir' && metodo === 'POST') {
    const card = db.cards.find((item) => item.id === Number(partes[2]))
    if (!card) return naoExiste()
    const motivo = textoDaReabertura(String(corpo.motivo ?? ''), Array.isArray(corpo.motivos) ? corpo.motivos.map(String) : [])
    if (!motivo) return resposta({ detail: 'informe o que não funcionou' }, 422)
    if (card.coluna !== 'testing') return resposta({ detail: `o card #${card.numero} não está em testes` }, 409)
    revisadosDemo.set(card.id, { ...card })
    Object.assign(card, { coluna: 'todo', agente_atual: null, motivo_reabertura: motivo, reaberto_vezes: card.reaberto_vezes + 1 })
    const projeto = projetoPorId(card.projeto_id)
    if (projeto) {
      registrar(projeto, 'voce', 'card_reaberto', `#${card.numero} reaberto: ${motivo.replaceAll('\n', '. ')}`, card.id)
      recalcular(projeto)
    }
    return resposta(clonar(card))
  }
  if (partes[1] === 'marcos' && partes[3] === 'dispensar-sugestao' && metodo === 'POST') return new Response(null, { status: 204 })
  if (partes[1] === 'workspaces' && partes[3] === 'aguardando') {
    const id = Number(partes[2])
    const aguardando: Aguardando[] = db.cards.filter((card) => card.coluna === 'testing')
      .map((card) => ({ card, projeto: projetoPorId(card.projeto_id) }))
      .filter((item): item is { card: Card; projeto: ProjetoComIlha } => Boolean(item.projeto && item.projeto.workspace_id === id))
      .map(({ card, projeto }) => ({
        card, projeto_slug: projeto.slug, projeto_nome: projeto.nome, projeto_tipo: projeto.tipo,
        marco_nome: db.marcos.find((marco) => marco.id === card.marco_id)?.nome ?? null, commit: null, commits: [], anexos: [],
      }))
    return resposta(clonar(aguardando))
  }
  if (partes[1] === 'projetos' && url.pathname === '/api/projetos' && metodo === 'GET') {
    const id = Number(url.searchParams.get('workspace_id'))
    return resposta(clonar(db.projetos.filter((projeto) => projeto.workspace_id === id)))
  }
  if (url.pathname === '/api/projetos' && metodo === 'POST') {
    const projeto = criarProjeto(corpo)
    return resposta(clonar(projeto), 201)
  }
  if (url.pathname === '/api/pastas' && metodo === 'GET') return resposta(listaDePastas(url.searchParams.get('caminho') ?? ''))
  if (url.pathname === '/api/pastas/detectar' && metodo === 'POST') return resposta(detectar(String(corpo.caminho ?? '')))
  if (url.pathname === '/api/pastas/gravar' && metodo === 'POST') {
    const pedido = corpo as { caminho?: string; nova_pasta?: string | null; arquivos?: string[]; slug?: string }
    const caminhoGravado = [pedido.caminho, pedido.nova_pasta].filter(Boolean).join('/')
    return resposta({
      caminho: caminhoGravado,
      pasta_container: `/projetos-demo/${caminhoGravado}`,
      pasta_host: null,
      git_iniciado: false,
      arquivos: (pedido.arquivos ?? []).map((arquivo) => ({ arquivo, acao: 'criar', motivo: 'prévia fictícia; nenhum arquivo foi gravado', conteudo: `Conteúdo de demonstração para ${arquivo}` })),
    })
  }
  if (partes[1] === 'projetos' && partes[2]) {
    const projeto = projetoPorSlug(partes[2])
    if (!projeto) return naoExiste()
    const recurso = partes[3]
    if (!recurso && metodo === 'DELETE') {
      db.projetos = db.projetos.filter((item) => item.id !== projeto.id)
      db.cards = db.cards.filter((card) => card.projeto_id !== projeto.id)
      db.bugs = db.bugs.filter((bug) => bug.card.projeto_id !== projeto.id)
      db.marcos = db.marcos.filter((marco) => marco.projeto_id !== projeto.id)
      return new Response(null, { status: 204 })
    }
    if (!recurso && metodo === 'PATCH') {
      Object.assign(projeto, corpo)
      registrar(projeto, 'voce', 'projeto_editado', `${projeto.nome} atualizado`)
      return resposta(clonar(projeto))
    }
    if (recurso === 'resumo' && metodo === 'GET') return resposta(clonar(recalcular(projeto)))
    if (recurso === 'concluir-em-testes' && metodo === 'POST') {
      const ids = new Set(Array.isArray(corpo.cards) ? corpo.cards.map(Number) : [])
      const alvos = db.cards.filter((card) => card.projeto_id === projeto.id && card.coluna === 'testing' && ids.has(card.id))
      alvos.forEach((card) => {
        revisadosDemo.set(card.id, { ...card })
        Object.assign(card, { coluna: 'done', concluido_em: new Date().toISOString(), agente_atual: null })
        registrar(projeto, 'voce', 'card_movido', `#${card.numero} movido para Concluído`, card.id)
      })
      recalcular(projeto)
      return resposta({ concluidos: alvos.map((card) => card.numero) })
    }
    if (recurso === 'desfazer-revisao' && metodo === 'POST') {
      const ids = new Set(Array.isArray(corpo.cards) ? corpo.cards.map(Number) : [])
      const devolvidos = db.cards.filter((card) => card.projeto_id === projeto.id && ids.has(card.id) && revisadosDemo.has(card.id) && card.coluna !== 'testing')
      devolvidos.forEach((card) => {
        Object.assign(card, revisadosDemo.get(card.id))
        revisadosDemo.delete(card.id)
        // Os eventos ficam do mais novo para o mais antigo: sai o da ação desfeita.
        const ultimo = db.eventos.find((evento) => evento.card_id === card.id)
        if (ultimo && ultimo.ator === 'voce' && ['card_movido', 'card_reaberto'].includes(ultimo.tipo)) db.eventos = db.eventos.filter((evento) => evento !== ultimo)
      })
      recalcular(projeto)
      return resposta({ devolvidos: devolvidos.map((card) => card.numero) })
    }
    if (recurso === 'cards' && metodo === 'GET') return resposta(clonar(db.cards.filter((card) => card.projeto_id === projeto.id)))
    if (recurso === 'cards' && metodo === 'POST') {
      if (projeto.modo === 'ideia') return resposta({ detail: 'projeto em modo ideia não tem kanban' }, 409)
      return resposta(clonar(novoCard(projeto, corpo as Partial<Card> & { titulo: string })), 201)
    }
    if (recurso === 'bugs' && metodo === 'GET') return resposta(clonar(db.bugs.filter((bug) => bug.card.projeto_id === projeto.id)))
    if (recurso === 'bugs' && metodo === 'POST') {
      if (projeto.modo === 'ideia') return resposta({ detail: 'projeto em modo ideia não tem kanban' }, 409)
      const card = novoCard(projeto, { titulo: String(corpo.titulo ?? 'Novo bug'), tipo: 'bug' })
      const bug: Bug = {
        card, severidade: (corpo.severidade as Bug['severidade']) ?? 'media',
        passos: String(corpo.passos ?? ''), esperado: String(corpo.esperado ?? ''),
        obtido: String(corpo.obtido ?? ''), causa: null, anexos: [],
      }
      db.bugs.push(bug)
      recalcular(projeto)
      return resposta(clonar(bug), 201)
    }
    if (recurso === 'marcos' && metodo === 'GET') {
      return resposta(clonar(db.marcos.filter((marco) => marco.projeto_id === projeto.id).sort((a, b) => a.ordem - b.ordem || a.id - b.id)))
    }
    if (recurso === 'marcos' && metodo === 'POST') {
      const existentes = db.marcos
        .filter((marco) => marco.projeto_id === projeto.id)
        .sort((a, b) => a.ordem - b.ordem || a.id - b.id)
      const atual = existentes.find((marco) => !marco.concluido_em && marco.atual)
        ?? existentes.find((marco) => !marco.concluido_em)
        ?? null
      existentes.forEach((marco) => { marco.atual = marco === atual })
      const marco: Marco = {
        id: db.proximoId++, projeto_id: projeto.id, nome: String(corpo.nome ?? 'Novo marco'),
        versao_alvo: (corpo.versao_alvo as string | null) ?? null,
        ordem: 0,
        concluido_em: null, atual: atual === null, cards_total: 0, cards_concluidos: 0, progresso: 0,
      }
      // Marco novo entra no topo; os demais do projeto descem uma posição.
      db.marcos.filter((item) => item.projeto_id === projeto.id).forEach((item) => { item.ordem += 1 })
      db.marcos.push(marco)
      recalcular(projeto)
      return resposta(clonar(marco), 201)
    }
    if (recurso === 'eventos' && metodo === 'GET') {
      const cardId = Number(url.searchParams.get('card_id'))
      return resposta(clonar(db.eventos.filter((evento) => evento.projeto_id === projeto.id && (!cardId || evento.card_id === cardId))))
    }
    if (recurso === 'commits' && metodo === 'GET') {
      const horas = (n: number) => new Date(new Date(db.ancora).getTime() - n * 3_600_000).toISOString()
      const fonte = projeto.modo === 'pasta' ? 'local' : projeto.modo === 'repo' ? 'github' : null
      if (!fonte) return resposta({ disponivel: false, motivo: 'projeto sem pasta local', fonte: null, branch: null, ultima_tag: null, versao_manifesto: null, manifesto: null, divergencia: null, commits: [], pagina: 1, tem_mais: false })
      const cards = db.cards.filter((card) => card.projeto_id === projeto.id).slice(0, 2).map((card) => card.numero)
      return resposta({
        disponivel: true, motivo: null, fonte, branch: 'main', ultima_tag: projeto.versao ? `v${projeto.versao.replace(/^v/, '')}` : null,
        versao_manifesto: fonte === 'local' ? projeto.versao : null, manifesto: fonte === 'local' ? 'package.json' : null, divergencia: fonte === 'local' ? { referencia: 'origin/main', a_frente: 1, atras: 0 } : null,
        commits: [
          { hash: 'd3m0000000000000000000000000000000000001', hash_curto: 'd3m0001', titulo: `feat: tela de exemplo (${cards.map((n) => `#${n}`).join(' ')})`, autor: 'Demonstração', em: horas(2), tags: [], cards, merge: false, url: null },
          { hash: 'd3m0000000000000000000000000000000000002', hash_curto: 'd3m0002', titulo: 'chore(release): versão de exemplo', autor: 'Demonstração', em: horas(30), tags: projeto.versao ? [`v${projeto.versao.replace(/^v/, '')}`] : [], cards: [], merge: false, url: null },
        ],
        pagina: 1, tem_mais: false,
      })
    }
    if (recurso === 'varredura' && metodo === 'POST') {
      const cardsDoProjeto = db.cards.filter((card) => card.projeto_id === projeto.id)
      return resposta({ ligacoes: 0, selo: verificacaoDemo(projeto, cardsDoProjeto).selo })
    }
    if (recurso === 'verificacao' && metodo === 'GET') {
      return resposta(verificacaoDemo(projeto, db.cards.filter((card) => card.projeto_id === projeto.id)))
    }
    if (recurso === 'changelog' && metodo === 'GET') {
      const changelog: Changelog = {
        disponivel: projeto.modo === 'pasta', motivo: projeto.modo === 'pasta' ? null : 'Projeto de demonstração sem arquivo local.',
        arquivo: projeto.modo === 'pasta' ? 'CHANGELOG.md' : null,
        versoes: [{ nome: 'Unreleased', versao: null, data: null, tag: false, grupos: [{ nome: 'Added', itens: [{ texto: 'Fluxo de demonstração com dados fictícios.', cards: [4] }] }] }],
      }
      return resposta(clonar(changelog))
    }
  }
  if (partes[1] === 'cards' && partes[3] === 'commits' && metodo === 'GET') return resposta([])
  if (partes[1] === 'cards' && partes[3] === 'anexos' && metodo === 'POST') {
    const id = db.proximoId++
    const arquivo = opcoes.formulario?.get('arquivo')
    const blob = arquivo instanceof Blob ? arquivo : new Blob(['imagem fictícia'], { type: 'image/png' })
    db.anexos.set(id, blob)
    const anexo: Anexo = { id, card_id: Number(partes[2]), mime: blob.type || 'image/png', criado_em: new Date().toISOString() }
    const bug = db.bugs.find((item) => item.card.id === anexo.card_id)
    bug?.anexos.push(anexo)
    return resposta(anexo, 201)
  }
  if (partes[1] === 'cards' && partes[3] === undefined && metodo === 'DELETE') {
    const card = db.cards.find((item) => item.id === Number(partes[2]))
    if (!card) return naoExiste()
    const projeto = projetoPorId(card.projeto_id)
    const bug = db.bugs.find((item) => item.card.id === card.id)
    if (bug) {
      bug.anexos.forEach((anexo) => db.anexos.delete(anexo.id))
      db.bugs = db.bugs.filter((item) => item.card.id !== card.id)
    }
    db.cards = db.cards.filter((item) => item.id !== card.id)
    db.eventos.forEach((evento) => {
      if (evento.card_id === card.id) evento.card_id = null
    })
    if (projeto) {
      registrar(projeto, 'voce', 'card_excluido', `#${card.numero} excluído: ${card.titulo}`)
      recalcular(projeto)
    }
    return new Response(null, { status: 204 })
  }
  if (partes[1] === 'cards' && partes[3] === undefined && metodo === 'PATCH') {
    const card = db.cards.find((item) => item.id === Number(partes[2]))
    if (!card) return naoExiste()
    const antes = card.coluna
    Object.assign(card, corpo)
    if (corpo.coluna === 'doing') { card.iniciado_em = new Date().toISOString(); card.agente_atual = 'voce' }
    if (corpo.coluna === 'testing') { card.em_testes_em = new Date().toISOString(); card.agente_atual = null }
    if (corpo.coluna === 'done') { card.concluido_em = new Date().toISOString(); card.agente_atual = null }
    const projeto = projetoPorId(card.projeto_id)
    if (projeto) {
      const texto = antes !== card.coluna ? `#${card.numero} movido para ${nomeColuna(card.coluna)}` : `#${card.numero} atualizado: ${card.titulo}`
      registrar(projeto, 'voce', antes !== card.coluna ? 'card_movido' : 'card_editado', texto, card.id)
      recalcular(projeto)
    }
    return resposta(clonar(card))
  }
  if (partes[1] === 'bugs' && metodo === 'PATCH') {
    const bug = db.bugs.find((item) => item.card.id === Number(partes[2]))
    if (!bug) return naoExiste()
    const { titulo, ...campos } = corpo
    Object.assign(bug, campos)
    if (typeof titulo === 'string') bug.card.titulo = titulo
    const projeto = projetoPorId(bug.card.projeto_id)
    if (projeto) { registrar(projeto, 'voce', 'bug_editado', `#${bug.card.numero} atualizado: ${bug.card.titulo}`, bug.card.id); recalcular(projeto) }
    return resposta(clonar(bug))
  }
  if (partes[1] === 'marcos' && metodo === 'PATCH') {
    const marco = db.marcos.find((item) => item.id === Number(partes[2]))
    if (!marco) return naoExiste()
    const { concluido, atual, ...campos } = corpo
    if (Object.hasOwn(corpo, 'atual') && atual === null) {
      return resposta({ detail: 'não pode ser nulo: atual' }, 422)
    }
    const concluindo = concluido === true
    if (atual === true && concluindo) {
      return resposta({ detail: 'um marco concluído não pode ser definido como atual' }, 409)
    }
    if (atual === false && marco.atual && !concluindo) {
      return resposta({ detail: 'selecione outro marco aberto para substituir o atual' }, 409)
    }
    if (atual === true && marco.concluido_em && concluido !== false) {
      return resposta({ detail: 'um marco concluído não pode ser definido como atual' }, 409)
    }
    Object.assign(marco, campos)
    if (typeof concluido === 'boolean') marco.concluido_em = concluido ? new Date().toISOString() : null
    if (marco.concluido_em) marco.atual = false
    const projeto = projetoPorId(marco.projeto_id)
    if (atual === true) {
      db.marcos
        .filter((item) => item.projeto_id === marco.projeto_id)
        .forEach((item) => { item.atual = item === marco })
    }
    if (projeto) recalcular(projeto)
    return resposta(clonar(marco))
  }
  if (partes[1] === 'anexos' && metodo === 'GET') {
    const arquivo = db.anexos.get(Number(partes[2]))
    return arquivo ? new Response(arquivo) : naoExiste()
  }
  return naoExiste()
}

function projetoPorId(id: number): ProjetoComIlha | undefined {
  return dados().projetos.find((projeto) => projeto.id === id)
}

function criarProjeto(campos: Record<string, unknown>): ProjetoComIlha {
  const db = dados()
  const id = db.proximoId++
  const projeto: ProjetoComIlha = {
    id,
    workspace_id: Number(campos.workspace_id ?? db.workspaces[0]?.id ?? 0),
    slug: String(campos.slug ?? `projeto-${id}`),
    nome: String(campos.nome ?? 'Projeto de demonstração'),
    descricao: String(campos.descricao ?? ''),
    tipo: (campos.tipo as ProjetoComIlha['tipo']) ?? 'web',
    modo: (campos.modo as ProjetoComIlha['modo']) ?? 'ideia',
    pasta_container: null, pasta_host: null, repo_url: null, wiki_url: null,
    versao: (campos.versao as string | null) ?? null,
    onde_parei_resumo: null, onde_parei_proximo: null, onde_parei_autor: null, onde_parei_em: null,
    ultima_atividade_em: new Date().toISOString(), limite_em_andamento: 3, visiveis_concluido: 5, criado_em: new Date().toISOString(),
    ilha: { atividade: 'ativo', estagio: 1, progresso: null, farol_bug: false, aguardando_voce: false, marco_atual_id: null },
  }
  db.projetos.push(projeto)
  registrar(projeto, 'voce', 'projeto_criado', `${projeto.nome} adicionado ao workspace`)
  return projeto
}

/** Mudança de selo que some com `selos=false`: toda, menos a que vai para vermelho. */
function seloOculto(evento: EventoDoWorkspace): boolean {
  return evento.tipo === 'selo_alterado' && !evento.texto.includes('para vermelho')
}

function nomeColuna(coluna: Card['coluna']): string {
  return { todo: 'A fazer', doing: 'Em andamento', testing: 'Em testes', done: 'Concluído' }[coluna]
}
