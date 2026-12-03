// SPDX-License-Identifier: AGPL-3.0-or-later
import { t } from '../../i18n/idioma.ts'
// Componentes do projeto nas Configurações (fase 15): adicionar, editar, remover (sem
// apagar nada do disco) e ordenar. O primeiro define o tipo da ilha.

import { useState, type FormEvent } from 'react'
import { api } from '../../api/cliente.ts'
import type { CamposComponente, Componente, Projeto, TipoProjeto } from '../../api/tipos.ts'
import { OPCOES_TIPO } from '../../util/ilha.ts'

const TIPOS = OPCOES_TIPO

type Valores = { nome: string; tipo: TipoProjeto; pasta_host: string; repo_url: string; manifesto_versao: string }

const VAZIO: Valores = { nome: '', tipo: 'web', pasta_host: '', repo_url: '', manifesto_versao: '' }

function valoresDe(componente: Componente): Valores {
  return {
    nome: componente.nome,
    tipo: componente.tipo,
    pasta_host: componente.pasta_host ?? '',
    repo_url: componente.repo_url ?? '',
    manifesto_versao: componente.manifesto_versao ?? '',
  }
}

function campos(valores: Valores): CamposComponente & { nome: string } {
  const opcional = (texto: string) => texto.trim() || null
  return {
    nome: valores.nome.trim(),
    tipo: valores.tipo,
    pasta_host: opcional(valores.pasta_host),
    repo_url: opcional(valores.repo_url),
    manifesto_versao: opcional(valores.manifesto_versao),
  }
}

function FormularioComponente({
  inicial,
  rotulo,
  aoSalvar,
  aoCancelar,
}: {
  inicial: Valores
  rotulo: string
  aoSalvar: (valores: Valores) => Promise<void>
  aoCancelar?: () => void
}) {
  const [valores, setValores] = useState(inicial)
  const [salvando, setSalvando] = useState(false)
  const [erro, setErro] = useState<string | null>(null)
  const mudar = (campo: keyof Valores, valor: string) => setValores((atuais) => ({ ...atuais, [campo]: valor }))
  const enviar = async (evento: FormEvent) => {
    evento.preventDefault()
    setSalvando(true)
    setErro(null)
    try {
      await aoSalvar(valores)
    } catch (motivo) {
      setErro(motivo instanceof Error ? motivo.message : t("projeto.componentesDoProjeto.naoFoiPossivelSalvarOComponente.texto"))
    } finally {
      setSalvando(false)
    }
  }
  return (
    <form className="formulario-componente" aria-label={rotulo} onSubmit={(evento) => void enviar(evento)}>
      <label>
        {t("comum.nome.texto")}<input value={valores.nome} required maxLength={64} onChange={(e) => mudar('nome', e.target.value)} />
      </label>
      <label>
        {t("comum.tipo.texto")}<select value={valores.tipo} onChange={(e) => mudar('tipo', e.target.value)}>
          {TIPOS.map((tipo) => (
            <option key={tipo.valor} value={tipo.valor}>
              {tipo.nome}
            </option>
          ))}
        </select>
      </label>
      <label>
        {t("projeto.componentesDoProjeto.pastaNoComputador.texto")}<input value={valores.pasta_host} placeholder={t("projeto.componentesDoProjeto.cProjetosAppBackend.texto")} onChange={(e) => mudar('pasta_host', e.target.value)} />
      </label>
      <label>
        {t("projeto.componentesDoProjeto.repositorioRemoto.texto")}<input value={valores.repo_url} placeholder={t("projeto.componentesDoProjeto.httpsGitlabComGrupoAppBackend.texto")} onChange={(e) => mudar('repo_url', e.target.value)} />
      </label>
      <label>
        {t("comum.manifestoDeVersao.texto")}<input value={valores.manifesto_versao} placeholder={t("projeto.componentesDoProjeto.versionOuPackageJson.texto")} onChange={(e) => mudar('manifesto_versao', e.target.value)} />
      </label>
      {erro && (
        <p className="aviso-erro" role="alert">
          {erro}
        </p>
      )}
      <div className="lista-componentes__acoes">
        <button type="submit" className="botao-primario" disabled={salvando || !valores.nome.trim()}>
          {salvando ? t("comum.salvando.texto") : t("projeto.componentesDoProjeto.salvarComponente.texto")}
        </button>
        {aoCancelar && (
          <button type="button" className="botao-claro" onClick={aoCancelar}>
            {t("comum.cancelar.texto")}</button>
        )}
      </div>
    </form>
  )
}

