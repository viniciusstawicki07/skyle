// SPDX-License-Identifier: AGPL-3.0-or-later
// Formatos devolvidos pela API REST (backend/skyle/api/esquemas.py).

export type TipoProjeto = 'web' | 'mobile' | 'desktop' | 'reverse' | 'infra' | 'jogo'
export type ModoProjeto = 'pasta' | 'repo' | 'ideia'
export type Ator = string
/** Agentes com presença por hooks prontos no Skyle. */
export type AgentePronto = 'claude' | 'codex' | 'antigravity'
export type Coluna = 'todo' | 'doing' | 'testing' | 'done'
export type Atividade = 'ativo' | 'pouco_movimento' | 'parado'
export type TipoCard = 'feature' | 'bug' | 'tarefa'
export type Severidade = 'alta' | 'media' | 'baixa'

export interface Workspace {
  id: number
  nome: string
  cor: string
  ordem: number
}

/** Seção "Sobre" das configurações do Skyle. */
export interface Sobre {
  versao: string
  raiz_container: string | null
  raiz_host: string | null
  banco: string
  readme: string
  modo: 'servidor' | 'desktop'
  pasta_dados: string
  verificado_em?: string | null
  estado_atualizacao?: EstadoVersao['estado'] | null
  url_release?: string | null
  /** Identificador SPDX da licença (AGPL-3.0-or-later). */
  licenca?: string
  url_licenca?: string
  url_marca?: string
  url_avisos_terceiros?: string
  /** Código-fonte desta versão; null até existir o repositório público oficial. */
  url_codigo_fonte?: string | null
}

/** Progresso do botão "Atualizar" (desktop). */
export interface ProgressoAtualizacao {
  fase: 'parado' | 'baixando' | 'backup' | 'instalando' | 'instrucoes' | 'erro'
  versao: string | null
  erro: string | null
  instrucoes: string | null
  arquivo: string | null
}

/** Situação da verificação de versão nova pelas releases. */
export interface EstadoVersao {
  estado: 'desligada' | 'indisponivel' | 'pendente' | 'atualizado' | 'disponivel'
  ativa: boolean
  prerelease: boolean
  repositorio: string
  repositorio_oficial: string
  versao_atual: string
  versao_nova: string | null
  nome: string | null
  resumo: string | null
  url_release: string | null
  publicada_em: string | null
  verificado_em: string | null
  proxima_em: string | null
  motivo: string | null
  modo: 'servidor' | 'desktop'
  pode_atualizar: boolean
  comandos_docker: string[]
  progresso: ProgressoAtualizacao
}

export interface PreferenciasVersao {
  ativa: boolean
  prerelease: boolean
  repositorio: string
}

/** Pastas nativas do desktop; vazio = desligado. */
export interface PastasDesktop {
  raiz_projetos: string
  fonte_claude: string
  fonte_codex: string
  fonte_ai_memory: string
  pasta_backup: string
}

export interface EstadoDesktop {
  modo: 'servidor' | 'desktop'
  pasta_dados: string
  pasta_logs: string | null
  pastas: PastasDesktop | null
  reiniciar_necessario: boolean
  pode_reiniciar: boolean
  sem_dados: boolean
}

export interface ResumoImportacao {
  nome: string
  workspaces: number
  projetos: number
  cards: number
  anexos: number
  schema_do_pacote: string
  migrado: boolean
  segredos: string
  token_preservado: boolean
  /** Pastas do pacote que existem neste computador (#124); a interface pergunta antes. */
  pastas_sugeridas?: Partial<PastasDesktop>
}

export interface EstadoIlha {
  atividade: Atividade
  estagio: 1 | 2 | 3
  progresso: number | null
  farol_bug: boolean
  aguardando_voce: boolean
  marco_atual_id: number | null
}

/** Componente de um projeto (fase 15): repositório próprio, com manifesto e CHANGELOG. */
export interface Componente {
  id: number
  projeto_id: number
  nome: string
  ordem: number
  tipo: TipoProjeto
  pasta_container: string | null
  pasta_host: string | null
  repo_url: string | null
  manifesto_versao: string | null
  versao: string | null
}

export type CamposComponente = Partial<
  Pick<Componente, 'nome' | 'tipo' | 'pasta_container' | 'pasta_host' | 'repo_url' | 'manifesto_versao' | 'versao'>
>

