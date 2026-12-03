// SPDX-License-Identifier: AGPL-3.0-or-later
import { Mensagem } from '../i18n/Mensagem.tsx'
import { t } from '../i18n/idioma.ts'
import { useEffect, useState } from 'react'
import { api } from '../api/cliente.ts'
import type { Aguardando, EstatisticasGerais, EventoDoWorkspace, Insight, LinkInsight, PresencaAgente, ProjetoComIlha, VersaoRecente, Workspace } from '../api/tipos.ts'
import { useRecurso, type Recurso } from '../api/useRecurso.ts'
import { useResumosPorProjeto } from '../api/useResumosPorProjeto.ts'
import { AbasWorkspace } from '../componentes/AbasWorkspace.tsx'
import { ChipAtualizacao } from '../componentes/ChipAtualizacao.tsx'
import { ChipBackup } from '../componentes/ChipBackup.tsx'
import { Arquipelago } from '../componentes/Arquipelago.tsx'
import { ListaProjetos, PainelAguardando, PainelAtividade, PainelEstaSemana } from '../componentes/PaineisInicio.tsx'
import { ListaInsights } from '../componentes/PainelInsights.tsx'
import type { Aba } from '../rotas.ts'
import type { ItemDoMapa } from '../util/mapa.ts'
import { nomeDoAutor, tempoRelativo } from '../util/tempo.ts'

interface TelaInicioProps {
  workspaces: Workspace[]
  workspaceAtivo: Workspace | null
  aoTrocarWorkspace: (id: number) => void
  projetos: Recurso<ProjetoComIlha[]>
  eventosNovos?: EventoDoWorkspace[]
  presencas?: PresencaAgente[]
  abrindo: string | null
  aoAbrir: (slug: string, aba?: Aba) => void
  aoVerAtividade: (projetoSlug?: string) => void
  aoNovoProjeto: () => void
  aoAbrirLinkInsight?: (link: LinkInsight) => void
  /** Abre Configurações › Backup (chip de aviso do backup). */
  aoAbrirBackup?: () => void
  /** Cards em testes do workspace (o painel recarrega junto com a barra lateral). */
  aguardando?: Recurso<Aguardando[]>
  aoRevisar?: () => void
}

type Exibicao = 'mapa' | 'lista'
const CHAVE_EXIBICAO = 'skyle.inicio.exibicao'

function lerExibicao(): Exibicao {
  try {
    return localStorage.getItem(CHAVE_EXIBICAO) === 'lista' ? 'lista' : 'mapa'
  } catch {
    return 'mapa'
  }
}

function salvarExibicao(exibicao: Exibicao): void {
  try {
    localStorage.setItem(CHAVE_EXIBICAO, exibicao)
  } catch {
    // Sem armazenamento: a escolha vale só nesta visita.
  }
}

const SEM_AGUARDANDO: Recurso<Aguardando[]> = { estado: 'pronto', dados: [] }

const EVENTOS_NA_HOME = 6

const buscarAtividade = (chave: string, sinal: AbortSignal): Promise<EventoDoWorkspace[]> =>
  api.atividade(Number(chave), EVENTOS_NA_HOME, sinal)

const buscarSemana = (chave: string, sinal: AbortSignal): Promise<EstatisticasGerais> =>
  api.estatisticasGerais(new URLSearchParams({ workspace_id: chave, dias: '7' }).toString(), sinal)

const buscarVersoes = (chave: string, sinal: AbortSignal): Promise<VersaoRecente[]> =>
  api.versoesRecentes(Number(chave), 7, sinal)

const INSIGHTS_NA_HOME = 3

const buscarInsights = (chave: string, sinal: AbortSignal): Promise<Insight[]> =>
  api.insights({ workspace_id: Number(chave), limite: INSIGHTS_NA_HOME }, sinal)

/** Os 3 insights mais importantes do workspace (fase 14). */
function PainelInsightsDaSemana({ chave, aoAbrirLink }: { chave: string | null; aoAbrirLink: (link: LinkInsight) => void }) {
  const [insights] = useRecurso(chave, buscarInsights)
  return (
    <section className="painel-lateral" aria-label={t("inicio.insightsDaSemana.texto")}>
      <div className="painel-lateral__topo">
        <h2 className="titulo-painel">{t("inicio.insightsDaSemana.texto")}</h2>
      </div>
      {insights.estado === 'carregando' && <p className="texto-apoio">{t("comum.carregando.texto")}</p>}
      {insights.estado === 'erro' && <p className="aviso-erro">{t("inicio.naoFoiPossivelCarregarOsInsights.texto")}</p>}
      {insights.estado === 'pronto' && (
        <ListaInsights insights={insights.dados} compacto mostrarProjeto aoAbrirLink={aoAbrirLink} vazio={t("inicio.nadaForaDoNormalNoUsoDestaSemana.texto")} />
      )}
    </section>
  )
}

/** Projeto com o "Onde parei" mais recente, para o atalho do topo. */
function ultimoOndeParei(projetos: ProjetoComIlha[]): ProjetoComIlha | null {
  const comProximo = projetos.filter((p) => p.onde_parei_proximo && p.onde_parei_em)
  comProximo.sort((a, b) => (b.onde_parei_em ?? '').localeCompare(a.onde_parei_em ?? ''))
  return comProximo[0] ?? null
}

