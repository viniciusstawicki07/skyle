// SPDX-License-Identifier: AGPL-3.0-or-later
import { Mensagem } from '../../i18n/Mensagem.tsx'
import { t, mensagensDinamicas } from '../../i18n/idioma.ts'
import { useCallback, useEffect, useState, type FormEvent } from 'react'
import { api } from '../../api/cliente.ts'
import type { EventoDoWorkspace, Severidade } from '../../api/tipos.ts'
import { useRecurso } from '../../api/useRecurso.ts'
import { eventoAlteraBug } from '../../util/eventos.ts'
import { grupoDoBug, NOME_SEVERIDADE, statusDoBug, type GrupoDeBugs } from '../../util/bugs.ts'
import { tempoRelativo } from '../../util/tempo.ts'
import { BugDetalhe } from './BugDetalhe.tsx'

interface AbaBugsProps {
  slug: string
  eventosNovos?: EventoDoWorkspace[]
  aoMudar: () => void
  cardParaAbrir?: number | null
  aoAbrirCard?: (cardId: number) => void
  aoLimparCard?: () => void
  /** Solicitação da paleta para abrir o formulário nativo de bug. */
  reportarBugPelaPaleta?: number | null
  aoConsumirReportarBugPelaPaleta?: () => void
}

const buscarBugs = (slug: string, sinal: AbortSignal) => api.bugs(slug, sinal)

const GRUPOS: Array<{ id: GrupoDeBugs; nome: string }> = mensagensDinamicas(() => ([
  { id: 'abertos', nome: t("projeto.bugs.abertos.texto") },
  { id: 'testes', nome: t("comum.emTestes.texto") },
  { id: 'resolvidos', nome: t("projeto.bugs.resolvidos.texto") },
]))

function ReportarBug({ slug, aoCriar, aoCancelar }: { slug: string; aoCriar: (id: number) => void; aoCancelar: () => void }) {
  const [campos, setCampos] = useState({
    titulo: '',
    severidade: 'media' as Severidade,
    passos: '',
    esperado: '',
    obtido: '',
  })
  const [erro, setErro] = useState<string | null>(null)
  const mudar = (campo: keyof typeof campos) => (evento: { target: { value: string } }) =>
    setCampos((atuais) => ({ ...atuais, [campo]: evento.target.value }))

  const enviar = async (evento: FormEvent) => {
    evento.preventDefault()
    if (!campos.titulo.trim()) return
    try {
      const bug = await api.criarBug(slug, { ...campos, titulo: campos.titulo.trim() })
      aoCriar(bug.card.id)
    } catch (motivo) {
      setErro(motivo instanceof Error ? motivo.message : t("projeto.bugs.naoFoiPossivelReportarOBug.texto"))
    }
  }

  return (
    <form className="formulario caixa-cinza" onSubmit={enviar} aria-label={t("comum.reportarBug.texto")}>
      <label>
        {t("comum.titulo.texto")}<input value={campos.titulo} onChange={mudar('titulo')} required autoFocus />
      </label>
      <label>
        {t("comum.severidade.texto")}<select value={campos.severidade} onChange={mudar('severidade')}>
          {(['alta', 'media', 'baixa'] as Severidade[]).map((nivel) => (
            <option key={nivel} value={nivel}>
              {NOME_SEVERIDADE[nivel]}
            </option>
          ))}
        </select>
      </label>
      <label>
        {t("comum.passosParaReproduzir.texto")}<textarea rows={3} value={campos.passos} onChange={mudar('passos')} />
      </label>
      <label>
        {t("comum.esperado.texto")}<textarea rows={2} value={campos.esperado} onChange={mudar('esperado')} />
      </label>
      <label>
        {t("comum.obtido.texto")}<textarea rows={2} value={campos.obtido} onChange={mudar('obtido')} />
      </label>
      {erro && <p className="aviso-erro">{erro}</p>}
      <div className="linha-botoes">
        <button type="submit" className="botao-vermelho">
          {t("projeto.bugs.reportar.texto")}</button>
        <button type="button" className="botao-claro" onClick={aoCancelar}>
          {t("comum.cancelar.texto")}</button>
      </div>
    </form>
  )
}

