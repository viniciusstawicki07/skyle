// SPDX-License-Identifier: AGPL-3.0-or-later
import { Mensagem } from '../../i18n/Mensagem.tsx'
import { t } from '../../i18n/idioma.ts'
// Aba Changelog: o painel "Verificações" (feito pelo servidor) e o CHANGELOG.md
// da pasta do projeto como linha do tempo (docs/mockup/Changelog.dc.html). As
// entradas citam os cards como (#N) e viram links para o card.
// Multirepo (fase 15): seletor de componente; a verificação e a linha do tempo são do
// componente escolhido, e o selo do projeto é o pior entre eles.

import { Fragment, useState } from 'react'
import { api } from '../../api/cliente.ts'
import type { Card, Changelog, Projeto, ResultadoVerificacao, VersoesLidas } from '../../api/tipos.ts'
import { useRecurso } from '../../api/useRecurso.ts'
import type { Aba } from '../../rotas.ts'
import { SeloChangelog } from '../../componentes/SeloChangelog.tsx'
import { dataCurta } from '../../util/tempo.ts'
import { PainelVerificacoes } from './PainelVerificacoes.tsx'

interface AbaChangelogProps {
  projeto: Projeto
  aoTrocarAba: (aba: Aba) => void
}

const SEPARADOR = '|'

const buscarChangelog = (chave: string, sinal: AbortSignal): Promise<Changelog> => {
  const [slug, componente] = chave.split(SEPARADOR)
  return api.changelog(slug, sinal, componente ? Number(componente) : null)
}
const buscarCards = (slug: string, sinal: AbortSignal): Promise<Card[]> => api.cards(slug, sinal)
const buscarVerificacao = (slug: string, sinal: AbortSignal): Promise<ResultadoVerificacao> =>
  api.verificacao(slug, sinal)

const TOM_DO_GRUPO: Record<string, string> = {
  added: 'adicionado',
  changed: 'alterado',
  fixed: 'corrigido',
  removed: 'removido',
  deprecated: 'alterado',
  security: 'removido',
}

/** Link do arquivo no GitHub ou no GitLab, quando o projeto tem repositório. */
function linkNoRepositorio(repo: string | null, arquivo: string): string | null {
  if (!repo) return null
  if (repo.includes('github.com')) return `${repo}/blob/HEAD/${arquivo}`
  if (repo.includes('gitlab')) return `${repo}/-/blob/HEAD/${arquivo}`
  return null
}

/** Texto da entrada com `código` em fonte mono e [links](url) só como texto. */
function TextoDaEntrada({ texto }: { texto: string }) {
  const partes = texto.replace(/\[([^\]]+)\]\([^)]+\)/g, '$1').split('`')
  return (
    <>
      {partes.map((parte, indice) => (
        <Fragment key={indice}>{indice % 2 === 1 ? <code>{parte}</code> : parte}</Fragment>
      ))}
    </>
  )
}

/** CHANGELOG, manifesto e tag lado a lado, como no mockup. */
function PainelVersoes({ versoes }: { versoes: VersoesLidas }) {
  const caixas = [
    { rotulo: 'CHANGELOG', valor: versoes.changelog },
    { rotulo: versoes.manifesto_arquivo?.split('/').pop() ?? 'manifesto', valor: versoes.manifesto },
    { rotulo: t("projeto.changelog.tagGit.texto"), valor: versoes.tag },
  ]
  const referencia = versoes.changelog ?? versoes.manifesto
  return (
    <section className="painel-branco changelog__lateral" aria-label={t("projeto.changelog.versoes.texto")}>
      <h2 className="titulo-painel">{t("projeto.changelog.versoes.texto")}</h2>
      <div className="versoes-conferidas">
        {caixas.map((caixa) => {
          const valor = caixa.valor?.replace(/^v/, '') ?? null
          const tom = valor === null ? 'vazia' : valor === referencia ? 'confere' : 'diverge'
          return (
            <div key={caixa.rotulo} className={`versoes-conferidas__caixa versoes-conferidas__caixa--${tom}`}>
              <div className="versoes-conferidas__rotulo">{caixa.rotulo}</div>
              <div className="mono versoes-conferidas__valor">{caixa.valor ?? '—'}</div>
            </div>
          )
        })}
      </div>
      {versoes.manifesto_arquivo && (
        <p className="texto-apoio"><Mensagem chave="frases.changelog.manifestoTroqueEmConfiguracoes" parametros={{ destaque: <span className="mono">{versoes.manifesto_arquivo}</span> }} /></p>
      )}
    </section>
  )
}

/** Resultado do componente escolhido (multirepo) ou o do projeto. */
function doComponente(dados: ResultadoVerificacao, componente: number | null): ResultadoVerificacao {
  if (componente === null || !dados.componentes?.length) return dados
  return dados.componentes.find((item) => item.componente_id === componente) ?? dados
}

