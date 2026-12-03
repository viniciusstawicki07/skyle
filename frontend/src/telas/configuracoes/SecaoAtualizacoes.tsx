// SPDX-License-Identifier: AGPL-3.0-or-later
import { t } from '../../i18n/idioma.ts'
// Atualizações: verificação diária das releases, canal (estável ou pré-releases) e o
// repositório consultado. Desligar aqui para todas as consultas ao GitHub.

import { useState, type FormEvent } from 'react'
import { api } from '../../api/cliente.ts'
import type { EstadoVersao } from '../../api/tipos.ts'
import { useRecurso } from '../../api/useRecurso.ts'

const buscar = (_chave: string, sinal: AbortSignal): Promise<EstadoVersao> => api.versao(sinal)

function formatarData(texto: string | null): string | null {
  if (!texto) return null
  const data = new Date(texto)
  return Number.isNaN(data.getTime()) ? null : data.toLocaleString()
}

function textoSituacao(estado: EstadoVersao): string {
  switch (estado.estado) {
    case 'desligada':
      return t('configuracoes.atualizacoes.situacaoDesligada.texto')
    case 'indisponivel':
      return t('configuracoes.atualizacoes.situacaoIndisponivel.texto')
    case 'pendente':
      return t('configuracoes.atualizacoes.situacaoPendente.texto')
    case 'disponivel':
      return t('configuracoes.atualizacoes.situacaoDisponivel.texto', { versao: estado.versao_nova ?? '' })
    default:
      return t('configuracoes.atualizacoes.situacaoAtualizado.texto')
  }
}

function Formulario({ estado, aoMudar }: { estado: EstadoVersao; aoMudar: (novo: EstadoVersao) => void }) {
  const [ativa, setAtiva] = useState(estado.ativa)
  const [prerelease, setPrerelease] = useState(estado.prerelease)
  const [repositorio, setRepositorio] = useState(estado.repositorio)
  const [ocupado, setOcupado] = useState(false)
  const [erro, setErro] = useState<string | null>(null)
  const [salvo, setSalvo] = useState(false)

  const salvar = async (evento: FormEvent) => {
    evento.preventDefault()
    setOcupado(true)
    setErro(null)
    setSalvo(false)
    try {
      aoMudar(await api.configurarVersao({ ativa, prerelease, repositorio }))
      setSalvo(true)
    } catch (falha) {
      setErro(falha instanceof Error ? falha.message : String(falha))
    } finally {
      setOcupado(false)
    }
  }

  const verificar = async () => {
    setOcupado(true)
    setErro(null)
    try {
      aoMudar(await api.verificarVersao())
    } catch (falha) {
      setErro(falha instanceof Error ? falha.message : String(falha))
    } finally {
      setOcupado(false)
    }
  }

  const verificadoEm = formatarData(estado.verificado_em)
  return (
    <form className="atualizacoes painel-branco" onSubmit={(evento) => void salvar(evento)}>
      <p className="config-hooks__intro">{t('configuracoes.atualizacoes.intro.texto')}</p>

      <p role="status" className={estado.estado === 'disponivel' ? 'aviso-ok' : 'texto-apoio'}>
        {textoSituacao(estado)}
        {verificadoEm && <> {t('configuracoes.atualizacoes.ultimaVerificacao.texto', { quando: verificadoEm })}</>}
      </p>

      <label className="atualizacoes__opcao">
        <input type="checkbox" checked={ativa} onChange={(evento) => setAtiva(evento.currentTarget.checked)} />
        {t('configuracoes.atualizacoes.verificarDiariamente.rotulo')}
      </label>
      <label className="atualizacoes__opcao">
        <input
          type="checkbox"
          checked={prerelease}
          disabled={!ativa}
          onChange={(evento) => setPrerelease(evento.currentTarget.checked)}
        />
        {t('configuracoes.atualizacoes.incluirPrereleases.rotulo')}
      </label>

      <div className="pastas-desktop__campo">
        <label htmlFor="atualizacoes-repositorio">{t('configuracoes.atualizacoes.repositorio.rotulo')}</label>
        <input
          id="atualizacoes-repositorio"
          className="mono"
          value={repositorio}
          placeholder={estado.repositorio_oficial || t('configuracoes.atualizacoes.repositorio.exemplo')}
          disabled={!ativa}
          onChange={(evento) => setRepositorio(evento.currentTarget.value)}
        />
        <p className="texto-apoio">
          {estado.repositorio_oficial
            ? t('configuracoes.atualizacoes.repositorio.ajuda')
            : t('configuracoes.atualizacoes.repositorio.ajudaSemOficial')}
        </p>
      </div>

      <div className="linha-botoes">
        <button type="submit" className="botao-escuro" disabled={ocupado}>
          {t('comum.salvar.texto')}</button>
        <button type="button" className="botao-claro" disabled={ocupado || !estado.ativa} onClick={() => void verificar()}>
          {t('configuracoes.atualizacoes.verificarAgora.texto')}</button>
        {salvo && <span className="aviso-ok" role="status">{t('configuracoes.atualizacoes.salvo.texto')}</span>}
        {erro && <span className="aviso-erro" role="alert">{erro}</span>}
      </div>
    </form>
  )
}

export function SecaoAtualizacoes() {
  const [recurso] = useRecurso('versao', buscar)
  const [estado, setEstado] = useState<EstadoVersao | null>(null)
  if (recurso.estado === 'carregando') return <p className="texto-apoio">{t('comum.carregando.texto')}</p>
  if (recurso.estado === 'erro') return <p className="aviso-erro">{t('configuracoes.sobre.naoFoiPossivelLerAsInformacoesDoServidor.texto')}</p>
  return <Formulario estado={estado ?? recurso.dados} aoMudar={setEstado} />
}
