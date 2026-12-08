// SPDX-License-Identifier: AGPL-3.0-or-later
import { t, mensagensDinamicas, idiomaAtual } from '../i18n/idioma.ts'
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { api } from '../api/cliente.ts'
import type { Ator, ConsultaAtividade, EventoAtividade, EventoDoWorkspace, ProjetoComIlha, Workspace } from '../api/tipos.ts'
import { aoPedirAtualizacao } from '../api/atualizacao.ts'
import { useRecurso } from '../api/useRecurso.ts'
import { ChipAtualizacao } from '../componentes/ChipAtualizacao.tsx'
import { FiltroPeriodo } from '../componentes/FiltroPeriodo.tsx'
import { autorDe } from '../util/autores.ts'
import { consultaDoPeriodo, dataLocal, type EscolhaPeriodo } from '../util/uso.ts'
import { tempoRelativo } from '../util/tempo.ts'
import { AvatarAutor } from '../componentes/SeloAutor.tsx'
import { reduzirMovimento } from '../util/movimento.ts'
import { agruparPorCard, type LinhaDoFeed } from '../util/agruparAtividade.ts'

interface TelaAtividadeProps {
  workspaces: Workspace[]
  workspaceAtivo: Workspace | null
  eventosNovos: EventoDoWorkspace[]
  projetoInicial?: string
  aoMudarProjeto?: (slug?: string) => void
  aoNavegar?: (href: string) => void
}

const LIMITE = 30
const ATORES: Ator[] = ['voce', 'claude', 'codex', 'antigravity', 'sistema']
const TIPOS = mensagensDinamicas(() => ([
  ['card_criado', t("atividade.cardCriado.texto")],
  ['card_movido', t("atividade.cardMovido.texto")],
  ['card_editado', t("atividade.cardEditado.texto")],
  ['card_reordenado', t("atividade.cardReordenado.texto")],
  ['card_reaberto', t('atividade.cardReaberto')],
  ['skyle_start', t("atividade.trabalhoIniciado.texto")],
  ['skyle_passo', t("atividade.checklistAtualizado.texto")],
  ['skyle_done', t("atividade.cardEnviadoParaTestes.texto")],
  ['next_bug', t("atividade.bugIniciado.texto")],
  ['bug_editado', t("atividade.bugEditado.texto")],
  ['anexo_adicionado', t("atividade.anexoAdicionado.texto")],
  ['commit_ligado', t("atividade.commitVinculado.texto")],
  ['tag_criada', t("atividade.tagCriada.texto")],
  ['versao_publicada', t("atividade.versaoPublicada.texto")],
  ['changelog_alerta', t("atividade.alertaDoChangelog.texto")],
  ['projeto_criado', t("atividade.projetoCriado.texto")],
  ['projeto_editado', t("atividade.projetoEditado.texto")],
  ['projeto_excluido', t("atividade.projetoExcluido.texto")],
  ['marco_criado', t("atividade.marcoCriado.texto")],
  ['marco_editado', t("atividade.marcoEditado.texto")],
  ['integracao_salva', t("atividade.integracaoSalva.texto")],
  ['integracao_removida', t("atividade.integracaoRemovida.texto")],
  ['arquivos_gravados', t("atividade.arquivosGravados.texto")],
  ['selo_alterado', t("atividade.seloDoChangelogAlterado.texto")],
  ['workspace_criado', t("atividade.workspaceCriado.texto")],
  ['workspace_editado', t("atividade.workspaceEditado.texto")],
  ['workspace_excluido', t("atividade.workspaceExcluido.texto")],
  ['token_trocado', t("atividade.tokenTrocado.texto")],
  ['backup_antigo_removido', t("atividade.backupsAntigosRemovidos.texto")],
] as const))

const NOMES_TIPO = new Map<string, string>(TIPOS)

function buscarProjetos(chave: string, sinal: AbortSignal): Promise<ProjetoComIlha[]> {
  if (!chave) return Promise.resolve([])
  return Promise.all(chave.split(',').map((id) => api.projetos(Number(id), sinal))).then((listas) => listas.flat())
}

function chaveDoDia(instante: string): string {
  return dataLocal(new Date(instante))
}

