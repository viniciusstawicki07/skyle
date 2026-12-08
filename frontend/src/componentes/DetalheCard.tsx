// SPDX-License-Identifier: AGPL-3.0-or-later
import { t } from '../i18n/idioma.ts'
import { useContext, useEffect, useId, useRef, useState, type FormEvent } from 'react'
import { api } from '../api/cliente.ts'
import type { Card, Marco, TipoCard } from '../api/tipos.ts'
import { AtoresCard } from './AtoresCard.tsx'
import { ComponentesDoProjeto } from '../util/componentes.ts'
import { COLUNAS, passosDoTexto, passosValidos } from '../util/kanban.ts'
import { CamposDoCard } from './CamposDoCard.tsx'
import { CommitsDoCard } from './CommitsDoCard.tsx'
import { UsoDoCard } from './UsoDoCard.tsx'
import { InsightsDoCard } from './InsightsDoCard.tsx'

interface DetalheCardProps {
  card: Card
  marcos: Marco[]
  aoFechar: () => void
  aoMudar: () => void
}

/** Edição de título, tipo, descrição e passos de um card criado por você. */
function EdicaoDoCard({ card, aoSalvar, aoCancelar }: { card: Card; aoSalvar: () => void; aoCancelar: () => void }) {
  const [titulo, setTitulo] = useState(card.titulo)
  const [tipo, setTipo] = useState<TipoCard>(card.tipo)
  const [descricao, setDescricao] = useState(card.descricao)
  const [passos, setPassos] = useState(card.passos.map((passo) => passo.texto).join('\n'))
  const [salvando, setSalvando] = useState(false)
  const [erro, setErro] = useState<string | null>(null)
  const lista = passosDoTexto(passos)

  const enviar = async (evento: FormEvent) => {
    evento.preventDefault()
    if (!titulo.trim() || !passosValidos(lista)) return
    setSalvando(true)
    setErro(null)
    try {
      await api.editarCard(card.id, { titulo: titulo.trim(), tipo, descricao: descricao.trim(), passos: lista })
      aoSalvar()
    } catch (motivo) {
      setErro(motivo instanceof Error ? motivo.message : t("componentes.detalheCard.naoFoiPossivelSalvarOCard.texto"))
    } finally {
      setSalvando(false)
    }
  }

  return (
    <form className="formulario detalhe-card__edicao" aria-label={t("componentes.detalheCard.editarCard.texto", { p0: card.numero })} onSubmit={(evento) => void enviar(evento)}>
      <label className="campos-card__campo">
        {t("comum.titulo.texto")}<input value={titulo} required maxLength={200} onChange={(evento) => setTitulo(evento.target.value)} />
      </label>
      <label className="campos-card__campo">
        {t("comum.tipo.texto")}<select value={tipo} onChange={(evento) => setTipo(evento.target.value as TipoCard)}>
          <option value="tarefa">{t("comum.tarefa.texto")}</option>
          <option value="feature">{t("comum.feature.texto")}</option>
          <option value="bug">{t("comum.bug.texto")}</option>
        </select>
      </label>
      <CamposDoCard descricao={descricao} passos={passos} aoMudarDescricao={setDescricao} aoMudarPassos={setPassos} />
      {erro && (
        <p className="aviso-erro" role="alert">
          {erro}
        </p>
      )}
      <div className="linha-botoes">
        <button type="submit" className="botao-escuro botao-pequeno" disabled={salvando || !titulo.trim() || !passosValidos(lista)}>
          {salvando ? t("comum.salvando.texto") : t("componentes.detalheCard.salvarCard.texto")}
        </button>
        <button type="button" className="botao-claro botao-pequeno" onClick={aoCancelar} disabled={salvando}>
          {t("comum.cancelar.texto")}</button>
      </div>
    </form>
  )
}

