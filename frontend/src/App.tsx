// SPDX-License-Identifier: AGPL-3.0-or-later
import { Mensagem } from './i18n/Mensagem.tsx'
import { t, useIdioma } from './i18n/idioma.ts'
import { lazy, Suspense, useCallback, useEffect, useRef, useState } from 'react'
import { aoPerderAcesso, api, esquecerToken, lerToken, salvarToken } from './api/cliente.ts'
import { encerrarModoDemo, iniciarModoDemo, modoDemoAtivo } from './api/demo.ts'
import type { Aguardando, EventoDoWorkspace, LinkInsight, ProjetoComIlha, Workspace } from './api/tipos.ts'
import { useAtualizacaoTempoReal } from './api/useAtualizacaoTempoReal.ts'
import { usePresencas } from './api/usePresencas.ts'
import { useRecurso } from './api/useRecurso.ts'
import { atualizarStatusAgentes } from './api/useStatusAgentes.ts'
import { pedirAtualizacao } from './api/atualizacao.ts'
import { AvisoVersao } from './componentes/AvisoVersao.tsx'
import { BarraLateral } from './componentes/BarraLateral.tsx'
import { FacetasPrincipal } from './componentes/Decoracao.tsx'
import { ModalNovoProjeto } from './componentes/ModalNovoProjeto.tsx'
import { PrimeiroAcesso } from './componentes/PrimeiroAcesso.tsx'
import { indiceDaAba, lerRota, useRota, type Aba, type Rota, type SecaoConfig } from './rotas.ts'
import { TelaInicio } from './telas/TelaInicio.tsx'
import { TelaProjeto, type Direcao } from './telas/TelaProjeto.tsx'
import { TelaToken } from './telas/TelaToken.tsx'
import { tokenDoDesktop } from './util/desktop.ts'
import { eventoAlteraAguardando, movimentoDoAgente } from './util/eventos.ts'
import { reduzirMovimento, SAIDA_DA_HOME_MS, SAIDA_DO_PROJETO_MS } from './util/movimento.ts'

// Telas pesadas carregadas sob demanda (fase 15): só baixam quando abertas.
const TelaConfiguracoes = lazy(() =>
  import('./telas/TelaConfiguracoes.tsx').then((modulo) => ({ default: modulo.TelaConfiguracoes })),
)
const TelaAtividade = lazy(() => import('./telas/TelaAtividade.tsx').then((modulo) => ({ default: modulo.TelaAtividade })))
const TelaEstatisticasGerais = lazy(() =>
  import('./telas/TelaEstatisticasGerais.tsx').then((modulo) => ({ default: modulo.TelaEstatisticasGerais })),
)
const TelaRevisar = lazy(() => import('./telas/TelaRevisar.tsx').then((modulo) => ({ default: modulo.TelaRevisar })))
const TelaSessao = lazy(() => import('./telas/TelaSessao.tsx').then((modulo) => ({ default: modulo.TelaSessao })))
const PaletaComandos = lazy(() =>
  import('./componentes/PaletaComandos.tsx').then((modulo) => ({ default: modulo.PaletaComandos })),
)

function Carregando() { return <p className="texto-apoio carregando-tela">{t("comum.carregando.texto")}</p> }

const CHAVE_WORKSPACE = 'skyle.workspace'

type Saida = { tipo: 'abrir'; slug: string } | { tipo: 'voltar' }
type AcaoDaPaleta = { tipo: 'novo-card' | 'reportar-bug'; slug: string; nonce: number }

const buscarWorkspaces = (_chave: string, sinal: AbortSignal): Promise<Workspace[]> =>
  api.workspaces(sinal)
const buscarProjetos = (chave: string, sinal: AbortSignal): Promise<ProjetoComIlha[]> =>
  api.projetos(Number(chave), sinal)
const buscarAguardando = (chave: string, sinal: AbortSignal): Promise<Aguardando[]> =>
  api.aguardando(Number(chave), sinal)

function lerWorkspaceSalvo(demo: boolean): number | null {
  if (demo) return null
  try {
    const valor = localStorage.getItem(CHAVE_WORKSPACE)
    return valor ? Number(valor) : null
  } catch {
    return null
  }
}