export interface Projeto {
  ai_memory?: boolean | null
  /** Variante da ilha escolhida; null usa a padrão, que sai do id (fase 24). */
  variante_ilha?: number | null
  /** Prefixo das citações dos cards nos commits e no CHANGELOG (`SK` → `SK-24`); null usa `#24`. */
  prefixo_cards?: string | null
  /** Manifestos fora da comparação de versões (subpastas que são outros projetos). */
  manifestos_ignorados?: string[]
  modelo_pipeline?: string | null
  id: number
  workspace_id: number
  slug: string
  nome: string
  descricao: string
  tipo: TipoProjeto
  modo: ModoProjeto
  pasta_container: string | null
  pasta_host: string | null
  repo_url: string | null
  wiki_url: string | null
  versao: string | null
  onde_parei_resumo: string | null
  onde_parei_proximo: string | null
  onde_parei_autor: Ator | null
  onde_parei_em: string | null
  ultima_atividade_em: string | null
  limite_em_andamento: number
  visiveis_concluido: number
  /** Manifesto que dá a versão (ex.: backend/pyproject.toml); null = detecção automática. */
  manifesto_versao?: string | null
  criado_em: string
  /** Um ou mais; com um só, ele espelha a pasta do projeto (fase 15). */
  componentes?: Componente[]
}

export interface ProjetoComIlha extends Projeto {
  ilha: EstadoIlha
  /** Selo da última verificação do CHANGELOG; null enquanto não houve nenhuma. */
  selo_changelog?: SeloChangelog | null
}

export interface Marco {
  id: number
  projeto_id: number
  nome: string
  versao_alvo: string | null
  ordem: number
  concluido_em: string | null
  atual: boolean
  /** Versão-alvo por componente ({id do componente: versão}), opcional. */
  versoes_componentes?: Record<string, string>
  cards_total: number
  cards_concluidos: number
  /** Cards em testes: progresso parcial na barra da Visão geral (fase 23). */
  cards_em_testes?: number
  progresso: number
}

/** "A tag vX já existe. Fechar o marco?" (fase 23). */
export interface SugestaoMarco {
  marco_id: number
  marco_nome: string
  tag: string
}

export interface Resumo {
  projeto: Projeto
  ilha: EstadoIlha
  marco_atual: Marco | null
  colunas: Record<Coluna, number>
  bugs_abertos: number
  /** Versão e selo de cada componente (fase 15). */
  versoes?: { componente_id: number; nome: string; versao: string | null; selo_changelog: SeloChangelog | null }[]
  sugestao_marco?: SugestaoMarco | null
}

export interface Card {
  id: number
  projeto_id: number
  numero: number
  marco_id: number | null
  /** Etiqueta opcional do componente (fase 15). */
  componente_id?: number | null
  tipo: TipoCard
  titulo: string
  descricao: string
  coluna: Coluna
  posicao: number
  autor: Ator
  agente_atual: Ator | null
  participantes: Ator[]
  nota_agente: string | null
  changelog_linha: string | null
  changelog_confirmado: boolean
  /** "Não precisa de entrada": fora da verificação do CHANGELOG. */
  changelog_dispensado?: boolean
  /** Motivo curto do "Sem entrada no CHANGELOG". */
  changelog_dispensa_motivo?: string | null
  passos: { texto: string; concluido: boolean }[]
  criado_em: string
  iniciado_em: string | null
  em_testes_em: string | null
  concluido_em: string | null
  reaberto_vezes: number
  /** "Como testar" do último skyle_done (fase 23); vazio em cards antigos. */
  testar?: string[]
  /** Motivo da última reabertura pela tela Revisar. */
  motivo_reabertura?: string | null
}

export interface Anexo {
  id: number
  card_id: number
  mime: string
  criado_em: string
}

export interface Bug {
  card: Card
  severidade: Severidade
  passos: string
  esperado: string
  obtido: string
  causa: string | null
  anexos: Anexo[]
}

export interface Evento {
  id: number
  projeto_id: number | null
  card_id: number | null
  ator: Ator
  tipo: string
  texto: string
  em: string
}

export interface EventoDoWorkspace extends Evento {
  projeto_slug: string | null
  projeto_nome: string | null
  url?: string | null
  card_numero?: number | null
  card_titulo?: string | null
  card_tipo?: TipoCard | null
}

/** Evento do feed global e de suas páginas históricas. */
export interface EventoAtividade extends Evento {
  projeto_slug: string | null
  projeto_nome: string | null
  url: string | null
  card_numero?: number | null
  card_titulo?: string | null
  card_tipo?: TipoCard | null
  comando_commit?: string | null
}

export interface PaginaAtividade {
  eventos: EventoAtividade[]
  proximo_cursor: string | null
  /** Com `selos: false`, na primeira página: mudanças de selo ocultas nos últimos 7 dias. */
  selos_ocultos_semana?: number | null
}

export interface ItemBusca {
  tipo: 'projeto' | 'card' | 'bug'
  id: number
  titulo: string
  descricao: string
  projeto_slug: string
  projeto_nome: string
  numero: number | null
  url: string
}

