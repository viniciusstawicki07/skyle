// SPDX-License-Identifier: AGPL-3.0-or-later
import { t } from '../../i18n/idioma.ts'
// Visão geral do uso (Configurações > Fontes de uso): tokens por tipo e custo
// equivalente de cada projeto no período, com a linha "fora dos projetos" (sessões em
// pastas que ainda não são projetos no Skyle) e a soma de cada tipo.

import { useState } from 'react'
import { api } from '../../api/cliente.ts'
import type { TokensUso, VisaoGeralUso } from '../../api/tipos.ts'
import { useRecurso } from '../../api/useRecurso.ts'
import { FiltroPeriodo } from '../../componentes/FiltroPeriodo.tsx'
import { AvisoCusto } from '../../componentes/TokensPorTipo.tsx'
import { TIPOS_TABELA, consultaDoPeriodo, custoEmDolares, tokensCompletos, tokensCurtos, type EscolhaPeriodo } from '../../util/uso.ts'

const buscar = (consulta: string, sinal: AbortSignal): Promise<VisaoGeralUso> => api.usoPorProjeto(consulta, sinal)

function Celulas({ tokens }: { tokens: TokensUso }) {
  return (
    <>
      {TIPOS_TABELA.map((tipo) => (
        <td key={tipo.campo} title={tokensCompletos(tokens[tipo.campo])}>
          {tokensCurtos(tokens[tipo.campo])}
        </td>
      ))}
      <td>
        {tokens.mensagens === 0 ? '—' : custoEmDolares(tokens.custo)}
        {tokens.tokens_sem_preco > 0 && (
          <span className="tabela-uso__nota">{t("frases.usoPorProjeto.semPreco", { tokensCurtostokenssempreco: tokensCurtos(tokens.tokens_sem_preco) })}</span>
        )}
      </td>
    </>
  )
}

export function UsoPorProjeto() {
  const [escolha, setEscolha] = useState<EscolhaPeriodo>({ tipo: 'dias', dias: 30 })
  const consulta = consultaDoPeriodo(escolha)
  const [recurso] = useRecurso(consulta, buscar)
  const fora = recurso.estado === 'pronto' ? recurso.dados.projetos.find((linha) => linha.slug === null) : undefined

  return (
    <section className="uso-por-projeto" aria-labelledby="titulo-uso-por-projeto">
      <h3 id="titulo-uso-por-projeto" className="fontes-uso__subtitulo">
        {t("configuracoes.usoPorProjeto.usoPorProjeto.texto")}</h3>
      <FiltroPeriodo escolha={escolha} aoMudar={setEscolha} />
      <AvisoCusto />
      {recurso.estado === 'carregando' && <p className="texto-apoio">{t("comum.somandoOsTokens.texto")}</p>}
      {recurso.estado === 'erro' && <p className="aviso-erro">{t("configuracoes.usoPorProjeto.naoFoiPossivelLerOUsoPorProjeto.texto")}</p>}
      {recurso.estado === 'pronto' && recurso.dados.projetos.length === 0 && (
        <p className="texto-apoio">{t("configuracoes.usoPorProjeto.nenhumUsoNoPeriodo.texto")}</p>
      )}
      {recurso.estado === 'pronto' && recurso.dados.projetos.length > 0 && (
        <>
          {fora && (
            <p className="aviso-historico" role="note">{t("frases.usoPorProjeto.tokensDeSaidaVieramDePastasQueAinda", { tokensCurtossaida: tokensCurtos(fora.tokens.saida) })}</p>
          )}
          <div className="tabela-rolavel">
            <table className="tabela-uso">
              <caption>{t("configuracoes.usoPorProjeto.tokensECustoEquivalentePorProjeto.texto")}</caption>
              <thead>
                <tr>
                  <th scope="col">{t("comum.projeto.texto")}</th>
                  {TIPOS_TABELA.map((tipo) => (
                    <th key={tipo.campo} scope="col">
                      {tipo.nome}
                    </th>
                  ))}
                  <th scope="col">{t("comum.custoEquivalenteEmApi.texto")}</th>
                  <th scope="col">{t("configuracoes.usoPorProjeto.consolidacoesDoAiMemory.texto")}</th>
                </tr>
              </thead>
              <tbody>
                {recurso.dados.projetos.map((linha) => (
                  <tr key={linha.slug ?? 'fora'} className={linha.slug === null ? 'tabela-uso__fora' : undefined}>
                    <th scope="row">
                      {linha.nome}
                      {linha.workspace && <span className="tabela-uso__nota">{linha.workspace}</span>}
                    </th>
                    <Celulas tokens={linha.tokens} />
                    <td>{linha.ai_memory_chamadas}</td>
                  </tr>
                ))}
              </tbody>
              <tfoot>
                <tr>
                  <th scope="row">{t("configuracoes.usoPorProjeto.somaDeCadaTipo.texto")}</th>
                  <Celulas tokens={recurso.dados.total} />
                  <td>{recurso.dados.projetos.reduce((soma, linha) => soma + linha.ai_memory_chamadas, 0)}</td>
                </tr>
              </tfoot>
            </table>
          </div>
        </>
      )}
    </section>
  )
}
