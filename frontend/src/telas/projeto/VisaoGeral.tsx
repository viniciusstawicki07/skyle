// SPDX-License-Identifier: AGPL-3.0-or-later
import { Mensagem } from '../../i18n/Mensagem.tsx'
import { mensagensDinamicas, t } from '../../i18n/idioma.ts'
import { useState, type FormEvent } from 'react'
import { api } from '../../api/cliente.ts'
import type { Coluna, EventoDoWorkspace, ResultadoVerificacao, Resumo, SugestaoMarco } from '../../api/tipos.ts'
import { useRecurso } from '../../api/useRecurso.ts'
import { SeloChangelog } from '../../componentes/SeloChangelog.tsx'
import { VersoesComponentes } from '../../componentes/VersoesComponentes.tsx'
import { pendencias } from '../../util/verificacao.ts'
import { COR_TIPO } from '../../util/ilha.ts'
import { nomeDoAutor, tempoRelativo } from '../../util/tempo.ts'
import { Marcos } from './Marcos.tsx'

interface VisaoGeralProps {
  resumo: Resumo
  eventosNovos?: EventoDoWorkspace[]
  aoIrAoKanban: () => void
  aoIrAoChangelog?: () => void
  /** Abre a tela Revisar (contador "em testes"). */
  aoRevisar?: () => void
  aoMudar: () => void
}

const NOME_CONTADOR: Record<Coluna, string> = mensagensDinamicas(() => ({
  testing: t('projeto.visaoGeral.contadorEmTestes'),
  todo: t('projeto.visaoGeral.contadorAFazer'),
  doing: t('projeto.visaoGeral.contadorEmAndamento'),
  done: t('projeto.visaoGeral.contadorConcluidos'),
}))

const buscarVerificacao = (slug: string, sinal: AbortSignal): Promise<ResultadoVerificacao> =>
  api.verificacao(slug, sinal)

/** Selo do CHANGELOG com a primeira pendência; abre a aba Changelog. */
function ResumoDoChangelog({ slug, aoAbrir }: { slug: string; aoAbrir?: () => void }) {
  const [verificacao] = useRecurso(slug, buscarVerificacao)
  if (verificacao.estado !== 'pronto') return null
  const resultado = verificacao.dados
  const primeira = pendencias(resultado)[0]
  const texto = !resultado.disponivel
    ? resultado.motivo
    : primeira
      ? primeira.mensagem
      : t("projeto.visaoGeral.formatoVersoesTagsECardsConferem.texto")
  return (
    <button type="button" className="visao-geral__changelog elevavel" onClick={aoAbrir} aria-label={t("projeto.visaoGeral.verificacoesDoChangelog.texto", { p0: texto })}>
      <SeloChangelog selo={resultado.selo} grande />
      <span>{texto}</span>
      <span>{t("projeto.visaoGeral.verVerificacoes.texto")}</span>
    </button>
  )
}

function EdicaoOndeParei({
  resumo,
  aoSalvar,
  aoCancelar,
}: {
  resumo: Resumo
  aoSalvar: () => void
  aoCancelar: () => void
}) {
  const { projeto } = resumo
  const [feito, setFeito] = useState(projeto.onde_parei_resumo ?? '')
  const [proximo, setProximo] = useState(projeto.onde_parei_proximo ?? '')
  const [erro, setErro] = useState<string | null>(null)

  const salvar = async (evento: FormEvent) => {
    evento.preventDefault()
    try {
      await api.editarProjeto(projeto.slug, {
        onde_parei_resumo: feito.trim() || null,
        onde_parei_proximo: proximo.trim() || null,
      })
      aoSalvar()
    } catch (motivo) {
      setErro(motivo instanceof Error ? motivo.message : t("comum.naoFoiPossivelSalvar.texto"))
    }
  }

  return (
    <form className="onde-parei onde-parei--editando" onSubmit={salvar} aria-label={t("projeto.visaoGeral.editarOndeParei.texto")}>
      <div className="onde-parei__rotulo">{t("comum.ondeParei.texto")}</div>
      <label>
        {t("projeto.visaoGeral.oQueFoiFeito.texto")}<textarea rows={2} value={feito} onChange={(evento) => setFeito(evento.target.value)} />
      </label>
      <label>
        {t("projeto.visaoGeral.proximoPasso.texto")}<textarea rows={2} value={proximo} onChange={(evento) => setProximo(evento.target.value)} />
      </label>
      {erro && <p className="aviso-erro">{erro}</p>}
      <div className="linha-botoes">
        <button type="submit" className="botao-claro botao-pequeno">
          {t("comum.salvar.texto")}</button>
        <button type="button" className="botao-transparente botao-pequeno" onClick={aoCancelar}>
          {t("comum.cancelar.texto")}</button>
      </div>
    </form>
  )
}

