// SPDX-License-Identifier: AGPL-3.0-or-later
import { t } from '../../i18n/idioma.ts'
// Pastas: no desktop, a pasta raiz dos projetos, as fontes de uso e a pasta de backup
// são caminhos nativos escolhidos aqui. No Docker, continuam vindo do .env.

import { useEffect, useState, type FormEvent } from 'react'
import { api } from '../../api/cliente.ts'
import type { EstadoDesktop, PastasDesktop } from '../../api/tipos.ts'
import { useRecurso } from '../../api/useRecurso.ts'
import { ponteDesktop, type PonteDesktop } from '../../util/desktop.ts'
import { CAMPOS_PASTAS, esperarReinicio, rotuloDaPasta } from '../../util/pastasDesktop.ts'

const buscarEstado = (_chave: string, sinal: AbortSignal): Promise<EstadoDesktop> => api.desktop(sinal)

const VAZIO: PastasDesktop = {
  raiz_projetos: '',
  fonte_claude: '',
  fonte_codex: '',
  fonte_ai_memory: '',
  pasta_backup: '',
}

type Campo = keyof PastasDesktop

function ajuda(campo: Campo): string {
  switch (campo) {
    case 'raiz_projetos':
      return t('configuracoes.pastas.raizProjetos.ajuda')
    case 'fonte_claude':
      return t('configuracoes.pastas.fonteClaude.ajuda')
    case 'fonte_codex':
      return t('configuracoes.pastas.fonteCodex.ajuda')
    case 'fonte_ai_memory':
      return t('configuracoes.pastas.fonteAiMemory.ajuda')
    case 'pasta_backup':
      return t('configuracoes.pastas.pastaBackup.ajuda')
  }
}

function FormularioPastas({ estado, aoMudar }: { estado: EstadoDesktop; aoMudar: (novo: EstadoDesktop) => void }) {
  const [pastas, setPastas] = useState<PastasDesktop>(estado.pastas ?? VAZIO)
  const [ponte, setPonte] = useState<PonteDesktop | null>(null)
  const [situacao, setSituacao] = useState<'livre' | 'salvando' | 'reiniciando'>('livre')
  const [erro, setErro] = useState<string | null>(null)
  const [aviso, setAviso] = useState<string | null>(null)

  useEffect(() => {
    let ativo = true
    void ponteDesktop(1500).then((encontrada) => {
      if (ativo) setPonte(encontrada)
    })
    return () => {
      ativo = false
    }
  }, [])

  const escolher = async (campo: Campo) => {
    if (!ponte) return
    const caminho = await ponte.escolher_pasta()
    if (caminho) setPastas((atual) => ({ ...atual, [campo]: caminho }))
  }

  const salvar = async (evento: FormEvent) => {
    evento.preventDefault()
    setSituacao('salvando')
    setErro(null)
    setAviso(null)
    try {
      const novo = await api.salvarPastasDesktop(pastas)
      aoMudar(novo)
      setAviso(novo.reiniciar_necessario ? t('configuracoes.pastas.salvasReinicie.texto') : t('configuracoes.pastas.salvas.texto'))
    } catch (motivo) {
      setErro(motivo instanceof Error ? motivo.message : t('configuracoes.pastas.naoFoiPossivelSalvar.texto'))
    } finally {
      setSituacao('livre')
    }
  }

  const reiniciar = async () => {
    setSituacao('reiniciando')
    setErro(null)
    try {
      await api.reiniciarDesktop()
      if (await esperarReinicio()) {
        window.location.reload()
        return
      }
      setErro(t('configuracoes.pastas.servidorNaoVoltou.texto'))
    } catch (motivo) {
      setErro(motivo instanceof Error ? motivo.message : t('configuracoes.pastas.servidorNaoVoltou.texto'))
    }
    setSituacao('livre')
  }

  const ocupado = situacao !== 'livre'
  return (
    <form className="pastas-desktop painel-branco" onSubmit={salvar}>
      <p className="texto-apoio">{t('configuracoes.pastas.introducaoDesktop.texto')}</p>
      {CAMPOS_PASTAS.map((campo) => (
        <div className="pastas-desktop__campo" key={campo}>
          <label htmlFor={`pasta-${campo}`}>{rotuloDaPasta(campo)}</label>
          <div className="pastas-desktop__linha">
            <input
              id={`pasta-${campo}`}
              className="mono"
              value={pastas[campo]}
              onChange={(evento) => setPastas((atual) => ({ ...atual, [campo]: evento.target.value }))}
              placeholder={t('configuracoes.pastas.desligada.texto')}
              aria-describedby={`pasta-${campo}-ajuda`}
              disabled={ocupado}
              spellCheck={false}
            />
            {ponte && (
              <button type="button" className="botao-claro" onClick={() => void escolher(campo)} disabled={ocupado}>
                {t('configuracoes.pastas.escolher.texto')}</button>
            )}
          </div>
          <p id={`pasta-${campo}-ajuda`} className="texto-apoio">{ajuda(campo)}</p>
        </div>
      ))}
      <div className="linha-botoes">
        <button type="submit" className="botao-escuro" disabled={ocupado}>
          {situacao === 'salvando' ? t('configuracoes.pastas.salvando.texto') : t('configuracoes.pastas.salvar.texto')}</button>
        {estado.reiniciar_necessario && estado.pode_reiniciar && (
          <button type="button" className="botao-claro" onClick={() => void reiniciar()} disabled={ocupado}>
            {situacao === 'reiniciando' ? t('configuracoes.pastas.reiniciando.texto') : t('configuracoes.pastas.reiniciarAgora.texto')}</button>
        )}
      </div>
      {estado.reiniciar_necessario && <p className="texto-apoio" role="status">{t('configuracoes.pastas.pendenteReinicio.texto')}</p>}
      {aviso && <p className="aviso-ok" role="status">{aviso}</p>}
      {erro && <p className="aviso-erro" role="alert">{erro}</p>}
    </form>
  )
}

export function SecaoPastas() {
  const [recurso, recarregar] = useRecurso('desktop', buscarEstado)
  const [estado, setEstado] = useState<EstadoDesktop | null>(null)
  if (recurso.estado === 'carregando') return <p className="texto-apoio">{t('comum.carregando.texto')}</p>
  if (recurso.estado === 'erro') return <p className="aviso-erro">{t('configuracoes.sobre.naoFoiPossivelLerAsInformacoesDoServidor.texto')}</p>
  const atual = estado ?? recurso.dados
  if (atual.modo !== 'desktop') {
    return (
      <div className="painel-branco">
        <p className="texto-apoio">{t('configuracoes.pastas.noDocker.texto')}</p>
        <pre className="mono">{t('configuracoes.pastas.variaveisDocker.texto')}</pre>
      </div>
    )
  }
  return (
    <FormularioPastas
      estado={atual}
      aoMudar={(novo) => {
        setEstado(novo)
        recarregar()
      }}
    />
  )
}
