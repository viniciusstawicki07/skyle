// SPDX-License-Identifier: AGPL-3.0-or-later
import { t, mensagensDinamicas } from '../i18n/idioma.ts'
// Insights de uso (fase 14): regras do servidor sobre os tokens, sem IA. Cada item
// mostra severidade, título, o número que disparou, a explicação, a ação sugerida,
// o link para os dados e os botões "Entendi" e "Ignorar este tipo".

import { useState } from 'react'
import { api } from '../api/cliente.ts'
import type { Insight, LinkInsight, SeveridadeInsight } from '../api/tipos.ts'

const NOME_SEVERIDADE: Record<SeveridadeInsight, string> = mensagensDinamicas(() => ({
  alerta: t("comum.alerta.texto"),
  atencao: t("comum.atencao.texto"),
  info: t("comum.info.texto"),
}))

const TEXTO_LINK: Record<LinkInsight['tipo'], string> = mensagensDinamicas(() => ({
  estatisticas: t("componentes.painelInsights.verEstatisticas.texto"),
  card: t("componentes.painelInsights.abrirCard.texto"),
  sessao: t("componentes.painelInsights.abrirSessao.texto"),
  uso_projetos: t("componentes.painelInsights.verUsoPorProjeto.texto"),
  adicionar_projeto: t("comum.adicionarProjeto.texto"),
}))

function linkDoInsight(insight: Insight): LinkInsight | null {
  return 'tipo' in insight.link ? (insight.link as LinkInsight) : null
}

export function SeloSeveridade({ severidade }: { severidade: SeveridadeInsight }) {
  return (
    <span className={`selo-insight selo-insight--${severidade}`}>
      <span className="selo-insight__ponto" aria-hidden="true" />
      {NOME_SEVERIDADE[severidade]}
    </span>
  )
}

interface ItemProps {
  insight: Insight
  compacto: boolean
  mostrarProjeto: boolean
  aoAbrirLink: (link: LinkInsight) => void
  aoAlterar: () => void
}

function ItemInsight({ insight, compacto, mostrarProjeto, aoAbrirLink, aoAlterar }: ItemProps) {
  const [ocupado, setOcupado] = useState(false)
  const [erro, setErro] = useState<string | null>(null)
  const link = linkDoInsight(insight)
  const agir = async (acao: () => Promise<void>) => {
    setOcupado(true)
    setErro(null)
    try {
      await acao()
      aoAlterar()
    } catch (falha) {
      setErro(falha instanceof Error ? falha.message : t("comum.naoFoiPossivelSalvar.texto"))
    } finally {
      setOcupado(false)
    }
  }
  const ondeEsta = mostrarProjeto ? (insight.projeto_nome ?? t("comum.foraDosProjetos.texto")) : null
  return (
    <li className={`insight insight--${insight.severidade}`}>
      <div className="insight__topo">
        <SeloSeveridade severidade={insight.severidade} />
        <span className="insight__titulo">{insight.titulo}</span>
        <span className="insight__valor mono">{insight.valor}</span>
      </div>
      {ondeEsta && <div className="texto-apoio insight__onde">{ondeEsta}</div>}
      {!compacto && <p className="insight__explicacao">{insight.explicacao}</p>}
      <p className="insight__acao">
        <span className="insight__acao-rotulo">{t("componentes.painelInsights.sugestao.texto")}</span> {insight.acao}
      </p>
      <div className="insight__botoes">
        {link && (
          <button type="button" className="link-texto" onClick={() => aoAbrirLink(link)}>
            {TEXTO_LINK[link.tipo]}
          </button>
        )}
        {!compacto && (
          <>
            <button
              type="button"
              className="botao-claro botao-claro--pequeno"
              disabled={ocupado}
              onClick={() => void agir(() => api.entenderInsight(insight.id))}
              title={t("componentes.painelInsights.escondeAteACondicaoPiorar.texto")}
            >
              {t("componentes.painelInsights.entendi.texto")}</button>
            <button
              type="button"
              className="botao-claro botao-claro--pequeno"
              disabled={ocupado}
              onClick={() => void agir(() => api.ignorarTipoDeInsight(insight.id))}
              title={insight.projeto_nome ? t("componentes.painelInsights.naoMostrarMaisEsteTipoEm.texto", { p0: insight.projeto_nome }) : t("componentes.painelInsights.naoMostrarMaisEsteTipoForaDosProjetos.texto")}
            >
              {t("componentes.painelInsights.ignorarEsteTipo.texto")}</button>
          </>
        )}
      </div>
      {erro && <p className="aviso-erro" role="alert">{erro}</p>}
    </li>
  )
}

interface ListaInsightsProps {
  insights: Insight[]
  /** Só título, número, ação e link (cartão da home). */
  compacto?: boolean
  mostrarProjeto?: boolean
  vazio?: string
  aoAbrirLink: (link: LinkInsight) => void
  aoAlterar?: () => void
}

export function ListaInsights({
  insights,
  compacto = false,
  mostrarProjeto = false,
  vazio = t("componentes.painelInsights.nenhumInsightAgoraOUsoEstaDentroDosLimites.texto"),
  aoAbrirLink,
  aoAlterar = () => undefined,
}: ListaInsightsProps) {
  if (insights.length === 0) return <p className="texto-apoio">{vazio}</p>
  return (
    <ul className="insights">
      {insights.map((insight) => (
        <ItemInsight
          key={insight.id}
          insight={insight}
          compacto={compacto}
          mostrarProjeto={mostrarProjeto}
          aoAbrirLink={aoAbrirLink}
          aoAlterar={aoAlterar}
        />
      ))}
    </ul>
  )
}
