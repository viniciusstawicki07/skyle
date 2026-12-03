// SPDX-License-Identifier: AGPL-3.0-or-later
import { idiomaAtual, numero, t } from '../i18n/idioma.ts'
// Painéis da home (docs/mockup/conforto/Main.dc.html): o que os agentes e você
// fizeram por último, o que está em "Em testes" esperando a sua validação, a semana
// e a vista em lista dos projetos.

import type { Aguardando, EstatisticasGerais, EventoDoWorkspace, ProjetoComIlha, VersaoRecente } from '../api/tipos.ts'
import type { Recurso } from '../api/useRecurso.ts'
import type { Aba } from '../rotas.ts'
import { autorDe } from '../util/autores.ts'
import { COR_ATIVIDADE, COR_TIPO, porcentagem } from '../util/ilha.ts'
import { legendaDaIlha, type ItemDoMapa } from '../util/mapa.ts'
import { aguardandoPorProjeto, LIMITE_DIAS_ESPERA } from '../util/revisar.ts'
import { tempoRelativo } from '../util/tempo.ts'
import { duracao } from '../util/tempoTarefas.ts'
import { custoEmDolares } from '../util/uso.ts'
import { AvatarAutor } from './SeloAutor.tsx'
import { SeloChangelog } from './SeloChangelog.tsx'

export function PainelAtividade({
  eventos,
  aoVerTudo,
  aoAbrirProjeto,
}: {
  eventos: Recurso<EventoDoWorkspace[]>
  aoVerTudo: () => void
  aoAbrirProjeto: (slug: string, aba: Aba) => void
}) {
  return (
    <section className="painel-lateral" aria-label={t("comum.atividade.texto")}>
      <div className="painel-lateral__topo">
        <h2 className="titulo-painel">{t("comum.atividade.texto")}</h2>
        <button type="button" className="link-texto" onClick={aoVerTudo}>{t("componentes.paineisInicio.verTudo.texto")}</button>
      </div>
      {eventos.estado === 'carregando' && <p className="texto-apoio">{t("comum.carregando.texto")}</p>}
      {eventos.estado === 'erro' && <p className="aviso-erro">{t("comum.naoFoiPossivelCarregarAAtividade.texto")}</p>}
      {eventos.estado === 'pronto' && eventos.dados.length === 0 && (
        <p className="texto-apoio">{t("componentes.paineisInicio.semAtividadeAinda.texto")}</p>
      )}
      {eventos.estado === 'pronto' &&
        eventos.dados.map((evento) => {
          const aba: Aba = evento.tipo === 'commit_ligado' || evento.tipo === 'tag_criada'
            ? 'commits'
            : evento.tipo.startsWith('bug_') || evento.tipo === 'anexo_adicionado'
              ? 'bugs'
              : evento.card_id !== null
                ? 'kanban'
                : 'visao-geral'
          const linha = (
            <>
            <AvatarAutor ator={evento.ator} />
            <div className="atividade__corpo">
              <div className="atividade__linha">
                <span className="atividade__quem">{autorDe(evento.ator).nome}</span>
                <span className="texto-apoio atividade__quando">{tempoRelativo(evento.em)}</span>
              </div>
              <div className="atividade__texto">
                {evento.texto} <span className="texto-apoio">· {evento.projeto_nome}</span>
              </div>
            </div>
            </>
          )
          return evento.projeto_slug ? (
            <button
              key={evento.id}
              type="button"
              className="atividade atividade--clicavel"
              onClick={() => aoAbrirProjeto(evento.projeto_slug!, aba)}
              aria-label={`${evento.texto} · ${evento.projeto_nome}`}
            >
              {linha}
            </button>
          ) : <div key={evento.id} className="atividade">{linha}</div>
        })}
    </section>
  )
}