function nomeDoDia(chave: string): string {
  const hoje = dataLocal(new Date())
  const ontem = dataLocal(new Date(Date.now() - 86_400_000))
  if (chave === hoje) return t("atividade.hoje.texto")
  if (chave === ontem) return t("atividade.ontem.texto")
  const [ano, mes, dia] = chave.split('-').map(Number)
  return new Intl.DateTimeFormat(idiomaAtual(), { weekday: 'long', day: 'numeric', month: 'long', year: ano === new Date().getFullYear() ? undefined : 'numeric' })
    .format(new Date(ano, mes - 1, dia))
}

function consultaDoFeed(
  escopo: number | 'todos',
  projeto: string,
  ator: string,
  tipo: string,
  escolha: EscolhaPeriodo,
  selos: boolean,
  cursor?: string,
): ConsultaAtividade | null {
  const periodo = consultaDoPeriodo(escolha)
  if (!periodo) return null
  const consulta: ConsultaAtividade = { limite: LIMITE }
  if (!selos) consulta.selos = false
  if (escopo !== 'todos') consulta.workspace_id = escopo
  if (projeto) consulta.projeto = projeto
  if (ator) consulta.ator = ator as Ator
  if (tipo) consulta.tipo = tipo
  const parametros = new URLSearchParams(periodo)
  const dias = parametros.get('dias')
  if (dias === '7' || dias === '14' || dias === '30') consulta.dias = Number(dias) as 7 | 14 | 30
  else {
    const desde = parametros.get('desde')
    const ate = parametros.get('ate')
    if (desde) consulta.desde = desde
    if (ate) consulta.ate = ate
  }
  if (cursor) consulta.cursor = cursor
  return consulta
}

function agrupar(eventos: EventoAtividade[]): Array<{ dia: string; eventos: EventoAtividade[] }> {
  const grupos = new Map<string, EventoAtividade[]>()
  for (const evento of eventos) {
    const dia = chaveDoDia(evento.em)
    const itens = grupos.get(dia)
    if (itens) itens.push(evento)
    else grupos.set(dia, [evento])
  }
  return [...grupos].map(([dia, itens]) => ({ dia, eventos: itens }))
}

function mesclarEventos(...listas: EventoAtividade[][]): EventoAtividade[] {
  const porId = new Map<number, EventoAtividade>()
  listas.flat().forEach((evento) => porId.set(evento.id, evento))
  return [...porId.values()].sort((a, b) => Date.parse(b.em) - Date.parse(a.em) || b.id - a.id)
}

function urlInterna(evento: EventoAtividade): string | null {
  if (evento.url) return evento.url.replace(/([?&])card=(\d+)(?=(&|$))/, '$1card_id=$2')
  if (!evento.projeto_slug) return null
  const aba = evento.tipo === 'commit_ligado' || evento.tipo === 'tag_criada'
    ? 'commits'
    : evento.tipo.startsWith('bug') || evento.tipo === 'anexo_adicionado'
      ? 'bugs'
      : evento.card_id !== null
        ? 'kanban'
        : 'visao-geral'
  const base = `/projetos/${encodeURIComponent(evento.projeto_slug)}`
  if (aba === 'visao-geral') return base
  const consulta = evento.card_id === null ? '' : `?card_id=${evento.card_id}`
  return `${base}/${aba}${consulta}`
}

