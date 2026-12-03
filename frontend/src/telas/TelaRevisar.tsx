// SPDX-License-Identifier: AGPL-3.0-or-later
import { t } from '../i18n/idioma.ts'
// Tela Revisar (fase 23, #126; refeita em #138, docs/mockup/conforto/RevisarV2.dc.html):
// fila dos cards em testes do workspace à esquerda, do mais antigo para o mais novo e
// agrupada por projeto, e a folha de leitura do card atual à direita, com a barra de
// ações fixa no rodapé. Concluir (C), Reabrir com motivos (R) e Pular (→) só valem aqui
// e nunca com um campo de texto em foco. Toda ação mostra um aviso com Desfazer.

import { useCallback, useEffect, useMemo, useRef, useState, type RefObject } from 'react'
import { api } from '../api/cliente.ts'
import type { Aguardando, EventoDoWorkspace, MotivoRapido, ProjetoComIlha, Workspace } from '../api/tipos.ts'
import { useRecurso } from '../api/useRecurso.ts'
import { ImagemAnexo } from '../componentes/ImagemAnexo.tsx'
import { Island } from '../componentes/Island.tsx'
import { AvatarAutor } from '../componentes/SeloAutor.tsx'
import type { Aba } from '../rotas.ts'
import { autorDe } from '../util/autores.ts'
import { eventoAlteraAguardando } from '../util/eventos.ts'
import { COR_ATIVIDADE, propsDaIlha, varianteDoProjeto } from '../util/ilha.ts'
import {
  diasEmTestes,
  entradasDoChangelog,
  LIMITE_DIAS_ESPERA,
  revisadosHoje,
  salvarRevisadosHoje,
} from '../util/revisar.ts'
import { tempoRelativo } from '../util/tempo.ts'

type Estado = 'concluido' | 'reaberto'

interface Revisado {
  item: Aguardando
  estado: Estado
}

interface Grupo {
  slug: string
  nome: string
  itens: Aguardando[]
  pendentes: Aguardando[]
}

/** Última ação, que o aviso deixa desfazer por alguns segundos. */
interface Acao {
  id: number
  texto: string
  itens: Aguardando[]
}

const DURACAO_AVISO_MS = 6000
/** Acima disso, "Concluir os N" pergunta antes, além do Desfazer (#144). */
const LOTE_SEM_CONFIRMAR = 5

const MOTIVOS: MotivoRapido[] = ['nao_funciona', 'visual_quebrado', 'faltou_parte', 'erro_console']

function rotuloDoMotivo(id: MotivoRapido): string {
  if (id === 'nao_funciona') return t('revisar.motivoNaoFunciona')
  if (id === 'visual_quebrado') return t('revisar.motivoVisualQuebrado')
  if (id === 'faltou_parte') return t('revisar.motivoFaltouParte')
  return t('revisar.motivoErroNoConsole')
}

interface TelaRevisarProps {
  workspaceAtivo: Workspace | null
  projetos: ProjetoComIlha[]
  eventosNovos?: EventoDoWorkspace[]
  aoAbrirCard: (slug: string, aba: Aba, cardId: number) => void
  /** Avisa o painel (contagem da barra lateral, ilhas) depois de concluir, reabrir ou desfazer. */
  aoMudar?: () => void
}

const buscarFila = (chave: string, sinal: AbortSignal): Promise<Aguardando[]> => api.aguardando(Number(chave), sinal)

function campoDeTexto(alvo: EventTarget | null): boolean {
  if (!(alvo instanceof HTMLElement)) return false
  return alvo.isContentEditable || ['INPUT', 'TEXTAREA', 'SELECT'].includes(alvo.tagName)
}

function ordenar(itens: Aguardando[]): Aguardando[] {
  return [...itens].sort((a, b) =>
    (a.card.em_testes_em ?? '').localeCompare(b.card.em_testes_em ?? '') || a.card.id - b.card.id)
}

function agrupar(itens: Aguardando[], revisados: Map<number, Revisado>): Grupo[] {
  const grupos = new Map<string, Grupo>()
  for (const item of itens) {
    const grupo = grupos.get(item.projeto_slug) ?? { slug: item.projeto_slug, nome: item.projeto_nome, itens: [], pendentes: [] }
    grupo.itens.push(item)
    if (!revisados.has(item.card.id)) grupo.pendentes.push(item)
    grupos.set(item.projeto_slug, grupo)
  }
  return [...grupos.values()]
}

