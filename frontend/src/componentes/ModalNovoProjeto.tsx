// SPDX-License-Identifier: AGPL-3.0-or-later
import { Mensagem } from '../i18n/Mensagem.tsx'
import { t, mensagensDinamicas } from '../i18n/idioma.ts'
// Modal "Adicionar projeto" (docs/mockup/NovoProjeto.dc.html), nos quatro
// modos do escopo. Também promove uma ideia para pasta ou repositório.
// Antes de gravar, mostra o que foi detectado e deixa marcar os arquivos;
// nenhum commit é feito: os comandos aparecem prontos para copiar.
// Multirepo (fase 15): numa pasta que não é repositório mas contém repositórios, sugere
// cadastrá-los como componentes, com lista marcável; os arquivos vão em cada componente.

import { useEffect, useId, useRef, useState, type FormEvent, type ReactNode } from 'react'
import { api, type CamposProjeto, type NovoProjeto, type PedidoGravacao } from '../api/cliente.ts'
import type {
  ArquivoPrevisto,
  Deteccao,
  ListagemPastas,
  NomeArquivo,
  PastaListada,
  Projeto,
  RepositorioDetectado,
  TipoProjeto,
  Workspace,
} from '../api/tipos.ts'
import { useRecurso, type Recurso } from '../api/useRecurso.ts'
import {
  comandosDeCommit,
  nomeDePasta,
  nomeDoRepositorio,
  PADRAO_SLUG,
  slugificar,
  urlDeRepositorioValida,
} from '../util/projetoNovo.ts'
import { Island } from './Island.tsx'
import { OPCOES_TIPO } from '../util/ilha.ts'

type Modo = 'pasta' | 'nova' | 'repo' | 'ideia'

const MODOS: { id: Modo; titulo: string; descricao: string }[] = mensagensDinamicas(() => ([
  { id: 'pasta', titulo: t("componentes.modalNovoProjeto.pastaExistente.texto"), descricao: t("componentes.modalNovoProjeto.umProjetoQueJaEstaNoSeuComputador.texto") },
  { id: 'nova', titulo: t("componentes.modalNovoProjeto.criarNovaPasta.texto"), descricao: t("componentes.modalNovoProjeto.comecaDoZeroComGitInitEChangelog.texto") },
  { id: 'repo', titulo: t("comum.soRepositorio.texto"), descricao: t("componentes.modalNovoProjeto.acompanhaUmRepoRemotoDoGithubGitlab.texto") },
  { id: 'ideia', titulo: t("componentes.modalNovoProjeto.ideia.texto"), descricao: t("componentes.modalNovoProjeto.semPastaNemKanbanAteVocePromover.texto") },
]))

const ARQUIVOS: NomeArquivo[] = ['.skyle.toml', 'AGENTS.md', 'CLAUDE.md', 'CHANGELOG.md']

const ARQUIVOS_DA_NOVA_PASTA: ArquivoPrevisto[] = mensagensDinamicas(() => ([
  { arquivo: '.skyle.toml', acao: 'criar', motivo: t("componentes.modalNovoProjeto.ligaAPastaAEsteProjetoNoSkyle.texto") },
  { arquivo: 'AGENTS.md', acao: 'criar', motivo: t("componentes.modalNovoProjeto.blocoComARotinaDeFimDeTarefaClaude.texto") },
  { arquivo: 'CLAUDE.md', acao: 'criar', motivo: t("componentes.modalNovoProjeto.umaLinhaImportandoOAgentsMd.texto") },
  { arquivo: 'CHANGELOG.md', acao: 'criar', motivo: t("componentes.modalNovoProjeto.vazioNoFormatoKeepAChangelog.texto") },
]))

const NOME_TIPO: Record<TipoProjeto, string> = mensagensDinamicas(() => ({
  web: 'web',
  mobile: 'mobile',
  desktop: 'desktop',
  reverse: t("componentes.modalNovoProjeto.engenhariaReversa.texto"),
  infra: t("componentes.modalNovoProjeto.infra.texto"),
  jogo: t("componentes.modalNovoProjeto.jogo.texto"),
}))

const PADRAO_NOME_DE_PASTA = /^[A-Za-z0-9](?:[A-Za-z0-9._ -]{0,78}[A-Za-z0-9_-])?$/

type EstadoDeteccao =
  | { estado: 'vazio' }
  | { estado: 'carregando'; caminho: string }
  | { estado: 'pronto'; dados: Deteccao }
  | { estado: 'erro'; mensagem: string }

interface Pronto {
  slug: string
  nome: string
  arquivos: ArquivoPrevisto[]
  manual: boolean
  gitIniciado: boolean
  memoria: string | null
  /** Multirepo: arquivos gravados em cada componente. */
  componentes?: { nome: string; caminho: string; arquivos: ArquivoPrevisto[] }[]
}

/** Repositório detectado com a escolha do usuário (incluir e o nome do componente). */
interface EscolhaComponente {
  repositorio: RepositorioDetectado
  incluir: boolean
  nome: string
}

