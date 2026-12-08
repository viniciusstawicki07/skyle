// SPDX-License-Identifier: AGPL-3.0-or-later
import { t } from '../i18n/idioma.ts'
// Cliente da API REST. O token fica só neste navegador (localStorage) e vai
// no cabeçalho Authorization de toda chamada a /api.

import type {
  CamposComponente,
  Componente,
  Aguardando,
  Anexo,
  Bug,
  Card,
  Changelog,
  MotivoRapido,
  CommitDoCard,
  CommitsProjeto,
  Deteccao,
  Evento,
  EventoDoWorkspace,
  FonteDeUso,
  FontesUso,
  Integracoes,
  ListagemPastas,
  Marco,
  NomeArquivo,
  Projeto,
  ProjetoComIlha,
  PresencaAgente,
  PrecoModelo,
  ConsultaPrecos,
  EstatisticasProjeto,
  EstatisticasGerais,
  FormatoExportacaoEstatisticas,
  SecaoExportacaoEstatisticas,
  UsoDaSemana,
  VersaoRecente,
  UsoDoCard,
  VisaoGeralUso,
  ProvedorGit,
  ResultadoGravacao,
  ResultadoVerificacao,
  Resumo,
  Sobre,
  ConfigAvisos,
  EstadoAvisos,
  EstadoVersao,
  PreferenciasVersao,
  StatusAgentes,
  Workspace,
  ConsultaAtividade,
  PaginaAtividade,
  ResultadoBusca,
  Insight,
  InsightIgnorado,
  LimiarInsight,
  SessaoDetalhe,
  BackupAntigo,
  ConfigBackup,
  EstadoBackup,
  ResultadoRemocaoBackupsAntigos,
  Restaurado,
  EstadoDesktop,
  PastasDesktop,
  ResumoImportacao,
} from './tipos.ts'
import { registrarFalha, registrarSucesso } from './atualizacao.ts'
import { atenderDemo, modoDemoAtivo } from './demo.ts'

const CHAVE_TOKEN = 'skyle.token'

export class NaoAutorizado extends Error {
  constructor() {
    super(t("comum.cliente.tokenAusenteOuInvalido.texto"))
  }
}

/** Erro devolvido pela API, com a mensagem de uma linha do servidor. */
export class ErroDaApi extends Error {
  readonly status: number

  constructor(status: number, mensagem: string) {
    super(mensagem)
    this.status = status
  }
}

const ouvintes = new Set<() => void>()

/** Avisa quando a API recusar o token (para voltar à tela de token). */
export function aoPerderAcesso(ouvinte: () => void): () => void {
  ouvintes.add(ouvinte)
  return () => ouvintes.delete(ouvinte)
}

export function lerToken(): string | null {
  try {
    return localStorage.getItem(CHAVE_TOKEN)
  } catch {
    return null
  }
}

export function salvarToken(token: string): void {
  try {
    localStorage.setItem(CHAVE_TOKEN, token)
  } catch {
    // Sem armazenamento (navegação privada): vale só enquanto a página estiver aberta.
  }
}

export function esquecerToken(): void {
  try {
    localStorage.removeItem(CHAVE_TOKEN)
  } catch {
    // Nada a apagar.
  }
}

type Metodo = 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE'

async function mensagemDeErro(resposta: Response): Promise<string> {
  try {
    const corpo = (await resposta.json()) as { detail?: unknown }
    if (typeof corpo.detail === 'string') return corpo.detail
    if (Array.isArray(corpo.detail)) return t("comum.cliente.dadosInvalidos.texto")
  } catch {
    // Corpo sem JSON.
  }
  return t("comum.cliente.erro.texto", { p0: resposta.status })
}