function LinhaAtividade({ linha, aoNavegar }: { linha: LinhaDoFeed; aoNavegar?: (href: string) => void }) {
  const evento = linha.tipo === 'evento' ? linha.evento : linha.recente
  const href = urlInterna(evento)
  const conteudo = (
    <>
      <AvatarAutor ator={evento.ator} />
      <span className="atividade-feed__corpo">
        <span className="atividade-feed__linha">
          <strong>{autorDe(evento.ator)?.nome ?? evento.ator}</strong>
          <time className="texto-apoio" dateTime={evento.em}>{tempoRelativo(evento.em)}</time>
        </span>
        <span className="atividade-feed__texto">{linha.tipo === 'card' ? linha.titulo : evento.texto}</span>
        {linha.tipo === 'card' && (
          <span className="atividade-feed__passos">
            {linha.passos.map((passo, indice) => (
              <span key={indice} className="atividade-feed__passo">
                <span className={`ponto atividade-feed__ponto--${passo.parte}`} aria-hidden="true" />
                {passo.texto}
              </span>
            ))}
          </span>
        )}
        <span className="atividade-feed__meta">
          {evento.projeto_nome && <span>{evento.projeto_nome}</span>}
          {linha.tipo === 'evento' && evento.card_numero !== null && evento.card_numero !== undefined && <span>#{evento.card_numero}</span>}
          {linha.tipo === 'evento' && <span>{NOMES_TIPO.get(evento.tipo) ?? evento.tipo.replaceAll('_', ' ')}</span>}
        </span>
      </span>
      {href && <span className="atividade-feed__seta" aria-hidden="true">›</span>}
    </>
  )
  return href ? (
    <a
      className="atividade-feed__evento"
      href={href}
      onClick={(clique) => {
        if (!aoNavegar || clique.button !== 0 || clique.metaKey || clique.ctrlKey || clique.shiftKey || clique.altKey) return
        const destino = new URL(href, window.location.origin)
        if (destino.origin !== window.location.origin) return
        clique.preventDefault()
        aoNavegar(`${destino.pathname}${destino.search}${destino.hash}`)
      }}
    >
      {conteudo}
    </a>
  ) : (
    <div className="atividade-feed__evento">{conteudo}</div>
  )
}

export function TelaAtividade({ workspaces, workspaceAtivo, eventosNovos, projetoInicial, aoMudarProjeto, aoNavegar }: TelaAtividadeProps) {
  const workspaceIds = workspaces.map((workspace) => workspace.id).sort((a, b) => a - b).join(',')
  const [projetosRecurso, recarregarProjetos] = useRecurso(workspaceIds || null, buscarProjetos)
  const todosProjetos = useMemo(() => projetosRecurso.estado === 'pronto' ? projetosRecurso.dados : [], [projetosRecurso])
  const [escopo, setEscopo] = useState<number | 'todos'>(projetoInicial ? 'todos' : workspaceAtivo?.id ?? 'todos')
  const escopoAlterado = useRef(false)
  const projeto = projetoInicial ?? ''
  const [ator, setAtor] = useState('')
  const [tipo, setTipo] = useState('')
  const [escolha, setEscolha] = useState<EscolhaPeriodo>({ tipo: 'dias', dias: 7 })
  // Fase 23: mudanças de selo ocultas e eventos agrupados por card, por padrão.
  const [selos, setSelos] = useState(false)
  const [agruparCards, setAgruparCards] = useState(true)
  const [selosOcultos, setSelosOcultos] = useState<number | null>(null)
  const [eventos, setEventos] = useState<EventoAtividade[]>([])
  const eventosRef = useRef<EventoAtividade[]>([])
  const [eventosPendentes, setEventosPendentes] = useState<EventoAtividade[]>([])
  const [cursorGuardado, setCursorGuardado] = useState<{ chave: string; cursor: string | null }>({ chave: '', cursor: null })
  const [carregando, setCarregando] = useState(true)
  const [carregandoMais, setCarregandoMais] = useState(false)
  const [atualizandoTopo, setAtualizandoTopo] = useState(false)
  const [erro, setErro] = useState<string | null>(null)
  const [erroMais, setErroMais] = useState<string | null>(null)
  const [erroAtualizacao, setErroAtualizacao] = useState<string | null>(null)
  const [tentativa, setTentativa] = useState(0)
  const sentinela = useRef<HTMLDivElement | null>(null)
  const controladores = useRef(new Set<AbortController>())
  const chaveAtual = useRef('')
  const controladorTopo = useRef<AbortController | null>(null)
  const controladorMais = useRef<AbortController | null>(null)

  useEffect(() => {
    if (!escopoAlterado.current) setEscopo(projetoInicial ? 'todos' : workspaceAtivo?.id ?? 'todos')
  }, [workspaceAtivo?.id, projetoInicial])

  const consulta = useMemo(
    () => consultaDoFeed(escopo, projeto, ator, tipo, escolha, selos),
    [escopo, projeto, ator, tipo, escolha, selos],
  )
  const chave = JSON.stringify(consulta)
  const cursor = cursorGuardado.chave === chave ? cursorGuardado.cursor : null
  const salvarCursor = useCallback((novo: string | null) => setCursorGuardado({ chave, cursor: novo }), [chave])

  useEffect(() => {
    chaveAtual.current = chave
  }, [chave])

  const carregarPrimeira = useCallback(() => setTentativa((atual) => atual + 1), [])

  useEffect(() => {
    let ativo = true
    if (!consulta) {
      queueMicrotask(() => {
        if (!ativo) return
        setEventos([])
        eventosRef.current = []
        setEventosPendentes([])
        salvarCursor(null)
        setCarregando(false)
        setCarregandoMais(false)
        setAtualizandoTopo(false)
        setErro(t("atividade.escolhaUmIntervaloDeDatasValido.texto"))
      })
      return () => { ativo = false }
    }
    const controladoresDaConsulta = controladores.current
    const controlador = new AbortController()
    controladoresDaConsulta.add(controlador)
    queueMicrotask(() => {
      if (!ativo || controlador.signal.aborted) return
      setEventos([])
      eventosRef.current = []
      setEventosPendentes([])
      salvarCursor(null)
      setErro(null)
      setErroMais(null)
      setErroAtualizacao(null)
      setCarregando(true)
      setCarregandoMais(false)
      setAtualizandoTopo(false)
      void api.feedAtividade(consulta, controlador.signal).then((pagina) => {
        if (!ativo || controlador.signal.aborted || chaveAtual.current !== chave) return
        setEventos(pagina.eventos)
        eventosRef.current = pagina.eventos
        salvarCursor(pagina.proximo_cursor)
        setSelosOcultos(pagina.selos_ocultos_semana ?? null)
      }).catch((motivo: unknown) => {
        if (ativo && !controlador.signal.aborted && chaveAtual.current === chave) {
          setErro(motivo instanceof Error ? motivo.message : t("comum.naoFoiPossivelCarregarAAtividade.texto"))
        }
      }).finally(() => {
        controladoresDaConsulta.delete(controlador)
        if (ativo && !controlador.signal.aborted && chaveAtual.current === chave) setCarregando(false)
      })
    })
    return () => {
      ativo = false
      controladoresDaConsulta.forEach((atual) => atual.abort())
      controladoresDaConsulta.clear()
    }
  }, [chave, tentativa, consulta, salvarCursor])

  const eventoCorresponde = useCallback((evento: EventoDoWorkspace): boolean => {
    if (!consulta) return false
    if (consulta.projeto && evento.projeto_slug !== consulta.projeto) return false
    if (consulta.ator && evento.ator !== consulta.ator) return false
    if (consulta.tipo && evento.tipo !== consulta.tipo) return false
    if (consulta.selos === false && evento.tipo === 'selo_alterado' && !evento.texto.includes('para vermelho')) return false
    if (consulta.workspace_id !== undefined && evento.projeto_id !== null && projetosRecurso.estado === 'pronto') {
      const projetoEvento = todosProjetos.find((item) => item.id === evento.projeto_id)
      if (!projetoEvento || projetoEvento.workspace_id !== consulta.workspace_id) return false
    }
    const instante = Date.parse(evento.em)
    if (consulta.dias !== undefined && instante < Date.now() - consulta.dias * 86_400_000) return false
    if (consulta.desde && instante < Date.parse(consulta.desde)) return false
    if (consulta.ate && instante >= Date.parse(consulta.ate)) return false
    return true
  }, [consulta, projetosRecurso.estado, todosProjetos])

  const atualizarTopo = useCallback(async () => {
    if (!consulta) return
    controladorTopo.current?.abort()
    controladorMais.current?.abort()
    controladorMais.current = null
    setCarregandoMais(false)
    const controlador = new AbortController()
    controladorTopo.current = controlador
    controladores.current.add(controlador)
    const chaveDaConsulta = chave
    setAtualizandoTopo(true)
    try {
      const fronteira = eventosRef.current.at(-1)?.id
      const linhas: EventoAtividade[] = []
      let proximoCursor: string | null = null
      let cursorPagina: string | undefined
      let encontrouFronteira = fronteira === undefined

      // Releia da primeira página até reencontrar a borda do histórico já carregado.
      // Assim, páginas recentes inseridas desde a última consulta não ficam entre
      // o topo atualizado e o cursor que continua apontando para as páginas antigas.
      do {
        const pagina = await api.feedAtividade(
          cursorPagina ? { ...consulta, cursor: cursorPagina } : consulta,
          controlador.signal,
        )
        if (controlador.signal.aborted || chaveAtual.current !== chaveDaConsulta) return
        linhas.push(...pagina.eventos)
        encontrouFronteira ||= pagina.eventos.some((evento) => evento.id === fronteira)
        proximoCursor = pagina.proximo_cursor
        cursorPagina = pagina.proximo_cursor ?? undefined
      } while (proximoCursor && !encontrouFronteira)

      if (controlador.signal.aborted || chaveAtual.current !== chaveDaConsulta) return
      const idsVisiveis = new Set(eventosRef.current.map((evento) => evento.id))
      const linhasNovas = linhas.filter((evento) => !idsVisiveis.has(evento.id))
      if (window.scrollY > 180 && eventosRef.current.length > 0 && linhasNovas.length > 0) {
        setEventosPendentes((pendentes) => mesclarEventos(pendentes, linhasNovas))
      } else {
        setEventos((atuais) => {
          const mesclados = mesclarEventos(atuais, linhas)
          eventosRef.current = mesclados
          return mesclados
        })
        const idsLinhas = new Set(linhas.map((evento) => evento.id))
        setEventosPendentes((pendentes) => pendentes.filter((evento) => !idsLinhas.has(evento.id)))
      }
      salvarCursor(proximoCursor)
      setErroMais(null)
      setErroAtualizacao(null)
    } catch (motivo) {
      if (!controlador.signal.aborted && chaveAtual.current === chaveDaConsulta) {
        setErroAtualizacao(motivo instanceof Error ? motivo.message : t("atividade.naoFoiPossivelAtualizarAAtividade.texto"))
      }
    } finally {
      controladores.current.delete(controlador)
      if (controladorTopo.current === controlador) controladorTopo.current = null
      if (!controlador.signal.aborted && chaveAtual.current === chaveDaConsulta) setAtualizandoTopo(false)
    }
  }, [consulta, chave, salvarCursor])

  const carregarMais = useCallback(async () => {
    if (!consulta || !cursor || carregando || carregandoMais) return
    const chaveDaConsulta = chave
    const controlador = new AbortController()
    controladorMais.current = controlador
    controladores.current.add(controlador)
    setCarregandoMais(true)
    setErroMais(null)
    try {
      const pagina = await api.feedAtividade({ ...consulta, cursor }, controlador.signal)
      if (controlador.signal.aborted || chaveAtual.current !== chaveDaConsulta) return
      setEventos((atuais) => {
        const mesclados = mesclarEventos(atuais, pagina.eventos)
        eventosRef.current = mesclados
        return mesclados
      })
      salvarCursor(pagina.proximo_cursor)
    } catch (motivo) {
      if (!controlador.signal.aborted && chaveAtual.current === chaveDaConsulta) {
        setErroMais(motivo instanceof Error ? motivo.message : t("atividade.naoFoiPossivelCarregarMaisAtividade.texto"))
      }
    } finally {
      controladores.current.delete(controlador)
      if (controladorMais.current === controlador) controladorMais.current = null
      if (!controlador.signal.aborted && chaveAtual.current === chaveDaConsulta) setCarregandoMais(false)
    }
  }, [consulta, cursor, carregando, carregandoMais, chave, salvarCursor])

  const atualizar = useCallback(() => {
    if (erro && eventosRef.current.length === 0) carregarPrimeira()
    else void atualizarTopo()
  }, [carregarPrimeira, erro, atualizarTopo])

  useEffect(() => {
    const novos = mesclarEventos(
      eventosNovos.filter(eventoCorresponde).map((evento) => ({ ...evento, url: evento.url ?? null })),
    )
    if (novos.length === 0) return
    const idsConhecidos = new Set([
      ...eventosRef.current.map((evento) => evento.id),
      ...eventosPendentes.map((evento) => evento.id),
    ])
    const faltantes = novos.filter((evento) => !idsConhecidos.has(evento.id))
    if (faltantes.length === 0) return
    if (window.scrollY > 180 && eventosRef.current.length > 0) {
      setEventosPendentes((atuais) => mesclarEventos(atuais, faltantes))
      return
    }
    setEventos((atuais) => {
      const mesclados = mesclarEventos(atuais, faltantes)
      eventosRef.current = mesclados
      return mesclados
    })
  }, [eventosNovos, eventosPendentes, eventoCorresponde])

  useEffect(() => aoPedirAtualizacao(atualizar), [atualizar])

  useEffect(() => {
    const elemento = sentinela.current
    if (!elemento || !cursor || carregando || carregandoMais || typeof IntersectionObserver === 'undefined') return
    const observador = new IntersectionObserver((entradas) => {
      if (entradas.some((entrada) => entrada.isIntersecting)) void carregarMais()
    }, { rootMargin: '160px' })
    observador.observe(elemento)
    return () => observador.disconnect()
  }, [cursor, carregando, carregandoMais, carregarMais])


  const projetosFiltrados = todosProjetos.filter((item) => escopo === 'todos' || item.workspace_id === escopo)
  const grupos = agrupar(eventos)
  const abrirNovas = () => {
    setEventos((atuais) => {
      const mesclados = mesclarEventos(atuais, eventosPendentes)
      eventosRef.current = mesclados
      return mesclados
    })
    setEventosPendentes([])
    window.scrollTo({ top: 0, behavior: reduzirMovimento() ? 'auto' : 'smooth' })
  }

  const mudarEscopo = (valor: string) => {
    escopoAlterado.current = true
    setEscopo(valor === 'todos' ? 'todos' : Number(valor))
    aoMudarProjeto?.()
  }

  const mudarProjeto = (valor: string) => {
    escopoAlterado.current = true
    aoMudarProjeto?.(valor || undefined)
  }

  return (
    <div className="atividade-feed">
      <header className="atividade-feed__cabecalho">
        <div>
          <p className="rotulo-secao">{t("atividade.historicoDosProjetos.texto")}</p>
          <h1 className="titulo-tela">{t("comum.atividade.texto")}</h1>
        </div>
        <ChipAtualizacao />
      </header>

      <section className="atividade-feed__filtros painel-branco" aria-label={t("atividade.filtrosDeAtividade.texto")}>
        <label>
          {t("comum.workspace.texto")}<select value={escopo} onChange={(evento) => mudarEscopo(evento.target.value)}>
            {workspaceAtivo && <option value={workspaceAtivo.id}>{t("frases.atividade.atual", { nome: workspaceAtivo.nome })}</option>}
            {workspaces.filter((workspace) => workspace.id !== workspaceAtivo?.id).map((workspace) => (
              <option key={workspace.id} value={workspace.id}>{workspace.nome}</option>
            ))}
            <option value="todos">{t("atividade.todosOsWorkspaces.texto")}</option>
          </select>
        </label>
        <label>
          {t("comum.projeto.texto")}<select value={projeto} onChange={(evento) => mudarProjeto(evento.target.value)}>
            <option value="">{t("atividade.todosOsProjetos.texto")}</option>
            {projetosFiltrados.map((item) => <option key={item.slug} value={item.slug}>{item.nome}</option>)}
          </select>
        </label>
        <label>
          {t("atividade.ator.texto")}<select value={ator} onChange={(evento) => setAtor(evento.target.value)}>
            <option value="">{t("atividade.todosOsAtores.texto")}</option>
            {ATORES.map((item) => <option key={item} value={item}>{autorDe(item).nome}</option>)}
          </select>
        </label>
        <label>
          {t("comum.tipo.texto")}<select value={tipo} onChange={(evento) => setTipo(evento.target.value)}>
            <option value="">{t("comum.todosOsTipos.texto")}</option>
            {TIPOS.map(([valor, nome]) => <option key={valor} value={valor}>{nome}</option>)}
          </select>
        </label>
        <FiltroPeriodo escolha={escolha} aoMudar={setEscolha} />
      </section>

      <div className="atividade-feed__chaves">
        <button type="button" className="chave" role="switch" aria-checked={selos} onClick={() => setSelos((atual) => !atual)}>
          <span className="chave__trilho" aria-hidden="true"><span /></span>
          {t('atividade.mudancasDoSelo')}
        </button>
        <button type="button" className="chave" role="switch" aria-checked={agruparCards} onClick={() => setAgruparCards((atual) => !atual)}>
          <span className="chave__trilho" aria-hidden="true"><span /></span>
          {t('atividade.agruparPorCard')}
        </button>
        {!selos && selosOcultos !== null && selosOcultos > 0 && (
          <span className="texto-apoio">{t('atividade.selosOcultos', { count: selosOcultos })}</span>
        )}
      </div>

      {projetosRecurso.estado === 'carregando' && <p className="texto-apoio" role="status">{t("atividade.carregandoProjetosParaOsFiltros.texto")}</p>}
      {projetosRecurso.estado === 'erro' && (
        <div className="aviso-erro" role="alert">
          <span>{t("atividade.naoFoiPossivelCarregarAListaDeProjetos.texto")}</span>
          <button type="button" className="botao-claro" onClick={recarregarProjetos}>{t("comum.tentarNovamente.texto")}</button>
        </div>
      )}

      {eventosPendentes.length > 0 && (
        <div className="atividade-feed__novas" role="status">
          <span>{t('atividade.novosEventos', { count: eventosPendentes.length })}</span>
          <button type="button" className="botao-claro" onClick={abrirNovas}>{t("atividade.verNovasAtividades.texto")}</button>
        </div>
      )}
      {erroAtualizacao && <p className="aviso-erro" role="alert">{t("frases.atividade.falhaAoAtualizarAAtividade", { erroAtualizacao: erroAtualizacao })}</p>}

      <div className="atividade-feed__resumo" role="status" aria-live="polite">
        {t('atividade.eventosCarregados', { count: eventos.length, mais: cursor ? 'sim' : 'nao' })}
      </div>

      {erro && (
        <div className="aviso-erro atividade-feed__erro" role="alert">
          <span>{erro}</span>
          <button type="button" className="botao-claro" onClick={atualizar}>{t("comum.tentarNovamente.texto")}</button>
        </div>
      )}
      {(carregando || atualizandoTopo) && eventos.length === 0 && <p className="texto-apoio">{t("atividade.carregandoAtividade.texto")}</p>}
      {!carregando && !erro && eventos.length === 0 && <p className="painel-branco texto-apoio atividade-feed__vazio">{t("atividade.nenhumaAtividadeParaEssesFiltros.texto")}</p>}

      <div className="atividade-feed__lista">
        {grupos.map((grupo) => (
          <section key={grupo.dia} className="atividade-feed__dia" aria-label={nomeDoDia(grupo.dia)}>
            <h2 className="titulo-secao">{nomeDoDia(grupo.dia)}</h2>
            <div className="painel-branco atividade-feed__eventos">
              {(agruparCards ? agruparPorCard(grupo.eventos) : grupo.eventos.map((evento): LinhaDoFeed => ({ tipo: 'evento', evento })))
                .map((linha) => (
                  <LinhaAtividade
                    key={linha.tipo === 'evento' ? linha.evento.id : linha.chave}
                    linha={linha}
                    aoNavegar={aoNavegar}
                  />
                ))}
            </div>
          </section>
        ))}
      </div>
      <div ref={sentinela} className="atividade-feed__sentinela" aria-hidden="true" />
      {cursor && !erro && (
        <div className="atividade-feed__mais">
          {erroMais && <p className="aviso-erro" role="alert">{erroMais}</p>}
          <button type="button" className="botao-claro" disabled={carregandoMais} onClick={() => void carregarMais()}>
            {carregandoMais ? t("comum.carregando.texto") : t("comum.carregarMais.texto")}
          </button>
        </div>
      )}
    </div>
  )
}