export interface ResultadoBusca {
  itens: ItemBusca[]
  consulta: string
}

export interface ConsultaAtividade {
  workspace_id?: number
  projeto?: string
  ator?: Ator
  tipo?: string
  dias?: 7 | 14 | 30
  desde?: string
  ate?: string
  cursor?: string
  limite?: number
  /** false oculta as mudanças do selo do CHANGELOG, menos as que vão para vermelho. */
  selos?: boolean
}

export interface Aguardando {
  card: Card
  projeto_slug: string
  projeto_nome: string
  projeto_tipo?: TipoProjeto | null
  /** Commit mais recente ligado ao card. */
  commit?: { hash_curto: string; titulo: string } | null
  /** Nome do marco do card, quando houver. */
  marco_nome?: string | null
  /** Todos os commits ligados, do mais novo para o mais antigo. */
  commits?: { hash_curto: string; titulo: string }[]
  /** Imagens coladas no card. */
  anexos?: Anexo[]
}

/** Motivos rápidos do Reabrir na tela Revisar. */
export type MotivoRapido = 'nao_funciona' | 'visual_quebrado' | 'faltou_parte' | 'erro_console'

/** Versão publicada no período (tag nova ou seção nova do CHANGELOG). */
export interface VersaoRecente {
  projeto_slug: string
  projeto_nome: string
  versao: string
  em: string
}

/** Sinal temporário de uma sessão de agente, sanitizado pelo servidor. */
export interface PresencaAgente {
  projeto_id: number
  projeto_slug: string
  agente: AgentePronto
  card_id: number | null
  evento: string
  ferramenta: string | null
  arquivo: string | null
  em: string
  ativa: boolean
}

// Status de conexão: último sinal de MCP e de hooks por agente (null = nunca)
export interface StatusAgente {
  agente: AgentePronto
  mcp_em: string | null
  hooks_em: string | null
}

export interface StatusAgentes {
  agora: string
  agentes: StatusAgente[]
}

// Adicionar projeto: pasta raiz montada, detecção e gravação

export type NomeArquivo = '.skyle.toml' | 'AGENTS.md' | 'CLAUDE.md' | 'CHANGELOG.md'
export type AcaoArquivo = 'criar' | 'atualizar' | 'nada'

export interface PastaListada {
  nome: string
  caminho: string
  git: boolean
  projeto: string | null
}

export interface ListagemPastas {
  caminho: string
  caminho_host: string | null
  trilha: { nome: string; caminho: string }[]
  pastas: PastaListada[]
  somente_leitura: boolean
}

export interface ArquivoPrevisto {
  arquivo: NomeArquivo
  acao: AcaoArquivo
  motivo: string
  conteudo?: string | null
}

export interface Deteccao {
  pasta: string
  nome_sugerido: string
  slug_sugerido: string
  git: boolean
  remoto: string | null
  stack: string | null
  tipo: TipoProjeto
  versao: string | null
  manifesto: string | null
  tag: string | null
  changelog: boolean
  changelog_keep: boolean
  changelog_versao: string | null
  agents: boolean
  agents_slug: string | null
  claude: boolean
  claude_importa: boolean
  ai_memory: boolean
  ai_memory_workspace: string | null
  ai_memory_projeto: string | null
  skyle_slug: string | null
  arquivos: ArquivoPrevisto[]
  caminho: string
  pasta_container: string
  pasta_host: string | null
  projeto: string | null
  somente_leitura: boolean
  /** Multirepo (fase 15): repositórios numa pasta que não é repositório, até 2 níveis. */
  repositorios?: RepositorioDetectado[]
}

export interface RepositorioDetectado {
  /** Relativo à pasta detectada. */
  caminho: string
  nome_sugerido: string
  tipo: TipoProjeto
  stack: string | null
  versao: string | null
  manifesto: string | null
  remoto: string | null
  changelog: boolean
  componente_no_skyle: string | null
}

export interface ResultadoGravacao {
  caminho: string
  pasta_container: string
  pasta_host: string | null
  git_iniciado: boolean
  arquivos: ArquivoPrevisto[]
}

export interface ItemChangelog {
  texto: string
  cards: number[]
}

export interface VersaoChangelog {
  nome: string
  versao: string | null
  data: string | null
  tag: boolean
  grupos: { nome: string; itens: ItemChangelog[] }[]
}

export interface Changelog {
  disponivel: boolean
  motivo: string | null
  arquivo: string | null
  versoes: VersaoChangelog[]
}

// Verificação do CHANGELOG (backend/skyle/verificacao.py)

export type SeloChangelog = 'verde' | 'amarelo' | 'vermelho' | 'cinza'
export type EstadoVerificacao = 'ok' | 'aviso' | 'erro' | 'indisponivel'
export type ChaveVerificacao = 'formato' | 'versao' | 'tags' | 'atraso' | 'cards' | 'pendente'