function mensagemDeErro(erro: unknown, padrao: string): string {
  return erro instanceof Error ? erro.message : padrao
}

export function TelaRevisar({ workspaceAtivo, projetos, eventosNovos = [], aoAbrirCard, aoMudar }: TelaRevisarProps) {
  const chave = workspaceAtivo ? String(workspaceAtivo.id) : null
  const [fila, recarregar] = useRecurso(chave, buscarFila)
  const [revisados, setRevisados] = useState<Map<number, Revisado>>(() => new Map())
  const [hoje, setHoje] = useState<number[]>(() => revisadosHoje())
  const [atualId, setAtualId] = useState<number | null>(null)
  const [folhaAberta, setFolhaAberta] = useState(false)
  const [reabrindo, setReabrindo] = useState(false)
  const [motivos, setMotivos] = useState<MotivoRapido[]>([])
  const [motivo, setMotivo] = useState('')
  const [enviando, setEnviando] = useState(false)
  const [erro, setErro] = useState<string | null>(null)
  const [acao, setAcao] = useState<Acao | null>(null)
  const [loteAConfirmar, setLoteAConfirmar] = useState<string | null>(null)
  const confirmarLote = useRef<HTMLButtonElement | null>(null)
  const [ultimoSlug, setUltimoSlug] = useState<string | null>(null)
  const primeiroMotivo = useRef<HTMLButtonElement | null>(null)
  const sequenciaAcoes = useRef(0)

  useEffect(() => {
    if (eventosNovos.some(eventoAlteraAguardando)) recarregar()
  }, [eventosNovos, recarregar])

  useEffect(() => {
    if (!acao) return
    const relogio = window.setTimeout(() => setAcao((atual) => (atual?.id === acao.id ? null : atual)), DURACAO_AVISO_MS)
    return () => window.clearTimeout(relogio)
  }, [acao])

  // Os revisados nesta visita continuam na fila (com o estado), mesmo depois de sair da API.
  const itens = useMemo(() => {
    const daApi = fila.estado === 'pronto' ? fila.dados : []
    const ids = new Set(daApi.map((item) => item.card.id))
    const extras = [...revisados.values()].filter(({ item }) => !ids.has(item.card.id)).map(({ item }) => item)
    return ordenar([...daApi, ...extras])
  }, [fila, revisados])
  const grupos = useMemo(() => agrupar(itens, revisados), [itens, revisados])
  // Ordem de revisão: projeto a projeto, como a fila aparece.
  const sequencia = useMemo(() => grupos.flatMap((grupo) => grupo.itens), [grupos])
  const pendentes = useMemo(() => sequencia.filter((item) => !revisados.has(item.card.id)), [sequencia, revisados])
  const atual = pendentes.find((item) => item.card.id === atualId) ?? pendentes[0] ?? null
  const projetoPorSlug = useMemo(() => new Map(projetos.map((projeto) => [projeto.slug, projeto])), [projetos])

  const proximoDepois = useCallback((id: number, restantes: Aguardando[]): number | null => {
    const indice = sequencia.findIndex((item) => item.card.id === id)
    const depois = sequencia.slice(indice + 1).find((item) => restantes.some((pendente) => pendente.card.id === item.card.id))
    return (depois ?? restantes.find((item) => item.card.id !== id) ?? null)?.card.id ?? null
  }, [sequencia])

  const lembrarHoje = useCallback((ids: number[], somar: boolean) => {
    setHoje((atuais) => {
      const novos = somar ? [...atuais, ...ids] : atuais.filter((id) => !ids.includes(id))
      salvarRevisadosHoje(novos)
      return [...new Set(novos)]
    })
  }, [])

  const registrar = useCallback((lote: Aguardando[], estado: Estado, texto: string) => {
    const ids = lote.map((item) => item.card.id)
    const restantes = pendentes.filter((pendente) => !ids.includes(pendente.card.id))
    setRevisados((atuais) => {
      const novos = new Map(atuais)
      lote.forEach((item) => novos.set(item.card.id, { item, estado }))
      return novos
    })
    lembrarHoje(ids, true)
    setAtualId(proximoDepois(ids[ids.length - 1], restantes))
    setUltimoSlug(lote[0]?.projeto_slug ?? null)
    setReabrindo(false)
    setMotivos([])
    setMotivo('')
    sequenciaAcoes.current += 1
    setAcao({ id: sequenciaAcoes.current, texto, itens: lote })
    aoMudar?.()
  }, [pendentes, proximoDepois, lembrarHoje, aoMudar])

  const concluirItens = useCallback(async (lote: Aguardando[]) => {
    if (lote.length === 0 || enviando) return
    setEnviando(true)
    setErro(null)
    try {
      const { concluidos } = await api.concluirEmTestes(lote[0].projeto_slug, lote.map((item) => item.card.id))
      const feitos = new Set(concluidos)
      const aceitos = lote.filter((item) => feitos.has(item.card.numero))
      if (aceitos.length === 0) {
        setErro(t('revisar.saiuDeEmTestes'))
        recarregar()
        return
      }
      registrar(
        aceitos,
        'concluido',
        aceitos.length === 1
          ? t('revisar.avisoConcluido', { numero: aceitos[0].card.numero })
          : t('revisar.avisoConcluidosLote', { count: aceitos.length, projeto: aceitos[0].projeto_nome }),
      )
    } catch (motivoErro) {
      setErro(mensagemDeErro(motivoErro, t('revisar.erroAoConcluir')))
    } finally {
      setEnviando(false)
    }
  }, [enviando, registrar, recarregar])

  const concluir = useCallback(() => {
    if (atual && !reabrindo) void concluirItens([atual])
  }, [atual, reabrindo, concluirItens])

  const abrirMotivos = useCallback(() => {
    if (!atual || enviando) return
    setReabrindo(true)
    setErro(null)
  }, [atual, enviando])

  const cancelarReabertura = useCallback(() => {
    setReabrindo(false)
    setMotivos([])
    setMotivo('')
    setErro(null)
  }, [])

  const reabrir = useCallback(async () => {
    if (!atual || enviando) return
    const texto = motivo.trim()
    if (!texto && motivos.length === 0) {
      setErro(t('revisar.motivoObrigatorio'))
      primeiroMotivo.current?.focus()
      return
    }
    setEnviando(true)
    setErro(null)
    try {
      await api.reabrirCard(atual.card.id, texto, motivos)
      registrar([atual], 'reaberto', t('revisar.avisoReaberto', { numero: atual.card.numero }))
    } catch (motivoErro) {
      setErro(mensagemDeErro(motivoErro, t('revisar.erroAoReabrir')))
    } finally {
      setEnviando(false)
    }
  }, [atual, enviando, motivo, motivos, registrar])

  const pular = useCallback(() => {
    if (!atual) return
    setAtualId(proximoDepois(atual.card.id, pendentes) ?? atual.card.id)
    cancelarReabertura()
  }, [atual, pendentes, proximoDepois, cancelarReabertura])

  const desfazer = useCallback(async () => {
    if (!acao || enviando) return
    setEnviando(true)
    setErro(null)
    try {
      const porProjeto = new Map<string, Aguardando[]>()
      acao.itens.forEach((item) => porProjeto.set(item.projeto_slug, [...(porProjeto.get(item.projeto_slug) ?? []), item]))
      const devolvidos = new Set<number>()
      for (const [slug, lote] of porProjeto) {
        const resposta = await api.desfazerRevisao(slug, lote.map((item) => item.card.id))
        lote.filter((item) => resposta.devolvidos.includes(item.card.numero)).forEach((item) => devolvidos.add(item.card.id))
      }
      if (devolvidos.size < acao.itens.length) setErro(t('revisar.desfazerParcial'))
      const ids = [...devolvidos]
      setRevisados((atuais) => {
        const novos = new Map(atuais)
        ids.forEach((id) => novos.delete(id))
        return novos
      })
      lembrarHoje(ids, false)
      if (ids.length > 0) setAtualId(ids[0])
      setAcao(null)
      recarregar()
      aoMudar?.()
    } catch (motivoErro) {
      setErro(mensagemDeErro(motivoErro, t('revisar.erroAoDesfazer')))
    } finally {
      setEnviando(false)
    }
  }, [acao, enviando, lembrarHoje, recarregar, aoMudar])

  useEffect(() => {
    if (reabrindo) primeiroMotivo.current?.focus()
  }, [reabrindo])

  useEffect(() => {
    if (loteAConfirmar) confirmarLote.current?.focus()
  }, [loteAConfirmar])

  useEffect(() => {
    const aoTeclar = (evento: KeyboardEvent) => {
      if (evento.key === 'Escape' && (reabrindo || loteAConfirmar)) {
        cancelarReabertura()
        setLoteAConfirmar(null)
        return
      }
      if (evento.defaultPrevented || evento.ctrlKey || evento.metaKey || evento.altKey) return
      if (campoDeTexto(evento.target) || campoDeTexto(document.activeElement) || !atual || reabrindo || loteAConfirmar) return
      const tecla = evento.key.toLocaleLowerCase()
      if (tecla === 'c') {
        evento.preventDefault()
        concluir()
      } else if (tecla === 'r') {
        evento.preventDefault()
        abrirMotivos()
      } else if (evento.key === 'ArrowRight') {
        evento.preventDefault()
        pular()
      }
    }
    window.addEventListener('keydown', aoTeclar)
    return () => window.removeEventListener('keydown', aoTeclar)
  }, [atual, reabrindo, loteAConfirmar, concluir, abrirMotivos, pular, cancelarReabertura])

  const feitos = new Set([...hoje, ...revisados.keys()]).size
  const total = feitos + pendentes.length
  const posicao = atual ? pendentes.findIndex((item) => item.card.id === atual.card.id) + 1 : 0
  const projetoDoVazio = projetoPorSlug.get(ultimoSlug ?? '') ?? projetos[0] ?? null

  if (!workspaceAtivo) return null

  return (
    <div className={`revisar${folhaAberta && atual ? ' revisar--folha-aberta' : ''}`}>
      <header className="revisar__cabecalho">
        <div>
          <h1 className="titulo-tela">{t('revisar.titulo')}</h1>
          {fila.estado === 'pronto' && (
            <p className="texto-apoio revisar__subtitulo-tela">{t('revisar.subtitulo', { count: pendentes.length })}</p>
          )}
        </div>
        {total > 0 && (
          <div className="revisar__hoje">
            <div className="revisar__hoje-topo">
              <span className="texto-apoio">{t('revisar.revisadosHoje')}</span>
              <span>{t('revisar.revisados', { feitos, total })}</span>
            </div>
            <div
              className="revisar__barra"
              role="progressbar"
              aria-label={t('revisar.revisadosHoje')}
              aria-valuemin={0}
              aria-valuemax={total}
              aria-valuenow={feitos}
            >
              <span style={{ width: `${Math.round((feitos / total) * 100)}%` }} />
            </div>
          </div>
        )}
      </header>

      {fila.estado === 'carregando' && <p className="texto-apoio">{t('comum.carregando.texto')}</p>}
      {fila.estado === 'erro' && <p className="aviso-erro">{t('revisar.erroAoCarregar')}</p>}

      {fila.estado === 'pronto' && (
        <div className="revisar__corpo">
          {grupos.length > 0 && (
            <nav className="revisar__fila" aria-label={t('revisar.fila')}>
              {grupos.map((grupo) => (
                <section key={grupo.slug} className="revisar__grupo" aria-label={grupo.nome}>
                  <div className="revisar__grupo-topo">
                    <span className="ponto" style={{ background: corDoProjeto(projetoPorSlug.get(grupo.slug)) }} />
                    <span className="revisar__grupo-nome">{grupo.nome}</span>
                    <span className="revisar__grupo-n">{grupo.pendentes.length}</span>
                    {grupo.pendentes.length > 1 && (
                      <button
                        type="button"
                        className="revisar__lote"
                        disabled={enviando}
                        onClick={() => {
                          if (grupo.pendentes.length > LOTE_SEM_CONFIRMAR) setLoteAConfirmar(grupo.slug)
                          else void concluirItens(grupo.pendentes)
                        }}
                      >
                        {t('revisar.concluirOsN', { count: grupo.pendentes.length })}
                      </button>
                    )}
                  </div>
                  {loteAConfirmar === grupo.slug && (
                    <div className="revisar__confirmacao" role="alertdialog" aria-labelledby={`revisar-lote-${grupo.slug}`}>
                      <p id={`revisar-lote-${grupo.slug}`}>{t('revisar.confirmarLote', { count: grupo.pendentes.length, projeto: grupo.nome })}</p>
                      <div className="revisar__confirmacao-botoes">
                        <button
                          ref={confirmarLote}
                          type="button"
                          className="botao-verde botao-pequeno"
                          disabled={enviando}
                          onClick={() => {
                            setLoteAConfirmar(null)
                            void concluirItens(grupo.pendentes)
                          }}
                        >
                          {t('revisar.concluirOsN', { count: grupo.pendentes.length })}
                        </button>
                        <button type="button" className="botao-claro botao-pequeno" onClick={() => setLoteAConfirmar(null)}>{t('comum.cancelar.texto')}</button>
                      </div>
                    </div>
                  )}
                  <ul className="revisar__itens">
                    {grupo.itens.map((item) => (
                      <ItemDaFila
                        key={item.card.id}
                        item={item}
                        estado={revisados.get(item.card.id)?.estado}
                        ativo={atual?.card.id === item.card.id}
                        aoAbrir={() => {
                          setAtualId(item.card.id)
                          setFolhaAberta(true)
                          cancelarReabertura()
                        }}
                      />
                    ))}
                  </ul>
                </section>
              ))}
            </nav>
          )}

          <section className="revisar__folha" aria-label={t('revisar.cardEmRevisao')}>
            {atual ? (
              <FolhaDeLeitura
                item={atual}
                cor={corDoProjeto(projetoPorSlug.get(atual.projeto_slug))}
                posicao={posicao}
                totalPendentes={pendentes.length}
                reabrindo={reabrindo}
                motivos={motivos}
                motivo={motivo}
                enviando={enviando}
                erro={erro}
                primeiroMotivo={primeiroMotivo}
                aoAlternarMotivo={(id) => setMotivos((atuais) => (atuais.includes(id) ? atuais.filter((m) => m !== id) : [...atuais, id]))}
                aoMudarMotivo={setMotivo}
                aoVoltar={() => setFolhaAberta(false)}
                aoConcluir={concluir}
                aoAbrirMotivos={abrirMotivos}
                aoReabrir={() => void reabrir()}
                aoCancelarReabertura={cancelarReabertura}
                aoPular={pular}
                aoAbrir={() => aoAbrirCard(atual.projeto_slug, atual.card.tipo === 'bug' ? 'bugs' : 'kanban', atual.card.id)}
              />
            ) : (
              <div className="revisar__vazio">
                {projetoDoVazio && (
                  <div className="revisar__vazio-ilha" aria-hidden="true">
                    <Island {...propsDaIlha(projetoDoVazio.ilha, projetoDoVazio.tipo, { variante: varianteDoProjeto(projetoDoVazio) })} />
                  </div>
                )}
                <h2 className="revisar__titulo">{t('revisar.tudoRevisado')}</h2>
                <p className="texto-apoio">{t('revisar.proximosEntramAqui')}</p>
                {erro && <p className="aviso-erro" role="alert">{erro}</p>}
              </div>
            )}
          </section>
        </div>
      )}

      {acao && (
        <div className="revisar__aviso" role="status">
          <span>{acao.texto}</span>
          <button type="button" disabled={enviando} onClick={() => void desfazer()}>{t('revisar.desfazer')}</button>
        </div>
      )}
    </div>
  )
}

