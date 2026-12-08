// SPDX-License-Identifier: AGPL-3.0-or-later
import { t } from '../../i18n/idioma.ts'
// Edição dos campos do projeto (PATCH /api/projetos/{slug}). O slug fica só
// para leitura: os agentes o usam no AGENTS.md de cada repositório.

import { useId, useState, type FormEvent } from 'react'
import { api, type CamposProjeto } from '../../api/cliente.ts'
import type { ModoProjeto, Projeto, ResultadoVerificacao, TipoProjeto, Workspace } from '../../api/tipos.ts'
import { useRecurso } from '../../api/useRecurso.ts'
import { ComponentesDoProjeto } from './ComponentesDoProjeto.tsx'
import { Island } from '../../componentes/Island.tsx'
import { OPCOES_TIPO, OPCOES_VARIANTE, varianteDoProjeto, type VarianteIlha } from '../../util/ilha.ts'

interface AbaConfiguracoesProps {
  projeto: Projeto
  workspaces: Workspace[]
  aoSalvar: () => void
}

type Valores = {
  ai_memory: string
  modelo_pipeline: string
  nome: string
  descricao: string
  workspace_id: string
  tipo: TipoProjeto
  modo: ModoProjeto
  versao: string
  repo_url: string
  wiki_url: string
  pasta_container: string
  pasta_host: string
  limite_em_andamento: string
  visiveis_concluido: string
  manifesto_versao: string
  /** '' cita os cards como `#24`; com prefixo, `SK-24`. */
  prefixo_cards: string
  /** '' usa a variante automática, que sai do id do projeto. */
  variante_ilha: string
  /** Um caminho por linha. */
  manifestos_ignorados: string
}

/** Caminhos de "Manifestos ignorados", um por linha, sem repetir e em ordem. */
function listaDeIgnorados(texto: string): string[] {
  const caminhos = texto
    .split(/[\n,]/)
    .map((linha) => linha.trim().replace(/\\/g, '/').replace(/^\/+|\/+$/g, ''))
  return [...new Set(caminhos.filter(Boolean))].sort()
}

const buscarVerificacao = (slug: string, sinal: AbortSignal): Promise<ResultadoVerificacao> =>
  api.verificacao(slug, sinal)

function valoresDe(projeto: Projeto): Valores {
  return {
    ai_memory: String(projeto.ai_memory ?? false),
    modelo_pipeline: projeto.modelo_pipeline ?? "generico",
    nome: projeto.nome,
    descricao: projeto.descricao,
    workspace_id: String(projeto.workspace_id),
    tipo: projeto.tipo,
    modo: projeto.modo,
    versao: projeto.versao ?? '',
    repo_url: projeto.repo_url ?? '',
    wiki_url: projeto.wiki_url ?? '',
    pasta_container: projeto.pasta_container ?? '',
    pasta_host: projeto.pasta_host ?? '',
    limite_em_andamento: String(projeto.limite_em_andamento),
    visiveis_concluido: String(projeto.visiveis_concluido),
    manifesto_versao: projeto.manifesto_versao ?? '',
    prefixo_cards: projeto.prefixo_cards ?? '',
    variante_ilha: projeto.variante_ilha == null ? '' : String(projeto.variante_ilha),
    manifestos_ignorados: (projeto.manifestos_ignorados ?? []).join('\n'),
  }
}

