// SPDX-License-Identifier: AGPL-3.0-or-later
// API falsa para os testes: responde como o backend, exigindo o token, e
// guarda as chamadas de escrita para os testes conferirem.

import { vi } from 'vitest'
import type {
  EstadoAvisos,
  Aguardando,
  ConfigBackup,
  EstadoBackup,
  Anexo,
  Bug,
  Componente,
  Card,
  Changelog,
  CommitDaLista,
  CommitDoCard,
  CommitsProjeto,
  Deteccao,
  EstadoIlha,
  Evento,
  EventoAtividade,
  EventoDoWorkspace,
  ItemBusca,
  FontesUso,
  Integracoes,
  ListagemPastas,
  Marco,
  PrecoModelo,
  ProjetoComIlha,
  PresencaAgente,
  ResultadoGravacao,
  ResultadoVerificacao,
  Resumo,
  StatusAgentes,
  Verificacao,
  Workspace,
  EstatisticasProjeto,
  PeriodoUso,
  TokensUso,
  UsoDaSemana,
  VersaoRecente,
  UsoDoCard,
  VisaoGeralUso,
  Insight,
  InsightIgnorado,
  LimiarInsight,
  SessaoDetalhe,
} from '../api/tipos.ts'

export const TOKEN = 'token-de-teste'
export const TOKEN_NOVO = 'token-novo-de-teste'

const ILHA_PADRAO: EstadoIlha = {
  atividade: 'ativo',
  estagio: 2,
  progresso: 0.5,
  farol_bug: false,
  aguardando_voce: false,
  marco_atual_id: 1,
}

export function umWorkspace(campos: Partial<Workspace> = {}): Workspace {
  return { id: 1, nome: 'Pessoal', cor: '#7C6CF2', ordem: 0, ...campos }
}

export function umProjeto(campos: Partial<ProjetoComIlha> = {}): ProjetoComIlha {
  return {
    id: 1,
    workspace_id: 1,
    slug: 'skyle',
    nome: 'Skyle',
    descricao: 'Este painel',
    tipo: 'web',
    modo: 'pasta',
    pasta_container: null,
    pasta_host: null,
    repo_url: null,
    wiki_url: null,
    versao: '0.1.0',
    onde_parei_resumo: null,
    onde_parei_proximo: null,
    onde_parei_autor: null,
    onde_parei_em: null,
    ultima_atividade_em: new Date().toISOString(),
    limite_em_andamento: 3,
    visiveis_concluido: 5,
    criado_em: new Date().toISOString(),
    ilha: ILHA_PADRAO,
    ...campos,
  }
}

export function umMarco(campos: Partial<Marco> = {}): Marco {
  return {
    id: 1,
    projeto_id: 1,
    nome: 'v1',
    versao_alvo: '1.0.0',
    ordem: 0,
    concluido_em: null,
    atual: true,
    cards_total: 4,
    cards_concluidos: 2,
    progresso: 0.5,
    ...campos,
  }
}

export function umResumo(projeto: ProjetoComIlha, campos: Partial<Resumo> = {}): Resumo {
  const { ilha, ...dados } = projeto
  return {
    projeto: dados,
    ilha,
    marco_atual: umMarco({ projeto_id: projeto.id }),
    colunas: { todo: 2, doing: 1, testing: 1, done: 2 },
    bugs_abertos: 0,
    ...campos,
  }
}

export function umCard(campos: Partial<Card> = {}): Card {
  const id = campos.id ?? 1
  return {
    id,
    projeto_id: 1,
    numero: id,
    marco_id: null,
    tipo: 'tarefa',
    titulo: `Card ${id}`,
    descricao: '',
    coluna: 'todo',
    posicao: 0,
    autor: 'voce',
    agente_atual: null,
    participantes: [],
    nota_agente: null,
    changelog_linha: null,
    changelog_confirmado: false,
    passos: [],
    criado_em: new Date().toISOString(),
    iniciado_em: null,
    em_testes_em: null,
    concluido_em: null,
    reaberto_vezes: 0,
    ...campos,
  }
}

export function umBug(campos: Omit<Partial<Bug>, 'card'> & { card?: Partial<Card> } = {}): Bug {
  const { card, ...resto } = campos
  return {
    card: umCard({ tipo: 'bug', ...card }),
    severidade: 'media',
    passos: '',
    esperado: '',
    obtido: '',
    causa: null,
    anexos: [],
    ...resto,
  }
}

export function umEvento(campos: Partial<EventoDoWorkspace> = {}): EventoDoWorkspace {
  return {
    id: 1,
    projeto_id: 1,
    card_id: null,
    ator: 'voce',
    tipo: 'card_criado',
    texto: '#1 criado: Card 1',
    em: new Date().toISOString(),
    projeto_slug: 'skyle',
    projeto_nome: 'Skyle',
    ...campos,
  }
}

/** `pessoal/app` → `C:\Projetos\pessoal\app` (raiz do host nos testes). */
export function caminhoNoHost(relativo: string): string {
  return ['C:', 'Projetos', ...relativo.split('/').filter(Boolean)].join('\\')
}

export function umaListagem(caminho: string, campos: Partial<ListagemPastas> = {}): ListagemPastas {
  const partes = caminho.split('/').filter(Boolean)
  return {
    caminho,
    caminho_host: caminhoNoHost(caminho),
    trilha: [
      { nome: 'C:/Projetos', caminho: '' },
      ...partes.map((nome, i) => ({ nome, caminho: partes.slice(0, i + 1).join('/') })),
    ],
    pastas: [],
    somente_leitura: false,
    ...campos,
  }
}

export function umaDeteccao(caminho: string, campos: Partial<Deteccao> = {}): Deteccao {
  const pasta = caminho.split('/').pop() ?? caminho
  return {
    pasta,
    nome_sugerido: pasta,
    slug_sugerido: pasta,
    git: true,
    remoto: null,
    stack: null,
    tipo: 'web',
    versao: null,
    manifesto: null,
    tag: null,
    changelog: false,
    changelog_keep: false,
    changelog_versao: null,
    agents: false,
    agents_slug: null,
    claude: false,
    claude_importa: false,
    ai_memory: false,
    ai_memory_workspace: null,
    ai_memory_projeto: null,
    skyle_slug: null,
    arquivos: [
      { arquivo: '.skyle.toml', acao: 'criar', motivo: 'liga a pasta a este projeto no Skyle' },
      { arquivo: 'AGENTS.md', acao: 'criar', motivo: 'com a rotina de fim de tarefa (Claude e Codex)' },
      { arquivo: 'CLAUDE.md', acao: 'criar', motivo: 'uma linha importando o AGENTS.md' },
      { arquivo: 'CHANGELOG.md', acao: 'nada', motivo: 'já existe; o Skyle não altera' },
    ],
    caminho,
    pasta_container: `/projetos/${caminho}`,
    pasta_host: caminhoNoHost(caminho),
    projeto: null,
    somente_leitura: false,
    ...campos,
  }
}