/** Componente do card (multirepo): salva ao escolher; some com um componente só. */
function ComponenteDoCard({ card, aoMudar }: { card: Card; aoMudar: () => void }) {
  const componentes = useContext(ComponentesDoProjeto)
  const id = useId()
  const [erro, setErro] = useState<string | null>(null)
  if (componentes.length < 2) return null
  const mudar = async (valor: string) => {
    setErro(null)
    try {
      await api.editarCard(card.id, { componente_id: valor === '' ? null : Number(valor) })
      aoMudar()
    } catch (motivo) {
      setErro(motivo instanceof Error ? motivo.message : t("componentes.detalheCard.naoFoiPossivelTrocarOComponente.texto"))
    }
  }
  return (
    <div className="detalhe-card__marco">
      <label className="rotulo-secao" htmlFor={id}>
        {t("comum.componente.texto")}</label>
      <select id={id} value={card.componente_id ?? ''} onChange={(evento) => void mudar(evento.target.value)}>
        <option value="">{t("componentes.detalheCard.oProjetoTodo.texto")}</option>
        {componentes.map((item) => (
          <option key={item.id} value={item.id}>
            {item.nome}
          </option>
        ))}
      </select>
      {erro && (
        <p className="aviso-erro" role="alert">
          {erro}
        </p>
      )}
    </div>
  )
}

/** Linha do CHANGELOG do card, com o estado e a opção "Sem entrada no CHANGELOG" (com motivo). */
function ChangelogDoCard({ card, aoMudar }: { card: Card; aoMudar: () => void }) {
  // Valor marcado enquanto a API não devolve o card atualizado; depois vale o do card.
  const [marcado, setMarcado] = useState<{ cardId: number; valor: boolean } | null>(null)
  const [salvando, setSalvando] = useState(false)
  const [erro, setErro] = useState<string | null>(null)
  const [motivo, setMotivo] = useState<{ cardId: number; texto: string } | null>(null)
  const idMotivo = useId()
  const dispensado = marcado?.cardId === card.id ? marcado.valor : Boolean(card.changelog_dispensado)
  const motivoSalvo = card.changelog_dispensa_motivo ?? ''
  const motivoAtual = motivo?.cardId === card.id ? motivo.texto : motivoSalvo

  const enviar = async (campos: { changelog_dispensado?: boolean; changelog_dispensa_motivo?: string | null }) => {
    setSalvando(true)
    setErro(null)
    try {
      await api.editarCard(card.id, campos)
      aoMudar()
      return true
    } catch (falha) {
      setErro(falha instanceof Error ? falha.message : t("comum.naoFoiPossivelSalvar.texto"))
      return false
    } finally {
      setSalvando(false)
    }
  }

  const alternar = async (valor: boolean) => {
    setMarcado({ cardId: card.id, valor })
    const campos = valor
      ? { changelog_dispensado: true, changelog_dispensa_motivo: motivoAtual.trim() || null }
      : { changelog_dispensado: false }
    if (!(await enviar(campos))) setMarcado(null)
    if (!valor) setMotivo(null)
  }

  const salvarMotivo = async () => {
    if (!dispensado || motivoAtual.trim() === motivoSalvo) return
    await enviar({ changelog_dispensa_motivo: motivoAtual.trim() || null })
  }

  return (
    <section className="detalhe-card__changelog" aria-label={t("componentes.detalheCard.changelogDoCard.texto")}>
      <div className="detalhe-card__changelog-estado">
        <div className="rotulo-secao">CHANGELOG</div>
        {card.changelog_linha && !dispensado && (
          card.changelog_confirmado ? (
            <span className="etiqueta etiqueta--ok">{t("componentes.detalheCard.confirmado.texto")}</span>
          ) : (
            <span className="etiqueta etiqueta--pendente">{t("componentes.detalheCard.pendenteDeCommit.texto")}</span>
          )
        )}
        {dispensado && <span className="etiqueta etiqueta--neutra">{t("componentes.detalheCard.naoPrecisaDeEntrada.texto")}</span>}
        {dispensado && motivoSalvo && <span className="detalhe-card__dispensa-motivo">{motivoSalvo}</span>}
      </div>
      {card.changelog_linha ? (
        <code>{card.changelog_linha}</code>
      ) : (
        <p className="detalhe-card__changelog-vazio">{t("componentes.detalheCard.oAgenteAindaNaoInformouALinhaDoChangelog.texto")}</p>
      )}
      <label className="detalhe-card__dispensar">
        <input
          type="checkbox"
          checked={dispensado}
          disabled={salvando}
          onChange={(evento) => void alternar(evento.target.checked)}
        />
        {t("componentes.detalheCard.naoPrecisaDeEntradaExTarefaSoDeDocumentacao.texto")}</label>
      {dispensado && (
        <label className="detalhe-card__motivo" htmlFor={idMotivo}>
          {t("componentes.detalheCard.motivoSemEntrada.texto")}
          <input
            id={idMotivo}
            value={motivoAtual}
            maxLength={120}
            disabled={salvando}
            placeholder={t("componentes.detalheCard.motivoSemEntradaExemplo.texto")}
            onChange={(evento) => setMotivo({ cardId: card.id, texto: evento.target.value })}
            onBlur={() => void salvarMotivo()}
            onKeyDown={(evento) => {
              if (evento.key === 'Enter') {
                evento.preventDefault()
                void salvarMotivo()
              }
            }}
          />
        </label>
      )}
      {erro && (
        <p className="aviso-erro" role="alert">
          {erro}
        </p>
      )}
    </section>
  )
}