async function chamar(
  metodo: Metodo,
  caminho: string,
  opcoes: { corpo?: unknown; formulario?: FormData; sinal?: AbortSignal } = {},
): Promise<Response> {
  const demo = modoDemoAtivo()
  let resposta: Response
  if (demo) {
    // O desvio é local ao cliente do Skyle: nenhuma chamada demo chega ao
    // fetch, inclusive escritas e operações de arquivo.
    resposta = await atenderDemo(metodo, caminho, opcoes)
  } else {
    const token = lerToken()
    const cabecalhos: Record<string, string> = token ? { Authorization: `Bearer ${token}` } : {}
    let body: BodyInit | undefined
    if (opcoes.formulario) {
      body = opcoes.formulario
    } else if (opcoes.corpo !== undefined) {
      cabecalhos['Content-Type'] = 'application/json'
      body = JSON.stringify(opcoes.corpo)
    }
    try {
      resposta = await fetch(caminho, { method: metodo, headers: cabecalhos, body, signal: opcoes.sinal })
    } catch (erro) {
      if (metodo === 'GET' && !opcoes.sinal?.aborted) registrarFalha()
      throw erro
    }
  }
  if (resposta.status === 401 && !demo) {
    ouvintes.forEach((ouvinte) => ouvinte())
    throw new NaoAutorizado()
  }
  if (metodo === 'GET') {
    // Para o chip "Atualizado há X": erro do servidor conta como falha; um 4xx
    // mostra que o servidor respondeu, então não muda o estado.
    if (resposta.ok) registrarSucesso()
    else if (resposta.status >= 500) registrarFalha()
  }
  if (!resposta.ok) throw new ErroDaApi(resposta.status, await mensagemDeErro(resposta))
  return resposta
}

async function json<T>(
  metodo: Metodo,
  caminho: string,
  opcoes?: { corpo?: unknown; formulario?: FormData; sinal?: AbortSignal },
): Promise<T> {
  return (await (await chamar(metodo, caminho, opcoes)).json()) as T
}

/** Confere um token antes de guardá-lo. */
export async function tokenValido(token: string): Promise<boolean> {
  if (modoDemoAtivo()) return false
  const resposta = await fetch('/api/workspaces', {
    headers: { Authorization: `Bearer ${token}` },
  })
  return resposta.ok
}

const p = (slug: string) => `/api/projetos/${encodeURIComponent(slug)}`

export type CamposProjeto = Partial<
  Pick<
    Projeto,
    | 'workspace_id'
    | 'nome'
    | 'descricao'
    | 'tipo'
    | 'modo'
    | 'pasta_container'
    | 'pasta_host'
    | 'repo_url'
    | 'wiki_url'
    | 'ai_memory'
    | 'variante_ilha'
    | 'modelo_pipeline'
    | 'versao'
    | 'onde_parei_resumo'
    | 'onde_parei_proximo'
    | 'limite_em_andamento'
    | 'visiveis_concluido'
    | 'manifesto_versao'
    | 'prefixo_cards'
    | 'manifestos_ignorados'
  >
>

export type CamposCard = Partial<
  Pick<
    Card,
    | 'titulo'
    | 'tipo'
    | 'descricao'
    | 'marco_id'
    | 'componente_id'
    | 'coluna'
    | 'posicao'
    | 'changelog_linha'
    | 'changelog_dispensado'
    | 'changelog_dispensa_motivo'
  >
> & {
  /** Checklist (até 7 passos de até 120 caracteres); substitui a atual. */
  passos?: string[]
}

export type CamposBug = Partial<Pick<Bug, 'severidade' | 'passos' | 'esperado' | 'obtido' | 'causa'>> & {
  titulo?: string
}

export type NovoProjeto = CamposProjeto & {
  workspace_id: number
  slug: string
  nome: string
  /** Multirepo: os componentes; sem eles, o projeto ganha um só, espelho da pasta. */
  componentes?: (CamposComponente & { nome: string })[]
}

export interface PedidoGravacao {
  caminho: string
  slug: string
  nome: string
  arquivos: NomeArquivo[]
  nova_pasta?: string | null
  git_init?: boolean
  simular?: boolean
  /** Multirepo: grava o componente no .skyle.toml e no bloco do AGENTS.md. */
  componente?: string | null
}

export type CamposMarco = {
  nome?: string
  versao_alvo?: string | null
  ordem?: number
  concluido?: boolean
  atual?: boolean
  versoes_componentes?: Record<string, string>
}

export interface AgenteCadastrado { id: string; nome: string; presenca: boolean; uso: boolean }