/** Item envolvido numa verificação: `card` ou `hash` ficam clicáveis. */
export interface ItemVerificado {
  texto: string
  card: number | null
  hash: string | null
  /** Itens informativos, mostrados recolhidos: seções de histórico antes da primeira tag e
   * linhas commitadas num branch que ainda não está no principal. */
  grupo?: GrupoItemVerificado | null
  /** Manifesto de subpasta que diverge: o painel oferece "Ignorar este manifesto". */
  manifesto?: string | null
}

export type GrupoItemVerificado = 'historico' | 'branch'

export interface Verificacao {
  chave: ChaveVerificacao
  titulo: string
  estado: EstadoVerificacao
  mensagem: string
  itens: ItemVerificado[]
}

export interface VersoesLidas {
  changelog: string | null
  manifesto: string | null
  manifesto_arquivo: string | null
  tag: string | null
  /** `ignorado`: fora da comparação (subpasta com lockfile próprio ou "Manifestos ignorados"). */
  manifestos: { arquivo: string; versao: string; ignorado?: boolean }[]
  manifesto_sugerido: string | null
}

export interface ResultadoVerificacao {
  selo: SeloChangelog
  disponivel: boolean
  motivo: string | null
  fonte: 'local' | 'github' | 'gitlab' | null
  arquivo: string | null
  versoes: VersoesLidas
  verificacoes: Verificacao[]
  verificado_em: string
  componente_id?: number | null
  componente?: string | null
  /** Multirepo: o resultado de cada componente; o de cima é o pior. */
  componentes?: ResultadoVerificacao[]
}

/** Um commit da aba Commits; `cards` são os números citados que existem no projeto. */
export interface CommitDaLista {
  hash: string
  hash_curto: string
  titulo: string
  autor: string
  em: string
  tags: string[]
  cards: number[]
  merge: boolean
  url: string | null
  componente_id?: number | null
  componente?: string | null
}

/** Situação do repositório de um componente na aba Commits. */
export interface ComponenteCommits {
  componente_id: number
  nome: string
  disponivel: boolean
  motivo: string | null
  fonte: 'local' | 'github' | 'gitlab' | null
  branch: string | null
  ultima_tag: string | null
  versao_manifesto: string | null
  manifesto: string | null
  divergencia: { referencia: string; a_frente: number; atras: number } | null
}

export interface CommitsProjeto {
  disponivel: boolean
  motivo: string | null
  fonte: 'local' | 'github' | 'gitlab' | null
  branch: string | null
  ultima_tag: string | null
  versao_manifesto: string | null
  manifesto: string | null
  divergencia: { referencia: string; a_frente: number; atras: number } | null
  commits: CommitDaLista[]
  pagina: number
  tem_mais: boolean
  componentes?: ComponenteCommits[]
}

/** Commit ligado a um card pela citação `#N` na mensagem. */
export interface CommitDoCard {
  hash: string
  hash_curto: string
  titulo: string
  autor: string
  em: string
}

/** Situação de um provedor git: o token nunca volta, só os 4 últimos caracteres. */
export interface Integracao {
  configurado: boolean
  final: string | null
  url: string | null
}

export interface Integracoes {
  github: Integracao
  gitlab: Integracao
}

export type ProvedorGit = keyof Integracoes

export type FonteDeUso = 'claude' | 'codex' | 'ai-memory'

/** Tokens de um agente no período, por tipo (o raciocínio já está na saída); `custo` só soma modelos com preço. */
export interface TotalDoAgente {
  agente: string
  mensagens: number
  entrada: number
  saida: number
  cache_lido: number
  cache_criado: number
  raciocinio: number
  tokens_disponiveis: boolean
  custo: number | null
  /** Tokens de modelos sem preço (fora do custo). */
  tokens_sem_preco: number
  modelos_sem_preco: string[]
}

/** Situação de uma fonte de uso nas Configurações. */
export interface FonteUso {
  fonte: FonteDeUso
  nome: string
  ligada: boolean
  motivo: string | null
  lido_em: string | null
  ultimo_arquivo: string | null
  arquivos: number
  sessoes: number
  mensagens: number
  erro: string | null
  tokens_disponiveis: boolean
}

export interface FontesUso {
  coletando: boolean
  fontes: FonteUso[]
  dias: number
  por_agente: TotalDoAgente[]
}

/** Preços de uma faixa: requisições com mais de `acima_de` tokens de entrada. */
export interface FaixaPreco {
  acima_de: number
  entrada: number | null
  saida: number | null
  cache_lido: number | null
  cache_criado: number | null
  cache_criado_1h: number | null
}

