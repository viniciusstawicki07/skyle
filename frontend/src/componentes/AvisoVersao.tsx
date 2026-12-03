// SPDX-License-Identifier: AGPL-3.0-or-later
import { t } from '../i18n/idioma.ts'
// Aviso de versão nova no painel: versão, resumo do CHANGELOG e o botão "Atualizar".
// Nada é baixado sem o clique. No Docker, mostra os comandos para atualizar a imagem.

import { useCallback, useEffect, useState } from 'react'
import { api } from '../api/cliente.ts'
import type { EstadoVersao, ProgressoAtualizacao } from '../api/tipos.ts'
import { ponteDesktop } from '../util/desktop.ts'

const CHAVE_DISPENSADA = 'skyle.versaoDispensada'
const INTERVALO = 30 * 60_000
const INTERVALO_PROGRESSO = 1_000
const EM_ANDAMENTO: ProgressoAtualizacao['fase'][] = ['baixando', 'backup', 'instalando']

function lerDispensada(): string | null {
  try {
    return localStorage.getItem(CHAVE_DISPENSADA)
  } catch {
    return null
  }
}

function gravarDispensada(versao: string): void {
  try {
    localStorage.setItem(CHAVE_DISPENSADA, versao)
  } catch {
    // Sem armazenamento: o aviso volta na próxima abertura.
  }
}

function textoFase(progresso: ProgressoAtualizacao): string {
  switch (progresso.fase) {
    case 'baixando':
      return t('componentes.avisoVersao.baixando.texto')
    case 'backup':
      return t('componentes.avisoVersao.fazendoBackup.texto')
    case 'instalando':
      return t('componentes.avisoVersao.instalando.texto')
    default:
      return ''
  }
}

function textoInstrucoes(chave: string | null): string {
  if (chave === 'instrucoes_dmg') return t('componentes.avisoVersao.instrucoesDmg.texto')
  return t('componentes.avisoVersao.instrucoesAppimage.texto')
}

/** Busca a situação ao abrir e a cada 30 min; durante a atualização, a cada segundo. */
function useEstadoVersao(): [EstadoVersao | null, (novo: EstadoVersao) => void] {
  const [estado, setEstado] = useState<EstadoVersao | null>(null)
  const emAndamento = estado !== null && EM_ANDAMENTO.includes(estado.progresso.fase)
  useEffect(() => {
    let vivo = true
    const buscar = () => {
      api.versao().then((novo) => {
        if (vivo) setEstado(novo)
      }, () => {
        // Servidor fechando para instalar ou fora do ar: mantém o que já está na tela.
      })
    }
    buscar()
    const temporizador = window.setInterval(buscar, emAndamento ? INTERVALO_PROGRESSO : INTERVALO)
    return () => {
      vivo = false
      window.clearInterval(temporizador)
    }
  }, [emAndamento])
  return [estado, setEstado]
}

export function AvisoVersao() {
  const [estado, setEstado] = useEstadoVersao()
  const [dispensada, setDispensada] = useState<string | null>(lerDispensada)
  const [erro, setErro] = useState<string | null>(null)

  const atualizar = useCallback(async () => {
    setErro(null)
    try {
      setEstado(await api.atualizarVersao())
    } catch (falha) {
      setErro(falha instanceof Error ? falha.message : String(falha))
    }
  }, [setEstado])

  if (!estado || estado.estado !== 'disponivel' || !estado.versao_nova) return null
  const progresso = estado.progresso
  const andamento = EM_ANDAMENTO.includes(progresso.fase)
  if (dispensada === estado.versao_nova && progresso.fase === 'parado') return null
  const desktop = estado.modo === 'desktop'

  const abrirInstalador = async () => {
    const ponte = await ponteDesktop(1500)
    if (ponte?.abrir_arquivo && progresso.arquivo) await ponte.abrir_arquivo(progresso.arquivo)
  }

  return (
    <section className="aviso-versao" aria-labelledby="aviso-versao-titulo">
      <div className="aviso-versao__topo">
        <h2 id="aviso-versao-titulo" className="aviso-versao__titulo">
          {t('componentes.avisoVersao.titulo.texto', { versao: estado.versao_nova })}
        </h2>
        <span className="texto-apoio">
          {t('componentes.avisoVersao.versaoAtual.texto', { versao: estado.versao_atual })}
        </span>
      </div>

      {estado.resumo && (
        <details className="aviso-versao__resumo">
          <summary>{t('componentes.avisoVersao.novidades.texto')}</summary>
          <pre>{estado.resumo}</pre>
        </details>
      )}

      {desktop ? (
        <>
          {progresso.fase === 'erro' && (
            <p className="aviso-erro" role="alert">
              {t('componentes.avisoVersao.falhou.texto', { erro: progresso.erro ?? '' })}
            </p>
          )}
          {erro && <p className="aviso-erro" role="alert">{erro}</p>}
          {andamento && <p className="aviso-ok" role="status">{textoFase(progresso)}</p>}
          {progresso.fase === 'instrucoes' && (
            <div role="status">
              <p>{textoInstrucoes(progresso.instrucoes)}</p>
              {progresso.instrucoes === 'instrucoes_dmg' && (
                <button type="button" className="botao-claro" onClick={() => void abrirInstalador()}>
                  {t('componentes.avisoVersao.abrirInstalador.texto')}</button>
              )}
            </div>
          )}
          {!andamento && progresso.fase !== 'instrucoes' && (
            <>
              <p className="texto-apoio">{t('componentes.avisoVersao.nadaSemClique.texto')}</p>
              <div className="linha-botoes">
                {estado.pode_atualizar ? (
                  <button type="button" className="botao-escuro" onClick={() => void atualizar()}>
                    {t('componentes.avisoVersao.atualizar.texto')}</button>
                ) : (
                  <span className="texto-apoio">{t('componentes.avisoVersao.semInstalador.texto')}</span>
                )}
                {estado.url_release && (
                  <a className="botao-claro" href={estado.url_release} target="_blank" rel="noreferrer">
                    {t('componentes.avisoVersao.verRelease.texto')}</a>
                )}
                <button
                  type="button"
                  className="botao-claro"
                  onClick={() => {
                    gravarDispensada(estado.versao_nova ?? '')
                    setDispensada(estado.versao_nova)
                  }}
                >
                  {t('componentes.avisoVersao.agoraNao.texto')}</button>
              </div>
            </>
          )}
        </>
      ) : (
        <>
          <p className="texto-apoio">{t('componentes.avisoVersao.docker.texto')}</p>
          <pre className="aviso-versao__comandos mono">{estado.comandos_docker.join('\n')}</pre>
          <div className="linha-botoes">
            {estado.url_release && (
              <a className="botao-claro" href={estado.url_release} target="_blank" rel="noreferrer">
                {t('componentes.avisoVersao.verRelease.texto')}</a>
            )}
            <button
              type="button"
              className="botao-claro"
              onClick={() => {
                gravarDispensada(estado.versao_nova ?? '')
                setDispensada(estado.versao_nova)
              }}
            >
              {t('componentes.avisoVersao.agoraNao.texto')}</button>
          </div>
        </>
      )}
    </section>
  )
}
