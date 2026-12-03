// SPDX-License-Identifier: AGPL-3.0-or-later
import { t, mensagensDinamicas } from '../../i18n/idioma.ts'
// Configurações › Notificações (fase 24, docs/mockup/conforto/Notificacoes.dc.html): chave
// geral, chaves por tipo, horário de silêncio, silêncio com a janela em foco, workspaces e
// "Enviar um aviso de teste". Cada mudança é salva na hora. Os avisos são do aplicativo
// desktop; no Docker a seção só explica isso.

import { useId, useState } from 'react'
import { api } from '../../api/cliente.ts'
import type { ConfigAvisos, EstadoAvisos, Workspace } from '../../api/tipos.ts'
import { useRecurso } from '../../api/useRecurso.ts'

const buscar = (_chave: string, sinal: AbortSignal): Promise<EstadoAvisos> => api.avisos(sinal)

type Tipo = 'testes' | 'bug' | 'versao' | 'alertas' | 'semana'

const TIPOS: { id: Tipo; nome: string; descricao: string | null }[] = mensagensDinamicas(() => ([
  { id: 'testes', nome: t('configuracoes.notificacoes.testes.nome'), descricao: t('configuracoes.notificacoes.testes.descricao') },
  { id: 'bug', nome: t('configuracoes.notificacoes.bug.nome'), descricao: null },
  { id: 'versao', nome: t('configuracoes.notificacoes.versao.nome'), descricao: null },
  { id: 'alertas', nome: t('configuracoes.notificacoes.alertas.nome'), descricao: t('configuracoes.notificacoes.alertas.descricao') },
  { id: 'semana', nome: t('configuracoes.notificacoes.semana.nome'), descricao: t('configuracoes.notificacoes.semana.descricao') },
]))

const ORIGEM: Record<string, string> = mensagensDinamicas(() => ({
  windows: t('configuracoes.notificacoes.origem.windows'),
  macos: t('configuracoes.notificacoes.origem.macos'),
  linux: t('configuracoes.notificacoes.origem.linux'),
}))

function Chave({ ligada, rotulo, desativada, aoMudar, descricao }: {
  ligada: boolean
  rotulo: string
  desativada?: boolean
  aoMudar: (ligada: boolean) => void
  descricao?: string | null
}) {
  const id = useId()
  return (
    <div className="notificacoes__linha">
      <div className="notificacoes__texto">
        <span id={`${id}-nome`} className="notificacoes__nome">{rotulo}</span>
        {descricao && <span id={`${id}-descricao`} className="texto-apoio">{descricao}</span>}
      </div>
      <button
        type="button"
        className="chave"
        role="switch"
        aria-checked={ligada}
        aria-labelledby={`${id}-nome`}
        aria-describedby={descricao ? `${id}-descricao` : undefined}
        disabled={desativada}
        onClick={() => aoMudar(!ligada)}
      >
        <span className="chave__trilho" aria-hidden="true"><span /></span>
      </button>
    </div>
  )
}

