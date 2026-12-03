// SPDX-License-Identifier: AGPL-3.0-or-later
import { t } from '../../i18n/idioma.ts'
// Workspaces: criar, renomear, trocar a cor e reordenar (a ordem é a das abas
// da home). Excluir continua só pela API, para não apagar nada por engano.

import { useState, type FormEvent } from 'react'
import { api } from '../../api/cliente.ts'
import type { Workspace } from '../../api/tipos.ts'
import { useFormularioConfiguracao, useSalvamentoConfiguracoes } from './EdicaoConfiguracoes.tsx'
import { reordenar } from '../../util/marcos.ts'
import { CORES_WORKSPACE } from '../../util/workspaces.ts'

interface SecaoWorkspacesProps {
  workspaces: Workspace[]
  aoMudar: () => void
}

function EscolhaDeCor({ nome, cor, aoEscolher, disabled = false }: { nome: string; cor: string; aoEscolher: (cor: string) => void; disabled?: boolean }) {
  const opcoes: Array<{ nome: string; valor: string }> = CORES_WORKSPACE.some((item) => item.valor === cor)
    ? [...CORES_WORKSPACE]
    : [{ nome: t("comum.atual.texto"), valor: cor }, ...CORES_WORKSPACE]
  return (
    <fieldset className="cores-workspace">
      <legend className="sr-only">{t("frases.workspaces.corDe", { nome: nome })}</legend>
      {opcoes.map((item) => (
        <label key={item.valor} className="cores-workspace__opcao" title={item.nome}>
          <input
            type="radio"
            name={`cor-${nome}`}
            value={item.valor}
            checked={cor.toUpperCase() === item.valor.toUpperCase()}
            onChange={() => aoEscolher(item.valor)}
            aria-label={item.nome}
            disabled={disabled}
          />
          <span className="cores-workspace__amostra" style={{ background: item.valor }} aria-hidden="true" />
        </label>
      ))}
    </fieldset>
  )
}

function LinhaWorkspace({
  workspace,
  primeiro,
  ultimo,
  ocupado: acaoOcupada,
  aoMover,
  aoMudar,
}: {
  workspace: Workspace
  primeiro: boolean
  ultimo: boolean
  ocupado: boolean
  aoMover: (direcao: -1 | 1) => void
  aoMudar: () => void
}) {
  const [nome, setNome] = useState(workspace.nome)
  const [cor, setCor] = useState(workspace.cor)
  const [base, setBase] = useState({ nome: workspace.nome, cor: workspace.cor })
  const [salvando, setSalvando] = useState(false)
  const [erro, setErro] = useState<string | null>(null)
  const alterado = nome.trim() !== base.nome || cor !== base.cor

  const salvar = async (): Promise<boolean> => {
    if (!alterado || !nome.trim() || acaoOcupada) return false
    setErro(null)
    setSalvando(true)
    try {
      const campos = {
        ...(nome.trim() !== base.nome && { nome: nome.trim() }),
        ...(cor !== base.cor && { cor }),
      }
      await api.editarWorkspace(workspace.id, campos)
      const novo = { nome: nome.trim(), cor }
      setBase(novo)
      setNome(novo.nome)
      setCor(novo.cor)
      aoMudar()
      return true
    } catch (motivo) {
      setErro(motivo instanceof Error ? motivo.message : t("configuracoes.workspaces.naoFoiPossivelSalvarEsteWorkspace.texto"))
      return false
    } finally {
      setSalvando(false)
    }
  }
  const salvandoGeral = useFormularioConfiguracao(`workspace-${workspace.id}`, alterado, Boolean(nome.trim()) && !acaoOcupada, salvar)

  return (
    <li className="workspaces__item">
      <div className="marcos__ordem">
        <button type="button" aria-label={t("comum.subir.texto", { p0: workspace.nome })} disabled={primeiro || acaoOcupada || salvandoGeral || salvando} onClick={() => aoMover(-1)}>
          ↑
        </button>
        <button type="button" aria-label={t("comum.descer.texto", { p0: workspace.nome })} disabled={ultimo || acaoOcupada || salvandoGeral || salvando} onClick={() => aoMover(1)}>
          ↓
        </button>
      </div>
      <div className="workspaces__form formulario" role="group" aria-label={t("configuracoes.workspaces.workspace.texto", { p0: workspace.nome })}>
        <label>
          <span className="sr-only">{t("frases.workspaces.nomeDe", { nome: workspace.nome })}</span>
          <input value={nome} onChange={(evento) => setNome(evento.target.value)} maxLength={80} required disabled={acaoOcupada || salvandoGeral || salvando} />
        </label>
        <EscolhaDeCor nome={workspace.nome} cor={cor} aoEscolher={setCor} disabled={acaoOcupada || salvandoGeral || salvando} />
      </div>
      {erro && <p className="aviso-erro" role="alert">{erro}</p>}
    </li>
  )
}