export function tokensUso(campos: Partial<TokensUso> = {}): TokensUso {
  return {
    mensagens: 0,
    entrada: 0,
    saida: 0,
    raciocinio: 0,
    cache_lido: 0,
    cache_criado: 0,
    custo: null,
    tokens_sem_preco: 0,
    modelos_sem_preco: [],
    ...campos,
  }
}

export function umInsight(campos: Partial<Insight> = {}): Insight {
  return {
    id: 1,
    tipo: 'contexto_alto',
    severidade: 'atencao',
    titulo: 'Contexto alto no Claude Code',
    valor: '250 mil por chamada',
    explicacao: 'As chamadas levaram em média 250 mil de contexto.',
    acao: 'Abra uma conversa nova por assunto e arquive a anterior ao terminar.',
    link: { tipo: 'estatisticas', projeto: 'skyle', dias: 7 },
    projeto_id: 1,
    projeto_slug: 'skyle',
    projeto_nome: 'Skyle',
    card_id: null,
    card_numero: null,
    sessao_hash: null,
    agente: 'claude',
    detectado_em: '2026-10-14T10:00:00Z',
    entendido: false,
    ...campos,
  }
}

export const HASH_SESSAO = 'a'.repeat(64)

export function umaSessao(campos: Partial<SessaoDetalhe> = {}): SessaoDetalhe {
  return {
    sessao_hash: HASH_SESSAO,
    agente: 'codex',
    modelo: 'gpt-6-sol',
    projeto_slug: 'skyle',
    projeto_nome: 'Skyle',
    inicio_em: '2026-10-14T08:00:00Z',
    fim_em: '2026-10-14T13:00:00Z',
    duracao_min: 300,
    minutos_ativos: 135,
    chamadas: 3,
    contexto_medio: 80_000,
    contexto_maximo: 120_000,
    saida_total: 900,
    compactacoes: 1,
    maior_trecho_sem_compactacao: 2,
    maior_sequencia_saida_baixa: 0,
    cards: [{ id: 7, numero: 7, titulo: 'Card caro', chamadas: 3 }],
    linha: [
      { em: '2026-10-14T08:00:00Z', contexto: 100_000, entrada: 1_000, cache_lido: 99_000, cache_criado: 0, saida: 300, modelo: 'gpt-6-sol', card_id: 7, compactacao: false },
      { em: '2026-10-14T10:00:00Z', contexto: 120_000, entrada: 1_000, cache_lido: 119_000, cache_criado: 0, saida: 300, modelo: 'gpt-6-sol', card_id: 7, compactacao: false },
      { em: '2026-10-14T13:00:00Z', contexto: 20_000, entrada: 20_000, cache_lido: 0, cache_criado: 0, saida: 300, modelo: 'gpt-6-sol', card_id: 7, compactacao: true },
    ],
    ferramentas: [{ em: '2026-10-14T09:00:00Z', ferramenta: 'apply_patch', arquivo: 'app.py' }],
    ...campos,
  }
}

export const LIMIARES_PADRAO: LimiarInsight[] = [
  { chave: 'contexto_medio', valor: 200_000, padrao: 200_000, unidade: 'tokens', descricao: 'Contexto médio por chamada' },
  { chave: 'sessao_horas', valor: 4, padrao: 4, unidade: 'h', descricao: 'Sessão aberta por mais que isto' },
]

export function umPeriodo(dias: number, fim = new Date('2026-10-13T12:00:00Z')): PeriodoUso {
  return { desde: new Date(fim.getTime() - dias * 86_400_000).toISOString(), ate: fim.toISOString(), dias }
}

export function umasEstatisticas(campos: Partial<EstatisticasProjeto> = {}): EstatisticasProjeto {
  const periodo = campos.periodo ?? umPeriodo(7)
  const inicio = new Date(periodo.desde).getTime()
  return {
    periodo,
    anterior: null,
    resumo: tokensUso(),
    resumo_anterior: null,
    taxa_cache: null,
    taxa_cache_anterior: null,
    granularidade: 'dia',
    serie: Array.from({ length: 7 }, (_, dia) => ({
      ...tokensUso(),
      inicio: new Date(inicio + dia * 86_400_000).toISOString(),
      fim: new Date(inicio + (dia + 1) * 86_400_000).toISOString(),
    })),
    cards_caros: [],
    modelos: [],
    sem_card: tokensUso(),
    ai_memory: { chamadas: 0, chamadas_anterior: null, modelos: [], tokens_disponiveis: false },
    benchmark: {
      minimo: 5,
      lados: (['claude', 'codex'] as const).map((agente) => ({
        agente,
        n: 0,
        mediana_entrada: null,
        mediana_saida: null,
        mediana_cache_lido: null,
        mediana_cache_criado: null,
        mediana_custo: null,
        n_custo: 0,
        mediana_horas: null,
        n_bugs: 0,
        bug_mediana_entrada: null,
        bug_mediana_saida: null,
        bug_mediana_cache_lido: null,
        bug_mediana_cache_criado: null,
        taxa_reabertura: null,
      })),
    },
    ...campos,
  }
}

interface Dados {
  /** Modo devolvido pelo /health; 'desktop' liga as rotas da versão desktop. */
  modo?: 'servidor' | 'desktop'
  /** Situação de versão nova devolvida por /api/atualizacao (padrão: atualizado). */
  versao?: Record<string, unknown>
  workspaces?: Workspace[]
  projetos?: ProjetoComIlha[]
  resumos?: Resumo[]
  cards?: Card[]
  bugs?: Bug[]
  marcos?: Marco[]
  eventos?: EventoDoWorkspace[]
  presencas?: PresencaAgente[]
  aguardando?: Aguardando[]
  /** Último sinal de MCP e de hooks; sem ele, os dois agentes nunca conectaram. */
  statusAgentes?: StatusAgentes
  /** Listagens da pasta raiz, por caminho relativo. */
  pastas?: Record<string, ListagemPastas>
  /** Detecções, por caminho relativo. */
  deteccoes?: Record<string, Deteccao>
  /** CHANGELOG de cada projeto, por slug. */
  changelogs?: Record<string, Changelog>
  /** Verificação do CHANGELOG de cada projeto, por slug (padrão: cinza, sem CHANGELOG). */
  verificacoes?: Record<string, ResultadoVerificacao>
  /** Páginas da aba Commits de cada projeto, por slug (índice 0 = página 1). */
  commits?: Record<string, CommitsProjeto[]>
  /** Commits ligados, por id do card. */
  commitsDosCards?: Record<number, CommitDoCard[]>
  /** Situação inicial dos tokens do GitHub e do GitLab. */
  integracoes?: Integracoes
  /** Resposta do "Testar conexão". */
  testeIntegracao?: { ok: boolean; mensagem: string }
  /** Seção "Fontes de uso" das Configurações. */
  fontesDeUso?: FontesUso
  /** Tabela de preços por modelo. */
  precos?: PrecoModelo[]
  /** Última consulta de preços (botão "Atualizar preços"). */
  consultaPrecos?: { consultado_em: string | null; fontes: string[] }
  /** Aba Estatísticas, por slug (padrão: período sem uso). */
  estatisticas?: Record<string, EstatisticasProjeto>
  /** Tokens de cada card, por id (padrão: sem uso). */
  usoDosCards?: Record<number, UsoDoCard>
  /** Visão geral do uso por projeto. */
  usoPorProjeto?: VisaoGeralUso
  /** Tokens da semana do workspace (home). */
  usoDaSemana?: UsoDaSemana
  /** Insights de uso ativos (fase 14). */
  insights?: Insight[]
  /** Páginas de sessão, por hash. */
  sessoes?: Record<string, SessaoDetalhe>
  /** Tipos de insight ignorados. */
  insightsIgnorados?: InsightIgnorado[]
  /** Faz a gravação de verdade (não simulada) falhar. */
  falharGravacao?: boolean
  /** Configurações › Backup (padrão: um backup ok de agora há pouco, sem aviso). */
  backup?: EstadoBackup
  /** Cartão "Esta semana" do Início (fase 23): totais do período e do anterior. */
  semana?: { cards: number; anterior: number; segundos?: number; custo?: number | null }
  /** Versões publicadas nos últimos 7 dias (fase 23). */
  versoesRecentes?: VersaoRecente[]
  /** Configurações › Notificações (fase 24): o desktop mostra avisos; o Docker não. */
  avisos?: Partial<EstadoAvisos>
}