export function SecaoNotificacoes({ workspaces }: { workspaces: Workspace[] }) {
  const [recurso, recarregar] = useRecurso('avisos', buscar)
  const [atual, setAtual] = useState<EstadoAvisos | null>(null)
  const [erro, setErro] = useState<string | null>(null)
  const [teste, setTeste] = useState<'livre' | 'enviando' | 'enviado'>('livre')

  if (recurso.estado === 'carregando') return <p className="texto-apoio" role="status">{t('comum.carregando.texto')}</p>
  if (recurso.estado === 'erro') {
    return (
      <p className="aviso-erro" role="alert">
        {recurso.erro.message} <button type="button" className="botao-claro" onClick={recarregar}>{t('configuracoes.notificacoes.tentarDeNovo')}</button>
      </p>
    )
  }
  const estado = atual ?? recurso.dados

  if (!estado.disponivel) {
    return (
      <div className="notificacoes painel-branco">
        <p className="notificacoes__so-desktop">{t('configuracoes.notificacoes.soDesktop')}</p>
        <p className="texto-apoio">{t('configuracoes.notificacoes.soDesktopAjuda')}</p>
      </div>
    )
  }

  const config = estado.config
  const desligado = !config.ligado
  const salvar = async (mudanca: Partial<ConfigAvisos>) => {
    const novo = { ...config, ...mudanca }
    setAtual({ ...estado, config: novo })
    setErro(null)
    setTeste('livre')
    try {
      setAtual(await api.salvarAvisos(novo))
    } catch (motivo) {
      setAtual(estado)
      setErro(motivo instanceof Error ? motivo.message : t('comum.naoFoiPossivelSalvar.texto'))
    }
  }
  const enviarTeste = async () => {
    setTeste('enviando')
    setErro(null)
    try {
      await api.testarAviso()
      setTeste('enviado')
    } catch (motivo) {
      setTeste('livre')
      setErro(motivo instanceof Error ? motivo.message : t('configuracoes.notificacoes.testeFalhou'))
    }
  }
  const marcados = config.workspaces
  const alternarWorkspace = (id: number, marcado: boolean) => {
    const base = marcados ?? workspaces.map((w) => w.id)
    const proximos = marcado ? [...new Set([...base, id])] : base.filter((item) => item !== id)
    void salvar({ workspaces: proximos.length === workspaces.length ? null : proximos })
  }

  return (
    <div className="notificacoes">
      <section className="notificacoes__painel painel-branco">
        <div className="notificacoes__linha notificacoes__linha--geral">
          <div className="notificacoes__texto">
            <span id="notificacoes-geral" className="notificacoes__nome">{t('configuracoes.notificacoes.titulo')}</span>
            <span className="texto-apoio">{ORIGEM[estado.sistema ?? ''] ?? t('configuracoes.notificacoes.origem.outro')}</span>
          </div>
          <button type="button" className="chave" role="switch" aria-checked={config.ligado} aria-labelledby="notificacoes-geral"
            onClick={() => void salvar({ ligado: !config.ligado })}>
            <span className="chave__trilho" aria-hidden="true"><span /></span>
          </button>
        </div>

        <div className={desligado ? 'notificacoes__corpo notificacoes__corpo--desligado' : 'notificacoes__corpo'}>
          <h4 className="notificacoes__grupo">{t('configuracoes.notificacoes.avisarQuando')}</h4>
          {TIPOS.map((tipo) => (
            <Chave key={tipo.id} rotulo={tipo.nome} descricao={tipo.descricao} ligada={config[tipo.id]}
              desativada={desligado} aoMudar={(ligada) => void salvar({ [tipo.id]: ligada })} />
          ))}

          <h4 className="notificacoes__grupo">{t('configuracoes.notificacoes.silenciar')}</h4>
          <div className="notificacoes__linha">
            <div className="notificacoes__texto">
              <span id="notificacoes-silencio" className="notificacoes__nome">{t('configuracoes.notificacoes.horario')}</span>
              <span className="texto-apoio">{t('configuracoes.notificacoes.horarioAjuda')}</span>
            </div>
            <label className="notificacoes__hora">{t('configuracoes.notificacoes.de')}
              <input type="time" value={config.silencio_de} disabled={desligado}
                onChange={(evento) => evento.target.value && void salvar({ silencio_de: evento.target.value })} />
            </label>
            <label className="notificacoes__hora">{t('configuracoes.notificacoes.ate')}
              <input type="time" value={config.silencio_ate} disabled={desligado}
                onChange={(evento) => evento.target.value && void salvar({ silencio_ate: evento.target.value })} />
            </label>
            <button type="button" className="chave" role="switch" aria-checked={config.silencio} aria-labelledby="notificacoes-silencio"
              disabled={desligado} onClick={() => void salvar({ silencio: !config.silencio })}>
              <span className="chave__trilho" aria-hidden="true"><span /></span>
            </button>
          </div>
          <Chave rotulo={t('configuracoes.notificacoes.foco')} ligada={config.foco} desativada={desligado}
            aoMudar={(ligada) => void salvar({ foco: ligada })} />
          {workspaces.length > 1 && (
            <fieldset className="notificacoes__linha notificacoes__workspaces" disabled={desligado}>
              <legend className="notificacoes__nome">{t('comum.workspaces.texto')}</legend>
              {workspaces.map((workspace) => (
                <label key={workspace.id} className="notificacoes__marcar">
                  <input type="checkbox" checked={marcados === null || marcados.includes(workspace.id)}
                    onChange={(evento) => alternarWorkspace(workspace.id, evento.target.checked)} />
                  {workspace.nome}
                </label>
              ))}
            </fieldset>
          )}

          <div className="linha-botoes">
            <button type="button" className="botao-escuro" disabled={desligado || teste === 'enviando'} onClick={() => void enviarTeste()}>
              {t('configuracoes.notificacoes.enviarTeste')}
            </button>
            {teste === 'enviado' && <span className="aviso-ok" role="status">{t('configuracoes.notificacoes.testeEnviado')}</span>}
          </div>
        </div>
        {erro && <p className="aviso-erro" role="alert">{erro}</p>}
      </section>

      <p className="notificacoes__bandeja painel-branco">
        <span className="notificacoes__contagem" aria-hidden="true">{estado.em_testes}</span>
        {t('configuracoes.notificacoes.bandeja', { count: estado.em_testes })}
      </p>
    </div>
  )
}