/** Só os campos que mudaram, no formato da API (texto vazio vira null). */
function alteracoes(projeto: Projeto, valores: Valores): CamposProjeto {
  const opcional = (texto: string) => texto.trim() || null
  const novos: CamposProjeto = {
    ai_memory: valores.ai_memory === "true",
    modelo_pipeline: valores.modelo_pipeline,
    nome: valores.nome.trim(),
    descricao: valores.descricao.trim(),
    workspace_id: Number(valores.workspace_id),
    tipo: valores.tipo,
    modo: valores.modo,
    versao: opcional(valores.versao),
    repo_url: opcional(valores.repo_url),
    wiki_url: opcional(valores.wiki_url),
    pasta_container: opcional(valores.pasta_container),
    pasta_host: opcional(valores.pasta_host),
    limite_em_andamento: Number(valores.limite_em_andamento),
    visiveis_concluido: Number(valores.visiveis_concluido),
    manifesto_versao: opcional(valores.manifesto_versao),
    prefixo_cards: opcional(valores.prefixo_cards.toUpperCase().replace(/-+$/, '')),
    variante_ilha: valores.variante_ilha === '' ? null : Number(valores.variante_ilha),
  }
  const mudou = Object.fromEntries(
    Object.entries(novos).filter(([campo, valor]) => {
      const padrao = campo === 'ai_memory' ? false : campo === 'modelo_pipeline' ? 'generico' : null
      return (projeto[campo as keyof Projeto] ?? padrao) !== valor
    }),
  ) as CamposProjeto
  const ignorados = listaDeIgnorados(valores.manifestos_ignorados)
  if (ignorados.join('\n') !== [...(projeto.manifestos_ignorados ?? [])].sort().join('\n')) {
    mudou.manifestos_ignorados = ignorados
  }
  return mudou
}