/** Preço oficial de API por milhão de tokens (US$); `null` = sem preço.
 * `cache_criado` é a gravação de 5 min (a usada no custo); `cache_criado_1h`, a de 1 h. */
export interface PrecoModelo {
  modelo: string
  entrada: number | null
  saida: number | null
  cache_lido: number | null
  cache_criado: number | null
  cache_criado_1h: number | null
  raciocinio_como_saida: boolean
  sem_preco_publico: boolean
  fonte: string | null
  /** Data da consulta (AAAA-MM-DD). */
  consultado_em: string | null
  faixas: FaixaPreco[]
  em_uso: boolean
}

/** Última consulta da tabela de preços e as páginas oficiais usadas. */
export interface ConsultaPrecos {
  consultado_em: string | null
  fontes: string[]
}

/** Tokens por tipo e custo equivalente em API (fase 12). Nunca há um "total" misturado:
 * o raciocínio já está dentro da saída, e `tokens_sem_preco` diz quanto ficou fora do custo. */
export interface TokensUso {
  mensagens: number
  entrada: number
  saida: number
  raciocinio: number
  cache_lido: number
  cache_criado: number
  custo: number | null
  tokens_sem_preco: number
  modelos_sem_preco: string[]
}

export interface PeriodoUso {
  desde: string
  ate: string
  dias: number
}

export interface PontoSerieUso extends TokensUso {
  inicio: string
  fim: string
}

export interface CardCaro {
  id: number
  numero: number
  titulo: string
  tipo: TipoCard
  coluna: Coluna
  agentes: string[]
  tokens: TokensUso
}

export interface ModeloUso {
  agente: string
  modelo: string | null
  tokens: TokensUso
}

export interface LadoBenchmark {
  agente: AgentePronto
  n: number
  mediana_entrada: number | null
  mediana_saida: number | null
  mediana_cache_lido: number | null
  mediana_cache_criado: number | null
  mediana_custo: number | null
  n_custo: number
  mediana_horas: number | null
  n_bugs: number
  bug_mediana_entrada: number | null
  bug_mediana_saida: number | null
  bug_mediana_cache_lido: number | null
  bug_mediana_cache_criado: number | null
  taxa_reabertura: number | null
  /** Tempo ativo mediano por card, em minutos (fase 15); `null` sem trechos de tempo. */
  mediana_minutos_ativos?: number | null
  fracao_modelo?: number | null
  fracao_ferramenta?: number | null
  fracao_usuario?: number | null
}

// ---------- Tempo das tarefas (fase 15) ----------

/** Segundos de cada parte. `usuario` é a soma de aprovação, pergunta e resposta;
 * `ativo` é tudo menos as pausas (acima de 30 min). */
export interface TempoPartes {
  modelo: number
  ferramenta: number
  usuario: number
  pausa: number
  aprovacao: number
  pergunta: number
  resposta: number
  ativo: number
}

export interface FerramentaTempo {
  ferramenta: string | null
  /** Só o nome do executável de um comando de terminal, sem argumentos. */
  executavel: string | null
  segundos: number
  vezes: number
}

export interface TempoDoCard {
  /** Segundos de iniciado até Em testes (ou até agora); `null` se nunca começou. */
  relogio: number | null
  partes: TempoPartes
  por_agente: Record<string, TempoPartes>
  ferramentas: FerramentaTempo[]
  /** Multirepo: tempo por componente, pela pasta de trabalho dos trechos. */
  por_componente?: TempoComponente[]
}

export interface TempoComponente {
  componente_id: number | null
  nome: string
  partes: TempoPartes
}

export type TokensPorMinuto = Record<'entrada' | 'saida' | 'cache_lido' | 'cache_criado', number>

export interface TempoAgente {
  agente: 'claude' | 'codex'
  n: number
  mediana_ativo: number | null
  partes: TempoPartes
  por_minuto: TokensPorMinuto | null
}

export interface TempoProjeto {
  partes: TempoPartes
  n_cards: number
  mediana_ativo_card: number | null
  agentes: TempoAgente[]
  por_minuto: TokensPorMinuto | null
  modelos: { agente: string; modelo: string | null; esforco: string | null; partes: TempoPartes }[]
  ferramentas: FerramentaTempo[]
  por_componente?: TempoComponente[]
}

export interface TrechoTempo {
  inicio: string
  fim: string
  segundos: number
  parte: 'modelo' | 'ferramenta' | 'usuario' | 'pausa'
  motivo: 'aprovacao' | 'pergunta' | 'resposta' | null
  ferramenta: string | null
  executavel: string | null
  modelo: string | null
  esforco: string | null
}

