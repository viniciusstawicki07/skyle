// SPDX-License-Identifier: AGPL-3.0-or-later
import { t, idiomaAtual } from '../i18n/idioma.ts'
import { useCallback, useEffect, useMemo, useRef, useState, type KeyboardEvent, type MouseEvent, type ReactNode } from 'react'
import { api } from '../api/cliente.ts'
import type { EventoAtividade, ItemBusca, Projeto, ProjetoComIlha, Workspace } from '../api/tipos.ts'
import { ABAS, lerRota, SECOES_CONFIG, type Aba, type Rota } from '../rotas.ts'
import { reduzirMovimento } from '../util/movimento.ts'
import { alternarTema, useTema } from '../util/tema.ts'
import './PaletaComandos.css'

type AcaoProjeto = 'novo-card' | 'reportar-bug'
type AcaoPaleta = AcaoProjeto | 'trocar-workspace' | 'atualizar' | 'alternar-tema' | 'copiar-commit' | 'abrir-vscode'
type Opcao =
  | { id: string; tipo: 'resultado'; titulo: string; descricao: string; item: ItemBusca }
  | { id: string; tipo: 'rota'; titulo: string; descricao: string; rota: Rota }
  | { id: string; tipo: 'aba'; titulo: string; descricao: string; slug: string; aba: Aba; workspaceId: number }
  | { id: string; tipo: 'acao'; titulo: string; descricao: string; acao: AcaoPaleta }
  | { id: string; tipo: 'workspace'; titulo: string; descricao: string; workspace: Workspace }

interface PaletaComandosProps {
  aberto: boolean
  demo: boolean
  projetoAtual: ProjetoComIlha | null
  workspaceAtual: Workspace | null
  workspaces: Workspace[]
  aoFechar: () => void
  aoNavegar: (rota: Rota) => void
  aoTrocarWorkspace: (id: number) => void
  aoAcaoProjeto: (acao: AcaoProjeto) => void
  aoAtualizar: () => Promise<void>
}

const CHAVE_RECENTES_REAL = 'skyle.busca.recentes.real'
const ID_LISTA = 'paleta-comandos-lista'
let recentesDemo: ItemBusca[] = []
const descricaoAbas = (aba: Aba) => t("componentes.paletaComandos.abrirAAba.texto", { p0: ABAS.find((item) => item.id === aba)?.nome ?? aba })

function normalizar(texto: string): string {
  return texto.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLocaleLowerCase(idiomaAtual())
}

function distanciaLimitada(a: string, b: string, limite: number): number {
  if (Math.abs(a.length - b.length) > limite) return limite + 1
  let anterior = Array.from({ length: b.length + 1 }, (_, indice) => indice)
  for (let i = 1; i <= a.length; i += 1) {
    const atual = [i]
    let menor = i
    for (let j = 1; j <= b.length; j += 1) {
      const custo = a[i - 1] === b[j - 1] ? 0 : 1
      atual[j] = Math.min(atual[j - 1] + 1, anterior[j] + 1, anterior[j - 1] + custo)
      menor = Math.min(menor, atual[j])
    }
    if (menor > limite) return limite + 1
    anterior = atual
  }
  return anterior[b.length]
}

function limiteDeErro(termo: string): number {
  return termo.length >= 8 ? 2 : termo.length >= 4 ? 1 : 0
}

function correspondeConsulta(texto: string, consulta: string): boolean {
  const termos = normalizar(consulta).split(/[^\p{L}\p{N}]+/u).filter(Boolean)
  if (!termos.length) return true
  const palavras = normalizar(texto).split(/[^\p{L}\p{N}]+/u).filter(Boolean)
  return termos.every((termo) => palavras.some((palavra) => {
    const limite = limiteDeErro(termo)
    return palavra.includes(termo) || (termo.length >= 4 && distanciaLimitada(termo, palavra, limite) <= limite)
  }))
}

