// SPDX-License-Identifier: AGPL-3.0-or-later
import { t, mensagensDinamicas } from './i18n/idioma.ts'
// Roteamento mínimo pela URL: "/" (início), "/revisar", "/projetos/<slug>/<aba>",
// "/estatisticas" (workspace ou Skyle inteiro), "/configuracoes/<seção>" e "/sessoes/<hash>".
// O backend devolve o index.html para essas rotas, então o link funciona direto.

import { useCallback, useEffect, useRef, useState } from 'react'

export const ABAS = mensagensDinamicas(() => ([
  { id: 'visao-geral', nome: t("comum.rotas.visaoGeral.texto") },
  { id: 'kanban', nome: t("comum.rotas.kanban.texto") },
  { id: 'bugs', nome: t("comum.rotas.bugs.texto") },
  { id: 'changelog', nome: t("comum.changelog.texto") },
  { id: 'commits', nome: t("comum.commits.texto") },
  { id: 'estatisticas', nome: t("comum.estatisticas.texto") },
  { id: 'configuracoes', nome: t("comum.configuracoes.texto") },
] as const))

export type Aba = (typeof ABAS)[number]['id']

/** Seções das configurações, agrupadas para a navegação lateral. */
export const SECOES_CONFIG = mensagensDinamicas(() => ([
  { id: 'aparencia', nome: t("comum.rotas.aparencia.texto"), grupo: 'geral', descricao: t("comum.rotas.escolhaComoOSkyleApareceNesteNavegador.texto") },
  { id: 'notificacoes', nome: t("comum.rotas.notificacoes.texto"), grupo: 'geral', descricao: t("comum.rotas.escolhaQuandoOSkyleAvisaVoce.texto") },
  { id: 'sobre', nome: t("comum.rotas.sobre.texto"), grupo: 'geral', descricao: t("comum.rotas.consulteAVersaoEOsCaminhosDestaInstalacao.texto") },
  { id: 'atualizacoes', nome: t("comum.rotas.atualizacoes.texto"), grupo: 'geral', descricao: t("comum.rotas.verifiqueVersoesNovasECanal.texto") },
  { id: 'workspaces', nome: t("comum.workspaces.texto"), grupo: 'workspaces', descricao: t("comum.rotas.organizeOsEspacosDeTrabalhoExibidosNaPaginaInicial.texto") },
  { id: 'agentes', nome: t("comum.rotas.agentes.texto"), grupo: 'agentes', descricao: t("comum.rotas.confiraAConexaoEPrepareOsHooksDoClaude.texto") },
  { id: 'github', nome: 'GitHub', grupo: 'integracoes', descricao: t("comum.rotas.configureOAcessoDeLeituraAosRepositoriosDoGithub.texto") },
  { id: 'gitlab', nome: 'GitLab', grupo: 'integracoes', descricao: t("comum.rotas.configureOAcessoDeLeituraAosRepositoriosDoGitlab.texto") },
  { id: 'pastas', nome: t("comum.rotas.pastas.texto"), grupo: 'dados', descricao: t("comum.rotas.escolhaAsPastasDosProjetosDasFontesDeUso.texto") },
  { id: 'backup', nome: t("comum.backup.texto"), grupo: 'dados', descricao: t("comum.rotas.definaOsPacotesDeBackupEGerencieCopiasLocais.texto") },
  { id: 'uso', nome: t("comum.rotas.fontesDeUso.texto"), grupo: 'dados', descricao: t("comum.rotas.vejaDeOndeVemOsRegistrosDeUsoE.texto") },
  { id: 'precos', nome: t("comum.rotas.precos.texto"), grupo: 'dados', descricao: t("comum.rotas.reviseOsPrecosUsadosNoCustoEquivalenteEmApi.texto") },
  { id: 'insights', nome: t("comum.rotas.limiaresDosInsights.texto"), grupo: 'dados', descricao: t("comum.rotas.ajusteOsLimitesQueGeramAlertasDeUso.texto") },
  { id: 'token', nome: t("comum.tokenDeAcesso.texto"), grupo: 'seguranca', descricao: t("comum.rotas.gerencieACredencialLocalDaApiDoMcpE.texto") },
] as const))

export const GRUPOS_CONFIG = mensagensDinamicas(() => ([
  { id: 'geral', nome: t("comum.rotas.geral.texto") },
  { id: 'workspaces', nome: t("comum.workspaces.texto") },
  { id: 'agentes', nome: t("comum.rotas.agentes.texto") },
  { id: 'integracoes', nome: t("comum.rotas.integracoes.texto") },
  { id: 'dados', nome: t("comum.rotas.dados.texto") },
  { id: 'seguranca', nome: t("comum.rotas.seguranca.texto") },
] as const))

export type SecaoConfig = (typeof SECOES_CONFIG)[number]['id']

