// SPDX-License-Identifier: AGPL-3.0-or-later
import { t } from '../i18n/idioma.ts'
// Primeiro início do desktop sem dados: importar um backup do Skyle (pacote .zip,
// formato 1), preservando o token que os hooks e o MCP dos agentes já usam.

import { useState, type FormEvent } from 'react'
import { ErroDaApi, api, salvarToken } from '../api/cliente.ts'
import type { ResumoImportacao } from '../api/tipos.ts'
import { tokenDoDesktop } from '../util/desktop.ts'
import { ConfirmarPastas } from './ConfirmarPastas.tsx'

const TOKEN_NECESSARIO = 'token_necessario'
const SENHA_NECESSARIA = 'senha_necessaria'

interface ImportacaoDesktopProps {
  aoConcluir: () => void
}

export function ImportacaoDesktop({ aoConcluir }: ImportacaoDesktopProps) {
  const [arquivo, setArquivo] = useState<File | null>(null)
  const [senha, setSenha] = useState('')
  const [tokenAntigo, setTokenAntigo] = useState('')
  const [pedirSenha, setPedirSenha] = useState(false)
  const [pedirToken, setPedirToken] = useState(false)
  const [enviando, setEnviando] = useState(false)
  const [erro, setErro] = useState<string | null>(null)
  const [resumo, setResumo] = useState<ResumoImportacao | null>(null)
  const [pastasDecididas, setPastasDecididas] = useState(false)

  const enviar = async (evento: FormEvent) => {
    evento.preventDefault()
    if (!arquivo || enviando) return
    setEnviando(true)
    setErro(null)
    try {
      const resultado = await api.importarNoDesktop(arquivo, senha || undefined, tokenAntigo.trim() || undefined)
      // O token pode ter mudado para o do pacote (ou o antigo informado): a interface
      // passa a usar o que o aplicativo tem agora.
      const atual = await tokenDoDesktop()
      if (atual) salvarToken(atual)
      setResumo(resultado)
    } catch (motivo) {
      if (motivo instanceof ErroDaApi && motivo.message === TOKEN_NECESSARIO) {
        setPedirToken(true)
        setErro(t('desktop.importacao.precisaDoToken.texto'))
      } else if (motivo instanceof ErroDaApi && motivo.message === SENHA_NECESSARIA) {
        setPedirSenha(true)
        setErro(t('desktop.importacao.precisaDaSenha.texto'))
      } else {
        setErro(motivo instanceof Error ? motivo.message : t('desktop.importacao.falhou.texto'))
      }
    } finally {
      setEnviando(false)
    }
  }

  if (resumo) {
    return (
      <section className="importacao-desktop" aria-labelledby="importacao-concluida">
        <h2 id="importacao-concluida" className="titulo-secao">{t('desktop.importacao.concluida.titulo')}</h2>
        <dl className="importacao-desktop__resumo">
          <div><dt>{t('comum.workspaces.texto')}</dt><dd>{resumo.workspaces}</dd></div>
          <div><dt>{t('desktop.importacao.projetos.rotulo')}</dt><dd>{resumo.projetos}</dd></div>
          <div><dt>{t('desktop.importacao.cards.rotulo')}</dt><dd>{resumo.cards}</dd></div>
          <div><dt>{t('desktop.importacao.anexos.rotulo')}</dt><dd>{resumo.anexos}</dd></div>
        </dl>
        <p className="texto-apoio">{t('desktop.importacao.tokenPreservado.texto')}</p>
        {!pastasDecididas && Object.keys(resumo.pastas_sugeridas ?? {}).length > 0 && (
          <ConfirmarPastas sugeridas={resumo.pastas_sugeridas ?? {}} aoTerminar={() => setPastasDecididas(true)} />
        )}
        <h3 className="importacao-desktop__subtitulo">{t('desktop.importacao.desligarContainer.titulo')}</h3>
        <ol className="importacao-desktop__passos">
          <li>{t('desktop.importacao.passoPasta.texto')}</li>
          <li>{t('desktop.importacao.passoComando.texto')}<pre className="mono">{t('desktop.importacao.comando.texto')}</pre></li>
          <li>{t('desktop.importacao.passoSemVolume.texto')}</li>
          <li>{t('desktop.importacao.passoPastas.texto')}</li>
        </ol>
        <button type="button" className="botao-escuro" onClick={aoConcluir}>{t('desktop.importacao.abrirSkyle.texto')}</button>
      </section>
    )
  }

  return (
    <form className="importacao-desktop" onSubmit={enviar} aria-labelledby="importacao-titulo">
      <h2 id="importacao-titulo" className="titulo-secao">{t('desktop.importacao.titulo')}</h2>
      <p className="texto-apoio">{t('desktop.importacao.explicacao.texto')}</p>
      <label className="importacao-desktop__campo">
        {t('desktop.importacao.arquivo.rotulo')}
        <input
          type="file"
          accept=".zip,application/zip"
          onChange={(evento) => setArquivo(evento.target.files?.[0] ?? null)}
          disabled={enviando}
        />
      </label>
      {pedirSenha && (
        <label className="importacao-desktop__campo">
          {t('desktop.importacao.senha.rotulo')}
          <input type="password" autoComplete="off" value={senha} onChange={(evento) => setSenha(evento.target.value)} disabled={enviando} />
        </label>
      )}
      {pedirToken && (
        <label className="importacao-desktop__campo">
          {t('desktop.importacao.tokenAntigo.rotulo')}
          <input
            type="password"
            autoComplete="off"
            className="mono"
            value={tokenAntigo}
            onChange={(evento) => setTokenAntigo(evento.target.value)}
            disabled={enviando}
            aria-describedby="importacao-token-ajuda"
          />
          <span id="importacao-token-ajuda" className="texto-apoio">{t('desktop.importacao.tokenAntigo.ajuda')}</span>
        </label>
      )}
      {erro && <p className="aviso-erro" role="alert">{erro}</p>}
      <button type="submit" className="botao-escuro" disabled={!arquivo || enviando}>
        {enviando ? t('desktop.importacao.importando.texto') : t('desktop.importacao.importar.texto')}</button>
    </form>
  )
}