/** Realça texto como nós React; o conteúdo da busca nunca é interpretado como HTML. */
function TextoRealcado({ texto, consulta }: { texto: string; consulta: string }) {
  let normalizado = ''
  const origens: Array<{ inicio: number; fim: number }> = []
  let posicao = 0
  for (const caractere of texto) {
    const fim = posicao + caractere.length
    const semAcento = normalizar(caractere)
    for (const unidade of semAcento) {
      normalizado += unidade
      origens.push({ inicio: posicao, fim })
    }
    posicao = fim
  }
  const termos = normalizar(consulta.trim()).split(/[^\p{L}\p{N}]+/u).filter(Boolean)
  const palavras = [...normalizado.matchAll(/[\p{L}\p{N}]+/gu)].map((match) => ({
    texto: match[0], inicio: match.index ?? 0, fim: (match.index ?? 0) + match[0].length,
  }))
  const faixas: Array<{ inicio: number; fim: number }> = []
  for (const termo of termos) {
    const indice = normalizado.indexOf(termo)
    if (indice >= 0) {
      faixas.push({ inicio: origens[indice]?.inicio ?? 0, fim: origens[indice + termo.length - 1]?.fim ?? 0 })
      continue
    }
    const limite = limiteDeErro(termo)
    if (!limite) continue
    const aproximada = palavras
      .map((palavra) => ({ ...palavra, distancia: distanciaLimitada(termo, palavra.texto, limite) }))
      .filter((palavra) => palavra.distancia <= limite)
      .sort((a, b) => a.distancia - b.distancia || a.texto.length - b.texto.length)[0]
    if (aproximada) faixas.push({
      inicio: origens[aproximada.inicio]?.inicio ?? 0,
      fim: origens[aproximada.fim - 1]?.fim ?? 0,
    })
  }
  const consolidadas = faixas.sort((a, b) => a.inicio - b.inicio).reduce<Array<{ inicio: number; fim: number }>>((resultado, faixa) => {
    const anterior = resultado[resultado.length - 1]
    if (anterior && faixa.inicio <= anterior.fim) anterior.fim = Math.max(anterior.fim, faixa.fim)
    else resultado.push({ ...faixa })
    return resultado
  }, [])
  if (!consolidadas.length) return <>{texto}</>
  const partes: ReactNode[] = []
  let inicio = 0
  for (const [indice, faixa] of consolidadas.entries()) {
    if (faixa.inicio > inicio) partes.push(texto.slice(inicio, faixa.inicio))
    partes.push(<mark key={`realce-${indice}`}>{texto.slice(faixa.inicio, faixa.fim)}</mark>)
    inicio = faixa.fim
  }
  if (inicio < texto.length) partes.push(texto.slice(inicio))
  return <>{partes}</>
}

function lerRecentes(chave: string): ItemBusca[] {
  try {
    const valor: unknown = JSON.parse(localStorage.getItem(chave) ?? '[]')
    if (!Array.isArray(valor)) return []
    return valor.filter((item): item is ItemBusca => Boolean(
      item && typeof item === 'object' &&
      ['projeto', 'card', 'bug'].includes((item as ItemBusca).tipo) &&
      typeof (item as ItemBusca).id === 'number' &&
      typeof (item as ItemBusca).titulo === 'string' &&
      typeof (item as ItemBusca).projeto_slug === 'string' &&
      typeof (item as ItemBusca).url === 'string',
    )).slice(0, 5)
  } catch {
    return []
  }
}

function gravarRecente(chave: string, recentes: ItemBusca[], item: ItemBusca): ItemBusca[] {
  const proximos = [item, ...recentes.filter((antigo) => !(antigo.tipo === item.tipo && antigo.id === item.id))].slice(0, 5)
  try {
    localStorage.setItem(chave, JSON.stringify(proximos))
  } catch {
    // A busca continua funcionando sem armazenamento local.
  }
  return proximos
}

