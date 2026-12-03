// SPDX-License-Identifier: AGPL-3.0-or-later
import { t } from '../../i18n/idioma.ts'
// Kanban em tela cheia: quatro colunas com arrastar e soltar (dnd-kit), ordem
// persistida pela API, limite em "Em andamento" e filtros. Toda ação aqui é do
// usuário, então mover para "Concluído" é permitido (os agentes não podem).

import {
  closestCorners,
  DndContext,
  DragOverlay,
  KeyboardSensor,
  PointerSensor,
  useDroppable,
  useSensor,
  useSensors,
  type Announcements,
  type DragEndEvent,
  type DragOverEvent,
  type DragStartEvent,
  type UniqueIdentifier,
} from '@dnd-kit/core'
import {
  SortableContext,
  sortableKeyboardCoordinates,
  useSortable,
  verticalListSortingStrategy,
} from '@dnd-kit/sortable'
import { CSS } from '@dnd-kit/utilities'
import { useEffect, useMemo, useRef, useState, type FormEvent, type ReactNode } from 'react'
import { api } from '../../api/cliente.ts'
import type { Ator, Card, Coluna, Componente, EventoDoWorkspace, Marco, PresencaAgente, Projeto, TipoCard } from '../../api/tipos.ts'
import { useRecurso } from '../../api/useRecurso.ts'
import { CamposDoCard } from '../../componentes/CamposDoCard.tsx'
import { CartaoKanban } from '../../componentes/CartaoKanban.tsx'
import { DetalheCard } from '../../componentes/DetalheCard.tsx'
import { autorDe } from '../../util/autores.ts'
import { ComponentesDoProjeto } from '../../util/componentes.ts'
import { eventoAlteraCard, eventoAlteraMarco, movimentoDoAgente } from '../../util/eventos.ts'
import {
  aplicarMovimento,
  colunaDoCard,
  COLUNAS,
  destinoDoArraste,
  filtrarQuadro,
  limitarConcluidos,
  passosDoTexto,
  passosValidos,
  FILTROS_PADRAO,
  idDaColuna,
  montarQuadro,
  passouDoLimite,
  posicaoReal,
  type Filtros,
  type Quadro,
} from '../../util/kanban.ts'

interface AbaKanbanProps {
  projeto: Projeto
  eventosNovos?: EventoDoWorkspace[]
  presencas?: PresencaAgente[]
  aoMudar: () => void
  /** Card a abrir no detalhe ao entrar (ex.: clicado nas Estatísticas). */
  cardParaAbrir?: number | null
  /** Atualiza o deep link quando uma pessoa abre um card. */
  aoAbrirCard?: (cardId: number) => void
  /** O detalhe aberto por `cardParaAbrir` foi fechado. */
  aoFecharCardAberto?: () => void
  /** Solicitação vinda da paleta para abrir o formulário nativo de novo card. */
  novoCardPelaPaleta?: number | null
  aoConsumirNovoCardPelaPaleta?: () => void
}

const buscarCards = (slug: string, sinal: AbortSignal) => api.cards(slug, sinal)
const buscarMarcos = (slug: string, sinal: AbortSignal) => api.marcos(slug, sinal)

const NOME_COLUNA = Object.fromEntries(COLUNAS.map((coluna) => [coluna.id, coluna.nome])) as Record<
  Coluna,
  string
>

function descreverAlvo(id: UniqueIdentifier | undefined, quadro: Quadro): string {
  if (id === undefined) return t("projeto.kanban.foraDasColunas.texto")
  const texto = String(id)
  if (texto.startsWith('coluna-')) return NOME_COLUNA[texto.slice(7) as Coluna]
  const coluna = colunaDoCard(quadro, Number(id))
  return coluna ? NOME_COLUNA[coluna] : t("projeto.kanban.foraDasColunas.texto")
}