export function ComponentesDoProjeto({ projeto, aoMudar }: { projeto: Projeto; aoMudar: () => void }) {
  const componentes = projeto.componentes ?? []
  const [editando, setEditando] = useState<number | 'novo' | null>(null)
  const [erro, setErro] = useState<string | null>(null)

  const agir = async (acao: () => Promise<unknown>) => {
    setErro(null)
    try {
      await acao()
      aoMudar()
    } catch (motivo) {
      setErro(motivo instanceof Error ? motivo.message : t("projeto.componentesDoProjeto.naoFoiPossivelAlterarOsComponentes.texto"))
    }
  }
  const mover = (indice: number, passo: number) => {
    const ids = componentes.map((item) => item.id)
    const destino = indice + passo
    ;[ids[indice], ids[destino]] = [ids[destino], ids[indice]]
    void agir(() => api.ordenarComponentes(projeto.slug, ids))
  }
  const remover = (item: Componente) => {
    if (!window.confirm(t("projeto.componentesDoProjeto.tirarOComponenteDoProjetoNadaEApagadoDo.texto", { p0: item.nome }))) return
    void agir(() => api.removerComponente(item.id))
  }

  return (
    <section className="painel-branco" aria-labelledby="titulo-componentes">
      <h2 id="titulo-componentes" className="titulo-secao">
        {t("comum.componentes.texto")}</h2>
      <p className="texto-apoio">
        {t("projeto.componentesDoProjeto.cadaComponenteEUmRepositorioDoProjetoComManifesto.texto")}</p>
      <ol className="lista-componentes">
        {componentes.map((item, indice) =>
          editando === item.id ? (
            <li key={item.id} className="lista-componentes__item">
              <FormularioComponente
                inicial={valoresDe(item)}
                rotulo={t("comum.editar.comValores", { p0: item.nome })}
                aoCancelar={() => setEditando(null)}
                aoSalvar={async (valores) => {
                  await api.editarComponente(item.id, campos(valores))
                  setEditando(null)
                  aoMudar()
                }}
              />
            </li>
          ) : (
            <li key={item.id} className="lista-componentes__item">
              <div>
                <span className="etiqueta-componente">{item.nome}</span>{' '}
                <span className="texto-apoio">
                  {item.tipo} · {item.pasta_host ?? item.pasta_container ?? item.repo_url ?? t("projeto.componentesDoProjeto.semPastaNemRepositorio.texto")}
                  {item.manifesto_versao && ` · ${item.manifesto_versao}`}
                </span>
              </div>
              <div className="lista-componentes__acoes">
                <button type="button" className="botao-claro" disabled={indice === 0} aria-label={t("comum.subir.texto", { p0: item.nome })} onClick={() => mover(indice, -1)}>
                  ↑
                </button>
                <button
                  type="button"
                  className="botao-claro"
                  disabled={indice === componentes.length - 1}
                  aria-label={t("comum.descer.texto", { p0: item.nome })}
                  onClick={() => mover(indice, 1)}
                >
                  ↓
                </button>
                <button type="button" className="botao-claro" onClick={() => setEditando(item.id)}>
                  {t("comum.editar.texto")}</button>
                <button type="button" className="botao-claro" disabled={componentes.length <= 1} onClick={() => remover(item)}>
                  {t("projeto.componentesDoProjeto.remover.texto")}</button>
              </div>
            </li>
          ),
        )}
      </ol>
      {erro && (
        <p className="aviso-erro" role="alert">
          {erro}
        </p>
      )}
      {editando === 'novo' ? (
        <FormularioComponente
          inicial={VAZIO}
          rotulo={t("projeto.componentesDoProjeto.novoComponente.texto")}
          aoCancelar={() => setEditando(null)}
          aoSalvar={async (valores) => {
            await api.criarComponente(projeto.slug, campos(valores))
            setEditando(null)
            aoMudar()
          }}
        />
      ) : (
        <button type="button" className="botao-claro" onClick={() => setEditando('novo')}>
          {t("projeto.componentesDoProjeto.adicionarComponente.texto")}</button>
      )}
    </section>
  )
}