function criarUrlVsCode(caminho: string): string {
  const caminhoUrl = encodeURI(caminho.replace(/\\/g, '/')).replace(/[?#]/g, (caractere) => encodeURIComponent(caractere))
  return `vscode://file/${caminhoUrl}`
}

export function PaletaComandos({
  aberto,
  demo,
  projetoAtual,
  workspaceAtual,
  workspaces,
  aoFechar,
  aoNavegar,
  aoTrocarWorkspace,
  aoAcaoProjeto,
  aoAtualizar,
}: PaletaComandosProps) {
  const chaveRecentes = CHAVE_RECENTES_REAL
  const { tema } = useTema()
  const [consulta, setConsulta] = useState('')
  const [itens, setItens] = useState<ItemBusca[]>([])
  const [recentes, setRecentes] = useState<ItemBusca[]>(() => demo ? recentesDemo : lerRecentes(chaveRecentes))
  const [catalogoProjetos, setCatalogoProjetos] = useState<Projeto[]>([])
  const [carregando, setCarregando] = useState(false)
  const [erroBusca, setErroBusca] = useState<string | null>(null)
  const [modoWorkspaces, setModoWorkspaces] = useState(false)
  const [comandoCommitResolvido, setComandoCommitResolvido] = useState<{ workspaceId: number | null; projetoSlug: string | null; comando: string | null } | null>(null)
  const [mensagem, setMensagem] = useState<string | null>(null)
  const [indiceAtivo, setIndiceAtivo] = useState(0)
  const inputRef = useRef<HTMLInputElement>(null)
  const fecharRef = useRef<HTMLButtonElement>(null)
  const dialogoRef = useRef<HTMLDivElement>(null)
  const sequenciaBusca = useRef(0)

  useEffect(() => {
    if (!aberto) return
    const anterior = document.activeElement instanceof HTMLElement ? document.activeElement : null
    const frame = window.requestAnimationFrame(() => inputRef.current?.focus())
    return () => {
      window.cancelAnimationFrame(frame)
      if (anterior?.isConnected) anterior.focus()
    }
  }, [aberto])

  const comandoCommit = comandoCommitResolvido?.workspaceId === (workspaceAtual?.id ?? null)
    && comandoCommitResolvido.projetoSlug === (projetoAtual?.slug ?? null)
    ? comandoCommitResolvido.comando
    : null
  const pastaExistente = !demo && projetoAtual?.modo === 'pasta' ? projetoAtual.pasta_host : null
  const projetoSlug = projetoAtual?.slug ?? null
  const workspaceId = workspaceAtual?.id ?? null

  useEffect(() => {
    if (!aberto || !consulta.trim()) return
    const controlador = new AbortController()
    const atual = ++sequenciaBusca.current
    const temporizador = window.setTimeout(() => {
      void api.buscar(consulta.trim(), 20, controlador.signal)
        .then((resultado) => {
          if (!controlador.signal.aborted && sequenciaBusca.current === atual) setItens(resultado.itens)
        })
        .catch((erro: unknown) => {
          if (controlador.signal.aborted || sequenciaBusca.current !== atual) return
          setItens([])
          setErroBusca(erro instanceof Error ? erro.message : t("componentes.paletaComandos.naoFoiPossivelBuscarAgora.texto"))
        })
        .finally(() => {
          if (!controlador.signal.aborted && sequenciaBusca.current === atual) setCarregando(false)
        })
    }, 180)
    return () => {
      window.clearTimeout(temporizador)
      controlador.abort()
    }
  }, [aberto, consulta])

  useEffect(() => {
    if (!aberto || !workspaces.length) return
    const controlador = new AbortController()
    void Promise.all(workspaces.map((workspace) => api.projetos(workspace.id, controlador.signal)))
      .then((listas) => {
        if (!controlador.signal.aborted) setCatalogoProjetos(listas.flat())
      })
      .catch(() => {
        if (!controlador.signal.aborted) setCatalogoProjetos([])
      })
    return () => controlador.abort()
  }, [aberto, workspaces])

  useEffect(() => {
    if (!aberto) return
    const controlador = new AbortController()
    if (workspaceId !== null) {
      const consulta = projetoSlug
        ? { projeto: projetoSlug, tipo: 'skyle_done', desde: '1970-01-01T00:00:00Z', limite: 1 }
        : { workspace_id: workspaceId, tipo: 'skyle_done', desde: '1970-01-01T00:00:00Z', limite: 1 }
      void api.feedAtividade(consulta, controlador.signal)
        .then((pagina) => {
          const evento = pagina.eventos.find((item: EventoAtividade) => typeof item.comando_commit === 'string' && item.comando_commit.trim())
          if (!controlador.signal.aborted) setComandoCommitResolvido({ workspaceId, projetoSlug, comando: evento?.comando_commit ?? null })
        })
        .catch(() => {
          if (!controlador.signal.aborted) setComandoCommitResolvido({ workspaceId, projetoSlug, comando: null })
        })
    }
    return () => controlador.abort()
  }, [aberto, projetoSlug, workspaceId])

  const comandos = useMemo<Opcao[]>(() => {
    const opcoes: Opcao[] = [
      { id: 'atividade', tipo: 'rota', titulo: t("componentes.paletaComandos.abrirAtividade.texto"), descricao: t("componentes.paletaComandos.historicoRecenteDoWorkspace.texto"), rota: { tela: 'atividade' } },
      { id: 'estatisticas-workspace', tipo: 'rota', titulo: t("componentes.paletaComandos.abrirEstatisticas.texto"), descricao: t("componentes.paletaComandos.totaisEComparativosDoWorkspaceAtual.texto"), rota: { tela: 'estatisticas', escopo: 'workspace' } },
      { id: 'estatisticas-skyle', tipo: 'rota', titulo: t("componentes.paletaComandos.estatisticasDoSkyleInteiro.texto"), descricao: t("componentes.paletaComandos.compararTodosOsWorkspaces.texto"), rota: { tela: 'estatisticas', escopo: 'todos' } },
      { id: 'configuracoes', tipo: 'rota', titulo: t("componentes.paletaComandos.abrirConfiguracoes.texto"), descricao: t("componentes.paletaComandos.preferenciasEIntegracoesDoSkyle.texto"), rota: { tela: 'configuracoes', secao: 'aparencia' } },
      ...SECOES_CONFIG.map((secao) => ({
        id: `config-${secao.id}`, tipo: 'rota' as const,
        titulo: t("componentes.paletaComandos.configuracoes.texto", { p0: secao.nome }), descricao: t("componentes.paletaComandos.abrirASecao.texto", { p0: secao.nome }),
        rota: { tela: 'configuracoes', secao: secao.id } as Rota,
      })),
      { id: 'trocar-workspace', tipo: 'acao', titulo: t("componentes.paletaComandos.trocarWorkspace.texto"), descricao: workspaceAtual ? `Atual: ${workspaceAtual.nome}` : t("componentes.paletaComandos.escolherOutroWorkspace.texto"), acao: 'trocar-workspace' },
      { id: 'atualizar', tipo: 'acao', titulo: t("comum.atualizarAgora.texto"), descricao: t("componentes.paletaComandos.atualizarOsDadosAbertosEVerificarOProjeto.texto"), acao: 'atualizar' },
      { id: 'alternar-tema', tipo: 'acao', titulo: t("componentes.paletaComandos.alternarTema.texto"), descricao: tema === 'escuro' ? t("componentes.paletaComandos.agoraNoEscuroPassarParaOClaro.texto") : t("componentes.paletaComandos.agoraNoClaroPassarParaOEscuro.texto"), acao: 'alternar-tema' },
    ]
    if (projetoAtual && projetoAtual.modo !== 'ideia') {
      opcoes.push(
        { id: 'novo-card', tipo: 'acao', titulo: t("componentes.paletaComandos.criarNovoCard.texto"), descricao: t("componentes.paletaComandos.adicionarUmCardEm.texto", { p0: projetoAtual.nome }), acao: 'novo-card' },
        { id: 'reportar-bug', tipo: 'acao', titulo: t("comum.reportarBug.texto"), descricao: t("componentes.paletaComandos.abrirOFormularioDeBugEm.texto", { p0: projetoAtual.nome }), acao: 'reportar-bug' },
      )
    }
    if (comandoCommit) opcoes.push({ id: 'copiar-commit', tipo: 'acao', titulo: t("componentes.paletaComandos.copiarComandoDeCommit.texto"), descricao: t("componentes.paletaComandos.usarOComandoSugeridoPelaUltimaTarefaConcluida.texto"), acao: 'copiar-commit' })
    if (pastaExistente) opcoes.push({ id: 'abrir-vscode', tipo: 'acao', titulo: t("componentes.paletaComandos.abrirPastaNoVsCode.texto"), descricao: projetoAtual?.nome ?? pastaExistente, acao: 'abrir-vscode' })
    return opcoes
  }, [comandoCommit, pastaExistente, projetoAtual, tema, workspaceAtual])

  const abasDeProjeto = useMemo<Opcao[]>(() => catalogoProjetos.flatMap((projeto) => {
    const abas = projeto.modo === 'ideia'
      ? ABAS.filter((aba) => aba.id === 'visao-geral' || aba.id === 'configuracoes')
      : ABAS
    return abas.map((aba) => ({
      id: `aba-${projeto.slug}-${aba.id}`, tipo: 'aba', titulo: `${projeto.nome} · ${aba.nome}`,
      descricao: descricaoAbas(aba.id), slug: projeto.slug, aba: aba.id, workspaceId: projeto.workspace_id,
    }))
  }), [catalogoProjetos])

  const opcoes = useMemo<Opcao[]>(() => {
    if (modoWorkspaces) {
      return workspaces.map<Opcao>((workspace) => ({
        id: `workspace-${workspace.id}`, tipo: 'workspace', titulo: workspace.nome,
        descricao: workspace.id === workspaceAtual?.id ? t("componentes.paletaComandos.workspaceAtual.texto") : t("componentes.paletaComandos.trocarParaEsteWorkspace.texto"), workspace,
      })).filter((opcao) => !consulta.trim() || correspondeConsulta(`${opcao.titulo} ${opcao.descricao}`, consulta))
    }
    const busca = consulta.trim()
    const resultados = busca
      ? itens.map((item) => ({ id: `item-${item.tipo}-${item.id}`, tipo: 'resultado' as const, titulo: item.titulo, descricao: item.tipo === 'projeto' ? item.descricao : `${item.projeto_nome} · ${item.numero ? `#${item.numero}` : item.tipo}`, item }))
      : recentes.map((item) => ({ id: `recente-${item.tipo}-${item.id}`, tipo: 'resultado' as const, titulo: item.titulo, descricao: t("componentes.paletaComandos.recente.texto", { p0: item.projeto_nome, p1: item.numero ? ` · #${item.numero}` : '' }), item }))
    const comandosFiltrados = comandos.filter((opcao) => !busca || correspondeConsulta(`${opcao.titulo} ${opcao.descricao}`, busca))
    const abasFiltradas = busca
      ? abasDeProjeto.filter((opcao) => correspondeConsulta(`${opcao.titulo} ${opcao.descricao}`, busca))
      : []
    return [...resultados, ...comandosFiltrados, ...abasFiltradas]
  }, [abasDeProjeto, comandos, consulta, itens, modoWorkspaces, recentes, workspaceAtual?.id, workspaces])

  const indiceAtivoSeguro = opcoes.length ? Math.min(Math.max(indiceAtivo, 0), opcoes.length - 1) : -1

  useEffect(() => {
    if (indiceAtivoSeguro < 0) return
    const opcao = opcoes[indiceAtivoSeguro]
    if (!opcao) return
    document.getElementById(`${ID_LISTA}-${opcao.id}`)?.scrollIntoView?.({
      block: 'nearest',
      behavior: reduzirMovimento() ? 'auto' : 'smooth',
    })
  }, [indiceAtivoSeguro, opcoes])

  const selecionar = useCallback(async (opcao: Opcao, ctrlEnter = false) => {
    setMensagem(null)
    if (opcao.tipo === 'workspace') {
      aoTrocarWorkspace(opcao.workspace.id)
      aoFechar()
      return
    }
    if (opcao.tipo === 'aba') {
      if (opcao.workspaceId !== workspaceAtual?.id) aoTrocarWorkspace(opcao.workspaceId)
      aoNavegar({ tela: 'projeto', slug: opcao.slug, aba: ctrlEnter ? 'visao-geral' : opcao.aba })
      aoFechar()
      return
    }
    if (opcao.tipo === 'rota') {
      aoNavegar(opcao.rota)
      aoFechar()
      return
    }
    if (opcao.tipo === 'resultado') {
      setRecentes((atuais) => {
        const novas = demo
          ? [opcao.item, ...atuais.filter((item) => !(item.tipo === opcao.item.tipo && item.id === opcao.item.id))].slice(0, 5)
          : gravarRecente(chaveRecentes, atuais, opcao.item)
        if (demo) recentesDemo = novas
        return novas
      })
      const projetoDoCatalogo = catalogoProjetos.find((projeto) => projeto.slug === opcao.item.projeto_slug)
      if (projetoDoCatalogo && projetoDoCatalogo.workspace_id !== workspaceAtual?.id) aoTrocarWorkspace(projetoDoCatalogo.workspace_id)
      if (ctrlEnter && opcao.item.projeto_slug) {
        aoNavegar({ tela: 'projeto', slug: opcao.item.projeto_slug, aba: 'visao-geral' })
      } else if (opcao.item.tipo === 'projeto') {
        aoNavegar({ tela: 'projeto', slug: opcao.item.projeto_slug, aba: 'visao-geral' })
      } else {
        aoNavegar(lerRota(opcao.item.url))
      }
      aoFechar()
      return
    }
    if (opcao.acao === 'trocar-workspace') {
      setModoWorkspaces(true)
      setConsulta('')
      setItens([])
      setCarregando(false)
      setErroBusca(null)
      setIndiceAtivo(0)
      return
    }
    if (opcao.acao === 'novo-card' || opcao.acao === 'reportar-bug') {
      aoAcaoProjeto(opcao.acao)
      aoFechar()
      return
    }
    if (opcao.acao === 'alternar-tema') {
      alternarTema()
      aoFechar()
      return
    }
    if (opcao.acao === 'atualizar') {
      aoFechar()
      void aoAtualizar()
      return
    }
    if (opcao.acao === 'copiar-commit') {
      try {
        if (!comandoCommit) return
        await navigator.clipboard.writeText(comandoCommit)
        setMensagem(t("componentes.paletaComandos.comandoCopiado.texto"))
      } catch {
        setMensagem(t("componentes.paletaComandos.naoFoiPossivelCopiarOComando.texto"))
      }
      return
    }
    if (opcao.acao === 'abrir-vscode' && pastaExistente) {
      window.location.assign(criarUrlVsCode(pastaExistente))
      aoFechar()
    }
  }, [aoAcaoProjeto, aoAtualizar, aoFechar, aoNavegar, aoTrocarWorkspace, catalogoProjetos, chaveRecentes, comandoCommit, demo, pastaExistente, workspaceAtual?.id])

  const aoTeclar = (evento: KeyboardEvent<HTMLDivElement>) => {
    if (evento.nativeEvent.isComposing || evento.key === 'Process') return
    if (evento.key === 'Escape') {
      evento.preventDefault()
      evento.stopPropagation()
      aoFechar()
      return
    }
    if (evento.key === 'Tab') {
      evento.preventDefault()
      const focoAtual = evento.target
      if (focoAtual === inputRef.current) {
        if (evento.shiftKey) fecharRef.current?.focus()
        else fecharRef.current?.focus()
      } else if (focoAtual === fecharRef.current) {
        inputRef.current?.focus()
      } else {
        inputRef.current?.focus()
      }
      return
    }
    if (evento.key === 'ArrowDown' || evento.key === 'ArrowUp') {
      if (!opcoes.length) return
      evento.preventDefault()
      const passo = evento.key === 'ArrowDown' ? 1 : -1
      setIndiceAtivo((atual) => (atual + passo + opcoes.length) % opcoes.length)
      return
    }
    if (evento.key === 'Home' && opcoes.length) {
      evento.preventDefault()
      setIndiceAtivo(0)
      return
    }
    if (evento.key === 'End' && opcoes.length) {
      evento.preventDefault()
      setIndiceAtivo(opcoes.length - 1)
      return
    }
    if (evento.key === 'Enter' && indiceAtivoSeguro >= 0 && opcoes[indiceAtivoSeguro]) {
      evento.preventDefault()
      void selecionar(opcoes[indiceAtivoSeguro], evento.ctrlKey || evento.metaKey)
    }
  }

  const aoClicarOpcao = (evento: MouseEvent<HTMLDivElement>, opcao: Opcao) => {
    evento.preventDefault()
    void selecionar(opcao)
  }

  if (!aberto) return null

  const descricaoOpcao = (opcao: Opcao) => opcao.tipo === 'resultado'
    ? `${opcao.item.tipo === 'projeto' ? t("comum.projeto.texto") : opcao.item.tipo === 'bug' ? t("comum.bug.texto") : t("comum.card.rotulo")} · ${opcao.descricao}`
    : opcao.descricao

  return (
    <div className="paleta__fundo" onMouseDown={(evento) => { if (evento.target === evento.currentTarget) aoFechar() }}>
      <div
        ref={dialogoRef}
        className="paleta"
        role="dialog"
        aria-modal="true"
        aria-labelledby="paleta-titulo"
        onKeyDown={aoTeclar}
      >
        <div className="paleta__topo">
          <div>
            <p className="rotulo-secao">{t("componentes.paletaComandos.acessoRapido.texto")}</p>
            <h2 id="paleta-titulo">{t("componentes.paletaComandos.oQueVoceQuerFazer.texto")}</h2>
          </div>
          <button ref={fecharRef} type="button" className="paleta__fechar" onClick={aoFechar} aria-label={t("componentes.paletaComandos.fecharBusca.texto")}>×</button>
        </div>
        <label className="paleta__busca">
          <span aria-hidden="true">⌕</span>
          <input
            ref={inputRef}
            role="combobox"
            aria-label={t("componentes.paletaComandos.buscarProjetosCardsBugsEAcoes.texto")}
            aria-autocomplete="list"
            aria-expanded="true"
            aria-controls={ID_LISTA}
            aria-describedby="paleta-dica"
            aria-activedescendant={indiceAtivoSeguro >= 0 && opcoes[indiceAtivoSeguro] ? `${ID_LISTA}-${opcoes[indiceAtivoSeguro].id}` : undefined}
            autoComplete="off"
            spellCheck={false}
            placeholder={modoWorkspaces ? t("componentes.paletaComandos.escolhaUmWorkspace.texto") : t("componentes.paletaComandos.buscarProjetosCardsBugsEAcoes.rotulo")}
            value={consulta}
            onChange={(evento) => {
              const valor = evento.target.value
              setConsulta(valor)
              setIndiceAtivo(0)
              if (!valor.trim()) {
                setItens([])
                setCarregando(false)
                setErroBusca(null)
              } else {
                setItens([])
                setCarregando(true)
                setErroBusca(null)
              }
            }}
          />
          <kbd>{t("componentes.paletaComandos.esc.texto")}</kbd>
        </label>
        <div className="paleta__dica" id="paleta-dica">{t("componentes.paletaComandos.navegarEnterAbrirCtrlEnterAbrirProjetoEscFechar.texto")}</div>
        <div className="paleta__resultados">
          {carregando && <p className="paleta__estado" role="status">{t("componentes.paletaComandos.buscando.texto")}</p>}
          {erroBusca && <p className="paleta__erro" role="alert">{erroBusca}</p>}
          {!carregando && !erroBusca && opcoes.length === 0 && (
            <p className="paleta__estado">{consulta.trim() ? t("componentes.paletaComandos.nenhumResultadoEncontrado.texto") : t("componentes.paletaComandos.nenhumItemRecente.texto")}</p>
          )}
          <div role="listbox" id={ID_LISTA} aria-label={modoWorkspaces ? t("comum.workspaces.texto") : t("componentes.paletaComandos.resultadosEAcoes.texto")}>
            {opcoes.map((opcao, indice) => (
              <div
                key={opcao.id}
                id={`${ID_LISTA}-${opcao.id}`}
                className={`paleta__opcao${indice === indiceAtivoSeguro ? ' paleta__opcao--ativa' : ''}${opcao.tipo === 'aba' ? ' paleta__opcao--aba' : ''}`}
                role="option"
                aria-selected={indice === indiceAtivoSeguro}
                onMouseMove={() => setIndiceAtivo(indice)}
                onMouseDown={(evento) => evento.preventDefault()}
                onClick={(evento) => aoClicarOpcao(evento, opcao)}
              >
                <span className={`paleta__icone paleta__icone--${opcao.tipo}`} aria-hidden="true">
                  {opcao.tipo === 'resultado' ? (opcao.item.tipo === 'projeto' ? '◈' : opcao.item.tipo === 'bug' ? '!' : '#') : opcao.tipo === 'workspace' ? '▦' : opcao.tipo === 'aba' ? '↳' : opcao.tipo === 'rota' ? '↗' : '⌘'}
                </span>
                <span className="paleta__texto">
                  <span className="paleta__titulo">
                    <TextoRealcado texto={opcao.titulo} consulta={consulta} />
                  </span>
                  <span className="paleta__descricao">
                    <TextoRealcado texto={descricaoOpcao(opcao)} consulta={consulta} />
                  </span>
                </span>
                <span className="paleta__atalho" aria-hidden="true">
                  {opcao.tipo === 'workspace' && opcao.workspace.id === workspaceAtual?.id ? 'atual' : ''}
                </span>
              </div>
            ))}
          </div>
        </div>
        {mensagem && <p className="paleta__mensagem" role="status">{mensagem}</p>}
      </div>
    </div>
  )
}