/** "Aguardando você" por projeto, com o selo "há N dias" e o atalho para a tela Revisar. */
export function PainelAguardando({
  itens,
  projetos,
  aoRevisar,
}: {
  itens: Recurso<Aguardando[]>
  projetos: ProjetoComIlha[]
  aoRevisar: () => void
}) {
  const lista = itens.estado === 'pronto' ? itens.dados : []
  const grupos = aguardandoPorProjeto(lista)
  const cor = new Map(projetos.map((projeto) => [projeto.slug, COR_ATIVIDADE[projeto.ilha.atividade]]))
  return (
    <section className="painel-lateral" aria-labelledby="inicio-aguardando">
      <div className="painel-lateral__topo painel-lateral__topo--total">
        <h2 id="inicio-aguardando" className="titulo-painel">{t("comum.aguardandoVoce.rotulo")}</h2>
        {lista.length > 0 && <span className="painel-lateral__total">{numero(lista.length)}</span>}
      </div>
      {itens.estado === 'erro' && <p className="aviso-erro">{t("componentes.paineisInicio.naoFoiPossivelCarregar.texto")}</p>}
      {itens.estado === 'pronto' && lista.length === 0 && <p className="texto-apoio">{t("componentes.paineisInicio.nadaEsperandoValidacao.texto")}</p>}
      {grupos.length > 0 && (
        <ul className="aguardando-grupos">
          {grupos.map((grupo) => (
            <li key={grupo.slug}>
              <button type="button" className="aguardando-grupo" onClick={aoRevisar}>
                <span className="ponto" style={{ background: cor.get(grupo.slug) ?? 'var(--sk-stale)' }} />
                <span className="aguardando-grupo__nome">{grupo.nome}</span>
                {grupo.diasMaisAntigo > LIMITE_DIAS_ESPERA && (
                  <span className="etiqueta etiqueta--pendente">{t('inicio.haDias', { count: grupo.diasMaisAntigo })}</span>
                )}
                <span className="aguardando-grupo__quantidade">{numero(grupo.quantidade)}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
      {lista.length > 0 && (
        <button type="button" className="botao-escuro aguardando__revisar" onClick={aoRevisar}>
          {t('inicio.revisarOsNCards', { count: lista.length })}
        </button>
      )}
    </section>
  )
}

/** Cartão "Esta semana": cards concluídos em destaque e, embaixo, tempo, custo e versões. */
export function PainelEstaSemana({
  estatisticas,
  versoes,
}: {
  estatisticas: Recurso<EstatisticasGerais>
  versoes: Recurso<VersaoRecente[]>
}) {
  const totais = estatisticas.estado === 'pronto' ? estatisticas.dados.totais : null
  const anterior = estatisticas.estado === 'pronto' ? estatisticas.dados.totais_anterior : null
  const listaVersoes = versoes.estado === 'pronto' ? versoes.dados : []
  const custo = totais?.tokens.custo ?? null
  return (
    <section className="painel-lateral" aria-labelledby="inicio-semana">
      <h2 id="inicio-semana" className="titulo-painel">{t('inicio.estaSemana')}</h2>
      {estatisticas.estado === 'carregando' && <p className="texto-apoio">{t("comum.carregando.texto")}</p>}
      {estatisticas.estado === 'erro' && <p className="aviso-erro">{t('inicio.naoFoiPossivelCarregarASemana')}</p>}
      {totais && (
        <>
          <p className="semana__destaque">
            <span className="semana__numero">{numero(totais.cards_concluidos)}</span>
            <span className="texto-apoio">{textoVariacao(totais.cards_concluidos, anterior?.cards_concluidos ?? null)}</span>
          </p>
          <dl className="semana__dados">
            <div>
              <dt>{t('inicio.agentesTrabalhando')}</dt>
              <dd>{totais.tempo_ativo_segundos > 0 ? duracao(totais.tempo_ativo_segundos) : t('inicio.semRegistro')}</dd>
            </div>
            {custo !== null && custo > 0 && (
              <div>
                <dt>{t('inicio.equivalenteEmApi')}</dt>
                <dd>{custoEmDolares(custo)}</dd>
              </div>
            )}
            <div>
              <dt>{t('inicio.versoesPublicadas')}</dt>
              <dd>{listaVersoes.length > 0 ? listaDeVersoes(listaVersoes) : t('inicio.nenhuma')}</dd>
            </div>
          </dl>
        </>
      )}
    </section>
  )
}

function textoVariacao(atual: number, anterior: number | null): string {
  if (anterior === null || anterior === 0) return t('inicio.cardsConcluidos', { count: atual })
  const percentual = Math.round(((atual - anterior) / anterior) * 100)
  if (percentual === 0) return t('inicio.cardsConcluidosIgual', { count: atual })
  return percentual > 0
    ? t('inicio.cardsConcluidosMais', { count: atual, percentual: numero(percentual) })
    : t('inicio.cardsConcluidosMenos', { count: atual, percentual: numero(-percentual) })
}

/** "Skyle 1.3.0 e 1.3.1, Catálogo 2.0.0": versões agrupadas por projeto, na ordem. */
function listaDeVersoes(versoes: VersaoRecente[]): string {
  const porProjeto = new Map<string, string[]>()
  versoes.forEach((item) => porProjeto.set(item.projeto_nome, [...(porProjeto.get(item.projeto_nome) ?? []), item.versao]))
  const conjuncao = new Intl.ListFormat(idiomaAtual(), { style: 'long', type: 'conjunction' })
  const unidade = new Intl.ListFormat(idiomaAtual(), { style: 'short', type: 'unit' })
  return unidade.format([...porProjeto].map(([projeto, lista]) => `${projeto} ${conjuncao.format(lista)}`))
}

/** Vista "Lista" do Início: uma linha por projeto, com o marco e o que espera você. */
export function ListaProjetos({ itens, aoAbrir }: { itens: ItemDoMapa[]; aoAbrir: (slug: string) => void }) {
  return (
    <ul className="lista-projetos painel-branco">
      {itens.map((item) => {
        const { projeto, resumo } = item
        const marco = resumo?.marco_atual ?? null
        const pct = porcentagem(marco ? marco.progresso : null)
        const testes = resumo?.colunas.testing ?? 0
        return (
          <li key={projeto.slug}>
            <button type="button" className="lista-projetos__linha" onClick={() => aoAbrir(projeto.slug)}>
              <span className="lista-projetos__nome">
                <span className="ponto" style={{ background: COR_ATIVIDADE[projeto.ilha.atividade] }} />
                {projeto.nome}
              </span>
              <span className="lista-projetos__marco">
                {marco ? (
                  <>
                    <span className="barra lista-projetos__barra" role="img" aria-label={t('inicio.progressoDoMarco', { marco: marco.nome, percentual: pct })}>
                      <span className="barra__preenchida" style={{ width: `${pct}%`, background: COR_TIPO[projeto.tipo] }} />
                    </span>
                    <span className="texto-apoio mono">{pct}%</span>
                  </>
                ) : <span className="texto-apoio">{t("componentes.cartaoProjeto.semMarcoAberto.texto")}</span>}
              </span>
              <span className="texto-apoio lista-projetos__legenda">{legendaDaIlha(item)}</span>
              <span className="lista-projetos__aguardando">
                {testes > 0 && <span className="etiqueta etiqueta--aguardando">{t('inicio.nAguardando', { count: testes })}</span>}
                {projeto.modo !== 'ideia' && projeto.selo_changelog && projeto.selo_changelog !== 'verde' && <SeloChangelog selo={projeto.selo_changelog} />}
              </span>
            </button>
          </li>
        )
      })}
    </ul>
  )
}
