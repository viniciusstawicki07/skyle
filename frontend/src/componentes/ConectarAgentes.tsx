// SPDX-License-Identifier: AGPL-3.0-or-later
import { Mensagem } from '../i18n/Mensagem.tsx'
import { t } from '../i18n/idioma.ts'
import { useState } from 'react'
import { StatusAgentes } from './StatusAgentes.tsx'
import { CAMINHO_EXEMPLO_HOOK, CAMINHO_EXEMPLO_POSIX, sistemaPosix, caminhoHookValido, configuracoesHooks } from '../util/configuracaoHooks.ts'

function TrechoConfiguracao({
  nome,
  caminhoArquivo,
  texto,
  orientacao,
  copiado,
  aoCopiar,
}: {
  nome: string
  caminhoArquivo: string
  texto: string
  orientacao?: string
  copiado: boolean
  aoCopiar: () => void
}) {
  return (
    <details className="config-hooks__cliente">
      <summary>
        <span className="config-hooks__cliente-nome">{nome}</span>
        <span className="config-hooks__cliente-caminho mono">{caminhoArquivo}</span>
      </summary>
      <div className="config-hooks__trecho">
        <p>{orientacao ?? t("componentes.conectarAgentes.mescleEsteObjetoNoArquivoExistenteMantenhaOsHooks.texto")}</p>
        <textarea aria-label={t("componentes.conectarAgentes.trechoDeHooksPara.texto", { p0: nome })} readOnly rows={9} value={texto} onFocus={(evento) => evento.currentTarget.select()} />
        <button type="button" className="botao-claro" onClick={aoCopiar}>
          {copiado ? t("comum.copiado.texto") : t("comum.copiarConfiguracao.texto")}
        </button>
      </div>
    </details>
  )
}

type Cliente = 'claude' | 'codex' | 'antigravity'

function nomeCliente(cliente: Cliente): string {
  if (cliente === 'claude') return t("comum.claudeCode.texto")
  return cliente === 'codex' ? t("comum.codex.texto") : t("comum.antigravity.texto")
}

/** Instruções globais: copiar e mesclar não altera arquivos do usuário. */
export function ConectarAgentes() {
  const exemplo = sistemaPosix() ? CAMINHO_EXEMPLO_POSIX : CAMINHO_EXEMPLO_HOOK
  const [caminho, setCaminho] = useState(exemplo)
  const [copiado, setCopiado] = useState<Cliente | null>(null)
  const [aviso, setAviso] = useState('')
  const valido = caminhoHookValido(caminho) && caminho.trim() !== exemplo
  const configuracoes = valido ? configuracoesHooks(caminho) : null

  const copiar = async (cliente: Cliente) => {
    if (!configuracoes) return
    try {
      await navigator.clipboard.writeText(configuracoes[cliente])
      setCopiado(cliente)
      setAviso(t("componentes.conectarAgentes.configuracaoDeCopiada.texto", { p0: nomeCliente(cliente) }))
    } catch {
      setCopiado(null)
      setAviso(t("componentes.conectarAgentes.selecioneOTrechoECopieComCtrlC.texto"))
    }
  }

  return (
    <section className="config-hooks painel-branco" aria-labelledby="config-hooks-titulo">
      <div className="config-hooks__cabecalho">
        <div>
          <div className="rotulo-secao">{t("componentes.conectarAgentes.sinaisOpcionaisDeAtividade.texto")}</div>
          <h3 id="config-hooks-titulo" className="titulo-secao">{t("componentes.conectarAgentes.conectarClaudeCodeECodex.texto")}</h3>
        </div>
        <span className="config-hooks__selo">{t("componentes.conectarAgentes.configuracaoGlobal.texto")}</span>
      </div>
      <StatusAgentes variante="painel" />
      <p className="config-hooks__intro">
        {t("componentes.conectarAgentes.osHooksMostramAtividadeRecenteNasIlhasENos.texto")}</p>
      <label className="config-hooks__campo">
        {t("componentes.conectarAgentes.caminhoAbsolutoDoScriptVersionado.texto")}<input
          className="mono"
          value={caminho}
          onChange={(evento) => {
            setCaminho(evento.target.value)
            setCopiado(null)
            setAviso('')
          }}
          spellCheck={false}
          autoCapitalize="off"
        />
        <span className="texto-apoio">
          {t("componentes.conectarAgentes.troqueOExemploPelaLocalizacaoRealDoRepositorioO.texto")}</span>
      </label>
      <ol className="config-hooks__passos">
        <li><Mensagem chave="frases.conectarAgentes.definaNasVariaveisDeAmbienteDoUsuarioE" parametros={{ codigo: <code>SKYLE_TOKEN</code> }} /></li>
        <li>{t("componentes.conectarAgentes.copieOScriptParaUmLocalEstavelEInforme.texto")}</li>
        <li>{t("componentes.conectarAgentes.mescleOTrechoEscolhidoNoArquivoGlobalCorrespondenteNao.texto")}</li>
      </ol>
      {!valido && <p className="config-hooks__ajuda">{t("componentes.conectarAgentes.informeUmCaminhoAbsolutoValidoAntesDeCopiarA.texto")}</p>}
      {configuracoes && (
        <div className="config-hooks__clientes">
          <TrechoConfiguracao
            nome={t("comum.claudeCode.texto")}
            caminhoArquivo="~/.claude/settings.json"
            texto={configuracoes.claude}
            copiado={copiado === 'claude'}
            aoCopiar={() => void copiar('claude')}
          />
          <TrechoConfiguracao
            nome={t("comum.codex.texto")}
            caminhoArquivo="~/.codex/hooks.json"
            texto={configuracoes.codex}
            orientacao={t('hooks.orientacao')}
            copiado={copiado === 'codex'}
            aoCopiar={() => void copiar('codex')}
          />
          <TrechoConfiguracao
            nome={t("comum.antigravity.texto")}
            caminhoArquivo="~/.gemini/config/hooks.json"
            texto={configuracoes.antigravity}
            orientacao={t("componentes.conectarAgentes.orientacaoAntigravity.texto")}
            copiado={copiado === 'antigravity'}
            aoCopiar={() => void copiar('antigravity')}
          />
        </div>
      )}
      <span className="sr-only" aria-live="polite">{aviso}</span>
      <p className="config-hooks__seguranca"><Mensagem chave="frases.conectarAgentes.oTokenNuncaEntraNoTrechoDeConfiguracao" parametros={{ codigo: <code>SKYLE_TOKEN</code> }} /></p>
    </section>
  )
}