/** Situação do backup sem aviso, com um pacote. */
export function umEstadoBackup(campos: Partial<EstadoBackup> = {}): EstadoBackup {
  const registro = {
    em: new Date(Date.now() - 3_600_000).toISOString(),
    ok: true,
    motivo: 'diario',
    nome: 'skyle-20261020T030000Z-diario.zip',
    tamanho: 2_097_152,
    erro: null,
  }
  return {
    modo: 'excluir',
    horario: '03:00',
    fuso: 'UTC',
    tem_senha: false,
    automatico: true,
    destino: '/backups',
    mesmo_lugar_dos_dados: false,
    ultimo: registro,
    ultimo_ok: registro,
    alerta: null,
    pacotes: [
      {
        nome: 'skyle-20261020T030000Z-diario.zip',
        criado_em: '2026-10-20T03:00:00+00:00',
        motivo: 'diario',
        tamanho: 2_097_152,
        segredos: 'excluir',
        valido: true,
      },
    ],
    backups_antigos: [],
    backups_antigos_erro: null,
    ...campos,
  }
}

export interface Chamada {
  metodo: string
  caminho: string
  corpo: unknown
}

/** Passos enviados como textos viram itens da checklist, como a API devolve. */
function comPassos(corpo: unknown): Partial<Card> {
  const { passos, ...resto } = corpo as Omit<Partial<Card>, 'passos'> & { passos?: string[] }
  return passos ? { ...resto, passos: passos.map((texto) => ({ texto, concluido: false })) } : resto
}

const naoExiste = () => Response.json({ detail: 'não existe' }, { status: 404 })