function OndeParei({ resumo, aoMudar }: { resumo: Resumo; aoMudar: () => void }) {
  const { projeto } = resumo
  const [editando, setEditando] = useState(false)

  if (editando) {
    return (
      <EdicaoOndeParei
        resumo={resumo}
        aoCancelar={() => setEditando(false)}
        aoSalvar={() => {
          setEditando(false)
          aoMudar()
        }}
      />
    )
  }

  const vazio = !projeto.onde_parei_resumo && !projeto.onde_parei_proximo
  return (
    <div className="onde-parei">
      <div className="onde-parei__rotulo">
        {t("comum.ondeParei.texto")}{projeto.onde_parei_em && (
          <span className="onde-parei__quem">
            {nomeDoAutor(projeto.onde_parei_autor)} · {tempoRelativo(projeto.onde_parei_em)}
          </span>
        )}
        <button type="button" className="onde-parei__editar" onClick={() => setEditando(true)}>
          {t("comum.editar.texto")}</button>
      </div>
      {vazio ? (
        <>
          <div className="onde-parei__resumo">{t("projeto.visaoGeral.nadaRegistradoAinda.texto")}</div>
          <div className="onde-parei__proximo"><Mensagem chave="frases.visaoGeral.oAgentePreencheEsteCartaoComAoTerminar" parametros={{ codigo: <code>{t("projeto.visaoGeral.skyleDone.texto")}</code> }} /></div>
        </>
      ) : (
        <>
          {projeto.onde_parei_resumo && <div className="onde-parei__resumo">{projeto.onde_parei_resumo}</div>}
          {projeto.onde_parei_proximo && (
            <div className="onde-parei__proximo">
              <strong>{t("projeto.visaoGeral.proximoPasso.rotulo")}</strong> {projeto.onde_parei_proximo}
            </div>
          )}
        </>
      )}
    </div>
  )
}

/** "A tag vX já existe. Fechar o marco?": dispensar vale até a próxima tag (fase 23). */
function SugestaoFecharMarco({ sugestao, emTestes, aoMudar }: { sugestao: SugestaoMarco; emTestes: number; aoMudar: () => void }) {
  const [enviando, setEnviando] = useState(false)
  const [erro, setErro] = useState<string | null>(null)
  const agir = async (acao: () => Promise<unknown>) => {
    setEnviando(true)
    setErro(null)
    try {
      await acao()
      aoMudar()
    } catch (motivo) {
      setErro(motivo instanceof Error ? motivo.message : t("comum.naoFoiPossivelSalvar.texto"))
    } finally {
      setEnviando(false)
    }
  }
  return (
    <section className="sugestao-marco" aria-labelledby="sugestao-marco-titulo">
      <div className="sugestao-marco__textos">
        <p id="sugestao-marco-titulo" className="sugestao-marco__titulo">
          {t('projeto.visaoGeral.tagJaExiste', { tag: sugestao.tag, marco: sugestao.marco_nome })}
        </p>
        {emTestes > 0 && <p className="sugestao-marco__apoio">{t('projeto.visaoGeral.cardsEmTestesContinuam', { count: emTestes })}</p>}
        {erro && <p className="aviso-erro" role="alert">{erro}</p>}
      </div>
      <button type="button" className="botao-escuro" disabled={enviando} onClick={() => void agir(() => api.editarMarco(sugestao.marco_id, { concluido: true }))}>
        {t('projeto.visaoGeral.fecharOMarco')}
      </button>
      <button type="button" className="botao-claro" disabled={enviando} onClick={() => void agir(() => api.dispensarSugestaoMarco(sugestao.marco_id))}>
        {t('projeto.visaoGeral.agoraNao')}
      </button>
    </section>
  )
}

