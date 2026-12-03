// SPDX-License-Identifier: AGPL-3.0-or-later
import { t } from '../i18n/idioma.ts'
import simbolo from '../../../docs/marca/skyle-mark.svg'
import type { ProjetoComIlha } from '../api/tipos.ts'
import { useModoDesktop } from '../util/desktop.ts'
import { COR_ATIVIDADE } from '../util/ilha.ts'
import { FacetasLateral } from './Decoracao.tsx'
import { StatusAgentes } from './StatusAgentes.tsx'

interface BarraLateralProps {
  noInicio: boolean
  naRevisao?: boolean
  /** Cards em testes do workspace (fila da tela Revisar). */
  aRevisar?: number
  naAtividade: boolean
  nasEstatisticas: boolean
  nasConfiguracoes: boolean
  projetos: ProjetoComIlha[]
  projetoAberto: string | null
  aoIrParaInicio: () => void
  aoAbrirRevisar?: () => void
  aoAbrirAtividade: () => void
  aoAbrirEstatisticas: () => void
  aoAbrirProjeto: (slug: string) => void
  /** Abre as configurações do Skyle; com `agentes`, já na seção Agentes. */
  aoAbrirConfiguracoes: (secao?: 'agentes') => void
  aoSair: () => void
}

function IconeInicio() {
  return (
    <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M3 11l9-7 9 7v9a1 1 0 0 1-1 1h-5v-6H9v6H4a1 1 0 0 1-1-1z" />
    </svg>
  )
}

function IconeConfiguracoes() {
  return (
    <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <circle cx="12" cy="12" r="3" />
      <path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09a1.65 1.65 0 0 0-1-1.51 1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09a1.65 1.65 0 0 0 1.51-1 1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 1 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z" />
    </svg>
  )
}

function IconeEstatisticas() {
  return (
    <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M4 19V5m5 14V9m5 10V3m5 16v-7" />
    </svg>
  )
}

export function BarraLateral({
  noInicio,
  naRevisao = false,
  aRevisar = 0,
  naAtividade,
  nasEstatisticas,
  nasConfiguracoes,
  projetos,
  projetoAberto,
  aoIrParaInicio,
  aoAbrirRevisar,
  aoAbrirAtividade,
  aoAbrirEstatisticas,
  aoAbrirProjeto,
  aoAbrirConfiguracoes,
  aoSair,
}: BarraLateralProps) {
  const desktop = useModoDesktop()
  return (
    <nav className="lateral" aria-label={t("componentes.barraLateral.navegacaoPrincipal.texto")}>
      <FacetasLateral />
      <div className="lateral__marca">
        <img src={simbolo} alt="" width={40} height={40} />
        <span className="marca-nome">skyle</span>
      </div>

      <div className="lateral__itens">
        <button
          type="button"
          className="lateral__item"
          aria-current={noInicio ? 'page' : undefined}
          onClick={aoIrParaInicio}
        >
          <IconeInicio />
          {t("componentes.barraLateral.inicio.texto")}</button>
        {aoAbrirRevisar && (
          <button
            type="button"
            className="lateral__item"
            aria-current={naRevisao ? 'page' : undefined}
            onClick={aoAbrirRevisar}
            aria-label={aRevisar > 0 ? t('revisar.itemLateral', { count: aRevisar }) : undefined}
          >
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
              <path d="M9 11l3 3 8-8" />
              <path d="M20 12v7a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h9" />
            </svg>
            {t('revisar.titulo')}
            {aRevisar > 0 && <span className="lateral__contagem" aria-hidden="true">{aRevisar}</span>}
          </button>
        )}
        <button
          type="button"
          className="lateral__item"
          aria-current={naAtividade ? 'page' : undefined}
          onClick={aoAbrirAtividade}
        >
          <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            <path d="M3 12h4l3-8 4 16 3-8h4" />
          </svg>
          {t("comum.atividade.texto")}</button>
        <button
          type="button"
          className="lateral__item"
          aria-current={nasEstatisticas ? 'page' : undefined}
          onClick={aoAbrirEstatisticas}
        >
          <IconeEstatisticas />
          {t("comum.estatisticas.texto")}</button>
      </div>

      <div className="lateral__itens">
        <button
          type="button"
          className="lateral__item"
          aria-current={nasConfiguracoes ? 'page' : undefined}
          onClick={() => aoAbrirConfiguracoes()}
        >
          <IconeConfiguracoes />
          {t("comum.configuracoes.texto")}</button>
      </div>

      <div className="lateral__agentes">
        {/* O botão cobre o bloco inteiro (::after), menos o "Sair". */}
        <button
          type="button"
          className="lateral__agentes-link rotulo-secao"
          title={t("componentes.barraLateral.abrirASecaoAgentesDasConfiguracoes.texto")}
          onClick={() => aoAbrirConfiguracoes('agentes')}
        >
          {t("componentes.barraLateral.agentesViaMcp.texto")}</button>
        <StatusAgentes />
        <code className="lateral__endpoint">{window.location.host}/mcp</code>
        {/* No desktop o aplicativo entrega o token: "sair" só faz sentido no navegador. */}
        {!desktop && (
          <button type="button" className="lateral__sair" onClick={aoSair}>
            {t("componentes.barraLateral.sairDesteNavegador.texto")}</button>
        )}
      </div>

      {projetos.length > 0 && (
        <div className="lateral__grupo">
          <div className="rotulo-secao">{t("comum.projetos.texto")}</div>
          {projetos.map((projeto) => (
            <button
              key={projeto.slug}
              type="button"
              className="lateral__item lateral__item--projeto"
              aria-current={projetoAberto === projeto.slug ? 'page' : undefined}
              onClick={() => aoAbrirProjeto(projeto.slug)}
            >
              <span className="ponto" style={{ background: COR_ATIVIDADE[projeto.ilha.atividade] }} />
              {projeto.nome}
            </button>
          ))}
        </div>
      )}

    </nav>
  )
}
