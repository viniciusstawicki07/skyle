// SPDX-License-Identifier: AGPL-3.0-or-later
import { Mensagem } from '../../i18n/Mensagem.tsx'
import { t, idiomaAtual, mensagensDinamicas } from '../../i18n/idioma.ts'
// Painel "Verificações" da aba Changelog: as seis verificações do servidor,
// o selo, os itens envolvidos (cards e commits clicáveis) e o pedido pronto
// para colar no Claude ou no Codex.

import { useId, useState } from 'react'
import type {
  Card,
  EstadoVerificacao,
  GrupoItemVerificado,
  ItemVerificado,
  ResultadoVerificacao,
} from '../../api/tipos.ts'
import { SeloChangelog } from '../../componentes/SeloChangelog.tsx'
import type { Aba } from '../../rotas.ts'
import { tempoRelativo } from '../../util/tempo.ts'
import { pedidoParaOAgente, pendencias } from '../../util/verificacao.ts'

interface PainelVerificacoesProps {
  resultado: ResultadoVerificacao
  cards: Map<number, Card>
  aoTrocarAba: (aba: Aba) => void
  /** Acrescenta o manifesto a "Manifestos ignorados" e verifica de novo. */
  aoIgnorarManifesto?: (arquivo: string) => Promise<void>
}

const SIMBOLO: Record<EstadoVerificacao, string> = mensagensDinamicas(() => ({ ok: '✓', aviso: '!', erro: t("projeto.painelVerificacoes.valor.texto"), indisponivel: '–' }))
const NOME_DO_ESTADO: Record<EstadoVerificacao, string> = mensagensDinamicas(() => ({
  ok: 'ok',
  aviso: 'aviso',
  erro: 'erro',
  indisponivel: t("projeto.painelVerificacoes.indisponivel.texto"),
}))

const GRUPOS: GrupoItemVerificado[] = ['historico', 'branch']
const TITULO_DO_GRUPO: Record<GrupoItemVerificado, string> = mensagensDinamicas(() => ({
  historico: t('projeto.painelVerificacoes.grupoHistorico.texto'),
  branch: t('projeto.painelVerificacoes.grupoBranch.texto'),
}))

/** "4 ok, 2 avisos" para o painel recolhido, na ordem ok, aviso, erro, indisponível. */
function resumoDasVerificacoes(resultado: ResultadoVerificacao): string {
  const partes = (['ok', 'aviso', 'erro', 'indisponivel'] as const)
    .map(estado => ({ estado, count: resultado.verificacoes.filter(item => item.estado === estado).length }))
    .filter(item => item.count > 0)
    .map(item => t('projeto.verificacoes.quantidadePorEstado', item))
  return new Intl.ListFormat(idiomaAtual(), { style: 'short', type: 'unit' }).format(partes)
}

/** "Ignorar este manifesto" no item de um manifesto de subpasta que diverge. */
function IgnorarManifesto({ arquivo, texto, aoIgnorar }: {
  arquivo: string
  texto: string
  aoIgnorar: (arquivo: string) => Promise<void>
}) {
  const [estado, setEstado] = useState<'livre' | 'salvando' | 'feito' | { erro: string }>('livre')
  const ignorar = async () => {
    setEstado('salvando')
    try {
      await aoIgnorar(arquivo)
      setEstado('feito')
    } catch (falha) {
      setEstado({ erro: falha instanceof Error ? falha.message : t("comum.naoFoiPossivelSalvar.texto") })
    }
  }
  return (
    <li className="verificacao__item verificacao__item--manifesto">
      <span className="mono">{texto}</span>
      {estado === 'feito' ? (
        <span role="status">{t('projeto.painelVerificacoes.manifestoIgnorado.texto', { manifesto: arquivo })}</span>
      ) : (
        <button
          type="button"
          className="botao-claro botao-pequeno"
          disabled={estado === 'salvando'}
          aria-label={t('projeto.painelVerificacoes.ignorarManifestoRotulo.texto', { manifesto: arquivo })}
          onClick={() => void ignorar()}
        >
          {t('projeto.painelVerificacoes.ignorarManifesto.texto')}
        </button>
      )}
      {typeof estado === 'object' && <span className="aviso-erro" role="alert">{estado.erro}</span>}
    </li>
  )
}

