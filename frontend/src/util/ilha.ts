// SPDX-License-Identifier: AGPL-3.0-or-later
import { t, mensagensDinamicas } from '../i18n/idioma.ts'
// Traduz o estado da ilha vindo da API (regras derivadas no backend) para as
// props do componente Island e para os rótulos da interface.

import type { Atividade, EstadoIlha, PresencaAgente, Resumo, TipoProjeto } from '../api/tipos.ts'
import { presencasDoProjeto } from './presenca.ts'

export type Calor = 'hot' | 'warm' | 'cold'
export type Estagio = 1 | 2 | 3
/** 0 pinheiros, 1 árvores redondas e moinho, 2 casinha com chaminé e plantação (fase 24). */
export type VarianteIlha = 0 | 1 | 2

export interface PropsIlha {
  stage: Estagio
  heat: Calor
  bug: boolean
  kind: TipoProjeto
  variante: VarianteIlha
  agente: string | null
}

const CALOR: Record<Atividade, Calor> = {
  ativo: 'hot',
  pouco_movimento: 'warm',
  parado: 'cold',
}

/** Cor do ponto de atividade (tokens de estado). */
export const COR_ATIVIDADE: Record<Atividade, string> = {
  ativo: 'var(--sk-active)',
  pouco_movimento: 'var(--sk-warning)',
  parado: 'var(--sk-stale)',
}

export const NOME_ATIVIDADE: Record<Atividade, string> = mensagensDinamicas(() => ({
  ativo: t("comum.ativo.texto"),
  pouco_movimento: t("comum.poucoMovimento.texto"),
  parado: t("comum.ilha.parado.texto"),
}))

/** Cor principal de cada tipo de projeto (a face clara dos prédios da ilha). */
export const COR_TIPO: Record<TipoProjeto, string> = {
  web: '#2BB7A8',
  mobile: '#4C8DF6',
  desktop: '#8B7CF6',
  reverse: '#5A6B80',
  infra: '#3F6680',
  jogo: '#D27650',
}

/** Tipos de projeto na ordem dos seletores (cadastro, Configurações e componentes). */
export const OPCOES_TIPO: { valor: TipoProjeto; nome: string }[] = mensagensDinamicas(() => ([
  { valor: 'web', nome: t("comum.web.texto") },
  { valor: 'mobile', nome: t("comum.mobile.texto") },
  { valor: 'desktop', nome: t("comum.desktop.texto") },
  { valor: 'reverse', nome: t("comum.engenhariaReversa.texto") },
  { valor: 'infra', nome: t("comum.infra.texto") },
  { valor: 'jogo', nome: t("comum.jogo.texto") },
]))

/** Variantes da ilha, na ordem do valor gravado. */
export const OPCOES_VARIANTE: { valor: VarianteIlha; nome: string }[] = mensagensDinamicas(() => ([
  { valor: 0, nome: t("comum.ilha.pinheiros.texto") },
  { valor: 1, nome: t("comum.ilha.arvoresEMoinho.texto") },
  { valor: 2, nome: t("comum.ilha.casinhaEPlantacao.texto") },
]))

/** Variante padrão: sai do id do projeto, sempre a mesma para o mesmo projeto. */
export function varianteDoProjeto(projeto: { id: number; variante_ilha?: number | null }): VarianteIlha {
  const escolhida = projeto.variante_ilha
  if (escolhida === 0 || escolhida === 1 || escolhida === 2) return escolhida
  return (Math.abs(Math.trunc(projeto.id)) % 3) as VarianteIlha
}

export function propsDaIlha(
  ilha: EstadoIlha,
  tipo: TipoProjeto,
  extras: { variante?: VarianteIlha; agente?: string | null } = {},
): PropsIlha {
  return {
    stage: ilha.estagio,
    heat: CALOR[ilha.atividade],
    bug: ilha.farol_bug,
    kind: tipo,
    variante: extras.variante ?? 0,
    agente: extras.agente ?? null,
  }
}

/** Tarefas ativas: o que ainda não chegou em "Em testes". */
export function tarefasAtivas(resumo: Resumo): number {
  return resumo.colunas.todo + resumo.colunas.doing
}

export function porcentagem(progresso: number | null): number {
  return Math.round((progresso ?? 0) * 100)
}

/** Agente com sessão ativa no projeto agora (a presença que já existe), para as faíscas. */
export function agenteTrabalhando(presencas: PresencaAgente[], projetoId: number): string | null {
  const ativas = presencasDoProjeto(presencas, projetoId).filter((item) => item.ativa)
  return ativas.length > 0 ? ativas[0].agente : null
}