function salvarWorkspace(id: number, demo: boolean): void {
  if (demo) return
  try {
    localStorage.setItem(CHAVE_WORKSPACE, String(id))
  } catch {
    // Sem armazenamento: a escolha vale só nesta visita.
  }
}

interface PainelProps {
  token: string | null
  demo: boolean
  aoSair: () => void
  aoEntrarDemo: () => void
  aoSairDemo: () => void
}

function Painel({ token, demo, aoSair, aoEntrarDemo, aoSairDemo }: PainelProps) {
  const [rota, irPara] = useRota()
  const [direcao, setDirecao] = useState<Direcao>('direita')
  const [saida, setSaida] = useState<Saida | null>(null)
  const [escolhido, setEscolhido] = useState<number | null>(() => lerWorkspaceSalvo(demo))
  const [workspaceCriado, setWorkspaceCriado] = useState<Workspace | null>(null)
  const [guiaMcp, setGuiaMcp] = useState(false)
  const [adicionando, setAdicionando] = useState(false)
  const temporizador = useRef<number | undefined>(undefined)
  const temporizadorAviso = useRef<number | undefined>(undefined)
  const [eventosNovos, setEventosNovos] = useState<EventoDoWorkspace[]>([])
  const [avisoMovimento, setAvisoMovimento] = useState<string | null>(null)
  const [paletaAberta, setPaletaAberta] = useState(false)
  const [acaoDaPaleta, setAcaoDaPaleta] = useState<AcaoDaPaleta | null>(null)
  const nonceAcaoPaleta = useRef(0)
  const limparAcaoPaleta = useCallback(() => setAcaoDaPaleta(null), [])

  useEffect(() => {
    const aoTeclar = (evento: KeyboardEvent) => {
      if ((evento.ctrlKey || evento.metaKey) && evento.key.toLocaleLowerCase() === 'k') {
        evento.preventDefault()
        setPaletaAberta(true)
      }
    }
    window.addEventListener('keydown', aoTeclar)
    return () => window.removeEventListener('keydown', aoTeclar)
  }, [])

  useEffect(() => () => {
    window.clearTimeout(temporizador.current)
    window.clearTimeout(temporizadorAviso.current)
  }, [])

  const [workspacesRecurso, recarregarWorkspaces] = useRecurso('workspaces', buscarWorkspaces)
  const workspacesDaApi = workspacesRecurso.estado === 'pronto' ? workspacesRecurso.dados : []
  const listaWorkspaces = workspacesDaApi.length > 0 ? workspacesDaApi : workspaceCriado ? [workspaceCriado] : []
  const ativo = listaWorkspaces.find((w) => w.id === escolhido) ?? listaWorkspaces[0] ?? null
  const [projetos, recarregarProjetos] = useRecurso(ativo ? String(ativo.id) : null, buscarProjetos)
  const listaProjetos = projetos.estado === 'pronto' ? projetos.dados : []
  const presencas = usePresencas(ativo?.id ?? null, atualizarStatusAgentes)
  const [aguardando, recarregarAguardando] = useRecurso(ativo ? String(ativo.id) : null, buscarAguardando)
  const aRevisar = aguardando.estado === 'pronto' ? aguardando.dados.length : 0
  const aoMudarRevisao = useCallback(() => {
    recarregarAguardando()
    recarregarProjetos()
  }, [recarregarAguardando, recarregarProjetos])
  const projetoAtual = rota.tela === 'projeto' ? listaProjetos.find((projeto) => projeto.slug === rota.slug) ?? null : null

  const receberEventos = useCallback((novos: EventoDoWorkspace[]) => {
    setEventosNovos(novos)
    recarregarProjetos()
    if (novos.some(eventoAlteraAguardando)) recarregarAguardando()
    const movimento = [...novos].reverse().map(movimentoDoAgente).find((item) => item !== null)
    if (movimento) {
      setAvisoMovimento(movimento.mensagem)
      window.clearTimeout(temporizadorAviso.current)
      temporizadorAviso.current = window.setTimeout(() => setAvisoMovimento(null), 4_000)
    }
  }, [recarregarProjetos, recarregarAguardando])

  useAtualizacaoTempoReal(!demo, receberEventos)

  const tituloDaPagina =
      rota.tela === 'projeto'
        ? t("comum.app.skyle.texto", { p0: rota.slug })
        : rota.tela === 'configuracoes'
          ? t("comum.app.configuracoesSkyle.texto")
          : rota.tela === 'atividade'
            ? t("comum.app.atividadeSkyle.texto")
            : rota.tela === 'revisar'
              ? t('revisar.tituloDaPagina')
            : rota.tela === 'estatisticas'
              ? t("comum.app.estatisticasSkyle.texto")
            : rota.tela === 'sessao'
              ? t("comum.app.sessaoSkyle.texto")
              : 'skyle'
  useEffect(() => {
    document.title = tituloDaPagina
  }, [tituloDaPagina])

  /** Navega depois da animação de saída, ou na hora com "reduzir movimento". */
  const sairPara = (nova: Saida, destino: Rota, duracao: number) => {
    if (saida) return
    if (reduzirMovimento()) {
      irPara(destino)
      return
    }
    setSaida(nova)
    temporizador.current = window.setTimeout(() => {
      setSaida(null)
      irPara(destino)
    }, duracao)
  }

  const abrirProjeto = (slug: string, aba: Aba = 'visao-geral') => {
    const destino: Rota = { tela: 'projeto', slug, aba }
    setDirecao('direita')
    if (rota.tela === 'inicio') {
      sairPara({ tipo: 'abrir', slug }, destino, SAIDA_DA_HOME_MS)
    } else {
      irPara(destino)
    }
  }

  const irAoInicio = () => {
    if (rota.tela !== 'inicio') sairPara({ tipo: 'voltar' }, { tela: 'inicio' }, SAIDA_DO_PROJETO_MS)
  }

  const abrirConfiguracoes = (secao: SecaoConfig | null = null) => {
    irPara({ tela: 'configuracoes', secao })
  }

  const abrirEstatisticas = (escopo: 'workspace' | 'todos' = 'workspace') => {
    irPara({ tela: 'estatisticas', escopo })
  }

  const navegarEstatisticas = (href: string, workspaceId?: number) => {
    if (workspaceId !== undefined && listaWorkspaces.some((workspace) => workspace.id === workspaceId)) {
      trocarWorkspace(workspaceId)
    }
    const destinoUrl = new URL(href, window.location.origin)
    if (destinoUrl.origin !== window.location.origin) return
    irPara(lerRota(`${destinoUrl.pathname}${destinoUrl.search}`))
  }

  /** "Ver dados" de um insight: estatísticas, card, sessão, uso por projeto ou adicionar projeto. */
  const abrirLinkInsight = (link: LinkInsight) => {
    if (link.tipo === 'estatisticas') abrirProjeto(link.projeto, 'estatisticas')
    else if (link.tipo === 'card' && link.projeto) irPara({ tela: 'projeto', slug: link.projeto, aba: 'kanban', card_id: link.card })
    else if (link.tipo === 'sessao') irPara({ tela: 'sessao', hash: link.sessao })
    else if (link.tipo === 'uso_projetos') abrirConfiguracoes('uso')
    else if (link.tipo === 'adicionar_projeto') setAdicionando(true)
  }

  const trocarAba = (aba: Aba) => {
    if (rota.tela !== 'projeto' || aba === rota.aba) return
    setDirecao(indiceDaAba(aba) > indiceDaAba(rota.aba) ? 'direita' : 'esquerda')
    irPara({ tela: 'projeto', slug: rota.slug, aba })
  }

  const trocarWorkspace = (id: number) => {
    setEscolhido(id)
    salvarWorkspace(id, demo)
  }

  const acionarProjetoDaPaleta = (tipo: 'novo-card' | 'reportar-bug') => {
    if (rota.tela !== 'projeto') return
    const aba: Aba = tipo === 'novo-card' ? 'kanban' : 'bugs'
    nonceAcaoPaleta.current += 1
    setAcaoDaPaleta({ tipo, slug: rota.slug, nonce: nonceAcaoPaleta.current })
    irPara({ tela: 'projeto', slug: rota.slug, aba })
  }

  const atualizarAgora = async () => {
    if (rota.tela === 'projeto') {
      await api.varrerProjeto(rota.slug).catch(() => {
        // A varredura pode ter sido recusada pelo intervalo; a releitura ainda acontece.
      })
    }
    await pedirAtualizacao()
  }

  const criarWorkspaceInicial = async (nome: string, cor: string) => {
    const novo = await api.criarWorkspace({ nome, cor })
    setWorkspaceCriado(novo)
    setEscolhido(novo.id)
    salvarWorkspace(novo.id, demo)
    setGuiaMcp(true)
    recarregarWorkspaces()
  }

  let conteudo
  if (workspacesRecurso.estado === 'carregando') {
    conteudo = <p className="texto-apoio">{t("comum.carregando.texto")}</p>
  } else if (workspacesRecurso.estado === 'erro') {
    conteudo = <p className="aviso-erro">{t("comum.naoFoiPossivelFalarComOServidor.texto")}</p>
  } else if (!demo && guiaMcp) {
    conteudo = (
      <PrimeiroAcesso
        etapa="mcp"
        token={token}
        aoCriarWorkspace={criarWorkspaceInicial}
        aoConcluir={() => setGuiaMcp(false)}
      />
    )
  } else if (!demo && workspacesRecurso.estado === 'pronto' && listaWorkspaces.length === 0) {
    conteudo = (
      <PrimeiroAcesso
        etapa="workspace"
        token={token}
        aoCriarWorkspace={criarWorkspaceInicial}
        aoConcluir={() => setGuiaMcp(false)}
      />
    )
  } else if (rota.tela === 'estatisticas') {
    conteudo = (
      <div key="estatisticas-gerais" className="tela tela--projeto">
        <Suspense fallback={<Carregando />}>
          <TelaEstatisticasGerais
            escopo={rota.escopo}
            workspaces={listaWorkspaces}
            workspaceAtual={ativo}
            aoTrocarWorkspace={trocarWorkspace}
            aoMudarEscopo={abrirEstatisticas}
            aoNavegar={navegarEstatisticas}
          />
        </Suspense>
      </div>
    )
  } else if (rota.tela === 'configuracoes') {
    conteudo = (
      <div key="configuracoes" className={`tela tela--projeto${saida?.tipo === 'voltar' ? ' tela--saindo-projeto' : ''}`}>
        <Suspense fallback={<Carregando />}>
          <TelaConfiguracoes
            secao={rota.secao}
            workspaces={listaWorkspaces}
            aoIrPara={abrirConfiguracoes}
            aoMudarWorkspaces={() => {
              recarregarWorkspaces()
              recarregarProjetos()
            }}
          />
        </Suspense>
      </div>
    )
  } else if (rota.tela === 'sessao') {
    conteudo = (
      <div key={`sessao-${rota.hash}`} className="tela tela--projeto">
        <Suspense fallback={<Carregando />}>
          <TelaSessao
            hash={rota.hash}
            aoAbrirCard={(slug, cardId) => irPara({ tela: 'projeto', slug, aba: 'kanban', card_id: cardId })}
            aoAbrirProjeto={(slug) => abrirProjeto(slug, 'estatisticas')}
          />
        </Suspense>
      </div>
    )
  } else if (rota.tela === 'revisar') {
    conteudo = (
      <div key="revisar" className="tela tela--projeto">
        <Suspense fallback={<Carregando />}>
          <TelaRevisar
            workspaceAtivo={ativo}
            projetos={listaProjetos}
            eventosNovos={eventosNovos}
            aoAbrirCard={(slug, aba, cardId) => irPara({ tela: 'projeto', slug, aba, card_id: cardId })}
            aoMudar={aoMudarRevisao}
          />
        </Suspense>
      </div>
    )
  } else if (rota.tela === 'atividade') {
    conteudo = (
      <div key="atividade" className="tela tela--projeto">
        <Suspense fallback={<Carregando />}>
          <TelaAtividade
            workspaces={listaWorkspaces}
            workspaceAtivo={ativo}
            eventosNovos={eventosNovos}
            projetoInicial={rota.projeto}
            aoMudarProjeto={(slug) => irPara(slug ? { tela: 'atividade', projeto: slug } : { tela: 'atividade' })}
            aoNavegar={(href) => irPara(lerRota(href))}
          />
        </Suspense>
      </div>
    )
  } else if (rota.tela === 'projeto') {
    conteudo = (
      <div
        key={`projeto-${rota.slug}`}
        className={`tela tela--projeto${saida?.tipo === 'voltar' ? ' tela--saindo-projeto' : ''}`}
      >
        <TelaProjeto
          slug={rota.slug}
          aba={rota.aba}
          cardId={rota.card_id ?? null}
          direcao={direcao}
          eventosNovos={eventosNovos}
          presencas={presencas}
          workspaces={listaWorkspaces}
          aoVoltar={irAoInicio}
          aoTrocarAba={trocarAba}
          aoAbrirCard={(cardId, aba) => irPara({ tela: 'projeto', slug: rota.slug, aba, card_id: cardId })}
          aoFecharCard={() => irPara({ tela: 'projeto', slug: rota.slug, aba: rota.aba })}
          aoProjetoMudar={recarregarProjetos}
          acaoPaleta={acaoDaPaleta?.slug === rota.slug ? acaoDaPaleta : null}
          aoConsumirAcaoPaleta={limparAcaoPaleta}
          aoAbrirLinkInsight={abrirLinkInsight}
          aoRevisar={() => irPara({ tela: 'revisar' })}
        />
      </div>
    )
  } else {
    conteudo = (
      <div key="inicio" className={`tela tela--inicio${saida?.tipo === 'abrir' ? ' tela--saindo-inicio' : ''}`}>
        <TelaInicio
          workspaces={listaWorkspaces}
          workspaceAtivo={ativo}
          aoTrocarWorkspace={trocarWorkspace}
          projetos={projetos}
          eventosNovos={eventosNovos}
          presencas={presencas}
          abrindo={saida?.tipo === 'abrir' ? saida.slug : null}
          aoAbrir={abrirProjeto}
          aoVerAtividade={(slug) => irPara(slug ? { tela: 'atividade', projeto: slug } : { tela: 'atividade' })}
          aoNovoProjeto={() => setAdicionando(true)}
          aoAbrirLinkInsight={abrirLinkInsight}
          aoAbrirBackup={() => abrirConfiguracoes('backup')}
          aguardando={aguardando}
          aoRevisar={() => irPara({ tela: 'revisar' })}
        />
      </div>
    )
  }

  return (
    <div className={`layout${demo ? ' layout--demo' : ''}`}>
      <BarraLateral
        noInicio={rota.tela === 'inicio'}
        naRevisao={rota.tela === 'revisar'}
        aRevisar={aRevisar}
        naAtividade={rota.tela === 'atividade'}
        nasEstatisticas={rota.tela === 'estatisticas'}
        nasConfiguracoes={rota.tela === 'configuracoes'}
        projetos={listaProjetos}
        projetoAberto={rota.tela === 'projeto' ? rota.slug : null}
        aoIrParaInicio={irAoInicio}
        aoAbrirRevisar={() => irPara({ tela: 'revisar' })}
        aoAbrirAtividade={() => irPara({ tela: 'atividade' })}
        aoAbrirEstatisticas={() => abrirEstatisticas('workspace')}
        aoAbrirProjeto={abrirProjeto}
        aoAbrirConfiguracoes={(secao) => abrirConfiguracoes(secao ?? null)}
        aoSair={aoSair}
      />
      <main className="principal">
        <div className="demo-controle">
          <button type="button" className="paleta__atalho-abrir" onClick={() => setPaletaAberta(true)} aria-label={t("comum.app.abrirBuscaEComandos.texto")}><Mensagem chave="frases.app.buscar" parametros={{ destaque: <span aria-hidden="true">⌕</span>, destaque2: <kbd>{navigator.platform.toLowerCase().includes('mac') ? t("comum.app.k.texto") : t("comum.app.ctrlK.texto")}</kbd> }} /></button>
          {demo ? (
            <>
              <span className="demo-controle__estado"><span aria-hidden="true" /> {t("comum.app.demonstracaoDadosFicticios.texto")}</span>
              <button type="button" className="demo-controle__botao" onClick={aoSairDemo}>
                {token ? t("comum.app.voltarAosMeusDados.texto") : t("comum.app.sairDaDemonstracao.texto")}
              </button>
            </>
          ) : (
            <button type="button" className="demo-controle__botao" onClick={aoEntrarDemo}>
              {t("comum.explorarDemonstracao.texto")}</button>
          )}
        </div>
        {avisoMovimento && <div className="aviso-movimento" role="status" aria-live="polite">{avisoMovimento}</div>}
        {!demo && <AvisoVersao />}
        <FacetasPrincipal />
        {conteudo}
      </main>
      {adicionando && (
        <ModalNovoProjeto
          workspaces={listaWorkspaces}
          workspaceInicial={ativo?.id ?? null}
          aoFechar={() => setAdicionando(false)}
          aoConcluir={(slug, abrir) => {
            setAdicionando(false)
            recarregarProjetos()
            if (abrir) abrirProjeto(slug)
          }}
        />
      )}
      {paletaAberta && (
        <Suspense fallback={null}>
        <PaletaComandos
          aberto
          demo={demo}
          projetoAtual={projetoAtual}
          workspaceAtual={ativo}
          workspaces={listaWorkspaces}
          aoFechar={() => setPaletaAberta(false)}
          aoNavegar={(destino) => {
            setAcaoDaPaleta(null)
            irPara(destino)
          }}
          aoTrocarWorkspace={trocarWorkspace}
          aoAcaoProjeto={acionarProjetoDaPaleta}
          aoAtualizar={atualizarAgora}
        />
        </Suspense>
      )}
    </div>
  )
}

