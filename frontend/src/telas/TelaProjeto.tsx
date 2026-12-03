// SPDX-License-Identifier: AGPL-3.0-or-later
import { t } from '../i18n/idioma.ts'
import { lazy, Suspense, useCallback, useEffect, useState } from 'react'
import { api } from '../api/cliente.ts'
import type { EventoDoWorkspace, LinkInsight, PresencaAgente, Resumo, Workspace } from '../api/tipos.ts'
import { useRecurso } from '../api/useRecurso.ts'
import { AbasProjeto } from '../componentes/AbasProjeto.tsx'
import { ChipAtualizacao } from '../componentes/ChipAtualizacao.tsx'
import { Island } from '../componentes/Island.tsx'
import { ModalNovoProjeto } from '../componentes/ModalNovoProjeto.tsx'
import { idDoPainel, type Aba } from '../rotas.ts'
import { agenteTrabalhando, COR_ATIVIDADE, NOME_ATIVIDADE, porcentagem, propsDaIlha, varianteDoProjeto } from '../util/ilha.ts'
import { AbaBugs } from './projeto/AbaBugs.tsx'
import { AbaChangelog } from './projeto/AbaChangelog.tsx'
import { AbaCommits } from './projeto/AbaCommits.tsx'
import { AbaConfiguracoes } from './projeto/AbaConfiguracoes.tsx'
import { AbaKanban } from './projeto/AbaKanban.tsx'
import { VisaoGeral } from './projeto/VisaoGeral.tsx'

// A aba Estatísticas (gráficos, benchmark, tempo e insights) baixa só quando aberta.
const AbaEstatisticas = lazy(() =>
  import('./projeto/AbaEstatisticas.tsx').then((modulo) => ({ default: modulo.AbaEstatisticas })),
)

export type Direcao = 'direita' | 'esquerda'

interface TelaProjetoProps {
  slug: string
  aba: Aba
  cardId?: number | null
  direcao: Direcao
  eventosNovos?: EventoDoWorkspace[]
  presencas?: PresencaAgente[]
  workspaces: Workspace[]
  aoVoltar: () => void
  aoTrocarAba: (aba: Aba) => void
  aoAbrirCard: (cardId: number, aba: Aba) => void
  aoFecharCard: () => void
  /** Avisa que algo do projeto mudou (nome, cards...), para a lista lateral. */
  aoProjetoMudar: () => void
  acaoPaleta?: { tipo: 'novo-card' | 'reportar-bug'; nonce: number } | null
  aoConsumirAcaoPaleta?: () => void
  aoAbrirLinkInsight?: (link: LinkInsight) => void
  /** Abre a tela Revisar (contador "em testes" da Visão geral). */
  aoRevisar?: () => void
}

/** Uma ideia não tem pasta nem kanban: só a Visão geral e as Configurações. */
const ABAS_DA_IDEIA: readonly Aba[] = ['visao-geral', 'configuracoes']

async function buscarResumo(slug: string, sinal: AbortSignal): Promise<Resumo> {
  return api.resumo(slug, sinal)
}

