// SPDX-License-Identifier: AGPL-3.0-or-later
import { Mensagem } from '../../i18n/Mensagem.tsx'
import { t, idiomaAtual } from '../../i18n/idioma.ts'
// Aba Commits: branch, última tag, versão do manifesto e commits recentes, do
// git local (projeto com pasta) ou do GitHub/GitLab (projeto só com repositório).
// `#N` na mensagem liga o commit ao card; a lista mostra esses cards.
// Multirepo (fase 15): os repositórios dos componentes numa lista só, por data, com o
// selo do componente em cada commit e o filtro por componente.

import { useEffect, useState } from 'react'
import { api } from '../../api/cliente.ts'
import type { CommitDaLista, CommitsProjeto, ComponenteCommits, EventoDoWorkspace, Projeto } from '../../api/tipos.ts'
import { useRecurso } from '../../api/useRecurso.ts'
import { ChipComponente } from '../../componentes/VersoesComponentes.tsx'
import { tempoRelativo } from '../../util/tempo.ts'

interface AbaCommitsProps {
  projeto: Projeto
  eventosNovos?: EventoDoWorkspace[]
}

const NOME_FONTE = { local: 'git local', github: 'GitHub', gitlab: 'GitLab' } as const

const SEPARADOR = '|'

const buscarPrimeiraPagina = (chave: string, sinal: AbortSignal): Promise<CommitsProjeto> => {
  const [slug, componente] = chave.split(SEPARADOR)
  return api.commits(slug, 1, sinal, componente ? Number(componente) : null)
}

function ItemCommit({ commit, mostrarComponente }: { commit: CommitDaLista; mostrarComponente: boolean }) {
  const hash = commit.url ? (
    <a className="mono commits__hash" href={commit.url} target="_blank" rel="noreferrer">
      {commit.hash_curto}
    </a>
  ) : (
    <span className="mono commits__hash" title={commit.hash}>{commit.hash_curto}</span>
  )
  return (
    <li className="commits__item">
      {hash}
      <div className="commits__texto">
        <div className="commits__titulo">
          {mostrarComponente && <ChipComponente nome={commit.componente} />} {commit.titulo}
          {commit.tags.map((tag) => (
            <span key={tag} className="etiqueta etiqueta--ok commits__tag">{tag}</span>
          ))}
          {commit.merge && <span className="etiqueta etiqueta--neutra">{t("projeto.commits.merge.texto")}</span>}
        </div>
        <div className="texto-apoio">
          {commit.autor} · <time dateTime={commit.em} title={new Date(commit.em).toLocaleString(idiomaAtual())}>{tempoRelativo(commit.em)}</time>
        </div>
      </div>
      {commit.cards.length > 0 && (
        <div className="commits__cards" aria-label={t("comum.cardsLigados.texto")}>
          {commit.cards.map((numero) => (
            <span key={numero} className="mono commits__card">#{numero}</span>
          ))}
        </div>
      )}
    </li>
  )
}

/** Situação de cada repositório num projeto multirepo. */
function RepositoriosDosComponentes({ componentes }: { componentes: ComponenteCommits[] }) {
  return (
    <section className="commits__resumo painel-branco" aria-label={t("projeto.commits.repositoriosDosComponentes.texto")}>
      {componentes.map((item) => (
        <div key={item.componente_id}>
          <div className="rotulo-secao">
            <ChipComponente nome={item.nome} />
          </div>
          {item.disponivel ? (
            <div className="mono commits__valor">
              {item.branch ?? '—'} · {item.ultima_tag ?? t("projeto.commits.semTag.texto")} · {item.versao_manifesto ?? t("comum.semVersao.texto")}
            </div>
          ) : (
            <div className="texto-apoio">{item.motivo}</div>
          )}
        </div>
      ))}
    </section>
  )
}

export function AbaCommits({ projeto, eventosNovos = [] }: AbaCommitsProps) {
  const componentes = projeto.componentes ?? []
  const [filtro, setFiltro] = useState<number | null>(null)
  return (
    <>
      {componentes.length > 1 && (
        <div className="filtro-periodo__opcoes seletor-componente" role="group" aria-label={t("projeto.commits.filtrarCommitsPorComponente.texto")}>
          <button type="button" aria-pressed={filtro === null} onClick={() => setFiltro(null)}>
            {t("comum.todos.texto")}</button>
          {componentes.map((item) => (
            <button
              key={item.id}
              type="button"
              aria-pressed={filtro === item.id}
              onClick={() => setFiltro(item.id)}
            >
              {item.nome}
            </button>
          ))}
        </div>
      )}
      <ListaDeCommits
        key={filtro ?? 'todos'}
        projeto={projeto}
        filtro={filtro}
        multirepo={componentes.length > 1}
        eventosNovos={eventosNovos}
      />
    </>
  )
}