function corDoProjeto(projeto: ProjetoComIlha | undefined): string {
  return projeto ? COR_ATIVIDADE[projeto.ilha.atividade] : 'var(--sk-stale)'
}

function ItemDaFila({ item, estado, ativo, aoAbrir }: { item: Aguardando; estado?: Estado; ativo: boolean; aoAbrir: () => void }) {
  const { card } = item
  const antigo = diasEmTestes(card.em_testes_em) > LIMITE_DIAS_ESPERA
  const agente = autorDe(card.agente_atual ?? card.autor)
  const rotuloEstado = estado === 'concluido'
    ? t('revisar.estadoConcluido')
    : estado === 'reaberto' ? t('revisar.estadoReaberto') : t('revisar.estadoPendente')
  return (
    <li>
      <button
        type="button"
        className={`revisar__item${ativo ? ' revisar__item--atual' : ''}${estado ? ` revisar__item--${estado}` : ''}`}
        aria-current={ativo ? 'true' : undefined}
        disabled={Boolean(estado)}
        onClick={aoAbrir}
      >
        <span className="revisar__estado" role="img" aria-label={rotuloEstado}>
          {estado === 'concluido' ? '✓' : estado === 'reaberto' ? '↺' : ''}
        </span>
        <span className="revisar__item-textos">
          <span className="revisar__item-titulo">{card.titulo}</span>
          <span className="revisar__item-meta">
            <span className="mono">#{card.numero}</span>
            <span>{agente.nome}</span>
            {card.em_testes_em && (
              <span className={`revisar__idade${antigo && !estado ? ' revisar__idade--antiga' : ''}`}>{tempoRelativo(card.em_testes_em)}</span>
            )}
          </span>
        </span>
      </button>
    </li>
  )
}