function CartaoOrdenavel({
  card,
  marco,
  movido,
  presencas,
  recolhido,
  aoAlternarRecolhimento,
  aoMover,
  aoDetalhar,
}: {
  card: Card
  marco: string | null
  movido: 'a' | 'b' | null
  presencas: PresencaAgente[]
  recolhido: boolean
  aoAlternarRecolhimento: () => void
  aoMover: (coluna: Coluna) => void
  aoDetalhar: () => void
}) {
  const { attributes, listeners, setNodeRef, transform, transition, isDragging } = useSortable({
    id: card.id,
  })
  return (
    <div
      ref={setNodeRef}
      className={`kanban__item${isDragging ? ' kanban__item--fantasma' : ''}`}
      style={{ transform: CSS.Transform.toString(transform), transition }}
      {...attributes}
      aria-roledescription={t('comum.cardArrastavel')}
      {...listeners}
    >
      <CartaoKanban
        card={card}
        marco={marco}
        movido={movido}
        presencas={presencas}
        recolhido={recolhido}
        aoAlternarRecolhimento={aoAlternarRecolhimento}
        aoMover={aoMover}
        aoDetalhar={aoDetalhar}
      />
    </div>
  )
}

interface EstadoRecolhimento {
  todosRecolhidos: boolean
  excecoes: Set<number>
}

const ESTADO_EXPANDIDO: EstadoRecolhimento = { todosRecolhidos: false, excecoes: new Set() }

function ColunaKanban({
  coluna,
  quantidade,
  dica,
  destacada,
  estourada,
  children,
}: {
  coluna: (typeof COLUNAS)[number]
  quantidade: string
  dica: string
  destacada: boolean
  estourada: boolean
  children: ReactNode
}) {
  const { setNodeRef } = useDroppable({ id: idDaColuna(coluna.id) })
  const classes = ['kanban__coluna']
  if (destacada) classes.push('kanban__coluna--destino')
  if (estourada) classes.push('kanban__coluna--estourada')
  return (
    <section ref={setNodeRef} className={classes.join(' ')} aria-label={coluna.nome}>
      <header className="kanban__cabecalho">
        <span className="ponto ponto--grande" style={{ background: coluna.cor }} />
        <span className="kanban__nome">{coluna.nome}</span>
        <span className="mono texto-apoio">{quantidade}</span>
        {dica && <span className="kanban__dica">{dica}</span>}
      </header>
      {children}
    </section>
  )
}

function NovoCard({ slug, aoCriar, nonce, aoConsumir }: { slug: string; aoCriar: () => void; nonce?: number | null; aoConsumir?: () => void }) {
  const [abertoManual, setAbertoManual] = useState(false)
  const aberto = abertoManual || (nonce !== null && nonce !== undefined)
  const [titulo, setTitulo] = useState('')
  const [tipo, setTipo] = useState<TipoCard>('tarefa')
  const [descricao, setDescricao] = useState('')
  const [passos, setPassos] = useState('')
  const [erro, setErro] = useState<string | null>(null)
  const listaDePassos = passosDoTexto(passos)

  const cancelar = () => {
    setAbertoManual(false)
    aoConsumir?.()
  }

  const enviar = async (evento: FormEvent) => {
    evento.preventDefault()
    if (!titulo.trim() || !passosValidos(listaDePassos)) return
    try {
      await api.criarCard(slug, {
        titulo: titulo.trim(),
        tipo,
        ...(descricao.trim() && { descricao: descricao.trim() }),
        ...(listaDePassos.length > 0 && { passos: listaDePassos }),
      })
      setTitulo('')
      setDescricao('')
      setPassos('')
      cancelar()
      setErro(null)
      aoCriar()
    } catch (motivo) {
      setErro(motivo instanceof Error ? motivo.message : t("projeto.kanban.naoFoiPossivelCriarOCard.texto"))
    }
  }

  if (!aberto) {
    return (
      <button type="button" className="kanban__adicionar" onClick={() => setAbertoManual(true)}>
        {t("projeto.kanban.adicionarCard.texto")}</button>
    )
  }
  return (
    <form className="kanban__formulario" onSubmit={enviar}>
      <input
        aria-label={t("projeto.kanban.tituloDoCard.texto")}
        placeholder={t("projeto.kanban.tituloDoCard.texto")}
        value={titulo}
        onChange={(evento) => setTitulo(evento.target.value)}
        autoFocus
      />
      <select aria-label={t("projeto.kanban.tipoDoCard.texto")} value={tipo} onChange={(evento) => setTipo(evento.target.value as TipoCard)}>
        <option value="tarefa">{t("comum.tarefa.texto")}</option>
        <option value="feature">{t("comum.feature.texto")}</option>
        <option value="bug">{t("comum.bug.texto")}</option>
      </select>
      <CamposDoCard descricao={descricao} passos={passos} aoMudarDescricao={setDescricao} aoMudarPassos={setPassos} />
      {erro && <p className="aviso-erro">{erro}</p>}
      <div className="linha-botoes">
        <button type="submit" className="botao-escuro botao-pequeno" disabled={!passosValidos(listaDePassos)}>
          {t("projeto.kanban.adicionar.texto")}</button>
        <button type="button" className="botao-claro botao-pequeno" onClick={cancelar}>
          {t("comum.cancelar.texto")}</button>
      </div>
    </form>
  )
}