export interface EstatisticasProjeto {
  periodo: PeriodoUso
  /** Período anterior de mesmo tamanho; `null` sem histórico suficiente. */
  anterior: PeriodoUso | null
  resumo: TokensUso
  resumo_anterior: TokensUso | null
  taxa_cache: number | null
  taxa_cache_anterior: number | null
  granularidade: 'dia' | 'semana'
  serie: PontoSerieUso[]
  cards_caros: CardCaro[]
  modelos: ModeloUso[]
  sem_card: TokensUso
  ai_memory: { chamadas: number; chamadas_anterior: number | null; modelos: string[]; tokens_disponiveis: boolean }
  benchmark: { minimo: number; lados: LadoBenchmark[] }
  tempo?: TempoProjeto
}

/** Destino de um card que contribuiu para um agregado geral. */
export interface LinkCardEstatisticas {
  id: number
  numero: number
  titulo: string
  url: string
}

/** Destino de uma sessão agregada; não inclui dados da transcrição. */
export interface LinkSessaoEstatisticas {
  hash: string
  agente: string
  modelo: string | null
  url: string
}

/** Projeto que pode ser aberto a partir de um agregado global. */
export interface LinkProjetoEstatisticas {
  id: number
  slug: string
  nome: string
  projeto: string
  aba_estatisticas: string
}

/** Links concretos para detalhar os números agregados sem expor linhas de uso. */
export interface LinksDrilldownEstatisticas {
  projeto_id: number | null
  projeto_slug: string | null
  projeto: string | null
  aba_estatisticas: string | null
  projetos: LinkProjetoEstatisticas[]
  cards: LinkCardEstatisticas[]
  sessoes: LinkSessaoEstatisticas[]
}

export interface IndicadoresPeriodoEstatisticas {
  tokens: TokensUso
  tempo: TempoPartes
  tempo_ativo_segundos: number
  cards_concluidos: number
  bugs_abertos_atual: number | null
  bugs_corrigidos: number
  versoes_fechadas: number
  commits_ligados: number
  links: LinksDrilldownEstatisticas
}

export interface MedianasEficiencia {
  n_cards: number
  minimo_amostra: number
  aviso_amostra: boolean
  n_tokens: number
  aviso_amostra_tokens: boolean
  n_tempo: number
  aviso_amostra_tempo: boolean
  mediana_entrada: number | null
  mediana_saida: number | null
  mediana_raciocinio: number | null
  mediana_cache_lido: number | null
  mediana_cache_criado: number | null
  mediana_tempo_ativo_segundos: number | null
  mediana_custo?: number | null
  n_bugs_corrigidos: number
  tokens_por_bug_corrigido: Record<string, number> | null
  taxa_reabertura: number | null
  base: string
}

export interface ResumoProjetoEstatisticas {
  id: number
  slug: string
  nome: string
  workspace_id: number
  workspace: string
  metricas: IndicadoresPeriodoEstatisticas
  eficiencia: MedianasEficiencia
  parado: boolean
  ultima_atividade_em: string | null
  fonte_atividade: string
  anterior: IndicadoresPeriodoEstatisticas | null
}

export interface ResumoWorkspaceEstatisticas {
  id: number
  nome: string
  metricas: IndicadoresPeriodoEstatisticas
  anterior: IndicadoresPeriodoEstatisticas | null
}

export interface ItemRankingProjeto {
  projeto_id: number
  slug: string
  nome: string
  posicao: number
  valor: number
  unidade: string
}

export interface RankingsProjetos {
  por_tokens: Record<string, ItemRankingProjeto[]>
  por_custo: ItemRankingProjeto[]
  por_tempo_ativo: ItemRankingProjeto[]
  por_cards_concluidos: ItemRankingProjeto[]
  parados: number[]
}

export interface CoberturaAnteriorEstatisticas {
  uso_tokens: boolean
  tempo: boolean
  cards: boolean
  commits: boolean
  versoes: boolean
}

export interface VariacaoEstatisticas {
  valor_atual: number
  valor_anterior: number
  percentual: number | null
}

export interface BenchmarkAgenteEstatisticas {
  agente: string
  tipo_card: string | null
  tokens: TokensUso
  tempo: TempoPartes
  taxa_cache: number | null
  contexto_medio_tokens: number | null
  chamadas: number
  sessoes: number
  cards_concluidos: number
  medianas: MedianasEficiencia
  links: LinksDrilldownEstatisticas
}

export interface BenchmarkModeloEstatisticas {
  agente: string
  modelo: string | null
  tokens: TokensUso
  tempo: TempoPartes
  sessoes: number
  medianas?: MedianasEficiencia | null
  papel?: string | null
  links: LinksDrilldownEstatisticas
}

export interface BenchmarkEsforcoEstatisticas {
  agente: string
  modelo: string | null
  esforco: string | null
  tempo: TempoPartes
  trechos: number
  sessoes: number
  links: LinksDrilldownEstatisticas
}