function ProximoPasso({ projeto, aoAbrir }: { projeto: ProjetoComIlha; aoAbrir: (slug: string) => void }) {
  return (
    <button type="button" className="proximo-passo elevavel" onClick={() => aoAbrir(projeto.slug)}>
      <span className="proximo-passo__icone" aria-hidden="true">
        <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
          <path d="M9 18l-6-6 6-6M15 6l6 6-6 6" />
        </svg>
      </span>
      <span className="proximo-passo__textos">
        <span className="rotulo-secao">{t("frases.inicio.proximoPasso", { nome: projeto.nome })}</span>
        <span className="proximo-passo__titulo">{projeto.onde_parei_proximo}</span>
        {projeto.onde_parei_em && (
          <span className="proximo-passo__quando">{t("frases.inicio.deixadoPor", { nomeDoAutorondepareiautor: nomeDoAutor(projeto.onde_parei_autor), tempoRelativoondepareiem: tempoRelativo(projeto.onde_parei_em) })}</span>
        )}
      </span>
      <span className="proximo-passo__seta" aria-hidden="true">›</span>
    </button>
  )
}

export function TelaInicio({
  workspaces,
  workspaceAtivo,
  aoTrocarWorkspace,
  projetos,
  eventosNovos = [],
  presencas = [],
  abrindo,
  aoAbrir,
  aoVerAtividade,
  aoNovoProjeto,
  aoAbrirLinkInsight = () => undefined,
  aoAbrirBackup,
  aguardando = SEM_AGUARDANDO,
  aoRevisar = () => undefined,
}: TelaInicioProps) {
  const [exibicao, setExibicao] = useState<Exibicao>(lerExibicao)
  const trocarExibicao = (nova: Exibicao) => {
    setExibicao(nova)
    salvarExibicao(nova)
  }
  const lista = projetos.estado === 'pronto' ? projetos.dados : []
  const resumos = useResumosPorProjeto(lista, eventosNovos)
  const chaveWorkspace = workspaceAtivo ? String(workspaceAtivo.id) : null
  const [atividade, recarregarAtividade] = useRecurso(chaveWorkspace, buscarAtividade)
  const [semana, recarregarSemana] = useRecurso(chaveWorkspace, buscarSemana)
  const [versoes] = useRecurso(chaveWorkspace, buscarVersoes)

  useEffect(() => {
    if (eventosNovos.length === 0) return
    recarregarAtividade()
    if (eventosNovos.some((evento) => evento.tipo === 'card_movido')) recarregarSemana()
  }, [eventosNovos, recarregarAtividade, recarregarSemana])
  const porSlug = resumos
  const itens: ItemDoMapa[] = lista.map((projeto) => ({ projeto, resumo: porSlug.get(projeto.slug) }))
  const destaque = ultimoOndeParei(lista)

  if (workspaces.length === 0) {
    return (
      <div className="vazio">
        <h1 className="titulo-tela">{t("inicio.bemVindoAoSkyle.texto")}</h1>
        <p><Mensagem chave="frases.inicio.aindaNaoHaWorkspacesPorEnquantoCrieO" parametros={{ codigo: <code>{t("inicio.postApiWorkspaces.texto")}</code>, link: <a href="/docs">{t("inicio.docs.texto")}</a> }} /></p>
      </div>
    )
  }

  return (
    <div className="inicio">
      <div className="inicio__barra">
        <AbasWorkspace
          workspaces={workspaces}
          ativo={workspaceAtivo?.id ?? workspaces[0].id}
          aoEscolher={aoTrocarWorkspace}
        />
        <button type="button" className="botao-escuro inicio__novo" onClick={aoNovoProjeto}>
          {t("inicio.novoProjeto.texto")}</button>
      </div>

      <div className="inicio__cabecalho">
        <div className="inicio__titulo">
          <div className="cabecalho-linha">
            <div className="rotulo-secao rotulo-secao--largo">{t("frases.inicio.workspace", { nome: workspaceAtivo?.nome, count: lista.length })}</div>
            <ChipAtualizacao />
            {aoAbrirBackup && <ChipBackup aoAbrir={aoAbrirBackup} />}
          </div>
          <h1 className="titulo-tela">{t("comum.ondeParei.texto")}</h1>
        </div>
        {destaque && <ProximoPasso projeto={destaque} aoAbrir={aoAbrir} />}
      </div>

      <div className="inicio__mapa-e-paineis">
        <section className="inicio__mapa" aria-labelledby="inicio-projetos">
          <div className="inicio__projetos-topo">
            <h2 id="inicio-projetos" className="titulo-secao">{t('comum.projetos.texto')}</h2>
            <div className="alternancia" role="group" aria-label={t('inicio.exibicao')}>
              <button type="button" aria-pressed={exibicao === 'mapa'} onClick={() => trocarExibicao('mapa')}>{t('inicio.mapa')}</button>
              <button type="button" aria-pressed={exibicao === 'lista'} onClick={() => trocarExibicao('lista')}>{t('inicio.lista')}</button>
            </div>
          </div>
          {projetos.estado === 'erro' ? (
            <p className="aviso-erro">{t("inicio.naoFoiPossivelCarregarOsProjetos.texto")}</p>
          ) : exibicao === 'lista' && itens.length > 0 ? (
            <ListaProjetos itens={itens} aoAbrir={aoAbrir} />
          ) : (
            <Arquipelago itens={itens} abrindo={abrindo} aoAbrir={aoAbrir} presencas={presencas} />
          )}
        </section>
        <aside className="inicio__paineis">
          <PainelAguardando itens={aguardando} projetos={lista} aoRevisar={aoRevisar} />
          <PainelEstaSemana estatisticas={semana} versoes={versoes} />
          <PainelAtividade
            eventos={atividade}
            aoVerTudo={() => aoVerAtividade(lista.length === 1 ? lista[0].slug : undefined)}
            aoAbrirProjeto={aoAbrir}
          />
          <PainelInsightsDaSemana chave={chaveWorkspace} aoAbrirLink={aoAbrirLinkInsight} />
        </aside>
      </div>

    </div>
  )
}
