// SPDX-License-Identifier: AGPL-3.0-or-later
// Textos do vídeo em português e em inglês (mesma animação nas duas versões). A interface
// que aparece na tela é o próprio app, no idioma da versão, com os dados fictícios do modo
// demonstração.

export type Idioma = 'pt' | 'en'

export interface Textos {
  comandoGancho: string
  linha1: string
  linha2: string
  ilhas: string
  agente: [string, string]
  revisar: string
  bug: string
  corrigido: string
  numeros: [string, string, string]
  duelo: string
  local: string
  localSub: string
  aviso: { titulo: string; texto: string }
  backup: string
  agentes: string
  licenca: string
  /** Projetos fictícios acrescentados ao modo demonstração para o mapa ter mais ilhas. */
  projetosExtras: Array<{ nome: string; slug: string; tipo: 'infra' | 'jogo'; versao: string }>
}

const pt: Textos = {
  comandoGancho: 'skyle_done(#42)',
  linha1: 'Seus agentes de IA trabalham.',
  linha2: 'O Skyle mostra onde cada projeto parou.',
  ilhas: 'Cada projeto, uma ilha.',
  agente: ['Cada chamada do MCP', 'move o card.'],
  revisar: 'Você só revisa.',
  bug: 'Bug? O farol acende.',
  corrigido: 'Corrigido.',
  numeros: ['Tokens.', 'Tempo.', 'Custo.'],
  duelo: 'Claude × Codex',
  local: '100% local',
  localSub: 'No seu computador, em 127.0.0.1.',
  aviso: { titulo: 'Card #4 em testes', texto: 'Horizonte Studio · pronto para revisar' },
  backup: 'Backup',
  agentes: 'Claude Code, Codex e outros agentes pelo MCP.',
  licenca: 'Open source · AGPL-3.0',
  projetosExtras: [
    { nome: 'Farol Norte', slug: 'farol-norte', tipo: 'infra', versao: '2.1.0' },
    { nome: 'Pixel Arena', slug: 'pixel-arena', tipo: 'jogo', versao: '0.3.0' },
  ],
}

const en: Textos = {
  comandoGancho: 'skyle_done(#42)',
  linha1: 'Your AI agents do the work.',
  linha2: 'Skyle shows where every project left off.',
  ilhas: 'Every project, an island.',
  agente: ['Every MCP call', 'moves the card.'],
  revisar: 'You just review.',
  bug: 'A bug? The beacon lights up.',
  corrigido: 'Fixed.',
  numeros: ['Tokens.', 'Time.', 'Cost.'],
  duelo: 'Claude × Codex',
  local: '100% local',
  localSub: 'On your computer, at 127.0.0.1.',
  aviso: { titulo: 'Card #4 in testing', texto: 'Horizonte Studio · ready for review' },
  backup: 'Backup',
  agentes: 'Claude Code, Codex and other agents over MCP.',
  licenca: 'Open source · AGPL-3.0',
  projetosExtras: pt.projetosExtras,
}

export const TEXTOS: Record<Idioma, Textos> = { pt, en }