const ORDEM_CONTADORES: Coluna[] = ['testing', 'todo', 'doing', 'done']

export function VisaoGeral({ resumo, eventosNovos = [], aoIrAoKanban, aoIrAoChangelog, aoRevisar, aoMudar }: VisaoGeralProps) {
  const marco = resumo.marco_atual
  const cor = COR_TIPO[resumo.projeto.tipo]
  const total = marco?.cards_total ?? 0
  const concluidos = marco?.cards_concluidos ?? 0
  const emTestes = marco?.cards_em_testes ?? 0
  const aFazer = Math.max(0, total - concluidos - emTestes)
  const pctOk = total ? (concluidos / total) * 100 : 0
  const pctTeste = total ? (emTestes / total) * 100 : 0
  const sugestao = resumo.sugestao_marco ?? null
  const testesDoMarco = sugestao && marco && sugestao.marco_id === marco.id ? emTestes : 0
  return (
    <>
      {sugestao && <SugestaoFecharMarco sugestao={sugestao} emTestes={testesDoMarco} aoMudar={aoMudar} />}
      <div className="visao-geral__destaques">
        <OndeParei resumo={resumo} aoMudar={aoMudar} />
        <div className="painel-branco marco-atual">
          <div className="marco-atual__topo">
            <span className="rotulo-secao">{t("projeto.visaoGeral.marcoAtual.texto")}</span>
            {marco && <span className="mono texto-apoio">{t('projeto.visaoGeral.nCards', { count: total })}</span>}
          </div>
          <div className="marco-atual__nome">
            {marco ? [marco.versao_alvo, marco.nome].filter(Boolean).join(' · ') : t("projeto.visaoGeral.nenhumMarcoAberto.texto")}
          </div>
          {marco && (
            <>
              <div
                className="barra barra--alta marco-atual__barra"
                role="img"
                aria-label={t('projeto.visaoGeral.barraDoMarco', { concluidos, emTestes, aFazer, total })}
              >
                <span className="marco-atual__parte" style={{ width: `${pctOk}%`, background: cor }} />
                <span className="marco-atual__parte marco-atual__parte--testes" style={{ width: `${pctTeste}%` }} />
              </div>
              <div className="marco-atual__legenda">
                <span><span className="ponto" style={{ background: cor }} />{t('projeto.visaoGeral.nConcluidos', { count: concluidos })}</span>
                <span><span className="ponto marco-atual__ponto-testes" />{t('projeto.visaoGeral.nEmTestes', { count: emTestes })}</span>
                <span className="texto-apoio"><span className="ponto marco-atual__ponto-fazer" />{t('projeto.visaoGeral.nAFazer', { count: aFazer })}</span>
              </div>
            </>
          )}
        </div>
      </div>
      {resumo.projeto.modo !== 'ideia' && (
        <ResumoDoChangelog slug={resumo.projeto.slug} aoAbrir={aoIrAoChangelog} />
      )}
      <VersoesComponentes versoes={resumo.versoes} />
      <div className="painel-branco visao-geral__contadores" role="group" aria-label={t('projeto.visaoGeral.cardsPorColuna')}>
        {ORDEM_CONTADORES.map((id) => {
          const destaque = id === 'testing'
          return (
            <button
              key={id}
              type="button"
              className={destaque ? 'contador-linha contador-linha--destaque' : 'contador-linha'}
              onClick={destaque && aoRevisar ? aoRevisar : aoIrAoKanban}
            >
              <span className="contador-linha__valor">{resumo.colunas[id]}</span>{' '}
              <span>{NOME_CONTADOR[id]}</span>
            </button>
          )
        })}
      </div>
      <Marcos
        slug={resumo.projeto.slug}
        cor={cor}
        marcoAtualId={resumo.ilha.marco_atual_id}
        eventosNovos={eventosNovos}
        aoMudar={aoMudar}
        componentes={resumo.projeto.componentes}
      />
    </>
  )
}