export function AbaBugs({
  slug,
  eventosNovos = [],
  aoMudar,
  cardParaAbrir = null,
  aoAbrirCard,
  aoLimparCard,
  reportarBugPelaPaleta = null,
  aoConsumirReportarBugPelaPaleta,
}: AbaBugsProps) {
  const [recurso, recarregar] = useRecurso(slug, buscarBugs)
  const [grupo, setGrupo] = useState<GrupoDeBugs>('abertos')
  const [escolhido, setEscolhido] = useState<number | null>(null)
  const [reportandoManual, setReportandoManual] = useState(false)
  const reportando = reportandoManual || reportarBugPelaPaleta !== null
  const fecharFormulario = () => {
    setReportandoManual(false)
    aoConsumirReportarBugPelaPaleta?.()
  }

  useEffect(() => {
    if (eventosNovos.some((evento) => evento.projeto_slug === slug && eventoAlteraBug(evento))) recarregar()
  }, [eventosNovos, slug, recarregar])

  const atualizar = useCallback(() => {
    recarregar()
    aoMudar()
  }, [recarregar, aoMudar])

  if (recurso.estado === 'carregando') return <p className="texto-apoio">{t("projeto.bugs.carregandoBugs.texto")}</p>
  if (recurso.estado === 'erro') return <p className="aviso-erro">{t("projeto.bugs.naoFoiPossivelCarregarOsBugs.texto")}</p>

  const bugs = recurso.dados
  const bugDaRota = bugs.find((bug) => bug.card.id === cardParaAbrir)
  const grupoVisivel = bugDaRota ? grupoDoBug(bugDaRota.card) : grupo
  const lista = bugs.filter((bug) => grupoDoBug(bug.card) === grupoVisivel)
  const selecionado = lista.find((bug) => bug.card.id === (cardParaAbrir ?? escolhido)) ?? lista[0] ?? null

  return (
    <div className="bugs">
      <section className="bugs__lista painel-branco" aria-label={t("projeto.bugs.listaDeBugs.texto")}>
        <div className="bugs__barra">
          <div className="pilulas" role="group" aria-label={t("projeto.bugs.situacaoDosBugs.texto")}>
            {GRUPOS.map((item) => (
              <button
                key={item.id}
                type="button"
                className="pilula"
                aria-pressed={grupoVisivel === item.id}
                onClick={() => {
                  setGrupo(item.id)
                  aoLimparCard?.()
                }}
              >
                {item.nome} {bugs.filter((bug) => grupoDoBug(bug.card) === item.id).length}
              </button>
            ))}
          </div>
          {!reportando && (
            <button type="button" className="botao-vermelho botao-pequeno" onClick={() => setReportandoManual(true)}>
              {t("projeto.bugs.reportarBug.texto")}</button>
          )}
        </div>
        {reportando && (
          <ReportarBug
            slug={slug}
            aoCancelar={fecharFormulario}
            aoCriar={(id) => {
              fecharFormulario()
              setGrupo('abertos')
              setEscolhido(id)
              atualizar()
            }}
          />
        )}
        {lista.length === 0 && <p className="texto-apoio">{t("projeto.bugs.nenhumBugAqui.texto")}</p>}
        {lista.map((bug) => (
          <button
            key={bug.card.id}
            type="button"
            className="bugs__linha"
            aria-current={selecionado?.card.id === bug.card.id ? 'true' : undefined}
            onClick={() => {
              if (aoAbrirCard) aoAbrirCard(bug.card.id)
              else setEscolhido(bug.card.id)
            }}
          >
            <span className={`severidade severidade--${bug.severidade}`}>{NOME_SEVERIDADE[bug.severidade]}</span>
            <span className="bugs__textos">
              <span className="bugs__titulo">{bug.card.titulo}</span>
              <span className="texto-apoio">
                #{bug.card.numero} · {statusDoBug(bug.card)}
              </span>
            </span>
            <span className="texto-apoio bugs__quando">{tempoRelativo(bug.card.criado_em)}</span>
          </button>
        ))}
        <div className="caixa-cinza bugs__dica"><Mensagem chave="frases.bugs.digaAoAgenteEleChamaPegaODe" parametros={{ destaque: <strong>{t("projeto.bugs.leiaOsBugsECorrija.texto")}</strong>, codigo: <code>{t("projeto.bugs.nextBug.texto")}</code> }} /></div>
      </section>

      {selecionado ? (
        <BugDetalhe key={selecionado.card.id} slug={slug} bug={selecionado} aoMudar={atualizar} />
      ) : (
        <section className="bug-detalhe painel-branco">
          <p className="texto-apoio">{t("projeto.bugs.escolhaUmBugNaLista.texto")}</p>
        </section>
      )}
    </div>
  )
}