/** Troca o fetch global por um servidor em memória com os dados informados. */
export function instalarApiFalsa(dados: Dados = {}) {
  // Cards concluídos ou reabertos pela tela Revisar, para o Desfazer.
  let revisadosFalsos: Aguardando[] = []
  const banco = {
    workspaces: dados.workspaces ?? [umWorkspace()],
    projetos: dados.projetos ?? [],
    resumos: dados.resumos ?? [],
    cards: dados.cards ?? [],
    bugs: dados.bugs ?? [],
    marcos: dados.marcos ?? [],
    eventos: dados.eventos ?? [],
    presencas: dados.presencas ?? [],
    aguardando: dados.aguardando ?? [],
    anexos: [] as Anexo[],
    token: TOKEN,
    insights: dados.insights ?? [],
    insightsIgnorados: dados.insightsIgnorados ?? [],
    limiares: LIMIARES_PADRAO.map((limiar) => ({ ...limiar })),
    integracoes: dados.integracoes ?? {
      github: { configurado: false, final: null, url: null },
      gitlab: { configurado: false, final: null, url: 'https://gitlab.com' },
    },
    backup: dados.backup ?? umEstadoBackup(),
    avisos: {
      config: {
        ligado: true, testes: true, bug: true, versao: true, alertas: true, semana: false,
        silencio: false, silencio_de: '19:00', silencio_ate: '08:00', foco: true, workspaces: null,
      },
      disponivel: false,
      sistema: null,
      em_testes: 0,
      ...dados.avisos,
    } as EstadoAvisos,
  }
  const chamadas: Chamada[] = []

  const fetchFalso = vi.fn(async (entrada: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(String(entrada), 'http://localhost')
    const metodo = init?.method ?? 'GET'
    const caminho = url.pathname
    const cabecalhos = new Headers(init?.headers)
    if (caminho === '/health') {
      return Response.json({ status: 'ok', versao: '0.4.0', modo: dados.modo ?? 'servidor' })
    }
    if (cabecalhos.get('Authorization') !== `Bearer ${banco.token}`) {
      return Response.json({ detail: 'token ausente ou inválido' }, { status: 401 })
    }
    const corpo = typeof init?.body === 'string' ? JSON.parse(init.body) : init?.body ?? null
    if (metodo !== 'GET') chamadas.push({ metodo, caminho, corpo })
    const partes = caminho.split('/').filter(Boolean).map(decodeURIComponent)

    if (caminho === '/api/busca' && metodo === 'GET') {
      const consulta = (url.searchParams.get('q') ?? '').trim()
      const termo = consulta.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLocaleLowerCase('pt-BR')
      const itens: ItemBusca[] = []
      if (termo) {
        banco.projetos.forEach((projeto) => {
          const texto = `${projeto.nome} ${projeto.slug} ${projeto.descricao}`.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLocaleLowerCase('pt-BR')
          if (texto.includes(termo)) itens.push({ tipo: 'projeto', id: projeto.id, titulo: projeto.nome, descricao: projeto.descricao, projeto_slug: projeto.slug, projeto_nome: projeto.nome, numero: null, url: `/projetos/${projeto.slug}` })
        })
        banco.cards.forEach((card) => {
          const projeto = banco.projetos.find((item) => item.id === card.projeto_id)
          if (!projeto) return
          const texto = `#${card.numero} ${card.titulo} ${card.descricao} ${projeto.nome} ${projeto.slug}`.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLocaleLowerCase('pt-BR')
          if (!texto.includes(termo)) return
          const tipo = card.tipo === 'bug' ? 'bug' : 'card'
          const aba = tipo === 'bug' ? 'bugs' : 'kanban'
          itens.push({ tipo, id: card.id, titulo: card.titulo, descricao: card.descricao, projeto_slug: projeto.slug, projeto_nome: projeto.nome, numero: card.numero, url: `/projetos/${projeto.slug}/${aba}?card_id=${card.id}` })
        })
        banco.bugs.forEach((bug) => {
          if (banco.cards.some((card) => card.id === bug.card.id)) return
          const projeto = banco.projetos.find((item) => item.id === bug.card.projeto_id)
          if (!projeto) return
          const texto = `#${bug.card.numero} ${bug.card.titulo} ${bug.card.descricao} ${projeto.nome} ${projeto.slug}`.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLocaleLowerCase('pt-BR')
          if (texto.includes(termo)) itens.push({ tipo: 'bug', id: bug.card.id, titulo: bug.card.titulo, descricao: bug.card.descricao, projeto_slug: projeto.slug, projeto_nome: projeto.nome, numero: bug.card.numero, url: `/projetos/${projeto.slug}/bugs?card_id=${bug.card.id}` })
        })
      }
      return Response.json({ itens: itens.slice(0, Number(url.searchParams.get('limite') ?? 20)), consulta })
    }

    if (caminho === '/api/atividade' && metodo === 'GET') {
      const maximo = Math.max(0, ...banco.eventos.map((evento) => evento.id))
      if (url.searchParams.get('semente_cursor') === 'true') {
        return Response.json({ eventos: [], proximo_cursor: String(maximo) })
      }
      const serializar = (evento: EventoDoWorkspace): EventoAtividade => ({
        ...evento,
        url: evento.url ?? (evento.projeto_slug
          ? evento.card_id !== null
            ? `/projetos/${evento.projeto_slug}/${evento.tipo.startsWith('bug_') ? 'bugs' : 'kanban'}?card_id=${evento.card_id}`
            : `/projetos/${evento.projeto_slug}${evento.tipo === 'commit_ligado' ? '/commits' : ''}`
          : null),
      })
      if (url.searchParams.has('apos_id')) {
        const aposId = Number(url.searchParams.get('apos_id'))
        const limite = Number(url.searchParams.get('limite') ?? 30)
        if (limite < 1 || limite > 100) {
          return Response.json({ detail: 'limite deve ser entre 1 e 100' }, { status: 422 })
        }
        const eventos = banco.eventos.filter((evento) => evento.id > aposId).sort((a, b) => a.id - b.id)
          .slice(0, limite).map(serializar)
        return Response.json({ eventos, proximo_cursor: eventos.length ? String(eventos[eventos.length - 1].id) : String(aposId) })
      }
      const workspaceId = Number(url.searchParams.get('workspace_id'))
      let eventos = banco.eventos.filter((evento) => {
        if (url.searchParams.has('workspace_id') && evento.projeto_id !== null) {
          const projetoDoEvento = banco.projetos.find((item) => item.id === evento.projeto_id)
          if (projetoDoEvento?.workspace_id !== workspaceId) return false
        }
        const projetoSlug = url.searchParams.get('projeto')
        if (projetoSlug && evento.projeto_slug !== projetoSlug) return false
        const ator = url.searchParams.get('ator')
        if (ator && evento.ator !== ator) return false
        const tipo = url.searchParams.get('tipo')
        if (tipo && evento.tipo !== tipo) return false
        if (url.searchParams.get('selos') === 'false' && evento.tipo === 'selo_alterado' && !evento.texto.includes('para vermelho')) return false
        const instante = new Date(evento.em).getTime()
        const dias = Number(url.searchParams.get('dias'))
        if (dias && instante < Date.now() - dias * 86_400_000) return false
        const desde = url.searchParams.get('desde')
        const ate = url.searchParams.get('ate')
        if (desde && instante < new Date(desde).getTime()) return false
        if (ate && instante > new Date(ate).getTime()) return false
        return true
      })
      eventos.sort((a, b) => b.em.localeCompare(a.em) || b.id - a.id)
      const cursor = url.searchParams.get('cursor')
      if (cursor) {
        const [em, id] = cursor.split('|')
        eventos = eventos.filter((evento) => evento.em.localeCompare(em) < 0 || (evento.em === em && evento.id < Number(id)))
      }
      const limite = Number(url.searchParams.get('limite') ?? 30)
      const pagina = eventos.slice(0, limite)
      const ultimo = eventos.length > limite ? pagina[pagina.length - 1] : null
      return Response.json({ eventos: pagina.map(serializar), proximo_cursor: ultimo ? `${ultimo.em}|${ultimo.id}` : null })
    }

    if (caminho === '/api/insights' && metodo === 'GET') {
      const projeto = url.searchParams.get('projeto')
      const cardId = Number(url.searchParams.get('card_id'))
      const limite = Number(url.searchParams.get('limite') ?? 50)
      const lista = banco.insights.filter(
        (insight) => !insight.entendido && (!projeto || insight.projeto_slug === projeto) && (!cardId || insight.card_id === cardId),
      )
      return Response.json(lista.slice(0, limite))
    }
    if (caminho === '/api/insights/ignorados' && metodo === 'GET') return Response.json(banco.insightsIgnorados)
    if (partes[1] === 'insights' && partes[2] === 'ignorados' && metodo === 'DELETE') {
      banco.insightsIgnorados = banco.insightsIgnorados.filter((item) => item.id !== Number(partes[3]))
      return new Response(null, { status: 204 })
    }
    if (caminho === '/api/insights/limiares' && metodo === 'GET') return Response.json(banco.limiares)
    if (caminho === '/api/insights/limiares' && metodo === 'PUT') {
      const valores = (corpo as { valores: Record<string, number> }).valores
      banco.limiares = banco.limiares.map((limiar) => ({ ...limiar, valor: valores[limiar.chave] ?? limiar.valor }))
      return Response.json(banco.limiares)
    }
    if (caminho === '/api/insights/resumo') {
      return Response.json({ texto: `Uso de tokens do projeto ${url.searchParams.get('projeto')} (${url.search})` })
    }
    if (partes[1] === 'insights' && partes[3] === 'entendi' && metodo === 'POST') {
      banco.insights = banco.insights.map((item) => (item.id === Number(partes[2]) ? { ...item, entendido: true } : item))
      return new Response(null, { status: 204 })
    }
    if (partes[1] === 'insights' && partes[3] === 'ignorar' && metodo === 'POST') {
      const alvo = banco.insights.find((item) => item.id === Number(partes[2]))
      if (!alvo) return naoExiste()
      banco.insights = banco.insights.filter((item) => !(item.tipo === alvo.tipo && item.projeto_id === alvo.projeto_id))
      banco.insightsIgnorados.push({ id: 900 + banco.insightsIgnorados.length, tipo: alvo.tipo, nome_tipo: alvo.titulo, projeto_slug: alvo.projeto_slug, projeto_nome: alvo.projeto_nome })
      return new Response(null, { status: 204 })
    }
    if (partes[1] === 'sessoes' && metodo === 'GET') {
      const sessao = dados.sessoes?.[partes[2]]
      return sessao ? Response.json(sessao) : naoExiste()
    }

    if (partes[1] === 'projetos' && partes[3] === 'estatisticas') {
      return Response.json(dados.estatisticas?.[partes[2]] ?? umasEstatisticas())
    }
    if (partes[1] === 'cards' && partes[3] === 'uso') {
      return Response.json(dados.usoDosCards?.[Number(partes[2])] ?? { total: tokensUso(), por_agente: {} })
    }
    if (caminho === '/api/uso/projetos') {
      return Response.json(dados.usoPorProjeto ?? { periodo: umPeriodo(7), projetos: [], total: tokensUso() })
    }
    if (partes[1] === 'workspaces' && partes[3] === 'uso-semana') {
      return Response.json(dados.usoDaSemana ?? { total: tokensUso(), projetos: [] })
    }

    if (caminho === '/api/workspaces' && metodo === 'POST') {
      const campos = corpo as Partial<Workspace>
      const workspace = umWorkspace({
        id: Math.max(0, ...banco.workspaces.map((item) => item.id)) + 1,
        nome: campos.nome ?? 'Workspace',
        cor: campos.cor ?? '#2BB7A8',
        ordem: banco.workspaces.length,
      })
      banco.workspaces.push(workspace)
      return Response.json(workspace, { status: 201 })
    }
    if (caminho === '/api/workspaces' && metodo === 'GET') return Response.json(banco.workspaces)
    if (partes[1] === 'workspaces' && partes[2] && !partes[3] && metodo === 'PATCH') {
      const workspace = banco.workspaces.find((item) => item.id === Number(partes[2]))
      if (!workspace) return naoExiste()
      Object.assign(workspace, corpo)
      return Response.json(workspace)
    }
    if (caminho === '/api/avisos' && metodo === 'GET') return Response.json(banco.avisos)
    if (caminho === '/api/avisos' && metodo === 'PUT') {
      banco.avisos = { ...banco.avisos, config: corpo as EstadoAvisos['config'] }
      return Response.json(banco.avisos)
    }
    if (caminho === '/api/avisos/teste' && metodo === 'POST') {
      return banco.avisos.disponivel && banco.avisos.config.ligado
        ? Response.json({ ok: true }, { status: 202 })
        : Response.json({ detail: 'as notificações estão desligadas' }, { status: 409 })
    }
    if (caminho === '/api/backup' && metodo === 'GET') return Response.json(banco.backup)
    if (caminho === '/api/backup/desenvolvimento/remover' && metodo === 'POST') {
      const corpoRemocao = corpo as {
        confirmar?: boolean
        arquivos?: EstadoBackup['backups_antigos']
      }
      if (corpoRemocao.confirmar !== true) {
        return Response.json({ detail: 'confirmação explícita obrigatória' }, { status: 422 })
      }
      const atuais = banco.backup.backups_antigos
      if (JSON.stringify(corpoRemocao.arquivos) !== JSON.stringify(atuais)) {
        return Response.json({ detail: 'a lista mudou; atualize e confirme novamente' }, { status: 409 })
      }
      const arquivos = corpoRemocao.arquivos ?? []
      banco.backup = { ...banco.backup, backups_antigos: [] }
      return Response.json({
        removidos: arquivos.map((arquivo) => arquivo.nome),
        falhas: [],
        bytes_removidos: arquivos.reduce((total, arquivo) => total + arquivo.tamanho, 0),
      })
    }
    if (caminho === '/api/backup/config' && metodo === 'PUT') {
      const { senha, ...resto } = corpo as ConfigBackup
      if (resto.modo === 'criptografar' && !senha && !banco.backup.tem_senha) {
        return Response.json({ detail: 'o modo criptografado precisa de uma senha' }, { status: 422 })
      }
      banco.backup = { ...banco.backup, modo: resto.modo, horario: resto.horario, fuso: resto.fuso, tem_senha: banco.backup.tem_senha || Boolean(senha) }
      return Response.json(banco.backup)
    }
    if (caminho === '/api/backup/agora' && metodo === 'POST') {
      const registro = { em: new Date().toISOString(), ok: true, motivo: 'manual', nome: 'skyle-20261020T120000Z-manual.zip', tamanho: 1_048_576, erro: null }
      banco.backup = { ...banco.backup, ultimo: registro, ultimo_ok: registro, alerta: null }
      return Response.json(banco.backup)
    }
    if (caminho === '/api/backup/restaurar' && metodo === 'POST') {
      const { nome } = corpo as { nome: string }
      return Response.json({ nome, contagens: { card: 3 }, schema_do_pacote: '0017', migrado: false, segredos: 'excluir', copia_anterior: 'x.zip', token_trocado: false })
    }
    if (caminho === '/api/integracoes' && metodo === 'GET') return Response.json(banco.integracoes)
    if (partes[1] === 'integracoes' && partes[2] && !partes[3]) {
      const provedor = partes[2] as 'github' | 'gitlab'
      if (metodo === 'PUT') {
        const { token, url: instancia } = corpo as { token: string; url?: string }
        banco.integracoes[provedor] = {
          configurado: true,
          final: token.slice(-4),
          url: provedor === 'gitlab' ? (instancia ?? 'https://gitlab.com') : null,
        }
      }
      if (metodo === 'DELETE') banco.integracoes[provedor] = { ...banco.integracoes[provedor], configurado: false, final: null }
      return Response.json(banco.integracoes)
    }
    if (partes[1] === 'integracoes' && partes[3] === 'testar') {
      return Response.json(dados.testeIntegracao ?? { ok: true, mensagem: 'conectado como fulano' })
    }
    if (caminho === '/api/opcionais') return Response.json({ ai_memory: false })
    if (caminho === '/api/agentes') return Response.json([
      { id: 'claude', nome: 'Claude Code', presenca: true, uso: true },
      { id: 'codex', nome: 'Codex', presenca: true, uso: true },
    ])
    if (caminho === '/api/uso/fontes') {
      return Response.json(
        dados.fontesDeUso ?? { coletando: false, fontes: [], dias: 7, por_agente: [] },
      )
    }
    if (caminho === '/api/uso/precos' && metodo === 'GET') return Response.json(dados.precos ?? [])
    if (caminho === '/api/uso/precos/consulta') {
      return Response.json(dados.consultaPrecos ?? { consultado_em: null, fontes: [] })
    }
    if (partes[1] === 'uso' && partes[2] === 'precos' && metodo === 'PUT') {
      return Response.json({ modelo: decodeURIComponent(partes.slice(3).join('/')), ...(corpo as object), em_uso: true })
    }
    if (partes[1] === 'uso' && partes[4] === 'reimportar') return new Response(null, { status: 202 })
    if (caminho === '/api/atualizacao' || caminho.startsWith('/api/atualizacao/')) {
      const base = {
        estado: 'atualizado', ativa: true, prerelease: false, repositorio: '', repositorio_oficial: '',
        versao_atual: '0.4.0', versao_nova: null, nome: null, resumo: null, url_release: null,
        publicada_em: null, verificado_em: null, proxima_em: null, motivo: null,
        modo: dados.modo ?? 'servidor', pode_atualizar: false,
        comandos_docker: dados.modo === 'desktop' ? [] : ['git pull', 'docker compose up -d --build'],
        progresso: { fase: 'parado', versao: null, erro: null, instrucoes: null, arquivo: null },
      }
      const atual = { ...base, ...(dados.versao ?? {}) }
      if (caminho === '/api/atualizacao/aplicar') {
        // Fica em "baixando" também para as consultas seguintes, como no servidor.
        dados.versao = { ...(dados.versao ?? {}), progresso: { ...base.progresso, fase: 'baixando', versao: atual.versao_nova } }
        return Response.json({ ...atual, ...dados.versao }, { status: 202 })
      }
      if (caminho === '/api/atualizacao/config') {
        const preferencias = corpo as { ativa: boolean }
        dados.versao = { ...(dados.versao ?? {}), ...preferencias, estado: preferencias.ativa ? atual.estado : 'desligada' }
        return Response.json({ ...atual, ...dados.versao })
      }
      return Response.json(atual)
    }
    if (caminho === '/api/sobre') {
      return Response.json({
        versao: '0.4.0',
        raiz_container: '/projetos',
        raiz_host: 'C:/Projetos',
        banco: '/data/skyle.db',
        readme: '/README.md',
        modo: dados.modo ?? 'servidor',
        pasta_dados: '/data',
      })
    }
    if (caminho === '/api/desktop' && metodo === 'GET') {
      const desktop = dados.modo === 'desktop'
      return Response.json({
        modo: dados.modo ?? 'servidor',
        pasta_dados: '/data',
        pasta_logs: desktop ? '/data/logs' : null,
        pastas: desktop ? { raiz_projetos: '', fonte_claude: '', fonte_codex: '', fonte_ai_memory: '', pasta_backup: '' } : null,
        reiniciar_necessario: false,
        pode_reiniciar: desktop,
        sem_dados: banco.workspaces.length === 0,
      })
    }
    if (caminho === '/api/desktop/pastas' && metodo === 'PUT') {
      return Response.json({
        modo: 'desktop',
        pasta_dados: '/data',
        pasta_logs: '/data/logs',
        pastas: corpo,
        reiniciar_necessario: false,
        pode_reiniciar: true,
        sem_dados: banco.workspaces.length === 0,
      })
    }
    if (caminho === '/api/desktop/importar' && metodo === 'POST') {
      const formulario = init?.body as FormData
      const tokenAntigo = formulario.get('token_antigo')
      if (!tokenAntigo) return Response.json({ detail: 'token_necessario' }, { status: 422 })
      return Response.json({
        nome: 'skyle.zip', workspaces: 2, projetos: 5, cards: 40, anexos: 3,
        schema_do_pacote: '0014', migrado: false, segredos: 'excluir', token_preservado: true,
      })
    }
    if (partes[1] === 'workspaces' && partes[3] === 'eventos') {
      const desde = url.searchParams.get('desde')
      const limite = Number(url.searchParams.get('limite') ?? 50)
      const ordenados = desde === null
        ? [...banco.eventos].sort((a, b) => b.id - a.id)
        : banco.eventos.filter((evento) => evento.id > Number(desde)).sort((a, b) => a.id - b.id)
      return Response.json(ordenados.slice(0, limite))
    }
    if (partes[1] === 'workspaces' && partes[3] === 'presencas') {
      return Response.json(banco.presencas)
    }
    if (partes[1] === 'workspaces' && partes[3] === 'aguardando') return Response.json(banco.aguardando)
    if (partes[1] === 'workspaces' && partes[3] === 'versoes-recentes') return Response.json(dados.versoesRecentes ?? [])
    // Só o cartão "Esta semana" usa esta resposta resumida; sem `semana`, a rota não existe.
    if (caminho === '/api/estatisticas-gerais' && metodo === 'GET' && dados.semana) {
      const semana = dados.semana
      const totais = (cards: number, segundos = 0, custo: number | null = null) => ({
        tokens: tokensUso({ custo }), tempo_ativo_segundos: segundos, cards_concluidos: cards,
      })
      return Response.json({
        totais: totais(semana.cards, semana.segundos, semana.custo ?? null),
        totais_anterior: totais(semana.anterior),
      })
    }
    if (partes[1] === 'cards' && partes[3] === 'reabrir' && metodo === 'POST') {
      const item = banco.aguardando.find((aguardando) => aguardando.card.id === Number(partes[2]))
      if (!item) return naoExiste()
      banco.aguardando = banco.aguardando.filter((aguardando) => aguardando !== item)
      revisadosFalsos.push(item)
      return Response.json({ ...item.card, coluna: 'todo', motivo_reabertura: (corpo as { motivo: string }).motivo })
    }
    if (partes[1] === 'projetos' && partes[3] === 'concluir-em-testes' && metodo === 'POST') {
      const ids = new Set((corpo as { cards: number[] }).cards)
      const alvos = banco.aguardando.filter((item) => item.projeto_slug === partes[2] && ids.has(item.card.id))
      banco.aguardando = banco.aguardando.filter((item) => !alvos.includes(item))
      revisadosFalsos.push(...alvos)
      return Response.json({ concluidos: alvos.map((item) => item.card.numero) })
    }
    if (partes[1] === 'projetos' && partes[3] === 'desfazer-revisao' && metodo === 'POST') {
      const ids = new Set((corpo as { cards: number[] }).cards)
      const devolvidos = revisadosFalsos.filter((item) => item.projeto_slug === partes[2] && ids.has(item.card.id))
      revisadosFalsos = revisadosFalsos.filter((item) => !devolvidos.includes(item))
      banco.aguardando = [...banco.aguardando, ...devolvidos]
      return Response.json({ devolvidos: devolvidos.map((item) => item.card.numero) })
    }
    if (partes[1] === 'marcos' && partes[3] === 'dispensar-sugestao' && metodo === 'POST') return new Response(null, { status: 204 })
    if (caminho === '/api/token/rotacionar' && metodo === 'POST') {
      banco.token = TOKEN_NOVO
      return Response.json({ token: TOKEN_NOVO })
    }
    if (caminho === '/api/agentes/status') {
      return Response.json(
        dados.statusAgentes ?? {
          agora: new Date().toISOString(),
          agentes: [
            { agente: 'claude', mcp_em: null, hooks_em: null },
            { agente: 'codex', mcp_em: null, hooks_em: null },
            { agente: 'antigravity', mcp_em: null, hooks_em: null },
          ],
        },
      )
    }

    if (caminho === '/api/pastas') {
      const listagem = dados.pastas?.[url.searchParams.get('caminho') ?? '']
      return listagem ? Response.json(listagem) : naoExiste()
    }
    if (caminho === '/api/pastas/detectar') {
      const deteccao = dados.deteccoes?.[(corpo as { caminho: string }).caminho]
      return deteccao ? Response.json(deteccao) : naoExiste()
    }
    if (caminho === '/api/pastas/gravar') {
      const pedido = corpo as { caminho: string; nova_pasta?: string; git_init?: boolean; simular?: boolean; arquivos: string[] }
      if (dados.falharGravacao && !pedido.simular) {
        return Response.json({ detail: 'não foi possível gravar: Permission denied' }, { status: 409 })
      }
      const relativo = [pedido.caminho, pedido.nova_pasta].filter(Boolean).join('/')
      const resultado: ResultadoGravacao = {
        caminho: relativo,
        pasta_container: `/projetos/${relativo}`,
        pasta_host: caminhoNoHost(relativo),
        git_iniciado: Boolean(pedido.git_init && !pedido.simular),
        arquivos: pedido.arquivos.map((arquivo) => ({
          arquivo: arquivo as ResultadoGravacao['arquivos'][number]['arquivo'],
          acao: 'criar',
          motivo: '',
          conteudo: pedido.simular ? `conteúdo de ${arquivo}` : null,
        })),
      }
      return Response.json(resultado)
    }
    if (caminho === '/api/projetos' && metodo === 'POST') {
      const novo = umProjeto({ id: 500 + banco.projetos.length, ...(corpo as Partial<ProjetoComIlha>) })
      banco.projetos.push(novo)
      banco.resumos.push(umResumo(novo))
      return Response.json(novo, { status: 201 })
    }
    if (caminho === '/api/projetos') {
      const id = Number(url.searchParams.get('workspace_id'))
      return Response.json(banco.projetos.filter((p) => p.workspace_id === id))
    }
    if (partes[1] === 'projetos' && partes[2]) {
      const slug = partes[2]
      const resumo = banco.resumos.find((r) => r.projeto.slug === slug)
      const recurso = partes[3]
      if (!recurso && metodo === 'DELETE') {
        banco.projetos = banco.projetos.filter((p) => p.slug !== slug)
        return new Response(null, { status: 204 })
      }
      if (recurso === 'componentes' && partes[4] === 'ordem' && metodo === 'PUT') {
        const ids = (corpo as { ids: number[] }).ids
        const atuais = resumo?.projeto.componentes ?? []
        const novos = ids.map((id, ordem) => ({ ...atuais.find((c) => c.id === id)!, ordem }))
        if (resumo) resumo.projeto.componentes = novos
        return Response.json(novos)
      }
      if (recurso === 'componentes' && metodo === 'POST') {
        const atuais = resumo?.projeto.componentes ?? []
        const novo = {
          id: 900 + atuais.length,
          projeto_id: resumo?.projeto.id ?? 0,
          ordem: atuais.length,
          tipo: 'web' as const,
          pasta_container: null,
          pasta_host: null,
          repo_url: null,
          manifesto_versao: null,
          versao: null,
          ...(corpo as object),
        } as Componente
        if (resumo) resumo.projeto.componentes = [...atuais, novo]
        return Response.json(novo, { status: 201 })
      }
      if (recurso === 'componentes') return Response.json(resumo?.projeto.componentes ?? [])
      if (recurso === 'commits') {
        const pagina = Number(url.searchParams.get('pagina') ?? 1)
        const filtro = url.searchParams.get('componente')
        const paginas = dados.commits?.[filtro ? `${slug}#${filtro}` : slug]
        return paginas?.[pagina - 1] ? Response.json(paginas[pagina - 1]) : naoExiste()
      }
      if (recurso === 'verificacao') {
        return Response.json(dados.verificacoes?.[slug] ?? umaVerificacao({ selo: 'cinza', disponivel: false, motivo: 'a pasta não tem CHANGELOG.md' }))
      }
      if (recurso === 'changelog') {
        const filtro = url.searchParams.get('componente')
        const changelog = dados.changelogs?.[filtro ? `${slug}#${filtro}` : slug]
        return changelog ? Response.json(changelog) : naoExiste()
      }
      if (!recurso && metodo === 'PATCH') {
        if (!resumo) return naoExiste()
        Object.assign(resumo.projeto, corpo)
        return Response.json({ ...resumo.projeto, ilha: resumo.ilha })
      }
      if (recurso === 'resumo') return resumo ? Response.json(resumo) : naoExiste()
      if (recurso === 'cards' && metodo === 'POST') {
        const novo = umCard({ id: 100 + banco.cards.length, ...comPassos(corpo) })
        banco.cards.push(novo)
        return Response.json(novo, { status: 201 })
      }
      if (recurso === 'cards') return Response.json(banco.cards)
      if (recurso === 'bugs' && metodo === 'POST') {
        const { titulo, ...detalhes } = corpo as Partial<Bug> & { titulo: string }
        const novo = umBug({ ...detalhes, card: { id: 200 + banco.bugs.length, titulo } })
        banco.bugs.push(novo)
        return Response.json(novo, { status: 201 })
      }
      if (recurso === 'bugs') return Response.json(banco.bugs)
      if (recurso === 'marcos' && metodo === 'POST') {
        const projetoId = resumo?.projeto.id ?? 0
        const existentes = banco.marcos
          .filter((marco) => marco.projeto_id === projetoId)
          .sort((a, b) => a.ordem - b.ordem || a.id - b.id)
        const atual = existentes.find((marco) => !marco.concluido_em && marco.atual)
          ?? existentes.find((marco) => !marco.concluido_em)
          ?? null
        existentes.forEach((marco) => { marco.atual = marco === atual })
        const novo = umMarco({
          id: 300 + banco.marcos.length,
          projeto_id: projetoId,
          ordem: 0,
          atual: atual === null,
          ...(corpo as Partial<Marco>),
        })
        existentes.forEach((marco: Marco) => { marco.ordem += 1 })
        banco.marcos.unshift(novo)
        return Response.json(novo, { status: 201 })
      }
      if (recurso === 'marcos') {
        return Response.json(banco.marcos.filter((marco) => marco.projeto_id === resumo?.projeto.id))
      }
      if (recurso === 'eventos') {
        const cardId = Number(url.searchParams.get('card_id'))
        return Response.json(banco.eventos.filter((e: Evento) => !cardId || e.card_id === cardId))
      }
    }
    if (partes[1] === 'componentes' && partes[2]) {
      const id = Number(partes[2])
      const resumo = banco.resumos.find((r) => r.projeto.componentes?.some((c) => c.id === id))
      if (!resumo) return naoExiste()
      const componentes = resumo.projeto.componentes ?? []
      if (metodo === 'DELETE') {
        resumo.projeto.componentes = componentes.filter((c) => c.id !== id)
        return new Response(null, { status: 204 })
      }
      if (metodo === 'PATCH') {
        const atualizado = { ...componentes.find((c) => c.id === id)!, ...(corpo as object) }
        resumo.projeto.componentes = componentes.map((c) => (c.id === id ? atualizado : c))
        return Response.json(atualizado)
      }
    }
    if (partes[1] === 'cards' && partes[3] === 'commits') {
      return Response.json(dados.commitsDosCards?.[Number(partes[2])] ?? [])
    }
    if (partes[1] === 'cards' && partes[3] === 'anexos') {
      const anexo: Anexo = { id: 400 + banco.anexos.length, card_id: Number(partes[2]), mime: 'image/png', criado_em: '' }
      banco.anexos.push(anexo)
      return Response.json(anexo, { status: 201 })
    }
    if (partes[1] === 'cards' && metodo === 'DELETE') {
      const antes = banco.cards.length
      banco.cards = banco.cards.filter((c) => c.id !== Number(partes[2]))
      return banco.cards.length < antes ? new Response(null, { status: 204 }) : naoExiste()
    }
    if (partes[1] === 'cards' && metodo === 'PATCH') {
      const card = banco.cards.find((c) => c.id === Number(partes[2])) ?? banco.bugs.find((b) => b.card.id === Number(partes[2]))?.card
      if (!card) return naoExiste()
      Object.assign(card, comPassos(corpo))
      return Response.json(card)
    }
    if (partes[1] === 'bugs' && metodo === 'PATCH') {
      const bug = banco.bugs.find((b) => b.card.id === Number(partes[2]))
      if (!bug) return naoExiste()
      const { titulo, ...resto } = corpo as Partial<Bug> & { titulo?: string }
      Object.assign(bug, resto)
      if (titulo) bug.card.titulo = titulo
      return Response.json(bug)
    }
    if (partes[1] === 'marcos' && metodo === 'PATCH') {
      const marco = banco.marcos.find((m) => m.id === Number(partes[2]))
      if (!marco) return naoExiste()
      const { concluido, atual, ...resto } = corpo as Partial<Marco> & { concluido?: boolean; atual?: boolean | null }
      if (Object.hasOwn(corpo, 'atual') && atual === null) {
        return Response.json({ detail: 'não pode ser nulo: atual' }, { status: 422 })
      }
      const concluindo = concluido === true
      if (atual === true && concluindo) {
        return Response.json({ detail: 'um marco concluído não pode ser definido como atual' }, { status: 409 })
      }
      if (atual === false && marco.atual && !concluindo) {
        return Response.json({ detail: 'selecione outro marco aberto para substituir o atual' }, { status: 409 })
      }
      if (atual === true && marco.concluido_em && concluido !== false) {
        return Response.json({ detail: 'um marco concluído não pode ser definido como atual' }, { status: 409 })
      }
      Object.assign(marco, resto)
      if (concluido !== undefined) marco.concluido_em = concluido ? new Date().toISOString() : null
      if (marco.concluido_em) marco.atual = false
      if (atual === true) {
        banco.marcos
          .filter((item) => item.projeto_id === marco.projeto_id)
          .forEach((item) => { item.atual = item === marco })
      }
      const abertos = banco.marcos
        .filter((item) => item.projeto_id === marco.projeto_id && !item.concluido_em)
        .sort((a, b) => a.ordem - b.ordem || a.id - b.id)
      const escolhido = abertos.find((item) => item.atual) ?? abertos[0] ?? null
      banco.marcos
        .filter((item) => item.projeto_id === marco.projeto_id)
        .forEach((item) => { item.atual = item === escolhido })
      return Response.json(marco)
    }
    if (partes[1] === 'projetos' && partes[3] === 'varredura' && metodo === 'POST') {
      return Response.json({ ligacoes: 0, selo: 'cinza' })
    }
    if (partes[1] === 'anexos') return new Response(new Blob(['png'], { type: 'image/png' }))
    return naoExiste()
  })
  vi.stubGlobal('fetch', fetchFalso)
  return { fetch: fetchFalso, chamadas, banco }
}