/** Detalhe reutilizável do card, aberto a partir de um controle acessível do Kanban. */
export function DetalheCard({ card, marcos, aoFechar, aoMudar }: DetalheCardProps) {
  const tituloId = useId()
  const marcoId = useId()
  const dialogo = useRef<HTMLElement>(null)
  const fecharAtual = useRef(aoFechar)
  const [marcoSelecionado, setMarcoSelecionado] = useState(card.marco_id === null ? '' : String(card.marco_id))
  const [marcoSalvo, setMarcoSalvo] = useState(card.marco_id === null ? '' : String(card.marco_id))
  const marcoSalvoAtual = useRef(marcoSalvo)
  const [salvando, setSalvando] = useState(false)
  const [erro, setErro] = useState<string | null>(null)
  const [salvo, setSalvo] = useState(false)
  const [editando, setEditando] = useState(false)
  const [excluindo, setExcluindo] = useState(false)
  const doUsuario = card.autor === 'voce'
  const nomeColuna = COLUNAS.find((coluna) => coluna.id === card.coluna)?.nome ?? card.coluna

  useEffect(() => {
    fecharAtual.current = aoFechar
  }, [aoFechar])

  useEffect(() => {
    const recebido = card.marco_id === null ? '' : String(card.marco_id)
    setMarcoSelecionado((atual) => atual === marcoSalvoAtual.current ? recebido : atual)
    marcoSalvoAtual.current = recebido
    setMarcoSalvo(recebido)
  }, [card.id, card.marco_id])

  useEffect(() => {
    const focoAnterior = document.activeElement instanceof HTMLElement ? document.activeElement : null
    const painel = dialogo.current
    painel?.querySelector<HTMLElement>('.detalhe-card__fechar')?.focus()

    const tratarTeclado = (evento: KeyboardEvent) => {
      if (evento.key === 'Escape') {
        evento.preventDefault()
        fecharAtual.current()
        return
      }
      if (evento.key !== 'Tab' || !painel) return

      const controles = Array.from(
        painel.querySelectorAll<HTMLElement>(
          'button:not([disabled]), select:not([disabled]), input:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])',
        ),
      )
      if (controles.length === 0) {
        evento.preventDefault()
        painel.focus()
      } else if (evento.shiftKey && document.activeElement === controles[0]) {
        evento.preventDefault()
        controles.at(-1)?.focus()
      } else if (!evento.shiftKey && document.activeElement === controles.at(-1)) {
        evento.preventDefault()
        controles[0].focus()
      }
    }

    document.addEventListener('keydown', tratarTeclado)
    return () => {
      document.removeEventListener('keydown', tratarTeclado)
      focoAnterior?.focus()
    }
  }, [])

  const excluir = async () => {
    if (!window.confirm(t("componentes.detalheCard.excluirOCardONumeroNaoVoltaASer.texto", { p0: card.numero, p1: card.titulo }))) return
    setExcluindo(true)
    setErro(null)
    try {
      await api.excluirCard(card.id)
      aoMudar()
      aoFechar()
    } catch (motivo) {
      setErro(motivo instanceof Error ? motivo.message : t("componentes.detalheCard.naoFoiPossivelExcluirOCard.texto"))
      setExcluindo(false)
    }
  }

  const salvar = async (evento: FormEvent) => {
    evento.preventDefault()
    setSalvando(true)
    setErro(null)
    setSalvo(false)
    try {
      await api.editarCard(card.id, {
        marco_id: marcoSelecionado === '' ? null : Number(marcoSelecionado),
      })
      setMarcoSalvo(marcoSelecionado)
      marcoSalvoAtual.current = marcoSelecionado
      setSalvo(true)
      aoMudar()
    } catch (motivo) {
      setErro(motivo instanceof Error ? motivo.message : t("comum.naoFoiPossivelSalvarOMarco.texto"))
    } finally {
      setSalvando(false)
    }
  }

  return (
    <div
      className="modal-fundo modal-fundo--card"
      onMouseDown={(evento) => {
        if (evento.target === evento.currentTarget && !salvando) aoFechar()
      }}
    >
      <section
        ref={dialogo}
        className="modal detalhe-card"
        role="dialog"
        aria-modal="true"
        aria-labelledby={tituloId}
        tabIndex={-1}
      >
        <div className="detalhe-card__topo">
          <div className="detalhe-card__identidade">
            <span className="mono kanban-card__numero">#{card.numero}</span>
            <span className={`etiqueta-tipo etiqueta-tipo--${card.tipo}`}>{card.tipo}</span>
          </div>
          <button
            type="button"
            className="modal__fechar detalhe-card__fechar"
            aria-label={t("componentes.detalheCard.fecharDetalhesDoCard.texto", { p0: card.numero })}
            onClick={aoFechar}
            disabled={salvando}
          >
            ×
          </button>
          <h2 id={tituloId} className="detalhe-card__titulo">
            {card.titulo}
          </h2>
          <div className="detalhe-card__estado">
            <span className="etiqueta etiqueta--neutra">{nomeColuna}</span>
            {!editando && (
              <span className="detalhe-card__acoes">
                {doUsuario && (
                  <button type="button" className="botao-claro botao-pequeno" onClick={() => setEditando(true)}>
                    {t("componentes.detalheCard.editarCard.rotulo")}</button>
                )}
                <button type="button" className="botao-claro botao-pequeno" disabled={excluindo} onClick={() => void excluir()}>
                  {t("componentes.detalheCard.excluirCard.texto")}</button>
              </span>
            )}
          </div>
          <AtoresCard card={card} className="detalhe-card__atores" />
        </div>
        {editando && (
          <EdicaoDoCard
            card={card}
            aoCancelar={() => setEditando(false)}
            aoSalvar={() => {
              setEditando(false)
              aoMudar()
            }}
          />
        )}

        <form className="formulario detalhe-card__formulario" onSubmit={salvar}>
          <div className="detalhe-card__corpo">
            <div className="detalhe-card__descricao">
              <div className="rotulo-secao">{t("comum.descricao.texto")}</div>
              <p>{card.descricao || t("componentes.detalheCard.esteCardAindaNaoTemDescricao.texto")}</p>
            </div>
            {card.passos.length > 0 && (
              <section className="detalhe-card__passos" aria-label={t("componentes.detalheCard.checklistDoCard.texto")}>
                <div className="detalhe-card__passos-cabecalho">
                  <div className="rotulo-secao">{t("componentes.detalheCard.passos.texto")}</div>
                  <span className="mono">
                    {card.passos.filter((passo) => passo.concluido).length}/{card.passos.length}
                  </span>
                </div>
                <ol>
                  {card.passos.map((passo, indice) => (
                    <li key={`${indice}-${passo.texto}`} className={passo.concluido ? 'detalhe-card__passo detalhe-card__passo--feito' : 'detalhe-card__passo'}>
                      <span className="detalhe-card__passo-marca" aria-hidden="true">
                        {passo.concluido && (
                          <svg width="12" height="12" viewBox="0 0 16 16" fill="none">
                            <path d="m3 8 3.2 3.2L13 4.5" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
                          </svg>
                        )}
                      </span>
                      <span>{passo.texto}</span>
                      <span className="sr-only">{passo.concluido ? t("componentes.detalheCard.concluido.texto") : t("componentes.detalheCard.pendente.texto")}</span>
                    </li>
                  ))}
                </ol>
              </section>
            )}
            <div className="detalhe-card__marco">
              <label className="rotulo-secao" htmlFor={marcoId}>
                {t("componentes.detalheCard.marcoDoCard.texto")}</label>
              <select
                id={marcoId}
                value={marcoSelecionado}
                disabled={salvando}
                onChange={(evento) => {
                  setMarcoSelecionado(evento.target.value)
                  setSalvo(false)
                  setErro(null)
                }}
              >
                <option value="">{t("comum.semMarco.texto")}</option>
                {marcos
                  .filter((marco) => marco.concluido_em === null)
                  .map((marco) => (
                    <option key={marco.id} value={marco.id}>
                      {[marco.versao_alvo, marco.nome].filter(Boolean).join(' · ')}
                    </option>
                  ))}
                {marcos.some((marco) => marco.concluido_em !== null) && (
                  <optgroup label={t('comum.marcosConcluidos')}>
                    {marcos
                      .filter((marco) => marco.concluido_em !== null)
                      .map((marco) => (
                        <option key={marco.id} value={marco.id}>
                          {[marco.versao_alvo, marco.nome].filter(Boolean).join(' · ')}
                        </option>
                      ))}
                  </optgroup>
                )}
              </select>
              <span className="texto-apoio">
                {t("componentes.detalheCard.oPrimeiroMarcoAbertoPelaOrdemEOPadrao.texto")}</span>
            </div>
            <ComponenteDoCard card={card} aoMudar={aoMudar} />
            {card.nota_agente && (
              <div className="detalhe-card__nota">
                <div className="rotulo-secao">{t("componentes.detalheCard.notaDoAgente.texto")}</div>
                <p>{card.nota_agente}</p>
              </div>
            )}
            <ChangelogDoCard card={card} aoMudar={aoMudar} />
            <CommitsDoCard cardId={card.id} />
            <InsightsDoCard cardId={card.id} />
            <UsoDoCard cardId={card.id} />
            {erro && (
              <p className="aviso-erro" role="alert">
                {erro}
              </p>
            )}
            {salvo && <p className="detalhe-card__salvo" role="status">{t("componentes.detalheCard.marcoAtualizado.texto")}</p>}
          </div>
          <div className="detalhe-card__rodape">
            <button type="button" className="botao-claro" onClick={aoFechar} disabled={salvando}>
              {t("comum.fechar.texto")}</button>
            <button
              type="submit"
              className="botao-escuro"
              disabled={salvando || marcoSelecionado === marcoSalvo}
            >
              {salvando ? t("comum.salvando.texto") : t("componentes.detalheCard.salvarMarco.texto")}
            </button>
          </div>
        </form>
      </section>
    </div>
  )
}