export const api = {
  opcionais: (sinal?: AbortSignal) => json<{ ai_memory: boolean }>('GET', '/api/opcionais', { sinal }),
  salvarOpcionais: (ai_memory: boolean) => json<{ ai_memory: boolean }>('PUT', '/api/opcionais', { corpo: { ai_memory } }),
  agentes: (sinal?: AbortSignal) => json<AgenteCadastrado[]>('GET', '/api/agentes', { sinal }),
  cadastrarAgente: (nome: string) => json<AgenteCadastrado>('POST', '/api/agentes', { corpo: { nome } }),
  buscar: (consulta: string, limite = 20, sinal?: AbortSignal) =>
    json<ResultadoBusca>('GET', `/api/busca?q=${encodeURIComponent(consulta)}&limite=${limite}`, { sinal }),
  workspaces: (sinal?: AbortSignal) => json<Workspace[]>('GET', '/api/workspaces', { sinal }),
  criarWorkspace: (campos: Pick<Workspace, 'nome' | 'cor'>) =>
    json<Workspace>('POST', '/api/workspaces', { corpo: campos }),
  editarWorkspace: (id: number, campos: Partial<Pick<Workspace, 'nome' | 'cor' | 'ordem'>>) =>
    json<Workspace>('PATCH', `/api/workspaces/${id}`, { corpo: campos }),
  sobre: (sinal?: AbortSignal) => json<Sobre>('GET', '/api/sobre', { sinal }),
  avisos: (sinal?: AbortSignal) => json<EstadoAvisos>('GET', '/api/avisos', { sinal }),
  salvarAvisos: (config: ConfigAvisos) => json<EstadoAvisos>('PUT', '/api/avisos', { corpo: config }),
  testarAviso: () => json<{ ok: boolean }>('POST', '/api/avisos/teste'),
  versao: (sinal?: AbortSignal) => json<EstadoVersao>('GET', '/api/atualizacao', { sinal }),
  configurarVersao: (preferencias: PreferenciasVersao) =>
    json<EstadoVersao>('PUT', '/api/atualizacao/config', { corpo: preferencias }),
  verificarVersao: () => json<EstadoVersao>('POST', '/api/atualizacao/verificar'),
  atualizarVersao: () => json<EstadoVersao>('POST', '/api/atualizacao/aplicar'),
  integracoes: (sinal?: AbortSignal) => json<Integracoes>('GET', '/api/integracoes', { sinal }),
  fontesDeUso: (sinal?: AbortSignal) => json<FontesUso>('GET', '/api/uso/fontes', { sinal }),
  reimportarFonte: async (fonte: FonteDeUso): Promise<void> => {
    await chamar('POST', `/api/uso/fontes/${fonte}/reimportar`)
  },
  precosDeModelos: (sinal?: AbortSignal) => json<PrecoModelo[]>('GET', '/api/uso/precos', { sinal }),
  salvarPreco: (modelo: string, precos: Omit<PrecoModelo, 'modelo' | 'em_uso'>) =>
    json<PrecoModelo>('PUT', `/api/uso/precos/${encodeURIComponent(modelo)}`, { corpo: precos }),
  consultaDePrecos: (sinal?: AbortSignal) => json<ConsultaPrecos>('GET', '/api/uso/precos/consulta', { sinal }),
  /** `consulta`: "dias=7" ou "desde=...&ate=..." (veja `consultaDoPeriodo`). */
  estatisticas: (slug: string, consulta: string, sinal?: AbortSignal) =>
    json<EstatisticasProjeto>('GET', `/api/projetos/${encodeURIComponent(slug)}/estatisticas?${consulta}`, { sinal }),
  estatisticasGerais: (consulta: string, sinal?: AbortSignal) =>
    json<EstatisticasGerais>('GET', `/api/estatisticas-gerais${consulta ? `?${consulta}` : ''}`, { sinal }),
  exportarEstatisticasGerais: (
    consulta: string,
    formato: FormatoExportacaoEstatisticas,
    secao?: SecaoExportacaoEstatisticas,
    sinal?: AbortSignal,
  ) => {
    if (formato === 'csv' && !secao) throw new Error(t("comum.cliente.secaoEObrigatoriaParaExportarCsv.texto"))
    if (formato === 'zip' && secao) throw new Error(t("comum.cliente.secaoNaoDeveSerInformadaParaExportarZip.texto"))
    const parametros = new URLSearchParams(consulta)
    if (secao) parametros.set('secao', secao)
    parametros.set('formato', formato)
    return chamar('GET', `/api/estatisticas-gerais/exportar?${parametros.toString()}`, { sinal })
  },
  usoDoCard: (cardId: number, sinal?: AbortSignal) => json<UsoDoCard>('GET', `/api/cards/${cardId}/uso`, { sinal }),
  usoPorProjeto: (consulta: string, sinal?: AbortSignal) =>
    json<VisaoGeralUso>('GET', `/api/uso/projetos?${consulta}`, { sinal }),
  insights: (filtros: { workspace_id?: number; projeto?: string; card_id?: number; limite?: number }, sinal?: AbortSignal) => {
    const parametros = new URLSearchParams()
    Object.entries(filtros).forEach(([chave, valor]) => {
      if (valor !== undefined) parametros.set(chave, String(valor))
    })
    return json<Insight[]>('GET', `/api/insights?${parametros.toString()}`, { sinal })
  },
  entenderInsight: async (id: number) => {
    await chamar('POST', `/api/insights/${id}/entendi`)
  },
  ignorarTipoDeInsight: async (id: number) => {
    await chamar('POST', `/api/insights/${id}/ignorar`)
  },
  insightsIgnorados: (sinal?: AbortSignal) => json<InsightIgnorado[]>('GET', '/api/insights/ignorados', { sinal }),
  voltarAMostrarInsight: async (id: number) => {
    await chamar('DELETE', `/api/insights/ignorados/${id}`)
  },
  limiaresDeInsights: (sinal?: AbortSignal) => json<LimiarInsight[]>('GET', '/api/insights/limiares', { sinal }),
  salvarLimiaresDeInsights: (valores: Record<string, number>) =>
    json<LimiarInsight[]>('PUT', '/api/insights/limiares', { corpo: { valores } }),
  /** `consulta`: a mesma da aba Estatísticas ("dias=7" ou "desde=...&ate=..."). */
  resumoParaAnalise: (projeto: string, consulta: string) =>
    json<{ texto: string }>('GET', `/api/insights/resumo?projeto=${encodeURIComponent(projeto)}&${consulta}`),
  sessao: (hash: string, sinal?: AbortSignal) =>
    json<SessaoDetalhe>('GET', `/api/sessoes/${encodeURIComponent(hash)}`, { sinal }),
  usoDaSemana: (workspaceId: number, sinal?: AbortSignal) =>
    json<UsoDaSemana>('GET', `/api/workspaces/${workspaceId}/uso-semana`, { sinal }),
  salvarIntegracao: (provedor: ProvedorGit, campos: { token: string; url?: string }) =>
    json<Integracoes>('PUT', `/api/integracoes/${provedor}`, { corpo: campos }),
  removerIntegracao: (provedor: ProvedorGit) => json<Integracoes>('DELETE', `/api/integracoes/${provedor}`),
  testarIntegracao: (provedor: ProvedorGit) =>
    json<{ ok: boolean; mensagem: string }>('POST', `/api/integracoes/${provedor}/testar`),
  atividade: (workspaceId: number, limite: number, sinal?: AbortSignal) =>
    json<EventoDoWorkspace[]>('GET', `/api/workspaces/${workspaceId}/eventos?limite=${limite}`, { sinal }),
  feedAtividade: (consulta: ConsultaAtividade, sinal?: AbortSignal) => {
    const parametros = new URLSearchParams()
    Object.entries(consulta).forEach(([chave, valor]) => {
      if (valor !== undefined && valor !== '') parametros.set(chave, String(valor))
    })
    return json<PaginaAtividade>('GET', `/api/atividade?${parametros.toString()}`, { sinal })
  },
  semearCursorAtividade: (sinal?: AbortSignal) =>
    json<PaginaAtividade>('GET', '/api/atividade?semente_cursor=true', { sinal }),
  atividadeDesde: (aposId: number, sinal?: AbortSignal) =>
    json<PaginaAtividade>('GET', `/api/atividade?apos_id=${aposId}&limite=100`, { sinal }),
  eventosDesde: (workspaceId: number, desde: number, sinal?: AbortSignal) =>
    json<EventoDoWorkspace[]>(
      'GET',
      `/api/workspaces/${workspaceId}/eventos?desde=${desde}&limite=200`,
      { sinal },
    ),
  presencas: (workspaceId: number, sinal?: AbortSignal) =>
    json<PresencaAgente[]>('GET', `/api/workspaces/${workspaceId}/presencas`, { sinal }),
  rotacionarToken: () => json<{ token: string }>('POST', '/api/token/rotacionar'),
  statusAgentes: (sinal?: AbortSignal) => json<StatusAgentes>('GET', '/api/agentes/status', { sinal }),
  aguardando: (workspaceId: number, sinal?: AbortSignal) =>
    json<Aguardando[]>('GET', `/api/workspaces/${workspaceId}/aguardando`, { sinal }),
  versoesRecentes: (workspaceId: number, dias = 7, sinal?: AbortSignal) =>
    json<VersaoRecente[]>('GET', `/api/workspaces/${workspaceId}/versoes-recentes?dias=${dias}`, { sinal }),
  reabrirCard: (id: number, motivo: string, motivos: MotivoRapido[] = []) =>
    json<Card>('POST', `/api/cards/${id}/reabrir`, { corpo: { motivo, motivos } }),
  desfazerRevisao: (slug: string, cards: number[]) =>
    json<{ devolvidos: number[] }>('POST', `${p(slug)}/desfazer-revisao`, { corpo: { cards } }),
  concluirEmTestes: (slug: string, cards: number[]) =>
    json<{ concluidos: number[] }>('POST', `${p(slug)}/concluir-em-testes`, { corpo: { cards } }),
  dispensarSugestaoMarco: async (id: number) => {
    await chamar('POST', `/api/marcos/${id}/dispensar-sugestao`)
  },

  projetos: (workspaceId: number, sinal?: AbortSignal) =>
    json<ProjetoComIlha[]>('GET', `/api/projetos?workspace_id=${workspaceId}`, { sinal }),
  criarProjeto: (campos: NovoProjeto) => json<ProjetoComIlha>('POST', '/api/projetos', { corpo: campos }),
  excluirProjeto: async (slug: string) => {
    await chamar('DELETE', p(slug))
  },
  resumo: (slug: string, sinal?: AbortSignal) => json<Resumo>('GET', `${p(slug)}/resumo`, { sinal }),
  editarProjeto: (slug: string, campos: CamposProjeto) =>
    json<ProjetoComIlha>('PATCH', p(slug), { corpo: campos }),

  cards: (slug: string, sinal?: AbortSignal) => json<Card[]>('GET', `${p(slug)}/cards`, { sinal }),
  criarCard: (slug: string, campos: CamposCard & { titulo: string }) =>
    json<Card>('POST', `${p(slug)}/cards`, { corpo: campos }),
  editarCard: (id: number, campos: CamposCard) => json<Card>('PATCH', `/api/cards/${id}`, { corpo: campos }),
  excluirCard: async (id: number) => {
    await chamar('DELETE', `/api/cards/${id}`)
  },

  bugs: (slug: string, sinal?: AbortSignal) => json<Bug[]>('GET', `${p(slug)}/bugs`, { sinal }),
  criarBug: (slug: string, campos: CamposBug & { titulo: string }) =>
    json<Bug>('POST', `${p(slug)}/bugs`, { corpo: campos }),
  editarBug: (cardId: number, campos: CamposBug) =>
    json<Bug>('PATCH', `/api/bugs/${cardId}`, { corpo: campos }),
  anexar: (cardId: number, arquivo: Blob, nome: string) => {
    const formulario = new FormData()
    formulario.append('arquivo', arquivo, nome)
    return json<Anexo>('POST', `/api/cards/${cardId}/anexos`, { formulario })
  },
  imagemDoAnexo: async (id: number, sinal?: AbortSignal) =>
    (await chamar('GET', `/api/anexos/${id}`, { sinal })).blob(),

  backup: (sinal?: AbortSignal) => json<EstadoBackup>('GET', '/api/backup', { sinal }),
  salvarConfigBackup: (campos: ConfigBackup) => json<EstadoBackup>('PUT', '/api/backup/config', { corpo: campos }),
  fazerBackup: () => json<EstadoBackup>('POST', '/api/backup/agora'),
  removerBackupsAntigos: (arquivos: BackupAntigo[]) =>
    json<ResultadoRemocaoBackupsAntigos>('POST', '/api/backup/desenvolvimento/remover', {
      corpo: { confirmar: true, arquivos },
    }),
  baixarBackup: async (nome: string) =>
    (await chamar('GET', `/api/backup/pacotes/${encodeURIComponent(nome)}`)).blob(),
  restaurarBackup: (nome: string, senha?: string) =>
    json<Restaurado>('POST', '/api/backup/restaurar', { corpo: senha ? { nome, senha } : { nome } }),
  restaurarBackupEnviado: (arquivo: File, senha?: string) => {
    const formulario = new FormData()
    formulario.append('arquivo', arquivo, arquivo.name)
    if (senha) formulario.append('senha', senha)
    return json<Restaurado>('POST', '/api/backup/restaurar/envio', { formulario })
  },

  desktop: (sinal?: AbortSignal) => json<EstadoDesktop>('GET', '/api/desktop', { sinal }),
  salvarPastasDesktop: (pastas: PastasDesktop) =>
    json<EstadoDesktop>('PUT', '/api/desktop/pastas', { corpo: pastas }),
  reiniciarDesktop: () => json<{ ok: boolean }>('POST', '/api/desktop/reiniciar'),
  importarNoDesktop: (arquivo: File, senha?: string, tokenAntigo?: string) => {
    const formulario = new FormData()
    formulario.append('arquivo', arquivo, arquivo.name)
    if (senha) formulario.append('senha', senha)
    if (tokenAntigo) formulario.append('token_antigo', tokenAntigo)
    return json<ResumoImportacao>('POST', '/api/desktop/importar', { formulario })
  },

  eventos: (slug: string, cardId: number, sinal?: AbortSignal) =>
    json<Evento[]>('GET', `${p(slug)}/eventos?card_id=${cardId}`, { sinal }),

  changelog: (slug: string, sinal?: AbortSignal, componente?: number | null) =>
    json<Changelog>('GET', `${p(slug)}/changelog${componente ? `?componente=${componente}` : ''}`, { sinal }),
  varrerProjeto: (slug: string) =>
    json<{ ligacoes: number; selo: string }>('POST', `${p(slug)}/varredura`),
  verificacao: (slug: string, sinal?: AbortSignal) =>
    json<ResultadoVerificacao>('GET', `${p(slug)}/verificacao`, { sinal }),
  commits: (slug: string, pagina: number, sinal?: AbortSignal, componente?: number | null) =>
    json<CommitsProjeto>(
      'GET',
      `${p(slug)}/commits?pagina=${pagina}${componente ? `&componente=${componente}` : ''}`,
      { sinal },
    ),
  commitsDoCard: (cardId: number, sinal?: AbortSignal) =>
    json<CommitDoCard[]>('GET', `/api/cards/${cardId}/commits`, { sinal }),

  pastas: (caminho: string, sinal?: AbortSignal) =>
    json<ListagemPastas>('GET', `/api/pastas?caminho=${encodeURIComponent(caminho)}`, { sinal }),
  detectar: (caminho: string, sinal?: AbortSignal) =>
    json<Deteccao>('POST', '/api/pastas/detectar', { corpo: { caminho }, sinal }),
  gravar: (pedido: PedidoGravacao) =>
    json<ResultadoGravacao>('POST', '/api/pastas/gravar', { corpo: pedido }),

  componentes: (slug: string, sinal?: AbortSignal) =>
    json<Componente[]>('GET', `${p(slug)}/componentes`, { sinal }),
  criarComponente: (slug: string, campos: CamposComponente & { nome: string }) =>
    json<Componente>('POST', `${p(slug)}/componentes`, { corpo: campos }),
  editarComponente: (id: number, campos: CamposComponente) =>
    json<Componente>('PATCH', `/api/componentes/${id}`, { corpo: campos }),
  removerComponente: async (id: number) => {
    await chamar('DELETE', `/api/componentes/${id}`)
  },
  ordenarComponentes: (slug: string, ids: number[]) =>
    json<Componente[]>('PUT', `${p(slug)}/componentes/ordem`, { corpo: { ids } }),

  marcos: (slug: string, sinal?: AbortSignal) => json<Marco[]>('GET', `${p(slug)}/marcos`, { sinal }),
  criarMarco: (slug: string, campos: { nome: string; versao_alvo?: string | null }) =>
    json<Marco>('POST', `${p(slug)}/marcos`, { corpo: campos }),
  editarMarco: (id: number, campos: CamposMarco) =>
    json<Marco>('PATCH', `/api/marcos/${id}`, { corpo: campos }),
}