/** Simula a preferência do sistema por menos movimento. */
export function simularReduzirMovimento(ativo: boolean) {
  vi.stubGlobal('matchMedia', (consulta: string) => ({
    matches: ativo && consulta.includes('reduce'),
    media: consulta,
    addEventListener: () => {},
    removeEventListener: () => {},
  }))
}

/** Prepara o token e abre o app numa rota. */
export function entrarEm(caminho: string) {
  localStorage.setItem('skyle.token', TOKEN)
  window.history.replaceState(null, '', caminho)
}

/** Verificação do CHANGELOG com as seis linhas em ok e selo verde. */
export function umaVerificacao(campos: Partial<ResultadoVerificacao> = {}): ResultadoVerificacao {
  const ok = (chave: Verificacao['chave'], titulo: string, mensagem: string): Verificacao => ({
    chave,
    titulo,
    estado: 'ok',
    mensagem,
    itens: [],
  })
  return {
    selo: 'verde',
    disponivel: true,
    motivo: null,
    fonte: 'local',
    arquivo: 'CHANGELOG.md',
    versoes: {
      changelog: '1.4.2',
      manifesto: '1.4.2',
      manifesto_arquivo: 'backend/pyproject.toml',
      tag: 'v1.4.2',
      manifestos: [
        { arquivo: 'backend/pyproject.toml', versao: '1.4.2' },
        { arquivo: 'frontend/package.json', versao: '1.4.2' },
      ],
      manifesto_sugerido: 'backend/pyproject.toml',
    },
    verificacoes: [
      ok('formato', 'Formato', 'Formato Keep a Changelog válido'),
      ok('versao', 'Versão', 'CHANGELOG, backend/pyproject.toml, tag conferem (1.4.2)'),
      ok('tags', 'Tags', 'Toda tag tem uma seção correspondente'),
      ok('atraso', 'Atraso', 'Nenhum commit em código sem CHANGELOG'),
      ok('cards', 'Cards', 'Todo card em testes ou concluído tem entrada'),
      ok('pendente', 'Pendente de commit', 'Nenhuma linha aguardando commit'),
    ],
    verificado_em: new Date().toISOString(),
    ...campos,
  }
}

export function umCommit(campos: Partial<CommitDaLista> = {}): CommitDaLista {
  return {
    hash: 'a'.repeat(40),
    hash_curto: 'aaaaaaa',
    titulo: 'feat: algo',
    autor: 'Fulano',
    em: new Date(Date.now() - 2 * 60 * 60_000).toISOString(),
    tags: [],
    cards: [],
    merge: false,
    url: null,
    ...campos,
  }
}

export function umaListaDeCommits(campos: Partial<CommitsProjeto> = {}): CommitsProjeto {
  return {
    disponivel: true,
    motivo: null,
    fonte: 'local',
    branch: 'main',
    ultima_tag: 'v0.3.0',
    versao_manifesto: '0.3.0',
    manifesto: 'backend/pyproject.toml',
    divergencia: null,
    commits: [],
    pagina: 1,
    tem_mais: false,
    ...campos,
  }
}