export function TelaProjeto({
  slug,
  aba,
  cardId = null,
  direcao,
  eventosNovos = [],
  presencas = [],
  workspaces,
  aoVoltar,
  aoTrocarAba,
  aoAbrirCard,
  aoFecharCard,
  aoProjetoMudar,
  acaoPaleta = null,
  aoConsumirAcaoPaleta,
  aoAbrirLinkInsight,
  aoRevisar,
}: TelaProjetoProps) {
  const [recurso, recarregar] = useRecurso(slug, buscarResumo)
  const [promovendo, setPromovendo] = useState(false)
  const aoMudar = useCallback(() => {
    recarregar()
    aoProjetoMudar()
  }, [recarregar, aoProjetoMudar])

  useEffect(() => {
    if (eventosNovos.some((evento) => evento.projeto_slug === slug)) recarregar()
  }, [eventosNovos, slug, recarregar])

  /** Botão "Atualizar": pede a varredura de git e CHANGELOG antes de reler a tela. */
  const varrer = useCallback(async () => {
    await api.varrerProjeto(slug)
  }, [slug])

  if (recurso.estado === 'carregando') {
    return <p className="texto-apoio">{t("projeto.carregandoProjeto.texto")}</p>
  }
  if (recurso.estado === 'erro') {
    return (
      <div className="vazio">
        <button type="button" className="botao-voltar" onClick={aoVoltar} aria-label={t("projeto.voltarAoInicio.texto")}>
          ←
        </button>
        <p className="aviso-erro">{t("frases.projeto.projetoNaoEncontrado", { slug: slug })}</p>
      </div>
    )
  }

  const resumo = recurso.dados
  const { projeto, ilha } = resumo
  const workspace = workspaces.find((w) => w.id === projeto.workspace_id)
  // O selo do Kanban conta só os cards ativos (a fazer, em andamento e em testes).
  const cardsAtivos = resumo.colunas.todo + resumo.colunas.doing + resumo.colunas.testing
  const ideia = projeto.modo === 'ideia'
  const abaVisivel = ideia && !ABAS_DA_IDEIA.includes(aba) ? 'visao-geral' : aba

  let painel
  if (abaVisivel === 'visao-geral') {
    painel = <VisaoGeral resumo={resumo} eventosNovos={eventosNovos} aoIrAoKanban={() => aoTrocarAba('kanban')} aoIrAoChangelog={() => aoTrocarAba('changelog')} aoRevisar={aoRevisar} aoMudar={aoMudar} />
  } else if (abaVisivel === 'kanban') {
    painel = (
      <AbaKanban
        projeto={projeto}
        eventosNovos={eventosNovos}
        presencas={presencas}
        aoMudar={aoMudar}
        cardParaAbrir={cardId}
        aoAbrirCard={(id) => aoAbrirCard(id, 'kanban')}
        aoFecharCardAberto={aoFecharCard}
        novoCardPelaPaleta={acaoPaleta?.tipo === 'novo-card' ? acaoPaleta.nonce : null}
        aoConsumirNovoCardPelaPaleta={aoConsumirAcaoPaleta}
      />
    )
  } else if (abaVisivel === 'bugs') {
    painel = (
      <AbaBugs
        slug={projeto.slug}
        eventosNovos={eventosNovos}
        aoMudar={aoMudar}
        cardParaAbrir={cardId}
        aoAbrirCard={(id) => aoAbrirCard(id, 'bugs')}
        aoLimparCard={aoFecharCard}
        reportarBugPelaPaleta={acaoPaleta?.tipo === 'reportar-bug' ? acaoPaleta.nonce : null}
        aoConsumirReportarBugPelaPaleta={aoConsumirAcaoPaleta}
      />
    )
  } else if (abaVisivel === 'changelog') {
    painel = <AbaChangelog projeto={projeto} aoTrocarAba={aoTrocarAba} />
  } else if (abaVisivel === 'estatisticas') {
    painel = (
      <Suspense fallback={<p className="texto-apoio">{t("comum.carregando.texto")}</p>}>
        <AbaEstatisticas
          projeto={projeto}
          aoAbrirCard={(id, tipo) => aoAbrirCard(id, tipo === 'bug' ? 'bugs' : 'kanban')}
          aoAbrirLinkInsight={aoAbrirLinkInsight}
        />
      </Suspense>
    )
  } else if (abaVisivel === 'commits') {
    painel = <AbaCommits projeto={projeto} eventosNovos={eventosNovos} />
  } else {
    painel = <AbaConfiguracoes key={projeto.slug} projeto={projeto} workspaces={workspaces} aoSalvar={aoMudar} />
  }

  return (
    <div className="projeto">
      <div className="projeto__cabecalho">
        <button type="button" className="botao-voltar" onClick={aoVoltar} aria-label={t("projeto.voltarAoInicio.texto")}>
          ←
        </button>
        <div className="projeto__ilha">
          <Island {...propsDaIlha(ilha, projeto.tipo, { variante: varianteDoProjeto(projeto), agente: agenteTrabalhando(presencas, projeto.id) })} />
        </div>
        <div className="projeto__titulos">
          <div className="texto-apoio">
            {workspace ? `${workspace.nome} / ` : ''}
            {projeto.nome}
          </div>
          <div className="projeto__nome-linha">
            <h1 className="titulo-projeto">{projeto.nome}</h1>
            {projeto.versao && (
              <span className="selo-versao selo-versao--grande">v{projeto.versao.replace(/^v/, '')}</span>
            )}
          </div>
          <div className="projeto__etiquetas">
            <span className="etiqueta etiqueta--neutra">
              <span className="ponto" style={{ background: COR_ATIVIDADE[ilha.atividade] }} />
              {NOME_ATIVIDADE[ilha.atividade]}
            </span>
            {resumo.marco_atual && (
              <span className="etiqueta etiqueta--neutra">{t("frases.projeto.marco", { nome: resumo.marco_atual.nome, porcentagemprogresso: porcentagem(resumo.marco_atual.progresso) })}</span>
            )}
            {ilha.aguardando_voce && <span className="etiqueta etiqueta--aguardando">{t("comum.aguardandoVoce.rotulo")}</span>}
          </div>
        </div>
        <div className="projeto__links">
          <ChipAtualizacao antes={varrer} />
          {ideia && (
            <button type="button" className="botao-escuro" onClick={() => setPromovendo(true)}>
              {t("comum.promover.texto")}</button>
          )}
          {projeto.wiki_url && (
            <a className="botao-claro" href={projeto.wiki_url} target="_blank" rel="noreferrer">
              {t("projeto.wiki.texto")}</a>
          )}
          {projeto.repo_url && (
            <a className="botao-claro" href={projeto.repo_url} target="_blank" rel="noreferrer">
              {t("comum.repositorio.texto")}</a>
          )}
        </div>
      </div>

      <AbasProjeto
        ativa={abaVisivel}
        visiveis={ideia ? ABAS_DA_IDEIA : undefined}
        aoEscolher={aoTrocarAba}
        contagens={{
          kanban: { valor: String(cardsAtivos), tom: 'neutro' },
          ...(resumo.bugs_abertos > 0 && { bugs: { valor: String(resumo.bugs_abertos), tom: 'bug' } }),
        }}
      />

      <section
        key={abaVisivel}
        id={idDoPainel(abaVisivel)}
        role="tabpanel"
        aria-labelledby={`aba-${abaVisivel}`}
        className={`painel-aba painel-aba--da-${direcao}`}
      >
        {painel}
      </section>

      {promovendo && (
        <ModalNovoProjeto
          workspaces={workspaces}
          workspaceInicial={projeto.workspace_id}
          promover={projeto}
          aoFechar={() => setPromovendo(false)}
          aoConcluir={() => {
            setPromovendo(false)
            aoMudar()
          }}
        />
      )}
    </div>
  )
}
