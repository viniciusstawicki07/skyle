// SPDX-License-Identifier: AGPL-3.0-or-later
import { t } from '../i18n/idioma.ts'
import { useState, type FormEvent } from 'react'
import { api, type AgenteCadastrado } from '../api/cliente.ts'
import { useRecurso } from '../api/useRecurso.ts'

const buscarOpcionais = (_: string, sinal: AbortSignal) => api.opcionais(sinal)
const buscarAgentes = (_: string, sinal: AbortSignal) => api.agentes(sinal)

export function IntegracoesOpcionais() {
  const [opcionais, atualizar] = useRecurso('opcionais', buscarOpcionais)
  const [erro, setErro] = useState('')
  const [salvando, setSalvando] = useState(false)
  const mudar = async (valor: boolean) => {
    setSalvando(true)
    setErro('')
    try { await api.salvarOpcionais(valor); atualizar(); setErro(t("componentes.integracoesOpcionais.integracaoSalva.texto")) }
    catch { setErro(t("componentes.integracoesOpcionais.naoFoiPossivelSalvarAIntegracao.texto")) }
    finally { setSalvando(false) }
  }
  return <section className="painel-branco formulario" aria-label={t("componentes.integracoesOpcionais.integracoesOpcionais.texto")}>
    <h3 className="titulo-secao">{t("componentes.integracoesOpcionais.aiMemoryOpcional.texto")}</h3>
    <p className="texto-apoio">{t("componentes.integracoesOpcionais.aOpcaoGlobalPermiteAIntegracaoNosProjetosQue.texto")}</p>
    {opcionais.estado === 'pronto' && <label>
      <input type="checkbox" checked={opcionais.dados.ai_memory} disabled={salvando}
        onChange={(e) => void mudar(e.target.checked)} /> {t("componentes.integracoesOpcionais.permitirAiMemory.texto")}</label>}
    {opcionais.estado === 'erro' && <p role="alert">{t("componentes.integracoesOpcionais.naoFoiPossivelLerAIntegracao.texto")}</p>}
    {erro && <p role="alert">{erro}</p>}
    <a href="https://github.com/akitaonrails/ai-memory" target="_blank" rel="noreferrer">{t("componentes.integracoesOpcionais.projetoOriginalDoAiMemory.texto")}</a>
  </section>
}

function capacidades(agente: AgenteCadastrado): string {
  if (agente.presenca && agente.uso) return t("componentes.integracoesOpcionais.mcpPresencaEUso.texto")
  if (agente.presenca) return t("componentes.integracoesOpcionais.mcpEPresencaUsoIndisponivel.texto")
  return t("componentes.integracoesOpcionais.mcpPresencaEUsoIndisponiveis.texto")
}

export function CadastroAgentes() {
  const [agentes, atualizar] = useRecurso('cadastro-agentes', buscarAgentes)
  const [nome, setNome] = useState('')
  const [aviso, setAviso] = useState('')
  const [salvando, setSalvando] = useState(false)
  const salvar = async (evento: FormEvent) => {
    evento.preventDefault()
    setSalvando(true)
    try {
      const novo: AgenteCadastrado = await api.cadastrarAgente(nome)
      setAviso(t("componentes.integracoesOpcionais.agenteCadastradoUseAgenteNasChamadasMcp.texto", { p0: novo.id }))
      setNome(''); atualizar()
    } catch (erro) { setAviso(erro instanceof Error ? erro.message : t("componentes.integracoesOpcionais.naoFoiPossivelCadastrar.texto")) }
    finally { setSalvando(false) }
  }
  return <section className="painel-branco formulario" aria-label={t("componentes.integracoesOpcionais.cadastroDeAgentes.texto")}>
    <h3 className="titulo-secao">{t("componentes.integracoesOpcionais.agentesPeloMcp.texto")}</h3>
    <p className="texto-apoio">{t("componentes.integracoesOpcionais.todosOsAgentesCadastradosPodemAtualizarCardsPeloMcp.texto")}</p>
    {agentes.estado === 'pronto' && <ul>{agentes.dados.map((agente) => <li key={agente.id}>
      {agente.nome} · <code>{agente.id}</code> · {capacidades(agente)}
    </li>)}</ul>}
    {agentes.estado === 'erro' && <p role="alert">{t("componentes.integracoesOpcionais.naoFoiPossivelLerOsAgentes.texto")}</p>}
    <form onSubmit={(e) => void salvar(e)} className="formulario">
      <label>{t("componentes.integracoesOpcionais.nomeDoAgente.texto")}<input value={nome} maxLength={80} required onChange={(e) => setNome(e.target.value)} /></label>
      <button className="botao-escuro" disabled={salvando}>{t("componentes.integracoesOpcionais.cadastrarAgente.texto")}</button>
    </form>
    {aviso && <p role="status">{aviso}</p>}
  </section>
}