export function SecaoWorkspaces({ workspaces, aoMudar }: SecaoWorkspacesProps) {
  const [novoNome, setNovoNome] = useState('')
  const [novaCor, setNovaCor] = useState<string>(CORES_WORKSPACE[0].valor)
  const [ocupado, setOcupado] = useState(false)
  const [erro, setErro] = useState<string | null>(null)
  const [aviso, setAviso] = useState('')
  const salvandoGeral = useSalvamentoConfiguracoes()
  const ordenados = [...workspaces].sort((a, b) => a.ordem - b.ordem || a.id - b.id)

  const executar = async (acao: () => Promise<unknown>, mensagem: string): Promise<boolean> => {
    setOcupado(true)
    setErro(null)
    try {
      await acao()
      setAviso(mensagem)
      aoMudar()
      return true
    } catch (motivo) {
      setErro(motivo instanceof Error ? motivo.message : t("configuracoes.workspaces.naoFoiPossivelSalvar.texto"))
      return false
    } finally {
      setOcupado(false)
    }
  }

  const criar = async (evento: FormEvent) => {
    evento.preventDefault()
    const nome = novoNome.trim()
    if (!nome) return
    if (await executar(() => api.criarWorkspace({ nome, cor: novaCor }), t("configuracoes.workspaces.workspaceCriado.texto", { p0: nome }))) setNovoNome('')
  }

  return (
    <div className="workspaces painel-branco">
      <p className="config-hooks__intro">{t("configuracoes.workspaces.aOrdemAbaixoEADasAbasDaPagina.texto")}</p>
      <ol className="workspaces__lista">
        {ordenados.map((workspace, indice) => (
          <LinhaWorkspace
            key={workspace.id}
            workspace={workspace}
            primeiro={indice === 0}
            ultimo={indice === ordenados.length - 1}
            ocupado={ocupado}
            aoMudar={aoMudar}
            aoMover={(direcao) =>
              void executar(
                () => Promise.all(reordenar(ordenados, indice, direcao).map(([id, ordem]) => api.editarWorkspace(id, { ordem }))),
                t("configuracoes.workspaces.ordemDosWorkspacesSalva.texto"),
              )
            }
          />
        ))}
      </ol>
      <form className="workspaces__novo formulario" onSubmit={criar} aria-label={t("configuracoes.workspaces.novoWorkspace.texto")}>
        <label>
          {t("configuracoes.workspaces.novoWorkspace.texto")}<input value={novoNome} onChange={(evento) => setNovoNome(evento.target.value)} maxLength={80} placeholder={t("configuracoes.workspaces.porExemploTrabalho.texto")} />
        </label>
        <EscolhaDeCor nome={t("configuracoes.workspaces.novoWorkspace.rotulo")} cor={novaCor} aoEscolher={setNovaCor} disabled={ocupado || salvandoGeral} />
        <button type="submit" className="botao-escuro" disabled={ocupado || salvandoGeral || !novoNome.trim()}>
          {t("comum.criarWorkspace.texto")}</button>
      </form>
      {erro && <p className="aviso-erro" role="alert">{erro}</p>}
      <span className="sr-only" role="status" aria-live="polite">{aviso}</span>
    </div>
  )
}