export function AbaChangelog({ projeto, aoTrocarAba }: AbaChangelogProps) {
  const componentes = projeto.componentes ?? []
  const multirepo = componentes.length > 1
  const [componente, setComponente] = useState<number | null>(multirepo ? componentes[0].id : null)
  const [changelog] = useRecurso(`${projeto.slug}${SEPARADOR}${componente ?? ''}`, buscarChangelog)
  const [cards] = useRecurso(projeto.slug, buscarCards)
  const [verificacao, verificarDeNovo] = useRecurso(projeto.slug, buscarVerificacao)
  // Lista local: cada "Ignorar este manifesto" soma ao que já foi ignorado nesta tela.
  const [ignorados, setIgnorados] = useState<string[]>(() => projeto.manifestos_ignorados ?? [])
  const ignorarManifesto = async (arquivo: string) => {
    const lista = [...new Set([...ignorados, arquivo])].sort()
    await api.editarProjeto(projeto.slug, { manifestos_ignorados: lista })
    setIgnorados(lista)
    verificarDeNovo()
  }
  const porNumero = new Map(cards.estado === 'pronto' ? cards.dados.map((c) => [c.numero, c] as const) : [])
  const doProjeto = verificacao.estado === 'pronto' ? verificacao.dados : null
  const escolhido = doProjeto ? doComponente(doProjeto, componente) : null
  const resultado = escolhido?.disponivel ? escolhido : null
  const painel = (
    <>
      {multirepo && (
        <div className="changelog__seletor">
          <div className="filtro-periodo__opcoes seletor-componente" role="group" aria-label={t("comum.componente.texto")}>
            {componentes.map((item) => {
              const lido = doProjeto?.componentes?.find((r) => r.componente_id === item.id)
              return (
                <button key={item.id} type="button" aria-pressed={componente === item.id} onClick={() => setComponente(item.id)}>
                  {item.nome}
                  {lido && <span className={`ponto-selo ponto-selo--${lido.selo}`} role="img" aria-label={t("projeto.changelog.selo.texto", { p0: lido.selo })} />}
                </button>
              )
            })}
          </div>
          {doProjeto && (
            <span className="texto-apoio">
              <Mensagem chave="projeto.changelog.seloComponentes" parametros={{ selo: <SeloChangelog selo={doProjeto.selo} /> }} />
            </span>
          )}
        </div>
      )}
      {resultado && <PainelVerificacoes
          resultado={resultado}
          cards={porNumero}
          aoTrocarAba={aoTrocarAba}
          aoIgnorarManifesto={ignorarManifesto}
        />}
    </>
  )

  if (changelog.estado === 'carregando') return <p className="texto-apoio">{t("projeto.changelog.lendoOChangelog.texto")}</p>
  if (changelog.estado === 'erro') {
    return <p className="aviso-erro">{t("frases.changelog.naoFoiPossivelLerOCHANGELOG", { message: changelog.erro.message })}</p>
  }
  const dados = changelog.dados
  if (!dados.disponivel) {
    return (
      <div className="changelog">
        {painel}
        <div className="painel-branco em-breve changelog__vazio">
          <h2 className="titulo-secao">{t("comum.changelog.texto")}</h2>
          <p>
            {resultado
              ? t("projeto.changelog.aLinhaDoTempoPrecisaDaPastaLocal.texto", { p0: dados.motivo })
              : t("projeto.changelog.semChangelogParaMostrar.texto", { p0: dados.motivo })}
          </p>
        </div>
      </div>
    )
  }

  const arquivo = dados.arquivo ?? 'CHANGELOG.md'
  const repo = multirepo ? (componentes.find((item) => item.id === componente)?.repo_url ?? null) : projeto.repo_url
  const link = linkNoRepositorio(repo, arquivo)
  return (
    <div className="changelog">
      {painel}
      <section className="painel-branco changelog__linha-do-tempo" aria-label={arquivo}>
        <div className="changelog__topo">
          <span className="mono texto-apoio">{t("frases.changelog.pastaLocal", { arquivo: arquivo })}</span>
          {link && (
            <a href={link} target="_blank" rel="noreferrer">
              {t("projeto.changelog.abrirNoRepositorio.texto")}</a>
          )}
        </div>
        {dados.versoes.length === 0 && <p className="texto-apoio">{t("projeto.changelog.oArquivoAindaNaoTemVersoes.texto")}</p>}
        {dados.versoes.map((versao) => (
          <article key={versao.nome} className="changelog__versao" aria-label={versao.nome}>
            <div className="changelog__trilho" aria-hidden="true">
              <span className={`changelog__no${versao.versao ? '' : ' changelog__no--aberta'}`} />
              <span className="changelog__fio" />
            </div>
            <div className="changelog__conteudo">
              <div className="changelog__cabecalho">
                <h3 className="changelog__nome">{versao.versao ? versao.nome : '[Unreleased]'}</h3>
                <span className="texto-apoio">{versao.data ? dataCurta(versao.data) : versao.versao ? '' : t("projeto.changelog.emAndamento.texto")}</span>
                {versao.tag && <span className="changelog__tag mono">{t("projeto.changelog.tag.texto")}</span>}
              </div>
              {versao.grupos.map((grupo, indice) => (
                <div key={`${grupo.nome}-${indice}`} className="changelog__grupo">
                  {grupo.nome && (
                    <div
                      className={`changelog__categoria changelog__categoria--${TOM_DO_GRUPO[grupo.nome.toLowerCase()] ?? 'outro'}`}
                    >
                      {grupo.nome}
                    </div>
                  )}
                  {grupo.itens.map((item, posicao) => (
                    <div key={posicao} className="changelog__item">
                      <span className="changelog__texto">
                        <TextoDaEntrada texto={item.texto} />
                      </span>
                      {item.cards.map((numero) => {
                        const card = porNumero.get(numero)
                        return card ? (
                          <button
                            key={numero}
                            type="button"
                            className="changelog__card mono"
                            title={card.titulo}
                            aria-label={t("projeto.changelog.card.texto", { p0: numero, p1: card.titulo })}
                            onClick={() => aoTrocarAba(card.tipo === 'bug' ? 'bugs' : 'kanban')}
                          >
                            #{numero}
                          </button>
                        ) : (
                          <span key={numero} className="changelog__card mono">
                            #{numero}
                          </span>
                        )
                      })}
                    </div>
                  ))}
                </div>
              ))}
            </div>
          </article>
        ))}
      </section>
      {resultado && <PainelVersoes versoes={resultado.versoes} />}
    </div>
  )
}