export type Rota =
  | { tela: 'inicio' }
  | { tela: 'revisar' }
  | { tela: 'atividade'; projeto?: string }
  | { tela: 'estatisticas'; escopo: 'workspace' | 'todos' }
  | { tela: 'projeto'; slug: string; aba: Aba; card_id?: number }
  | { tela: 'configuracoes'; secao: SecaoConfig | null }
  | { tela: 'sessao'; hash: string }

type ProtecaoNavegacao = (destino: Rota) => boolean
let protegerNavegacao: ProtecaoNavegacao | null = null

/** Instala uma confirmação temporária para mudanças de rota com rascunhos pendentes. */
export function registrarProtecaoNavegacao(protecao: ProtecaoNavegacao): () => void {
  protegerNavegacao = protecao
  return () => {
    if (protegerNavegacao === protecao) protegerNavegacao = null
  }
}

const IDS_ABAS = new Set<string>(ABAS.map((aba) => aba.id))
const IDS_SECOES = new Set<string>(SECOES_CONFIG.map((secao) => secao.id))

export function lerRota(caminho: string): Rota {
  const [pathname, busca = ''] = caminho.split('?', 2)
  const parametros = new URLSearchParams(busca)
  const partes = pathname.split('/').filter(Boolean).map(decodeURIComponent)
  if (partes[0] === 'projetos' && partes[1]) {
    const aba = partes[2] && IDS_ABAS.has(partes[2]) ? (partes[2] as Aba) : 'visao-geral'
    const cardId = Number(parametros.get('card_id'))
    return Number.isSafeInteger(cardId) && cardId > 0
      ? { tela: 'projeto', slug: partes[1], aba, card_id: cardId }
      : { tela: 'projeto', slug: partes[1], aba }
  }
  if (partes[0] === 'configuracoes') {
    // A rota antiga continua válida como entrada para o formulário do GitHub.
    const id = partes[1] === 'integracoes' ? 'github' : partes[1]
    const secao = id && IDS_SECOES.has(id) ? (id as SecaoConfig) : 'aparencia'
    return { tela: 'configuracoes', secao }
  }
  if (partes[0] === 'sessoes' && partes[1] && /^[0-9a-f]{64}$/.test(partes[1])) {
    return { tela: 'sessao', hash: partes[1] }
  }
  if (partes[0] === 'revisar') return { tela: 'revisar' }
  if (partes[0] === 'atividade') {
    const projeto = parametros.get('projeto')
    return projeto ? { tela: 'atividade', projeto } : { tela: 'atividade' }
  }
  if (partes[0] === 'estatisticas') {
    return { tela: 'estatisticas', escopo: parametros.get('escopo') === 'todos' ? 'todos' : 'workspace' }
  }
  return { tela: 'inicio' }
}

export function caminhoDe(rota: Rota): string {
  if (rota.tela === 'inicio') return '/'
  if (rota.tela === 'revisar') return '/revisar'
  if (rota.tela === 'atividade') {
    const busca = rota.projeto ? `?${new URLSearchParams({ projeto: rota.projeto }).toString()}` : ''
    return `/atividade${busca}`
  }
  if (rota.tela === 'estatisticas') return rota.escopo === 'todos' ? '/estatisticas?escopo=todos' : '/estatisticas'
  if (rota.tela === 'configuracoes') return rota.secao ? `/configuracoes/${rota.secao}` : '/configuracoes'
  if (rota.tela === 'sessao') return `/sessoes/${rota.hash}`
  const base = `/projetos/${encodeURIComponent(rota.slug)}`
  const caminho = rota.aba === 'visao-geral' ? base : `${base}/${rota.aba}`
  return rota.card_id ? `${caminho}?${new URLSearchParams({ card_id: String(rota.card_id) })}` : caminho
}

export function indiceDaAba(aba: Aba): number {
  return ABAS.findIndex((item) => item.id === aba)
}

export function idDoPainel(aba: Aba): string {
  return `painel-${aba}`
}

/** Rota atual e função para navegar (com histórico do navegador). */
export function useRota(): [Rota, (rota: Rota) => void] {
  const [rota, setRota] = useState<Rota>(() => lerRota(`${window.location.pathname}${window.location.search}`))
  const rotaAtual = useRef(rota)

  useEffect(() => {
    const aoVoltar = () => {
      const destino = lerRota(`${window.location.pathname}${window.location.search}`)
      if (caminhoDe(destino) !== caminhoDe(rotaAtual.current) && protegerNavegacao && !protegerNavegacao(destino)) {
        window.history.pushState(null, '', caminhoDe(rotaAtual.current))
        return
      }
      rotaAtual.current = destino
      setRota(destino)
    }
    window.addEventListener('popstate', aoVoltar)
    return () => window.removeEventListener('popstate', aoVoltar)
  }, [])

  const irPara = useCallback((destino: Rota) => {
    const caminho = caminhoDe(destino)
    if (caminho !== `${window.location.pathname}${window.location.search}`) {
      if (protegerNavegacao && !protegerNavegacao(destino)) return
      window.history.pushState(null, '', caminho)
    }
    rotaAtual.current = destino
    setRota(destino)
  }, [])

  return [rota, irPara]
}