function BarraDeFiltros({
  filtros,
  marcos,
  componentes,
  autores,
  aoMudar,
}: {
  filtros: Filtros
  marcos: Marco[]
  componentes: Componente[]
  autores: Ator[]
  aoMudar: (filtros: Filtros) => void
}) {
  const valorMarco = typeof filtros.marco === 'number' ? String(filtros.marco) : filtros.marco
  const valorComponente = typeof filtros.componente === 'number' ? String(filtros.componente) : (filtros.componente ?? 'todos')
  return (
    <div className="kanban__filtros">
      <select
        aria-label={t("projeto.kanban.filtrarPorMarco.texto")}
        value={valorMarco}
        onChange={(evento) => {
          const valor = evento.target.value
          aoMudar({ ...filtros, marco: valor === 'todos' || valor === 'sem' ? valor : Number(valor) })
        }}
      >
        <option value="todos">{t("projeto.kanban.todosOsMarcos.texto")}</option>
        <option value="sem">{t("comum.semMarco.texto")}</option>
        {marcos.map((marco) => (
          <option key={marco.id} value={marco.id}>
            {[marco.versao_alvo, marco.nome].filter(Boolean).join(' · ')}
          </option>
        ))}
      </select>
      {componentes.length > 1 && (
        <select
          aria-label={t("projeto.kanban.filtrarPorComponente.texto")}
          value={valorComponente}
          onChange={(evento) => {
            const valor = evento.target.value
            aoMudar({ ...filtros, componente: valor === 'todos' || valor === 'sem' ? valor : Number(valor) })
          }}
        >
          <option value="todos">{t("projeto.kanban.todosOsComponentes.texto")}</option>
          <option value="sem">{t("projeto.kanban.semComponente.texto")}</option>
          {componentes.map((item) => (
            <option key={item.id} value={item.id}>
              {item.nome}
            </option>
          ))}
        </select>
      )}
      <select
        aria-label={t("projeto.kanban.filtrarPorTipo.texto")}
        value={filtros.tipo}
        onChange={(evento) => aoMudar({ ...filtros, tipo: evento.target.value as Filtros['tipo'] })}
      >
        <option value="todos">{t("comum.todosOsTipos.texto")}</option>
        <option value="feature">{t("comum.feature.texto")}</option>
        <option value="bug">{t("comum.bug.texto")}</option>
        <option value="tarefa">{t("comum.tarefa.texto")}</option>
      </select>
      <select
        aria-label={t("projeto.kanban.filtrarPorAutor.texto")}
        value={filtros.autor}
        onChange={(evento) => aoMudar({ ...filtros, autor: evento.target.value as Filtros['autor'] })}
      >
        <option value="todos">{t("projeto.kanban.qualquerAutor.texto")}</option>
        {autores.map((ator) => (
          <option key={ator} value={ator}>
            {autorDe(ator).nome}
          </option>
        ))}
      </select>
      <label className="kanban__ocultar">
        <input
          type="checkbox"
          checked={filtros.ocultarConcluidosAntigos}
          onChange={(evento) => aoMudar({ ...filtros, ocultarConcluidosAntigos: evento.target.checked })}
        />
        {t("projeto.kanban.ocultarConcluidosHaMaisDeDias.texto")}</label>
      <span className="kanban__legenda">
        {autores.map((ator) => (
          <span key={ator} className="selo-autor">
            <span className="ponto" style={{ background: autorDe(ator).cor }} />
            {autorDe(ator).nome}
          </span>
        ))}
      </span>
    </div>
  )
}