function ListaDeCommits({
  projeto,
  filtro,
  multirepo,
  eventosNovos,
}: {
  projeto: Projeto
  filtro: number | null
  multirepo: boolean
  eventosNovos: EventoDoWorkspace[]
}) {
  const [recurso, recarregar] = useRecurso(`${projeto.slug}${SEPARADOR}${filtro ?? ''}`, buscarPrimeiraPagina)
  const [extras, setExtras] = useState<CommitDaLista[]>([])
  const [proxima, setProxima] = useState<{ pagina: number; tem_mais: boolean } | null>(null)
  const [carregando, setCarregando] = useState(false)
  const [erro, setErro] = useState<string | null>(null)

  useEffect(() => {
    if (eventosNovos.some((evento) => evento.projeto_slug === projeto.slug && evento.tipo === 'commit_ligado')) {
      recarregar()
    }
  }, [eventosNovos, projeto.slug, recarregar])

  if (recurso.estado === 'carregando') return <p className="texto-apoio">{t("projeto.commits.lendoOsCommits.texto")}</p>
  if (recurso.estado === 'erro') {
    return (
      <div className="painel-branco em-breve">
        <h2 className="titulo-secao">{t("comum.commits.texto")}</h2>
        <p className="aviso-erro">{t("frases.commits.naoFoiPossivelLerOsCommits", { message: recurso.erro.message })}</p>
      </div>
    )
  }

  const dados = recurso.dados
  if (!dados.disponivel) {
    return (
      <div className="painel-branco em-breve">
        <h2 className="titulo-secao">{t("comum.commits.texto")}</h2>
        <p>{t("frases.commits.semCommitsParaMostrar", { motivo: dados.motivo })}</p>
      </div>
    )
  }

  const temMais = proxima ? proxima.tem_mais : dados.tem_mais
  const commits = [...dados.commits, ...extras.filter((extra) => !dados.commits.some((c) => c.hash === extra.hash))]

  const carregarMais = async () => {
    const pagina = (proxima?.pagina ?? dados.pagina) + 1
    setCarregando(true)
    setErro(null)
    try {
      const resposta = await api.commits(projeto.slug, pagina, undefined, filtro)
      setExtras((atuais) => [...atuais, ...resposta.commits])
      setProxima({ pagina, tem_mais: resposta.tem_mais })
    } catch (motivo) {
      setErro(motivo instanceof Error ? motivo.message : t("projeto.commits.naoFoiPossivelCarregarMaisCommits.texto"))
    } finally {
      setCarregando(false)
    }
  }

  const juntos = multirepo && filtro === null && (dados.componentes?.length ?? 0) > 1
  return (
    <div className="commits">
      {juntos && <RepositoriosDosComponentes componentes={dados.componentes ?? []} />}
      {!juntos && <section className="commits__resumo painel-branco" aria-label={t("projeto.commits.resumoDoRepositorio.texto")}>
        <div>
          <div className="rotulo-secao">{t("projeto.commits.branch.texto")}</div>
          <div className="mono commits__valor">{dados.branch ?? '—'}</div>
        </div>
        <div>
          <div className="rotulo-secao">{t("projeto.commits.ultimaTag.texto")}</div>
          <div className="mono commits__valor">{dados.ultima_tag ?? 'nenhuma'}</div>
        </div>
        <div>
          <div className="rotulo-secao">{t("projeto.commits.versaoDoManifesto.texto")}</div>
          <div className="mono commits__valor" title={dados.manifesto ?? undefined}>
            {dados.versao_manifesto ?? '—'}
          </div>
        </div>
        {dados.divergencia && (
          <div>
            <div className="rotulo-secao">{t("frases.commits.emRelacaoA", { referencia: dados.divergencia.referencia })}</div>
            <div className="commits__valor">{t("frases.commits.aFrenteAtras", { afrente: dados.divergencia.a_frente, atras: dados.divergencia.atras })}</div>
          </div>
        )}
        <span className="config-hooks__selo commits__fonte">{dados.fonte ? NOME_FONTE[dados.fonte] : ''}</span>
      </section>}

      <section className="painel-branco" aria-labelledby="commits-titulo">
        <h2 id="commits-titulo" className="titulo-painel">{t("projeto.commits.commitsRecentes.texto")}</h2>
        {commits.length === 0 ? (
          <p className="texto-apoio">{t("projeto.commits.oRepositorioAindaNaoTemCommits.texto")}</p>
        ) : (
          <ol className="commits__lista">
            {commits.map((commit) => (
              <ItemCommit key={`${commit.componente_id}-${commit.hash}`} commit={commit} mostrarComponente={multirepo} />
            ))}
          </ol>
        )}
        {erro && <p className="aviso-erro" role="alert">{erro}</p>}
        {temMais && (
          <button type="button" className="botao-claro" disabled={carregando} onClick={() => void carregarMais()}>
            {carregando ? t("comum.carregando.texto") : t("comum.carregarMais.texto")}
          </button>
        )}
        <p className="texto-apoio commits__dica"><Mensagem chave="frases.commits.citeOCardNaMensagemDoCommitComo" parametros={{ codigo: <code>#12</code>, codigo2: <code>(#10 #11)</code> }} /></p>
      </section>
    </div>
  )
}