export function AbaConfiguracoes({ projeto, workspaces, aoSalvar }: AbaConfiguracoesProps) {
  const [valores, setValores] = useState<Valores>(() => valoresDe(projeto))
  const listaManifestos = useId()
  const [verificacao] = useRecurso(projeto.modo === 'ideia' ? null : projeto.slug, buscarVerificacao)
  const versoes = verificacao.estado === 'pronto' ? verificacao.dados.versoes : null
  const sugerido = versoes?.manifesto_sugerido ?? null
  const [estado, setEstado] = useState<
    { tipo: 'livre' } | { tipo: 'salvando' } | { tipo: 'salvo' } | { tipo: 'erro'; mensagem: string }
  >({ tipo: 'livre' })
  const automatica = varianteDoProjeto({ id: projeto.id })
  const varianteEscolhida: VarianteIlha = valores.variante_ilha === ''
    ? automatica
    : varianteDoProjeto({ id: projeto.id, variante_ilha: Number(valores.variante_ilha) })
  const mudar = (campo: keyof Valores) => (evento: { target: { value: string } }) => {
    setValores((atuais) => ({ ...atuais, [campo]: evento.target.value }))
    setEstado({ tipo: 'livre' })
  }

  const salvar = async (evento: FormEvent) => {
    evento.preventDefault()
    const campos = alteracoes(projeto, valores)
    if (Object.keys(campos).length === 0) {
      setEstado({ tipo: 'salvo' })
      return
    }
    setEstado({ tipo: 'salvando' })
    try {
      await api.editarProjeto(projeto.slug, campos)
      setEstado({ tipo: 'salvo' })
      aoSalvar()
    } catch (motivo) {
      setEstado({ tipo: 'erro', mensagem: motivo instanceof Error ? motivo.message : t("comum.naoFoiPossivelSalvar.texto") })
    }
  }

  return (
    <>
    <form className="configuracoes painel-branco formulario" onSubmit={salvar} aria-label={t("projeto.configuracoes.configuracoesDoProjeto.texto")}>
      <div className="configuracoes__grade">
        <label>{t("projeto.configuracoes.aiMemoryNesteProjeto.texto")}<select value={valores.ai_memory} onChange={mudar('ai_memory')}>
            <option value="false">{t("projeto.configuracoes.desligado.texto")}</option><option value="true">{t("projeto.configuracoes.ligado.texto")}</option>
          </select>
          <span className="texto-apoio">{t("projeto.configuracoes.opcionalESujeitoAOpcaoGlobalDesligadoNaoExige.texto")}</span>
        </label>
        <label>{t("projeto.configuracoes.modeloDeInstrucoesDosAgentes.texto")}<select value={valores.modelo_pipeline} onChange={mudar('modelo_pipeline')}>
            <option value="generico">{t("projeto.configuracoes.generico.texto")}</option><option value="stawix-pipeline">{t("projeto.configuracoes.stawixPipelineOpcional.texto")}</option>
          </select>
          <span className="texto-apoio">{t("projeto.configuracoes.usadoAoGerarOBlocoDoAgentsMdAlterar.texto")}</span>
        </label>
        <label>
          {t("comum.nome.texto")}<input value={valores.nome} onChange={mudar('nome')} required maxLength={120} />
        </label>
        <label>
          {t("comum.slug.texto")}<input value={projeto.slug} readOnly aria-describedby="ajuda-slug" className="mono" />
          <span id="ajuda-slug" className="texto-apoio">
            {t("projeto.configuracoes.fixoOsAgentesUsamOSlugNoAgentsMd.texto")}</span>
        </label>
        <label className="configuracoes__largo">
          {t("comum.descricao.texto")}<textarea rows={2} value={valores.descricao} onChange={mudar('descricao')} />
        </label>
        <label>
          {t("comum.workspace.texto")}<select value={valores.workspace_id} onChange={mudar('workspace_id')}>
            {workspaces.map((workspace) => (
              <option key={workspace.id} value={workspace.id}>
                {workspace.nome}
              </option>
            ))}
          </select>
        </label>
        <label>
          {t("comum.tipo.texto")}<select value={valores.tipo} onChange={mudar('tipo')}>
            {OPCOES_TIPO.map((opcao) => (
              <option key={opcao.valor} value={opcao.valor}>{opcao.nome}</option>
            ))}
          </select>
        </label>
        <div className="configuracoes__variante">
          <label>
            {t("comum.ilha.variante.texto")}<select value={valores.variante_ilha} onChange={mudar('variante_ilha')} aria-describedby="ajuda-variante">
              <option value="">{t("comum.ilha.varianteAutomatica.texto", { p0: OPCOES_VARIANTE[automatica].nome })}</option>
              {OPCOES_VARIANTE.map((opcao) => (
                <option key={opcao.valor} value={opcao.valor}>{opcao.nome}</option>
              ))}
            </select>
            <span id="ajuda-variante" className="texto-apoio">{t("projeto.configuracoes.varianteAjuda.texto")}</span>
          </label>
          <span className="configuracoes__ilha" aria-hidden="true">
            <Island stage={2} heat="hot" kind={valores.tipo} variante={varianteEscolhida} />
          </span>
        </div>
        <label>
          {t("projeto.configuracoes.modo.texto")}<select value={valores.modo} onChange={mudar('modo')}>
            <option value="pasta">{t("projeto.configuracoes.pastaLocal.texto")}</option>
            <option value="repo">{t("comum.soRepositorio.texto")}</option>
            <option value="ideia">{t("projeto.configuracoes.ideiaSemKanban.texto")}</option>
          </select>
        </label>
        <label>
          {t("comum.versao.texto")}<input value={valores.versao} onChange={mudar('versao')} className="mono" maxLength={40} />
        </label>
        <label>
          {t("projeto.configuracoes.limiteEmEmAndamento.texto")}<input
            type="number"
            min={1}
            max={99}
            value={valores.limite_em_andamento}
            onChange={mudar('limite_em_andamento')}
            required
          />
        </label>
        <label>
          {t("projeto.configuracoes.cardsVisiveisEmConcluido.texto")}<input
            type="number"
            min={1}
            max={200}
            value={valores.visiveis_concluido}
            onChange={mudar('visiveis_concluido')}
            required
          />
        </label>
        {projeto.modo !== 'ideia' && (
          <label>
            {t("comum.manifestoDeVersao.texto")}<input
              value={valores.manifesto_versao}
              onChange={mudar('manifesto_versao')}
              className="mono"
              maxLength={200}
              list={listaManifestos}
              placeholder={sugerido ? t("projeto.configuracoes.automatico.texto", { p0: sugerido }) : t("projeto.configuracoes.automatico.rotulo")}
              aria-describedby="ajuda-manifesto"
            />
            <datalist id={listaManifestos}>
              {versoes?.manifestos.map((manifesto) => (
                <option key={manifesto.arquivo} value={manifesto.arquivo}>
                  {manifesto.versao}
                </option>
              ))}
            </datalist>
            <span id="ajuda-manifesto" className="texto-apoio">{t("frases.configuracoes.vazioUsaADeteccaoAutomaticaAVerificacaoDo", { valor: versoes && versoes.manifestos.length > 1
                ? `Encontrados: ${versoes.manifestos.map((m) => `${m.arquivo} (${m.versao})`).join(', ')}. `
                : '' })}</span>
          </label>
        )}
        {projeto.modo !== 'ideia' && (
          <label>
            {t("projeto.configuracoes.manifestosIgnorados.texto")}<textarea
              rows={2}
              value={valores.manifestos_ignorados}
              onChange={mudar('manifestos_ignorados')}
              className="mono"
              placeholder={t("projeto.configuracoes.manifestosIgnoradosExemplo.texto")}
              aria-describedby="ajuda-manifestos-ignorados"
            />
            <span id="ajuda-manifestos-ignorados" className="texto-apoio">
              {t("projeto.configuracoes.manifestosIgnoradosAjuda.texto")}
              {versoes?.manifestos.some((m) => m.ignorado) && ` ${t("projeto.configuracoes.manifestosForaDaComparacao.texto", {
                lista: versoes.manifestos.filter((m) => m.ignorado).map((m) => m.arquivo).join(', '),
              })}`}
            </span>
          </label>
        )}
        {projeto.modo !== 'ideia' && (
          <label>
            {t("projeto.configuracoes.prefixoCards.texto")}<input
              value={valores.prefixo_cards}
              onChange={mudar('prefixo_cards')}
              className="mono"
              maxLength={11}
              pattern="[A-Za-z][A-Za-z0-9]{0,9}-?"
              placeholder="#"
              aria-describedby="ajuda-prefixo-cards"
            />
            <span id="ajuda-prefixo-cards" className="texto-apoio">
              {t("projeto.configuracoes.prefixoCardsAjuda.texto", {
                exemplo: valores.prefixo_cards.trim() ? `${valores.prefixo_cards.trim().toUpperCase().replace(/-+$/, '')}-24` : '#24',
              })}
            </span>
          </label>
        )}
        <label>
          {t("comum.repositorio.texto")}<input type="url" value={valores.repo_url} onChange={mudar('repo_url')} placeholder={t("projeto.configuracoes.https.texto")} />
        </label>
        <label>
          {t("projeto.configuracoes.wikiOpcional.texto")}<input type="url" value={valores.wiki_url} onChange={mudar('wiki_url')} placeholder={t("projeto.configuracoes.https.texto")} />
        </label>
        <label>
          {t("projeto.configuracoes.pastaNoContainer.texto")}<input value={valores.pasta_container} onChange={mudar('pasta_container')} className="mono" />
        </label>
        <label>
          {t("projeto.configuracoes.pastaNoSeuComputador.texto")}<input value={valores.pasta_host} onChange={mudar('pasta_host')} className="mono" />
        </label>
      </div>
      <div className="linha-botoes">
        <button type="submit" className="botao-escuro" disabled={estado.tipo === 'salvando'}>
          {estado.tipo === 'salvando' ? t("comum.salvando.texto") : t("comum.salvarAlteracoes.texto")}
        </button>
        {estado.tipo === 'salvo' && (
          <span className="aviso-ok" role="status">
            {t("comum.alteracoesSalvas.texto")}</span>
        )}
        {estado.tipo === 'erro' && (
          <span className="aviso-erro" role="alert">
            {estado.mensagem}
          </span>
        )}
      </div>
    </form>
    {projeto.modo !== 'ideia' && <ComponentesDoProjeto projeto={projeto} aoMudar={aoSalvar} />}
    </>
  )
}