export interface SemanaBenchmarkEstatisticas {
  inicio: string
  fim: string
  tokens: TokensUso
  por_agente: Record<string, TokensUso>
  tempo: TempoPartes
  cards_concluidos: number
  links: LinksDrilldownEstatisticas
}

export interface BenchmarksEstatisticas {
  minimo_amostra: number
  agentes: BenchmarkAgenteEstatisticas[]
  por_tipo_card: BenchmarkAgenteEstatisticas[]
  por_modelo: BenchmarkModeloEstatisticas[]
  por_esforco: BenchmarkEsforcoEstatisticas[]
  semanal: SemanaBenchmarkEstatisticas[]
}

export interface RitmoSemanalEstatisticas {
  inicio: string
  fim: string
  cards_concluidos: number
  links: LinksDrilldownEstatisticas
}

export interface MedianaDuracaoEstatisticas {
  n: number
  minimo_amostra: number
  aviso_amostra: boolean
  mediana_segundos: number | null
  base: string
  links: LinksDrilldownEstatisticas
}

export interface EntregaEstatisticas {
  concluidos_por_semana: RitmoSemanalEstatisticas[]
  lead_time: MedianaDuracaoEstatisticas
  cycle_time: MedianaDuracaoEstatisticas
  espera_em_testes: MedianaDuracaoEstatisticas
}

export interface SeloChangelogEstatisticas {
  projeto_id: number
  projeto_slug: string
  projeto: string
  selo: 'verde' | 'amarelo' | 'vermelho' | 'cinza' | null
  verificado_em: string | null
  verificacao_disponivel: boolean
  url: string
}

export interface InsightSeveridadeEstatisticas {
  severidade: string
  quantidade: number
  links: LinksDrilldownEstatisticas
}

export interface EstadoBackupEstatisticas {
  ultimo_em: string | null
  ultimo_ok: boolean | null
  ultimo_nome: string | null
  ultimo_sucesso_em: string | null
  ultimo_sucesso_nome: string | null
}

export interface SaudeEstatisticas {
  base: 'estado_atual'
  changelog: SeloChangelogEstatisticas[]
  insights_abertos: InsightSeveridadeEstatisticas[]
  backup: EstadoBackupEstatisticas
  uso_fora_dos_projetos: TokensUso | null
  motivo_uso_fora_nulo: string | null
}

export interface EstatisticasGerais {
  escopo: 'workspace' | 'skyle'
  workspace_id: number | null
  workspace_nome: string | null
  periodo: PeriodoUso
  periodo_anterior: PeriodoUso
  cobertura_anterior: CoberturaAnteriorEstatisticas
  totais: IndicadoresPeriodoEstatisticas
  totais_anterior: IndicadoresPeriodoEstatisticas
  variacoes: Record<string, VariacaoEstatisticas | null>
  projetos: ResumoProjetoEstatisticas[]
  rankings: RankingsProjetos
  workspaces: ResumoWorkspaceEstatisticas[]
  benchmarks: BenchmarksEstatisticas
  entrega: EntregaEstatisticas
  saude: SaudeEstatisticas
  visual?: {
    fila_mediana_segundos?: number | null
    ferramentas?: Array<{ nome: string; segundos: number }>
    ciclos?: Array<{ projeto_id: number; fila: MedianaDuracaoEstatisticas; ciclo: MedianaDuracaoEstatisticas; espera: MedianaDuracaoEstatisticas; total: MedianaDuracaoEstatisticas }>
    diario: Array<{ dia: string; tokens: TokensUso; tempo_ativo_segundos: number; cards_concluidos: number }>
    semanas: RitmoSemanalEstatisticas[]
  }
}

export type SecaoExportacaoEstatisticas = 'totais' | 'projetos' | 'workspaces' | 'benchmarks' | 'entrega' | 'saude'
export type FormatoExportacaoEstatisticas = 'csv' | 'zip'

export interface UsoDoCard {
  total: TokensUso
  por_agente: Record<string, TokensUso>
  tempo?: TempoDoCard
}

export interface UsoProjetoGeral {
  /** `null` = "fora dos projetos". */
  slug: string | null
  nome: string
  workspace: string | null
  tokens: TokensUso
  ai_memory_chamadas: number
}

export interface VisaoGeralUso {
  periodo: PeriodoUso
  projetos: UsoProjetoGeral[]
  total: TokensUso
}

export interface UsoDaSemana {
  total: TokensUso
  projetos: { slug: string; tokens: TokensUso }[]
}

// ---------- Insights de uso (fase 14) ----------

export type SeveridadeInsight = 'info' | 'atencao' | 'alerta'