export function AbaKanban({
  projeto,
  eventosNovos = [],
  presencas = [],
  aoMudar,
  cardParaAbrir = null,
  aoAbrirCard,
  aoFecharCardAberto,
  novoCardPelaPaleta = null,
  aoConsumirNovoCardPelaPaleta,
}: AbaKanbanProps) {
  const [recurso, recarregar] = useRecurso(projeto.slug, buscarCards)
  const [marcos, recarregarMarcos] = useRecurso(projeto.slug, buscarMarcos)
  const nomeDoMarco = useMemo(
    () => new Map((marcos.estado === 'pronto' ? marcos.dados : []).map((marco) => [marco.id, marco.nome])),
    [marcos],
  )
  const [filtros, setFiltros] = useState<Filtros>(FILTROS_PADRAO)
  const [mostrarTodosConcluidos, setMostrarTodosConcluidos] = useState(false)
  const [recolhimentoPorProjeto, setRecolhimentoPorProjeto] = useState<Map<string, EstadoRecolhimento>>(() => new Map())
  const [ajuste, setAjuste] = useState<{ base: Card[]; quadro: Quadro } | null>(null)
  const [movido, setMovido] = useState<{ id: number; vez: 'a' | 'b' } | null>(null)
  const cardsAtuais = useRef<Card[] | null>(null)
  const movimentoPendente = useRef<{ id: number; base: Card[] | null } | null>(null)
  const [arrastado, setArrastado] = useState<number | null>(null)
  const [colunaSobre, setColunaSobre] = useState<Coluna | null>(null)
  const [erro, setErro] = useState<string | null>(null)
  const [cardDetalhadoLocal, setCardDetalhadoLocal] = useState<Card | null>(null)

  useEffect(() => {
    cardsAtuais.current = recurso.estado === 'pronto' ? recurso.dados : null
  }, [recurso])

  useEffect(() => {
    const doProjeto = eventosNovos.filter((evento) => evento.projeto_slug === projeto.slug)
    const alteraCards = doProjeto.some(eventoAlteraCard)
    const alteraMarcos = doProjeto.some(eventoAlteraMarco)
    if (!alteraCards && !alteraMarcos) return

    if (alteraCards) {
      const movimento = [...doProjeto].reverse().map(movimentoDoAgente).find((item) => item !== null)
      if (movimento) movimentoPendente.current = { id: movimento.id, base: cardsAtuais.current }
      recarregar()
    }
    if (alteraMarcos) recarregarMarcos()
  }, [eventosNovos, projeto.slug, recarregar, recarregarMarcos])

  useEffect(() => {
    const pendente = movimentoPendente.current
    if (!pendente || recurso.estado !== 'pronto' || pendente.base === recurso.dados) return
    movimentoPendente.current = null
    if (!recurso.dados.some((card) => card.id === pendente.id)) return
    setMovido((atual) => ({ id: pendente.id, vez: atual?.vez === 'a' ? 'b' : 'a' }))
  }, [recurso])
  const sensores = useSensors(
    useSensor(PointerSensor, { activationConstraint: { distance: 6 } }),
    useSensor(KeyboardSensor, { coordinateGetter: sortableKeyboardCoordinates }),
  )

  if (recurso.estado === 'carregando') return <p className="texto-apoio">{t("projeto.kanban.carregandoKanban.texto")}</p>
  if (recurso.estado === 'erro') return <p className="aviso-erro">{t("projeto.kanban.naoFoiPossivelCarregarOsCards.texto")}</p>

  const base = recurso.dados
  const recolhimento = recolhimentoPorProjeto.get(projeto.slug) ?? ESTADO_EXPANDIDO
  const estaRecolhido = (cardId: number) => recolhimento.todosRecolhidos !== recolhimento.excecoes.has(cardId)
  const alternarRecolhimento = (cardId: number) => {
    setRecolhimentoPorProjeto((atual) => {
      const estado = atual.get(projeto.slug) ?? ESTADO_EXPANDIDO
      const excecoes = new Set(estado.excecoes)
      if (excecoes.has(cardId)) excecoes.delete(cardId)
      else excecoes.add(cardId)
      const proximo = new Map(atual)
      proximo.set(projeto.slug, { ...estado, excecoes })
      return proximo
    })
  }
  const recolherTodos = (recolhido: boolean) => {
    setRecolhimentoPorProjeto((atual) => {
      const proximo = new Map(atual)
      proximo.set(projeto.slug, { todosRecolhidos: recolhido, excecoes: new Set() })
      return proximo
    })
  }
  const idDetalhado = cardParaAbrir ?? cardDetalhadoLocal?.id ?? null
  const cardDetalhadoAtual = idDetalhado === null ? null : base.find((card) => card.id === idDetalhado) ?? null
  const completo = ajuste && ajuste.base === base ? ajuste.quadro : montarQuadro(base)
  const concluidos = limitarConcluidos(
    filtrarQuadro(completo, filtros),
    projeto.visiveis_concluido,
    mostrarTodosConcluidos,
  )
  const visivel = concluidos.quadro
  const limite = projeto.limite_em_andamento
  const estourou = passouDoLimite(completo, limite)
  const cardArrastado = arrastado === null ? null : base.find((card) => card.id === arrastado) ?? null

  const mover = async (cardId: number, coluna: Coluna, posicao: number) => {
    setAjuste({ base, quadro: aplicarMovimento(completo, cardId, coluna, posicao) })
    setMovido((atual) => ({ id: cardId, vez: atual?.vez === 'a' ? 'b' : 'a' }))
    setErro(null)
    try {
      await api.editarCard(cardId, { coluna, posicao })
      aoMudar()
    } catch (motivo) {
      setAjuste(null)
      setErro(motivo instanceof Error ? motivo.message : t("projeto.kanban.naoFoiPossivelMoverOCard.texto"))
    } finally {
      recarregar()
    }
  }

  const aoComecar = ({ active }: DragStartEvent) => setArrastado(Number(active.id))

  const aoPassar = ({ active, over }: DragOverEvent) => {
    const destino = over ? destinoDoArraste(visivel, Number(active.id), over.id) : null
    setColunaSobre(destino?.coluna ?? null)
  }

  const aoSoltar = ({ active, over }: DragEndEvent) => {
    setArrastado(null)
    setColunaSobre(null)
    if (!over) return
    const cardId = Number(active.id)
    const solto = active.rect.current.translated
    const abaixo = solto !== null && solto.top + solto.height / 2 > over.rect.top + over.rect.height / 2
    const destino = destinoDoArraste(visivel, cardId, over.id, abaixo)
    const origem = colunaDoCard(completo, cardId)
    if (!destino || !origem) return
    const posicao = posicaoReal(completo, visivel, cardId, destino.coluna, destino.indice)
    const atual = completo[origem].findIndex((card) => card.id === cardId)
    if (destino.coluna === origem && posicao === atual) return
    void mover(cardId, destino.coluna, posicao)
  }

  const anuncios: Announcements = {
    onDragStart: ({ active }) => t("projeto.kanban.cardPego.texto", { p0: descreverCard(active.id) }),
    onDragOver: ({ active, over }) =>
      t("projeto.kanban.cardSobre.texto", { p0: descreverCard(active.id), p1: descreverAlvo(over?.id, visivel) }),
    onDragEnd: ({ active, over }) =>
      t("projeto.kanban.cardSoltoEm.texto", { p0: descreverCard(active.id), p1: descreverAlvo(over?.id, visivel) }),
    onDragCancel: ({ active }) => t("projeto.kanban.movimentoDoCardCancelado.texto", { p0: descreverCard(active.id) }),
  }
  function descreverCard(id: UniqueIdentifier): string {
    const card = base.find((item) => item.id === Number(id))
    return card ? `#${card.numero}` : ''
  }

  const dica = (coluna: Coluna): string => {
    if (coluna === 'doing') return estourou ? `${completo.doing.length}/${limite}` : t("projeto.kanban.max.texto", { p0: limite })
    if (coluna === 'testing') return t("projeto.kanban.aguardandoVoce.texto")
    if (coluna === 'done' && filtros.ocultarConcluidosAntigos) return t("comum.ultimosDias.texto")
    return ''
  }

  return (
    <ComponentesDoProjeto.Provider value={projeto.componentes ?? []}>
    <div className="kanban">
      <div className="kanban__apresentacao" role="group" aria-label={t("projeto.kanban.apresentacaoDosCards.texto")}>
        <button type="button" onClick={() => recolherTodos(true)}>{t("projeto.kanban.recolherTodos.texto")}</button>
        <button type="button" onClick={() => recolherTodos(false)}>{t("projeto.kanban.expandirTodos.texto")}</button>
      </div>
      <BarraDeFiltros
        filtros={filtros}
        marcos={marcos.estado === 'pronto' ? marcos.dados : []}
        componentes={projeto.componentes ?? []}
        autores={[...new Set(['voce', 'claude', 'codex', ...base.map((card) => card.autor)])]}
        aoMudar={setFiltros}
      />
      {estourou && (
        <p className="kanban__alerta" role="status">{t("frases.kanban.emAndamentoTemCardsAcimaDoLimiteDe", { length: completo.doing.length, limite: limite })}</p>
      )}
      {erro && (
        <p className="aviso-erro" role="alert">
          {erro}
        </p>
      )}
      <DndContext
        sensors={sensores}
        collisionDetection={closestCorners}
        onDragStart={aoComecar}
        onDragOver={aoPassar}
        onDragEnd={aoSoltar}
        onDragCancel={() => {
          setArrastado(null)
          setColunaSobre(null)
        }}
        accessibility={{
          announcements: anuncios,
          screenReaderInstructions: {
            draggable:
              t("projeto.kanban.paraPegarUmCardPressioneEspacoOuEnterUse.texto"),
          },
        }}
      >
        <div className="kanban__rolagem">
          <div className="kanban__colunas">
            {COLUNAS.map((coluna) => (
              <ColunaKanban
                key={coluna.id}
                coluna={coluna}
                quantidade={String(coluna.id === 'done' ? concluidos.total : visivel[coluna.id].length)}
                dica={dica(coluna.id)}
                destacada={colunaSobre === coluna.id}
                estourada={coluna.id === 'doing' && estourou}
              >
                <SortableContext
                  items={visivel[coluna.id].map((card) => card.id)}
                  strategy={verticalListSortingStrategy}
                >
                  {visivel[coluna.id].map((card) => (
                    <CartaoOrdenavel
                      key={card.id}
                      card={card}
                      marco={card.marco_id === null ? null : nomeDoMarco.get(card.marco_id) ?? null}
                      movido={movido?.id === card.id ? movido.vez : null}
                      presencas={presencas}
                      recolhido={estaRecolhido(card.id)}
                      aoAlternarRecolhimento={() => alternarRecolhimento(card.id)}
                      aoMover={(destino) => void mover(card.id, destino, completo[destino].length)}
                      aoDetalhar={() => {
                        if (aoAbrirCard) aoAbrirCard(card.id)
                        else setCardDetalhadoLocal(card)
                      }}
                    />
                  ))}
                </SortableContext>
                {coluna.id === 'done' && (concluidos.ocultos > 0 || mostrarTodosConcluidos) && (
                  <button
                    type="button"
                    className="kanban__mostrar-tudo"
                    aria-expanded={mostrarTodosConcluidos}
                    onClick={() => setMostrarTodosConcluidos((atual) => !atual)}
                  >
                    {mostrarTodosConcluidos ? t("comum.mostrarMenos.texto") : t("projeto.kanban.mostrarTudo.texto", { p0: concluidos.total })}
                  </button>
                )}
                {coluna.id === 'todo' && (
                  <NovoCard
                    slug={projeto.slug}
                    nonce={novoCardPelaPaleta}
                    aoConsumir={aoConsumirNovoCardPelaPaleta}
                    aoCriar={() => {
                      recarregar()
                      aoMudar()
                    }}
                  />
                )}
              </ColunaKanban>
            ))}
          </div>
        </div>
        <DragOverlay>
          {cardArrastado ? <CartaoKanban card={cardArrastado} marco={cardArrastado.marco_id === null ? null : nomeDoMarco.get(cardArrastado.marco_id) ?? null} recolhido={estaRecolhido(cardArrastado.id)} arrastando /> : null}
        </DragOverlay>
      </DndContext>
      {cardDetalhadoAtual && (
        <DetalheCard
          card={cardDetalhadoAtual}
          marcos={marcos.estado === 'pronto' ? marcos.dados : []}
          aoFechar={() => {
            setCardDetalhadoLocal(null)
            aoFecharCardAberto?.()
          }}
          aoMudar={() => {
            recarregar()
            aoMudar()
          }}
        />
      )}
    </div>
    </ComponentesDoProjeto.Provider>
  )
}