const ARQUIVOS_DO_COMPONENTE: ArquivoPrevisto[] = mensagensDinamicas(() => ([
  { arquivo: '.skyle.toml', acao: 'criar', motivo: t("componentes.modalNovoProjeto.ligaORepositorioAoProjetoEAoComponente.texto") },
  { arquivo: 'AGENTS.md', acao: 'atualizar', motivo: t("componentes.modalNovoProjeto.blocoDoSkyleComONomeDoComponente.texto") },
  { arquivo: 'CLAUDE.md', acao: 'atualizar', motivo: t("componentes.modalNovoProjeto.umaLinhaImportandoOAgentsMd.texto") },
]))

const PADRAO_NOME_COMPONENTE = /^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$/

function escolhasDe(dados: Deteccao): EscolhaComponente[] {
  return (dados.repositorios ?? []).map((repositorio) => ({
    repositorio,
    incluir: true,
    nome: repositorio.componente_no_skyle ?? repositorio.nome_sugerido,
  }))
}

/** "Detectei N repositórios": lista marcável com o nome de cada componente. */
function SugestaoDeComponentes({
  escolhas,
  usar,
  aoUsar,
  aoMudar,
}: {
  escolhas: EscolhaComponente[]
  usar: boolean
  aoUsar: (usar: boolean) => void
  aoMudar: (indice: number, mudanca: Partial<EscolhaComponente>) => void
}) {
  const quantos = escolhas.length
  return (
    <div className="sugestao-componentes" role="group" aria-label={t("componentes.modalNovoProjeto.repositoriosDetectados.texto")}>
      <label className="sugestao-componentes__pergunta">
        <input type="checkbox" checked={usar} onChange={(evento) => aoUsar(evento.target.checked)} />
        {t('projeto.novo.repositoriosDetectados', { count: quantos })}</label>
      {usar && (
        <ul className="sugestao-componentes__lista">
          {escolhas.map((escolha, indice) => (
            <li key={escolha.repositorio.caminho}>
              <input
                type="checkbox"
                aria-label={t("componentes.modalNovoProjeto.incluir.texto", { p0: escolha.repositorio.caminho })}
                checked={escolha.incluir}
                onChange={(evento) => aoMudar(indice, { incluir: evento.target.checked })}
              />
              <input
                aria-label={t("componentes.modalNovoProjeto.nomeDoComponenteDe.texto", { p0: escolha.repositorio.caminho })}
                className="mono"
                value={escolha.nome}
                disabled={!escolha.incluir}
                onChange={(evento) => aoMudar(indice, { nome: evento.target.value })}
              />
              <span className="texto-apoio">
                {t('projeto.novo.resumoRepositorio', { caminho: escolha.repositorio.caminho, versao: escolha.repositorio.versao ?? t('comum.semVersao.texto'), manifesto: escolha.repositorio.manifesto ? ` (${escolha.repositorio.manifesto})` : '', changelog: escolha.repositorio.changelog ? 'sim' : 'nao' })}
              </span>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

interface ModalNovoProjetoProps {
  workspaces: Workspace[]
  workspaceInicial: number | null
  /** Ideia a promover: o projeto já existe e ganha pasta ou repositório. */
  promover?: Projeto
  aoFechar: () => void
  aoConcluir: (slug: string, abrir: boolean) => void
}

const buscarPastas = (caminho: string, sinal: AbortSignal): Promise<ListagemPastas> =>
  api.pastas(caminho, sinal)

function mensagemDe(erro: unknown): string {
  return erro instanceof Error ? erro.message : String(erro)
}

function versaoDetectada(deteccao: Deteccao): string | null {
  return deteccao.versao ?? deteccao.tag?.replace(/^v/, '') ?? null
}

function linhasDetectadas(d: Deteccao): { ok: boolean; rotulo: string; valor: string }[] {
  const versao = [d.versao && `${d.versao} (${d.manifesto})`, d.tag && t("componentes.modalNovoProjeto.tag.texto", { p0: d.tag })].filter(Boolean).join(' · ')
  let changelog = t("componentes.modalNovoProjeto.naoExiste.texto")
  if (d.changelog) changelog = d.changelog_keep ? t("componentes.modalNovoProjeto.encontradoKeepAChangelog.texto") : t("componentes.modalNovoProjeto.encontradoForaDoKeepAChangelog.texto")
  let agents = t("componentes.modalNovoProjeto.naoExisteSeraCriado.texto")
  if (d.agents) agents = d.agents_slug ? t("componentes.modalNovoProjeto.comOBlocoDoSkyle.texto", { p0: d.agents_slug }) : 'encontrado'
  return [
    { ok: d.remoto !== null, rotulo: t("comum.repositorio.texto"), valor: d.remoto ?? (d.git ? t('comum.gitSemRemoto') : t("componentes.modalNovoProjeto.semGit.texto")) },
    { ok: d.stack !== null, rotulo: t("componentes.modalNovoProjeto.stack.texto"), valor: t("componentes.modalNovoProjeto.ilha.texto", { p0: d.stack ?? t("componentes.modalNovoProjeto.naoIdentificada.texto"), p1: NOME_TIPO[d.tipo] }) },
    { ok: versao !== '', rotulo: t("comum.versao.texto"), valor: versao || t("componentes.modalNovoProjeto.naoEncontrada.texto") },
    { ok: d.changelog && d.changelog_keep, rotulo: 'CHANGELOG', valor: changelog },
    { ok: d.agents, rotulo: 'AGENTS.md', valor: agents },
  ]
}

/** Arquivos que ainda têm o que gravar (os "em dia" não entram). */
function marcaveis(dados: Deteccao): NomeArquivo[] {
  return dados.arquivos.filter((a) => a.acao !== 'nada').map((a) => a.arquivo)
}

function etiquetaDaPasta(pasta: PastaListada): { texto: string; tom: string } {
  if (pasta.projeto) return { texto: 'cadastrado', tom: 'cadastrado' }
  if (pasta.git) return { texto: t('comum.gitNovo'), tom: 'novo' }
  return { texto: t("componentes.modalNovoProjeto.semGit.texto"), tom: 'sem-git' }
}

function IconePasta() {
  return (
    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinejoin="round" aria-hidden="true">
      <path d="M3 6a1 1 0 0 1 1-1h5l2 2h9a1 1 0 0 1 1 1v10a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1z" />
    </svg>
  )
}


function Secao({ titulo, children, rotulo }: { titulo: string; rotulo: string; children: ReactNode }) {
  return (
    <section aria-label={rotulo} className="novo-projeto__coluna">
      <div className="rotulo-secao">{titulo}</div>
      {children}
    </section>
  )
}

interface NavegadorProps {
  listagem: Recurso<ListagemPastas>
  modo: Modo
  selecionada: string | null
  aoNavegar: (caminho: string) => void
  aoEscolher: (caminho: string) => void
}

function NavegadorPastas({ listagem, modo, selecionada, aoNavegar, aoEscolher }: NavegadorProps) {
  if (listagem.estado === 'carregando') return <p className="texto-apoio">{t("componentes.modalNovoProjeto.carregandoPastas.texto")}</p>
  if (listagem.estado === 'erro') return <p className="aviso-erro" role="alert">{listagem.erro.message}</p>
  const { trilha, pastas, caminho } = listagem.dados
  return (
    <>
      <nav aria-label={t("componentes.modalNovoProjeto.caminho.texto")} className="trilha mono">
        {trilha.map((trecho, indice) => (
          <span key={trecho.caminho} className="trilha__trecho">
            {indice > 0 && <span aria-hidden="true">›</span>}
            <button
              type="button"
              aria-current={trecho.caminho === caminho ? 'location' : undefined}
              onClick={() => aoNavegar(trecho.caminho)}
            >
              {trecho.nome}
            </button>
          </span>
        ))}
      </nav>
      {modo === 'pasta' && caminho !== '' && (
        <button type="button" className="botao-claro botao-pequeno" onClick={() => aoEscolher(caminho)}>
          {t("componentes.modalNovoProjeto.escolherEstaPasta.texto")}</button>
      )}
      <ul className="pastas" aria-label={t("componentes.modalNovoProjeto.pastas.texto")}>
        {pastas.map((pasta) => {
          const etiqueta = etiquetaDaPasta(pasta)
          const escolhida = modo === 'pasta' && selecionada === pasta.caminho
          return (
            <li key={pasta.caminho} className={`pastas__item${escolhida ? ' pastas__item--escolhida' : ''}`}>
              <button
                type="button"
                className="pastas__nome"
                aria-pressed={modo === 'pasta' ? escolhida : undefined}
                onClick={() => (modo === 'pasta' ? aoEscolher(pasta.caminho) : aoNavegar(pasta.caminho))}
                onDoubleClick={() => aoNavegar(pasta.caminho)}
              >
                <IconePasta />
                <span className="pastas__texto">{pasta.nome}</span>
                <span className={`pastas__etiqueta pastas__etiqueta--${etiqueta.tom}`}>{etiqueta.texto}</span>
              </button>
              {modo === 'pasta' && (
                <button
                  type="button"
                  className="pastas__entrar"
                  aria-label={t("componentes.modalNovoProjeto.abrirAPasta.texto", { p0: pasta.nome })}
                  onClick={() => aoNavegar(pasta.caminho)}
                >
                  ›
                </button>
              )}
            </li>
          )
        })}
      </ul>
      {pastas.length === 0 && <p className="texto-apoio">{t("componentes.modalNovoProjeto.nenhumaSubpastaAqui.texto")}</p>}
    </>
  )
}

function ArquivosMarcaveis({
  itens,
  marcados,
  aoMarcar,
}: {
  itens: ArquivoPrevisto[]
  marcados: Set<NomeArquivo>
  aoMarcar: (arquivo: NomeArquivo, marcado: boolean) => void
}) {
  return (
    <div className="arquivos-marcaveis">
      {itens.map((item) => {
        const emDia = item.acao === 'nada'
        return (
          <label key={item.arquivo} className={emDia ? 'arquivos-marcaveis--em-dia' : undefined}>
            <input
              type="checkbox"
              checked={!emDia && marcados.has(item.arquivo)}
              disabled={emDia}
              onChange={(evento) => aoMarcar(item.arquivo, evento.target.checked)}
            />
            <span>
              <code>{item.arquivo}</code> <span className="texto-apoio">{item.motivo}</span>
            </span>
          </label>
        )
      })}
    </div>
  )
}

function EtapaPronto({
  pronto,
  promovendo,
  aoConcluir,
}: {
  pronto: Pronto
  promovendo: boolean
  aoConcluir: (slug: string, abrir: boolean) => void
}) {
  const alterados = pronto.arquivos.filter((a) => a.acao !== 'nada')
  return (
    <>
      <div className="novo-projeto__pronto">
        <h3 className="titulo-secao">
          {pronto.nome} {promovendo ? 'promovido' : t("componentes.modalNovoProjeto.adicionadoAoArquipelago.texto")}
        </h3>
        {pronto.manual ? (
          <>
            <p>{t("componentes.modalNovoProjeto.aPastaRaizEstaMontadaSoParaLeituraCrie.texto")}</p>
            {alterados.map((item) => (
              <div key={item.arquivo} className="novo-projeto__manual">
                <code>{item.arquivo}</code>
                <pre className="bloco-codigo">{item.conteudo}</pre>
              </div>
            ))}
          </>
        ) : (
          <ul className="novo-projeto__gravados">
            {pronto.gitIniciado && <li>{t("componentes.modalNovoProjeto.gitInitFeitoSemCommit.texto")}</li>}
            {alterados.map((item) => (
              <li key={item.arquivo}>
                <code>{item.arquivo}</code> {item.acao === 'criar' ? 'criado' : 'atualizado'}
              </li>
            ))}
            {!pronto.gitIniciado && alterados.length === 0 && <li>{t("componentes.modalNovoProjeto.nenhumArquivoAlteradoNaPasta.texto")}</li>}
          </ul>
        )}
        {!pronto.manual && alterados.length > 0 && (
          <>
            <p className="texto-apoio">{t("componentes.modalNovoProjeto.nenhumCommitFoiFeitoParaCommitar.texto")}</p>
            <pre className="bloco-codigo">{comandosDeCommit(alterados.map((a) => a.arquivo))}</pre>
          </>
        )}
        {pronto.componentes?.map((item) => {
          const doComponente = item.arquivos.filter((a) => a.acao !== 'nada')
          return (
            <div key={item.caminho} className="novo-projeto__componente">
              <p>
                <span className="etiqueta-componente">{item.nome}</span> <code>{item.caminho}</code>
              </p>
              {pronto.manual ? (
                doComponente.map((arquivo) => (
                  <div key={arquivo.arquivo} className="novo-projeto__manual">
                    <code>{arquivo.arquivo}</code>
                    <pre className="bloco-codigo">{arquivo.conteudo}</pre>
                  </div>
                ))
              ) : doComponente.length > 0 ? (
                <pre className="bloco-codigo">{comandosDeCommit(doComponente.map((a) => a.arquivo))}</pre>
              ) : (
                <p className="texto-apoio">{t("componentes.modalNovoProjeto.nenhumArquivoAlterado.texto")}</p>
              )}
            </div>
          )
        })}

      </div>
      <div className="novo-projeto__rodape">
        <button type="button" className="botao-claro" onClick={() => aoConcluir(pronto.slug, false)}>
          {t("comum.fechar.texto")}</button>
        <button type="button" className="botao-escuro" onClick={() => aoConcluir(pronto.slug, true)}>
          {t("componentes.modalNovoProjeto.abrirProjeto.texto")}</button>
      </div>
    </>
  )
}

export function ModalNovoProjeto({
  workspaces,
  workspaceInicial,
  promover,
  aoFechar,
  aoConcluir,
}: ModalNovoProjetoProps) {
  const idTitulo = useId()
  const titulo = useRef<HTMLHeadingElement>(null)
  const pedidoDeteccao = useRef<AbortController | null>(null)
  const [modo, setModo] = useState<Modo>('pasta')
  const [caminho, setCaminho] = useState('')
  const [selecionada, setSelecionada] = useState<string | null>(null)
  const [deteccao, setDeteccao] = useState<EstadoDeteccao>({ estado: 'vazio' })
  const [nome, setNome] = useState(promover?.nome ?? '')
  const [nomeTocado, setNomeTocado] = useState(false)
  const [slug, setSlug] = useState(promover?.slug ?? '')
  const [slugTocado, setSlugTocado] = useState(Boolean(promover))
  const [workspaceId, setWorkspaceId] = useState(
    String(promover?.workspace_id ?? workspaceInicial ?? workspaces[0]?.id ?? ''),
  )
  const [tipo, setTipo] = useState<TipoProjeto>(promover?.tipo ?? 'web')
  const [descricao, setDescricao] = useState(promover?.descricao ?? '')
  const [repo, setRepo] = useState(promover?.repo_url ?? '')
  const [novaPasta, setNovaPasta] = useState('')
  const [pastaTocada, setPastaTocada] = useState(false)
  const [gitInit, setGitInit] = useState(true)
  const [marcados, setMarcados] = useState<Set<NomeArquivo>>(() => new Set(ARQUIVOS))
  const [enviando, setEnviando] = useState(false)
  const [erro, setErro] = useState<string | null>(null)
  const [pronto, setPronto] = useState<Pronto | null>(null)
  const [escolhas, setEscolhas] = useState<EscolhaComponente[]>([])
  const [usarComponentes, setUsarComponentes] = useState(true)

  const comPasta = modo === 'pasta' || modo === 'nova'
  const [listagem] = useRecurso(comPasta ? caminho : null, buscarPastas)
  const slugFinal = promover ? promover.slug : slugTocado ? slug : slugificar(nome)
  const pastaFinal = pastaTocada ? novaPasta : slugFinal
  const workspace = workspaces.find((w) => String(w.id) === workspaceId)
  const modos = promover ? MODOS.filter((m) => m.id !== 'ideia') : MODOS

  useEffect(() => {
    titulo.current?.focus()
    return () => pedidoDeteccao.current?.abort()
  }, [])

  useEffect(() => {
    const aoTeclar = (evento: KeyboardEvent) => {
      if (evento.key === 'Escape' && !enviando) aoFechar()
    }
    document.addEventListener('keydown', aoTeclar)
    return () => document.removeEventListener('keydown', aoTeclar)
  }, [aoFechar, enviando])

  const trocarModo = (novo: Modo) => {
    setModo(novo)
    setErro(null)
    setMarcados(new Set(novo === 'pasta' && deteccao.estado === 'pronto' ? marcaveis(deteccao.dados) : ARQUIVOS))
  }

  const escolherPasta = (alvo: string) => {
    pedidoDeteccao.current?.abort()
    const controle = new AbortController()
    pedidoDeteccao.current = controle
    setSelecionada(alvo)
    setErro(null)
    setDeteccao({ estado: 'carregando', caminho: alvo })
    api.detectar(alvo, controle.signal).then(
      (dados) => {
        setDeteccao({ estado: 'pronto', dados })
        setEscolhas(escolhasDe(dados))
        setUsarComponentes(true)
        setSelecionada(dados.caminho)
        setTipo(dados.tipo)
        setMarcados(new Set(marcaveis(dados)))
        if (!promover) {
          setNome(dados.nome_sugerido)
          setSlug(dados.slug_sugerido)
          setSlugTocado(true)
        }
      },
      (motivo: unknown) => {
        if (!controle.signal.aborted) setDeteccao({ estado: 'erro', mensagem: mensagemDe(motivo) })
      },
    )
  }

  const marcar = (arquivo: NomeArquivo, marcado: boolean) => {
    setMarcados((atuais) => {
      const novos = new Set(atuais)
      if (marcado) novos.add(arquivo)
      else novos.delete(arquivo)
      return novos
    })
  }

  const mudarRepo = (url: string) => {
    setRepo(url)
    if (!promover && !nomeTocado) setNome(nomeDePasta(nomeDoRepositorio(url)))
  }

  const detectada = deteccao.estado === 'pronto' ? deteccao.dados : null
  // Promover uma ideia mantém o componente único: a sugestão multirepo é só no cadastro.
  const multirepo = !promover && usarComponentes && escolhas.some((escolha) => escolha.incluir)
  const componentesEscolhidos = escolhas.filter((escolha) => escolha.incluir)

  function validar(): string | null {
    if (!nome.trim()) return t("componentes.modalNovoProjeto.deUmNomeAoProjeto.texto")
    if (!PADRAO_SLUG.test(slugFinal)) return t("componentes.modalNovoProjeto.slugInvalidoUseLetrasMinusculasNumerosEHifens.texto")
    if (!promover && !workspace) return t("componentes.modalNovoProjeto.escolhaUmWorkspace.texto")
    if (modo === 'pasta') {
      if (!detectada) return t("componentes.modalNovoProjeto.escolhaUmaPasta.texto")
      if (detectada.projeto && detectada.projeto !== promover?.slug) {
        return t("componentes.modalNovoProjeto.estaPastaJaEstaCadastradaNoProjeto.texto", { p0: detectada.projeto })
      }
      if (multirepo) {
        const nomes = componentesEscolhidos.map((escolha) => escolha.nome.trim().toLowerCase())
        if (nomes.some((nomeComponente) => !PADRAO_NOME_COMPONENTE.test(nomeComponente))) {
          return t("componentes.modalNovoProjeto.nomeDeComponenteInvalidoUseLetrasNumerosPontoHifen.texto")
        }
        if (new Set(nomes).size !== nomes.length) return t("componentes.modalNovoProjeto.osComponentesPrecisamTerNomesDiferentes.texto")
      }
    }
    if (modo === 'nova') {
      if (!PADRAO_NOME_DE_PASTA.test(pastaFinal)) return t("componentes.modalNovoProjeto.nomeDePastaInvalido.texto")
      if (listagem.estado === 'pronto' && listagem.dados.somente_leitura) {
        return t("componentes.modalNovoProjeto.aPastaRaizEstaMontadaSoParaLeituraNao.texto")
      }
    }
    if (modo === 'repo' && !urlDeRepositorioValida(repo)) return t("componentes.modalNovoProjeto.informeOEnderecoHttpsDoRepositorio.texto")
    return null
  }

  /** Cria (ou, ao promover, edita) o projeto; devolve como desfazer se a gravação falhar. */
  async function salvarProjeto(
    campos: CamposProjeto & Pick<NovoProjeto, 'componentes'>,
  ): Promise<() => Promise<void>> {
    if (promover) {
      await api.editarProjeto(promover.slug, campos)
      return async () => {
        await api.editarProjeto(promover.slug, {
          modo: 'ideia',
          pasta_container: null,
          pasta_host: null,
          repo_url: promover.repo_url,
        })
      }
    }
    await api.criarProjeto({ workspace_id: Number(workspaceId), slug: slugFinal, nome: nome.trim(), ...campos })
    return () => api.excluirProjeto(slugFinal)
  }

  /** Multirepo: um componente por repositório marcado, com os arquivos em cada um. */
  async function adicionarMultirepo(existente: Deteccao) {
    const arquivos = ARQUIVOS.filter((a) => marcados.has(a) && a !== 'CHANGELOG.md')
    const pedidos: PedidoGravacao[] = componentesEscolhidos.map((escolha) => ({
      caminho: `${existente.caminho}/${escolha.repositorio.caminho}`,
      slug: slugFinal,
      nome: nome.trim(),
      arquivos,
      componente: escolha.nome.trim(),
    }))
    // A simulação valida cada caminho antes de cadastrar e mostra o conteúdo, se manual.
    const previas = await Promise.all(pedidos.map((pedido) => api.gravar({ ...pedido, simular: true })))
    const manual = existente.somente_leitura
    const desfazer = await salvarProjeto({
      modo: 'pasta',
      tipo: componentesEscolhidos[0].repositorio.tipo,
      pasta_container: existente.pasta_container,
      pasta_host: existente.pasta_host,
      componentes: componentesEscolhidos.map((escolha, indice) => ({
        nome: escolha.nome.trim(),
        tipo: escolha.repositorio.tipo,
        pasta_container: previas[indice].pasta_container,
        pasta_host: previas[indice].pasta_host,
        repo_url: escolha.repositorio.remoto,
        manifesto_versao: escolha.repositorio.manifesto,
        versao: escolha.repositorio.versao,
      })),
    })
    let resultados = previas
    if (!manual && arquivos.length > 0) {
      try {
        resultados = await Promise.all(pedidos.map((pedido) => api.gravar(pedido)))
      } catch (motivo) {
        await desfazer().catch(() => undefined)
        throw motivo
      }
    }
    setPronto({
      slug: slugFinal,
      nome: nome.trim(),
      arquivos: [],
      manual,
      gitIniciado: false,
      memoria: null,
      componentes: componentesEscolhidos.map((escolha, indice) => ({
        nome: escolha.nome.trim(),
        caminho: escolha.repositorio.caminho,
        arquivos: resultados[indice].arquivos,
      })),
    })
  }

  /** Pasta existente (`existente` = detecção) ou nova pasta (`existente` = null). */
  async function adicionarComPasta(existente: Deteccao | null) {
    if (existente && multirepo) {
      await adicionarMultirepo(existente)
      return
    }
    const permitidos = existente ? marcaveis(existente) : ARQUIVOS
    const arquivos = ARQUIVOS.filter((a) => marcados.has(a) && permitidos.includes(a))
    const pedido: PedidoGravacao = existente
      ? { caminho: existente.caminho, slug: slugFinal, nome: nome.trim(), arquivos }
      : { caminho, nova_pasta: pastaFinal, git_init: gitInit, slug: slugFinal, nome: nome.trim(), arquivos }
    // A simulação valida o caminho (e se a nova pasta já existe) antes de cadastrar.
    const previa = await api.gravar({ ...pedido, simular: true })
    const manual = Boolean(existente?.somente_leitura)
    const desfazer = await salvarProjeto({
      modo: 'pasta',
      tipo,
      pasta_container: previa.pasta_container,
      pasta_host: previa.pasta_host,
      ...(existente && { repo_url: existente.remoto, versao: versaoDetectada(existente) }),
    })
    let resultado = previa
    if (!manual && (!existente || arquivos.length > 0)) {
      try {
        resultado = await api.gravar(pedido)
      } catch (motivo) {
        await desfazer().catch(() => undefined)
        throw motivo
      }
    }
    setPronto({
      slug: slugFinal,
      nome: nome.trim(),
      arquivos: resultado.arquivos,
      manual,
      gitIniciado: resultado.git_iniciado,
      memoria: null,
    })
  }

  const adicionar = async (evento: FormEvent) => {
    evento.preventDefault()
    const problema = validar()
    if (problema) {
      setErro(problema)
      return
    }
    setEnviando(true)
    setErro(null)
    try {
      if (comPasta) {
        await adicionarComPasta(modo === 'pasta' ? detectada : null)
      } else {
        await salvarProjeto(
          modo === 'repo'
            ? { modo: 'repo', tipo, repo_url: repo.trim() }
            : { modo: 'ideia', tipo, descricao: descricao.trim() },
        )
        aoConcluir(slugFinal, true)
      }
    } catch (motivo) {
      setErro(mensagemDe(motivo))
    } finally {
      setEnviando(false)
    }
  }

  const camposIdentidade = (
    <div className="novo-projeto__identidade">
      <div className="novo-projeto__ilha" aria-hidden="true">
        <Island stage={1} heat="hot" kind={tipo} />
      </div>
      <div className="formulario novo-projeto__campos">
        <label>
          {t("comum.nome.texto")}<input
            value={nome}
            readOnly={Boolean(promover)}
            onChange={(e) => {
              setNome(e.target.value)
              setNomeTocado(true)
            }}
          />
        </label>
        <label>
          {t("comum.slug.texto")}<input
            className="mono"
            value={slugFinal}
            readOnly={Boolean(promover)}
            onChange={(e) => {
              setSlug(e.target.value)
              setSlugTocado(true)
            }}
          />
        </label>
        {!promover && (
          <label>
            {t("comum.workspace.texto")}<select value={workspaceId} onChange={(e) => setWorkspaceId(e.target.value)}>
              {workspaces.map((w) => (
                <option key={w.id} value={w.id}>
                  {w.nome}
                </option>
              ))}
            </select>
          </label>
        )}
        <label>
          {t("componentes.modalNovoProjeto.tipoDaIlha.texto")}<select value={tipo} onChange={(e) => setTipo(e.target.value as TipoProjeto)}>
            {OPCOES_TIPO.map((opcao) => (
              <option key={opcao.valor} value={opcao.valor}>{opcao.nome}</option>
            ))}
          </select>
        </label>
      </div>
    </div>
  )

  let colunaDireita: ReactNode
  if (modo === 'pasta') {
    colunaDireita = (
      <Secao titulo={t("componentes.modalNovoProjeto.confiraOQueDetectei.texto")} rotulo={t("componentes.modalNovoProjeto.oQueFoiDetectado.texto")}>
        {deteccao.estado === 'vazio' && <p className="texto-apoio">{t("componentes.modalNovoProjeto.escolhaUmaPastaAEsquerda.texto")}</p>}
        {deteccao.estado === 'carregando' && <p className="texto-apoio">{t("componentes.modalNovoProjeto.detectando.texto")}</p>}
        {deteccao.estado === 'erro' && <p className="aviso-erro">{deteccao.mensagem}</p>}
        {detectada && (
          <>
            {camposIdentidade}
            <ul className="detectado" aria-label={t("componentes.modalNovoProjeto.detectado.texto")}>
              {detectada.projeto && (
                <li>
                  <span className="marca marca--aviso">!</span>
                  <span className="detectado__rotulo">{t("comum.skyle.texto")}</span>
                  <span className="detectado__valor">{t("frases.modalNovoProjeto.jaCadastradaComo", { projeto: detectada.projeto })}</span>
                </li>
              )}
              {linhasDetectadas(detectada).map((linha) => (
                <li key={linha.rotulo}>
                  <span className={`marca marca--${linha.ok ? 'ok' : 'aviso'}`} aria-hidden="true">
                    {linha.ok ? '✓' : '!'}
                  </span>
                  <span className="detectado__rotulo">{linha.rotulo}</span>
                  <span className="detectado__valor">{linha.valor}</span>
                </li>
              ))}
            </ul>
            {!promover && escolhas.length > 0 && (
              <SugestaoDeComponentes
                escolhas={escolhas}
                usar={usarComponentes}
                aoUsar={setUsarComponentes}
                aoMudar={(indice, mudanca) =>
                  setEscolhas((atuais) => atuais.map((escolha, i) => (i === indice ? { ...escolha, ...mudanca } : escolha)))
                }
              />
            )}
            {multirepo ? (
              <>
                <div className="rotulo-secao">{t("componentes.modalNovoProjeto.arquivosQueSeraoCriadosEmCadaComponente.texto")}</div>
                <ArquivosMarcaveis itens={ARQUIVOS_DO_COMPONENTE} marcados={marcados} aoMarcar={marcar} />
              </>
            ) : (
              <>
                <div className="rotulo-secao">{t("componentes.modalNovoProjeto.arquivosQueSeraoCriadosNaPasta.texto")}</div>
                <ArquivosMarcaveis itens={detectada.arquivos} marcados={marcados} aoMarcar={marcar} />
              </>
            )}
            <p className="texto-apoio">
              {detectada.somente_leitura
                ? t("componentes.modalNovoProjeto.aPastaRaizEstaMontadaSoParaLeituraO.texto")
                : t("componentes.modalNovoProjeto.nenhumCommitEFeitoOsComandosAparecemProntosPara.texto")}
            </p>
          </>
        )}
      </Secao>
    )
  } else if (modo === 'nova') {
    // Caminho da nova pasta no host (C:\...\pasta), ou relativo à raiz se não houver mapeamento.
    const pai = listagem.estado === 'pronto' ? listagem.dados.caminho_host : null
    const destino = pai ? `${pai}${pai.includes('\\') ? '\\' : '/'}${pastaFinal}` : `${caminho}/${pastaFinal}`
    colunaDireita = (
      <Secao titulo={t("componentes.modalNovoProjeto.dadosDoProjeto.texto")} rotulo={t("componentes.modalNovoProjeto.dadosDoProjeto.rotulo")}>
        {camposIdentidade}
        <div className="formulario">
          <label>
            {t("componentes.modalNovoProjeto.nomeDaPasta.texto")}<input
              className="mono"
              value={pastaFinal}
              onChange={(e) => {
                setNovaPasta(e.target.value)
                setPastaTocada(true)
              }}
            />
          </label>
          {pai && <span className="texto-apoio mono">{destino}</span>}
        </div>
        <div className="rotulo-secao">{t("componentes.modalNovoProjeto.oQueSeraCriado.texto")}</div>
        <div className="arquivos-marcaveis">
          <label>
            <input type="checkbox" checked={gitInit} onChange={(e) => setGitInit(e.target.checked)} />
            <span>
              <code>{t("componentes.modalNovoProjeto.gitInit.texto")}</code> <span className="texto-apoio">{t("componentes.modalNovoProjeto.repositorioVazioSemCommit.texto")}</span>
            </span>
          </label>
        </div>
        <ArquivosMarcaveis itens={ARQUIVOS_DA_NOVA_PASTA} marcados={marcados} aoMarcar={marcar} />
      </Secao>
    )
  } else {
    colunaDireita = (
      <Secao titulo={modo === 'repo' ? t("comum.repositorio.texto") : t("componentes.modalNovoProjeto.ideia.texto")} rotulo={t("componentes.modalNovoProjeto.dadosDoProjeto.rotulo")}>
        {camposIdentidade}
        <div className="formulario">
          {modo === 'repo' ? (
            <>
              <label>
                {t("componentes.modalNovoProjeto.enderecoDoRepositorio.texto")}<input
                  className="mono"
                  type="url"
                  placeholder={t("componentes.modalNovoProjeto.httpsGithubComUsuarioProjeto.texto")}
                  value={repo}
                  onChange={(e) => mudarRepo(e.target.value)}
                />
              </label>
              <p className="texto-apoio">
                {t("componentes.modalNovoProjeto.osCommitsEAsTagsVemDaApiDo.texto")}</p>
            </>
          ) : (
            <>
              <label>
                {t("comum.descricao.texto")}<textarea rows={3} value={descricao} onChange={(e) => setDescricao(e.target.value)} />
              </label>
              <p className="texto-apoio">{t("componentes.modalNovoProjeto.semPastaNemKanbanQuandoAIdeiaVirarProjeto.texto")}</p>
            </>
          )}
        </div>
      </Secao>
    )
  }

  return (
    <div className="modal-fundo">
      <div className="modal novo-projeto" role="dialog" aria-modal="true" aria-labelledby={idTitulo}>
        <div className="novo-projeto__topo">
          <div className="novo-projeto__titulo-linha">
            <h2 id={idTitulo} ref={titulo} tabIndex={-1} className="novo-projeto__titulo">
              {promover ? t("componentes.modalNovoProjeto.promover.texto", { p0: promover.nome }) : t("comum.adicionarProjeto.texto")}
            </h2>
            <button type="button" className="modal__fechar" aria-label={t("comum.fechar.texto")} onClick={aoFechar} disabled={enviando}>
              ×
            </button>
          </div>
          {!pronto && (
            <div className="novo-projeto__modos" role="radiogroup" aria-label={t("componentes.modalNovoProjeto.comoAdicionar.texto")}>
              {modos.map((item) => (
                <button
                  key={item.id}
                  type="button"
                  role="radio"
                  aria-checked={item.id === modo}
                  className={`modo${item.id === modo ? ' modo--ativo' : ''}`}
                  onClick={() => trocarModo(item.id)}
                >
                  <span className="modo__titulo">{item.titulo}</span>
                  <span className="modo__descricao">{item.descricao}</span>
                </button>
              ))}
            </div>
          )}
        </div>

        {pronto ? (
          <EtapaPronto pronto={pronto} promovendo={Boolean(promover)} aoConcluir={aoConcluir} />
        ) : (
          <form onSubmit={adicionar}>
            <div className="novo-projeto__corpo">
              {comPasta && (
                <Secao titulo={modo === 'pasta' ? t("componentes.modalNovoProjeto.escolhaAPasta.texto") : t("componentes.modalNovoProjeto.ondeCriar.texto")} rotulo={t("componentes.modalNovoProjeto.escolherPasta.texto")}>
                  <NavegadorPastas
                    listagem={listagem}
                    modo={modo}
                    selecionada={selecionada}
                    aoNavegar={setCaminho}
                    aoEscolher={escolherPasta}
                  />
                  <p className="texto-apoio">
                    {t("componentes.modalNovoProjeto.mostraOConteudoDaPastaRaizMontadaNoContainer.texto")}</p>
                </Secao>
              )}
              {colunaDireita}
            </div>
            <div className="novo-projeto__rodape">
              {comPasta && (
                <span className="texto-apoio"><Mensagem chave="frases.modalNovoProjeto.tambemDaParaFazerPeloTerminalDentroDa" parametros={{ codigo: <code>{t("componentes.modalNovoProjeto.skyleInit.texto")}</code> }} /></span>
              )}
              {erro && (
                <p className="aviso-erro" role="alert">
                  {erro}
                </p>
              )}
              <button type="button" className="botao-claro" onClick={aoFechar} disabled={enviando}>
                {t("comum.cancelar.texto")}</button>
              <button type="submit" className="botao-escuro" disabled={enviando}>
                {promover ? t("comum.promover.texto") : t("componentes.modalNovoProjeto.adicionarAoArquipelago.texto")}
              </button>
            </div>
          </form>
        )}
      </div>
    </div>
  )
}