interface FolhaDeLeituraProps {
  item: Aguardando
  cor: string
  posicao: number
  totalPendentes: number
  reabrindo: boolean
  motivos: MotivoRapido[]
  motivo: string
  enviando: boolean
  erro: string | null
  primeiroMotivo: RefObject<HTMLButtonElement | null>
  aoAlternarMotivo: (id: MotivoRapido) => void
  aoMudarMotivo: (texto: string) => void
  aoVoltar: () => void
  aoConcluir: () => void
  aoAbrirMotivos: () => void
  aoReabrir: () => void
  aoCancelarReabertura: () => void
  aoPular: () => void
  aoAbrir: () => void
}

function nomeDoTipo(tipo: Aguardando['card']['tipo']): string {
  if (tipo === 'feature') return t('comum.feature.texto')
  if (tipo === 'bug') return t('comum.bug.texto')
  return t('comum.tarefa.texto')
}

function FolhaDeLeitura({
  item, cor, posicao, totalPendentes, reabrindo, motivos, motivo, enviando, erro, primeiroMotivo,
  aoAlternarMotivo, aoMudarMotivo, aoVoltar, aoConcluir, aoAbrirMotivos, aoReabrir, aoCancelarReabertura, aoPular, aoAbrir,
}: FolhaDeLeituraProps) {
  const { card } = item
  const ator = card.agente_atual ?? card.autor
  const agente = autorDe(ator)
  const passos = card.testar ?? []
  const resumo = card.nota_agente?.trim() || card.descricao.trim()
  const changelog = entradasDoChangelog(card.changelog_linha)
  const commits = item.commits ?? (item.commit ? [item.commit] : [])
  const anexos = item.anexos ?? []
  const antigo = diasEmTestes(card.em_testes_em) > LIMITE_DIAS_ESPERA
  return (
    <article className="revisar__detalhe" aria-labelledby={`revisar-titulo-${card.id}`}>
      <div className="revisar__rolagem">
        <div className="revisar__leitura">
          <button type="button" className="revisar__voltar botao-claro" onClick={aoVoltar}>{t('revisar.voltarParaAFila')}</button>
          <div className="revisar__cabeca">
            <div className="revisar__trilha">
              <span className="revisar__projeto"><span className="ponto" style={{ background: cor }} />{item.projeto_nome}</span>
              {item.marco_nome && <><span aria-hidden="true">/</span><span>{item.marco_nome}</span></>}
              <span className="revisar__posicao">{t('revisar.posicao', { posicao, total: totalPendentes })}</span>
            </div>
            <h2 id={`revisar-titulo-${card.id}`} className="revisar__titulo">{card.titulo}</h2>
            <div className="revisar__etiquetas">
              <span className="mono texto-apoio">#{card.numero}</span>
              <span className={`etiqueta-tipo etiqueta-tipo--${card.tipo}`}>{nomeDoTipo(card.tipo)}</span>
              <span className="etiqueta etiqueta--neutra revisar__agente"><AvatarAutor ator={ator} />{agente.nome}</span>
              {card.em_testes_em && (
                <span className={`etiqueta etiqueta--neutra${antigo ? ' revisar__espera--antiga' : ''}`}>
                  {t('revisar.emTestesHa', { tempo: tempoRelativo(card.em_testes_em) })}
                </span>
              )}
            </div>
            {resumo && <p className="revisar__resumo">{resumo}</p>}
          </div>

          <section className="revisar__secao" aria-labelledby={`revisar-testar-${card.id}`}>
            <h3 id={`revisar-testar-${card.id}`} className="revisar__subtitulo">{t('revisar.comoTestar')}</h3>
            {passos.length > 0 ? (
              <ol className="revisar__passos">
                {passos.map((passo, indice) => (
                  <li key={`${card.id}-${indice}`}>
                    <label className="revisar__passo">
                      <input type="checkbox" />
                      <span>{passo}</span>
                    </label>
                  </li>
                ))}
              </ol>
            ) : (
              <p className="revisar__sem-passos">{t('revisar.semPassos')}</p>
            )}
          </section>

          <section className="revisar__secao" aria-labelledby={`revisar-changelog-${card.id}`}>
            <h3 id={`revisar-changelog-${card.id}`} className="revisar__subtitulo">{t('revisar.noChangelog')}</h3>
            {changelog.length > 0 ? (
              <ul className={`revisar__changelog${changelog.some((entrada) => entrada.categoria) ? '' : ' revisar__changelog--sem-categoria'}`}>
                {changelog.map((entrada, indice) => (
                  <li key={`${card.id}-cl-${indice}`}>
                    {changelog.some((item) => item.categoria) && (entrada.categoria ? <span className="revisar__categoria">{entrada.categoria}</span> : <span aria-hidden="true" />)}
                    <span>{entrada.texto}</span>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="texto-apoio">{t('revisar.semLinhaNoChangelog')}</p>
            )}
          </section>

          <section className="revisar__secao" aria-labelledby={`revisar-evidencias-${card.id}`}>
            <h3 id={`revisar-evidencias-${card.id}`} className="revisar__subtitulo">{t('revisar.commitsEAnexos')}</h3>
            {commits.length === 0 && anexos.length === 0 && <p className="texto-apoio">{t('revisar.semCommitsNemAnexos')}</p>}
            {commits.length > 0 && (
              <ul className="revisar__commits">
                {commits.map((commit) => (
                  <li key={commit.hash_curto}><code>{commit.hash_curto}</code><span>{commit.titulo}</span></li>
                ))}
              </ul>
            )}
            {anexos.length > 0 && (
              <div className="revisar__anexos">
                {anexos.map((anexo, indice) => (
                  <ImagemAnexo key={anexo.id} anexo={anexo} descricao={t('revisar.anexoN', { numero: indice + 1, card: card.numero })} />
                ))}
              </div>
            )}
          </section>

          {reabrindo && (
            <section className="revisar__motivo" aria-labelledby={`revisar-motivo-${card.id}`}>
              <h3 id={`revisar-motivo-${card.id}`} className="revisar__subtitulo">{t('revisar.oQueNaoFuncionou')}</h3>
              <div className="revisar__motivos" role="group" aria-label={t('revisar.motivosRapidos')}>
                {MOTIVOS.map((opcao, indice) => (
                  <button
                    key={opcao}
                    ref={indice === 0 ? primeiroMotivo : undefined}
                    type="button"
                    className="revisar__motivo-chip"
                    aria-pressed={motivos.includes(opcao)}
                    onClick={() => aoAlternarMotivo(opcao)}
                  >
                    {rotuloDoMotivo(opcao)}
                  </button>
                ))}
              </div>
              <textarea
                aria-label={t('revisar.detalhesParaOAgente')}
                rows={3}
                maxLength={2000}
                value={motivo}
                onChange={(evento) => aoMudarMotivo(evento.target.value)}
                onKeyDown={(evento) => {
                  if (evento.key === 'Enter' && (evento.ctrlKey || evento.metaKey)) {
                    evento.preventDefault()
                    aoReabrir()
                  }
                }}
              />
              <span className="texto-apoio">{t('revisar.motivoVaiParaOAgente')}</span>
            </section>
          )}
          {erro && <p className="aviso-erro" role="alert">{erro}</p>}
        </div>
      </div>

      <div className="revisar__acoes">
        {reabrindo ? (
          <>
            <button type="button" className="botao-vermelho revisar__botao" disabled={enviando} onClick={aoReabrir}>{t('revisar.reabrirOCard')}</button>
            <button type="button" className="botao-claro revisar__botao" onClick={aoCancelarReabertura}>{t('comum.cancelar.texto')}</button>
          </>
        ) : (
          <>
            <button type="button" className="botao-verde revisar__botao" disabled={enviando} onClick={aoConcluir}>
              {t('revisar.concluir')} <kbd aria-hidden="true">{'C'}</kbd>
            </button>
            <button type="button" className="botao-claro revisar__botao revisar__botao--reabrir" disabled={enviando} onClick={aoAbrirMotivos}>
              {t('comum.reabrir.texto')} <kbd aria-hidden="true">{'R'}</kbd>
            </button>
            <button type="button" className="botao-claro revisar__botao" disabled={enviando || totalPendentes < 2} onClick={aoPular}>
              {t('revisar.pular')} <kbd aria-hidden="true">→</kbd>
            </button>
            <button type="button" className="botao-claro revisar__botao revisar__abrir" onClick={aoAbrir}>{t('revisar.abrirOCard')}</button>
          </>
        )}
      </div>
    </article>
  )
}
