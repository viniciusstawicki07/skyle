// SPDX-License-Identifier: AGPL-3.0-or-later
import { t } from '../i18n/idioma.ts'
// Configurações do Skyle: páginas agrupadas, cada uma acessível por uma rota própria.

import { useEffect, useRef, type ReactNode, type Ref } from 'react'
import type { Workspace } from '../api/tipos.ts'
import { ChipAtualizacao } from '../componentes/ChipAtualizacao.tsx'
import { TokenAcesso } from '../componentes/TokenAcesso.tsx'
import { GRUPOS_CONFIG, SECOES_CONFIG, type SecaoConfig } from '../rotas.ts'
import { SecaoAgentes } from './configuracoes/SecaoAgentes.tsx'
import { SecaoAparencia } from './configuracoes/SecaoAparencia.tsx'
import { SecaoNotificacoes } from './configuracoes/SecaoNotificacoes.tsx'
import { SecaoAtualizacoes } from './configuracoes/SecaoAtualizacoes.tsx'
import { SecaoBackup } from './configuracoes/SecaoBackup.tsx'
import { EdicaoConfiguracoes } from './configuracoes/EdicaoConfiguracoes.tsx'
import { SecaoFontesUso } from './configuracoes/SecaoFontesUso.tsx'
import { SecaoInsights } from './configuracoes/SecaoInsights.tsx'
import { SecaoIntegracoes } from './configuracoes/SecaoIntegracoes.tsx'
import { SecaoPastas } from './configuracoes/SecaoPastas.tsx'
import { SecaoPrecos } from './configuracoes/PrecosModelos.tsx'
import { SecaoSobre } from './configuracoes/SecaoSobre.tsx'
import { SecaoWorkspaces } from './configuracoes/SecaoWorkspaces.tsx'

interface TelaConfiguracoesProps {
  secao: SecaoConfig | null
  workspaces: Workspace[]
  aoIrPara: (secao: SecaoConfig) => void
  aoMudarWorkspaces: () => void
}

function Painel({ secao, children, referenciaCabecalho }: { secao: SecaoConfig; children: ReactNode; referenciaCabecalho: Ref<HTMLElement> }) {
  const item = SECOES_CONFIG.find((opcao) => opcao.id === secao)
  const grupo = GRUPOS_CONFIG.find((opcao) => opcao.id === item?.grupo)
  return (
    <section className="configuracoes-skyle__pagina" aria-labelledby={`config-${secao}-titulo`}>
      <header className="configuracoes-skyle__cabecalho-pagina" ref={referenciaCabecalho}>
        <div className="rotulo-secao">{grupo?.nome ?? t("comum.configuracoes.texto")}</div>
        <h2 id={`config-${secao}-titulo`} className="titulo-secao">{item?.nome}</h2>
        <p>{item?.descricao}</p>
      </header>
      <div className="configuracoes-skyle__bloco">{children}</div>
    </section>
  )
}

function ConteudoAtivo({
  secao,
  workspaces,
  aoMudarWorkspaces,
}: {
  secao: SecaoConfig
  workspaces: Workspace[]
  aoMudarWorkspaces: () => void
}) {
  switch (secao) {
    case 'aparencia':
      return <SecaoAparencia />
    case 'notificacoes':
      return <SecaoNotificacoes workspaces={workspaces} />
    case 'sobre':
      return <SecaoSobre />
    case 'atualizacoes':
      return <SecaoAtualizacoes />
    case 'workspaces':
      return <SecaoWorkspaces workspaces={workspaces} aoMudar={aoMudarWorkspaces} />
    case 'agentes':
      return <SecaoAgentes />
    case 'github':
      return <SecaoIntegracoes provedor="github" />
    case 'gitlab':
      return <SecaoIntegracoes provedor="gitlab" />
    case 'pastas':
      return <SecaoPastas />
    case 'backup':
      return <SecaoBackup />
    case 'uso':
      return <SecaoFontesUso />
    case 'precos':
      return <SecaoPrecos />
    case 'insights':
      return <SecaoInsights />
    case 'token':
      return (
        <div className="configuracoes-skyle__cuidado">
          <p className="configuracoes-skyle__cuidado-titulo">{t("comum.zonaDeCuidado.texto")}</p>
          <TokenAcesso />
        </div>
      )
  }
}

export function TelaConfiguracoes({ secao, workspaces, aoIrPara, aoMudarWorkspaces }: TelaConfiguracoesProps) {
  const principal = useRef<HTMLElement>(null)
  const cabecalhoPagina = useRef<HTMLElement>(null)
  const primeiroRender = useRef(true)
  const ativa = secao ?? 'aparencia'

  useEffect(() => {
    if (primeiroRender.current) {
      primeiroRender.current = false
      if (window.location.pathname === '/configuracoes') return
    }
    principal.current?.focus({ preventScroll: true })
    cabecalhoPagina.current?.scrollIntoView?.({ block: 'start', behavior: 'auto' })
  }, [ativa])

  return (
    <div className="configuracoes-skyle">
      <header className="configuracoes-skyle__topo">
        <div className="cabecalho-linha">
          <div className="rotulo-secao">{t("configuracoes.valeParaTodosOsProjetos.texto")}</div>
          <ChipAtualizacao />
        </div>
        <h1 className="titulo-tela">{t("comum.configuracoes.texto")}</h1>
      </header>

      <div className="configuracoes-skyle__corpo">
        <aside className="configuracoes-skyle__lateral">
          <nav aria-label={t("configuracoes.navegacaoDasConfiguracoes.texto")}>
            {GRUPOS_CONFIG.map((grupo) => {
              const secoes = SECOES_CONFIG.filter((item) => item.grupo === grupo.id)
              return (
                <div className="configuracoes-skyle__grupo" key={grupo.id}>
                  <span className="configuracoes-skyle__grupo-titulo">{grupo.nome}</span>
                  <ul>
                    {secoes.map((item) => (
                      <li key={item.id}>
                        <a
                          href={`/configuracoes/${item.id}`}
                          aria-current={ativa === item.id ? 'page' : undefined}
                          onClick={(evento) => {
                            evento.preventDefault()
                            aoIrPara(item.id)
                          }}
                        >
                          {item.nome}
                        </a>
                      </li>
                    ))}
                  </ul>
                </div>
              )
            })}
          </nav>
        </aside>

        <section className="configuracoes-skyle__principal" ref={principal} tabIndex={-1} role="region" aria-labelledby={`config-${ativa}-titulo`}>
          <EdicaoConfiguracoes key={ativa}>
            <Painel secao={ativa} referenciaCabecalho={cabecalhoPagina}>
              <ConteudoAtivo secao={ativa} workspaces={workspaces} aoMudarWorkspaces={aoMudarWorkspaces} />
            </Painel>
          </EdicaoConfiguracoes>
        </section>
      </div>
    </div>
  )
}