export function App() {
  useIdioma()
  return <Aplicacao />
}

function Aplicacao() {
  const [token, setToken] = useState<string | null>(lerToken)
  const [demo, setDemo] = useState(modoDemoAtivo)
  const rotaRealAntesDemo = useRef<string | null>(null)

  const entrarNaDemo = () => {
    rotaRealAntesDemo.current = window.location.pathname
    window.history.replaceState(null, '', '/')
    iniciarModoDemo()
    setDemo(true)
  }

  const sairDaDemo = () => {
    encerrarModoDemo()
    if (rotaRealAntesDemo.current) {
      window.history.replaceState(null, '', rotaRealAntesDemo.current)
      rotaRealAntesDemo.current = null
    }
    setDemo(false)
  }

  // No desktop, o aplicativo entrega o token: a tela de token só aparece no navegador.
  const [buscandoDesktop, setBuscandoDesktop] = useState(() => !lerToken() && !modoDemoAtivo())
  useEffect(() => {
    if (!buscandoDesktop) return
    let ativo = true
    void tokenDoDesktop().then((encontrado) => {
      if (!ativo) return
      if (encontrado) {
        salvarToken(encontrado)
        setToken(encontrado)
      }
      setBuscandoDesktop(false)
    })
    return () => {
      ativo = false
    }
  }, [buscandoDesktop])

  useEffect(
    () =>
      aoPerderAcesso(() => {
        esquecerToken()
        setToken(null)
        setBuscandoDesktop(true)
      }),
    [],
  )

  if (!token) {
    if (!demo && buscandoDesktop) {
      return <main className="tela-token"><p className="texto-apoio">{t("comum.carregando.texto")}</p></main>
    }
    if (!demo) {
      return (
        <TelaToken
          aoEntrar={(novo) => {
            salvarToken(novo)
            setToken(novo)
          }}
          aoEntrarDemo={() => {
            entrarNaDemo()
          }}
        />
      )
    }
  }

  return (
    <Painel
      key={demo ? 'demo' : `real-${token}`}
      token={token}
      demo={demo}
      aoSair={() => {
        encerrarModoDemo()
        esquecerToken()
        setToken(null)
      }}
      aoEntrarDemo={() => {
        entrarNaDemo()
      }}
      aoSairDemo={sairDaDemo}
    />
  )
}