/** Destino do "Ver dados" de um insight. */
export type LinkInsight =
  | { tipo: 'estatisticas'; projeto: string; dias: number }
  | { tipo: 'card'; projeto: string | null; card: number }
  | { tipo: 'sessao'; sessao: string }
  | { tipo: 'uso_projetos'; dias: number }
  | { tipo: 'adicionar_projeto' }

export interface Insight {
  id: number
  tipo: string
  severidade: SeveridadeInsight
  titulo: string
  valor: string
  explicacao: string
  acao: string
  link: LinkInsight | Record<string, never>
  projeto_id: number | null
  projeto_slug: string | null
  projeto_nome: string | null
  card_id: number | null
  card_numero: number | null
  sessao_hash: string | null
  agente: string | null
  detectado_em: string
  entendido: boolean
}

export interface LimiarInsight {
  chave: string
  valor: number
  padrao: number
  unidade: string
  descricao: string
}

export interface InsightIgnorado {
  id: number
  tipo: string
  nome_tipo: string
  projeto_slug: string | null
  projeto_nome: string | null
}

export interface ChamadaSessao {
  em: string
  contexto: number
  entrada: number
  cache_lido: number
  cache_criado: number
  saida: number
  modelo: string | null
  card_id: number | null
  compactacao: boolean
}

export interface SessaoDetalhe {
  sessao_hash: string
  agente: string
  modelo: string | null
  projeto_slug: string | null
  projeto_nome: string | null
  inicio_em: string
  fim_em: string
  duracao_min: number
  /** Soma dos intervalos entre chamadas, sem as pausas de mais de 30 min. */
  minutos_ativos: number
  chamadas: number
  contexto_medio: number
  contexto_maximo: number
  saida_total: number
  compactacoes: number
  maior_trecho_sem_compactacao: number
  maior_sequencia_saida_baixa: number
  cards: { id: number; numero: number; titulo: string; chamadas: number }[]
  linha: ChamadaSessao[]
  ferramentas: { em: string; ferramenta: string; arquivo: string | null }[]
  tempo?: TempoPartes
  trechos?: TrechoTempo[]
}

// ---------- Backup local (marco 1.0.0) ----------

export type ModoSegredos = 'excluir' | 'criptografar' | 'incluir'

export interface RegistroBackup {
  em: string
  ok: boolean
  motivo: string
  nome: string | null
  tamanho: number | null
  erro: string | null
}

export interface PacoteBackup {
  nome: string
  criado_em: string
  motivo: string
  tamanho: number
  /** `null` quando o pacote está ilegível. */
  segredos: ModoSegredos | null
  valido: boolean
}

export interface BackupAntigo {
  nome: string
  tamanho: number
  modificado_em: string
  /** Timestamp em string para não perder precisão ao passar pelo JavaScript. */
  modificado_ns: string
  /** Identidade do arquivo, também opaca para o cliente. */
  identidade: string
}

export interface EstadoBackup {
  modo: ModoSegredos
  horario: string
  fuso: string
  tem_senha: boolean
  automatico: boolean
  destino: string
  mesmo_lugar_dos_dados: boolean
  ultimo: RegistroBackup | null
  ultimo_ok: RegistroBackup | null
  /** Motivo do aviso na home, ou `null` quando está tudo em dia. */
  alerta: string | null
  pacotes: PacoteBackup[]
  backups_antigos: BackupAntigo[]
  backups_antigos_erro: string | null
}

export interface ResultadoRemocaoBackupsAntigos {
  removidos: string[]
  falhas: { nome: string; erro: string }[]
  bytes_removidos: number
}

export interface ConfigBackup {
  modo: ModoSegredos
  horario: string
  fuso: string
  deslocamento: number
  senha?: string
}

export interface Restaurado {
  nome: string
  contagens: Record<string, number>
  schema_do_pacote: string
  migrado: boolean
  segredos: string
  copia_anterior: string | null
  token_trocado: boolean
  /** Pastas do pacote que existem neste computador (#124); a interface pergunta antes. */
  pastas_sugeridas?: Partial<PastasDesktop>
}

/** Configurações › Notificações (fase 24): preferências dos avisos nativos do desktop. */
export interface ConfigAvisos {
  ligado: boolean
  testes: boolean
  bug: boolean
  versao: boolean
  alertas: boolean
  semana: boolean
  silencio: boolean
  silencio_de: string
  silencio_ate: string
  foco: boolean
  /** null: todos os workspaces, inclusive os criados depois. */
  workspaces: number[] | null
}

export interface EstadoAvisos {
  config: ConfigAvisos
  /** Só o aplicativo desktop mostra avisos do sistema. */
  disponivel: boolean
  sistema: 'windows' | 'macos' | 'linux' | null
  em_testes: number
}