/** Itens de uma verificação: cards e commits viram links para a aba deles. */
function ListaDeItens({ itens, cards, aoTrocarAba, aoIgnorarManifesto }: {
  itens: ItemVerificado[]
  cards: Map<number, Card>
  aoTrocarAba: (aba: Aba) => void
  aoIgnorarManifesto?: (arquivo: string) => Promise<void>
}) {
  return (
    <ul className="verificacao__itens">
      {itens.map((item, indice) => {
        if (item.manifesto && aoIgnorarManifesto) {
          return <IgnorarManifesto key={indice} arquivo={item.manifesto} texto={item.texto} aoIgnorar={aoIgnorarManifesto} />
        }
        const card = item.card !== null ? cards.get(item.card) : undefined
        if (card) {
          return (
            <li key={indice}>
              <button
                type="button"
                className="verificacao__item verificacao__item--link"
                title={card.titulo}
                onClick={() => aoTrocarAba(card.tipo === 'bug' ? 'bugs' : 'kanban')}
              >
                {item.texto}
              </button>
            </li>
          )
        }
        if (item.hash) {
          return (
            <li key={indice}>
              <button
                type="button"
                className="verificacao__item verificacao__item--link mono"
                title={t("projeto.painelVerificacoes.abrirAAbaCommits.texto")}
                onClick={() => aoTrocarAba('commits')}
              >
                {item.texto}
              </button>
            </li>
          )
        }
        return (
          <li key={indice} className="verificacao__item">
            {item.texto}
          </li>
        )
      })}
    </ul>
  )
}

export function PainelVerificacoes({ resultado, cards, aoTrocarAba, aoIgnorarManifesto }: PainelVerificacoesProps) {
  const [copiado, setCopiado] = useState<'sim' | 'falhou' | null>(null)
  const temPendencia = pendencias(resultado).length > 0
  // Recolhido por padrão: o selo e o resumo bastam; a lista abre ao clicar no título.
  const [aberto, setAberto] = useState(false)
  const idLista = useId()

  const copiar = async () => {
    try {
      await navigator.clipboard.writeText(pedidoParaOAgente(resultado))
      setCopiado('sim')
    } catch {
      setCopiado('falhou')
    }
  }

  return (
    <section className="painel-branco verificacoes" aria-label={t("projeto.painelVerificacoes.verificacoes.texto")}>
      <div className="verificacoes__topo">
        <h2 className="titulo-painel">
          <button
            type="button"
            className="botao-recolher"
            aria-expanded={aberto}
            aria-controls={idLista}
            onClick={() => setAberto(!aberto)}
          ><Mensagem chave="frases.painelVerificacoes.verificacoes" parametros={{ destaque: <span className="botao-recolher__seta" aria-hidden="true">
              {aberto ? '▾' : '▸'}
            </span> }} /></button>
        </h2>
        <SeloChangelog selo={resultado.selo} grande />
        <span className="texto-apoio">{t("frases.painelVerificacoes.verificado", { resumoDasVerificacoesresultado: resumoDasVerificacoes(resultado), tempoRelativoverificadoem: tempoRelativo(resultado.verificado_em) })}</span>
        {temPendencia && (
          <button type="button" className="botao-claro botao-pequeno verificacoes__copiar" onClick={() => void copiar()}>
            {copiado === 'sim' ? t("projeto.painelVerificacoes.pedidoCopiado.texto") : t("projeto.painelVerificacoes.copiarPedidoParaOAgente.texto")}
          </button>
        )}
      </div>
      {copiado === 'falhou' && (
        <p className="aviso-erro" role="alert">
          {t("projeto.painelVerificacoes.naoFoiPossivelCopiarONavegadorBloqueouAArea.texto")}</p>
      )}
      {copiado === 'sim' && (
        <p className="sr-only" role="status">
          {t("projeto.painelVerificacoes.pedidoCopiadoColeNoClaudeOuNoCodex.texto")}</p>
      )}
      <ul id={idLista} className="verificacoes__lista" hidden={!aberto}>
        {resultado.verificacoes.map((verificacao) => (
          <li key={verificacao.chave} className={`verificacao verificacao--${verificacao.estado}`}>
            <span className="verificacao__marca" aria-hidden="true">
              {SIMBOLO[verificacao.estado]}
            </span>
            <div className="verificacao__corpo">
              <div className="verificacao__linha">
                <strong>{verificacao.titulo}</strong>
                <span className="sr-only">{` (${NOME_DO_ESTADO[verificacao.estado]}): `}</span>
                <span className="verificacao__mensagem">{verificacao.mensagem}</span>
              </div>
              {verificacao.itens.some((item) => !item.grupo) && (
                <ListaDeItens
                  itens={verificacao.itens.filter((item) => !item.grupo)}
                  cards={cards}
                  aoTrocarAba={aoTrocarAba}
                  aoIgnorarManifesto={aoIgnorarManifesto}
                />
              )}
              {GRUPOS.map((grupo) => {
                const doGrupo = verificacao.itens.filter((item) => item.grupo === grupo)
                if (doGrupo.length === 0) return null
                return (
                  <details key={grupo} className="verificacao__grupo">
                    <summary>{t('projeto.painelVerificacoes.grupoComQuantidade.texto', {
                      titulo: TITULO_DO_GRUPO[grupo], quantidade: doGrupo.length,
                    })}</summary>
                    <ListaDeItens itens={doGrupo} cards={cards} aoTrocarAba={aoTrocarAba} />
                  </details>
                )
              })}
            </div>
          </li>
        ))}
      </ul>
    </section>
  )
}
