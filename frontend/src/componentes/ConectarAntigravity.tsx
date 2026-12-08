// SPDX-License-Identifier: AGPL-3.0-or-later
// Antigravity (Google): trecho do MCP para o arquivo global ~/.gemini/config/mcp_config.json.
// A documentação do Antigravity não prevê variável de ambiente nos cabeçalhos, então o trecho
// leva um marcador no lugar do token. O token nunca vai para o .agents/mcp_config.json do projeto.

import { useState } from 'react'
import { Mensagem } from '../i18n/Mensagem.tsx'
import { t } from '../i18n/idioma.ts'
import { configuracaoMcpAntigravity } from '../util/configuracaoHooks.ts'

export const ORIGEM_MCP = 'http://127.0.0.1:8420'
export const ARQUIVO_MCP_ANTIGRAVITY = '~/.gemini/config/mcp_config.json'
const ARQUIVO_MCP_PROJETO = '.agents/mcp_config.json'

export function ConectarAntigravity() {
  const [copiado, setCopiado] = useState(false)
  const [aviso, setAviso] = useState('')
  const texto = configuracaoMcpAntigravity(ORIGEM_MCP, t("componentes.conectarAntigravity.marcadorToken.texto"))
  const copiar = async () => {
    try {
      await navigator.clipboard.writeText(texto)
      setCopiado(true)
      setAviso(t("componentes.conectarAgentes.configuracaoDeCopiada.texto", { p0: t("comum.antigravity.texto") }))
    } catch {
      setCopiado(false)
      setAviso(t("componentes.conectarAgentes.selecioneOTrechoECopieComCtrlC.texto"))
    }
  }
  return (
    <section className="config-hooks painel-branco" aria-labelledby="antigravity-mcp-titulo">
      <div className="config-hooks__cabecalho">
        <div>
          <div className="rotulo-secao">{t("componentes.conectarAntigravity.rotulo.texto")}</div>
          <h3 id="antigravity-mcp-titulo" className="titulo-secao">{t("componentes.conectarAntigravity.titulo.texto")}</h3>
        </div>
        <span className="config-hooks__selo">{t("componentes.conectarAgentes.configuracaoGlobal.texto")}</span>
      </div>
      <p className="config-hooks__intro">
        <Mensagem chave="frases.conectarAntigravity.mescleNoArquivoGlobal" parametros={{ arquivo: <code>{ARQUIVO_MCP_ANTIGRAVITY}</code>, projeto: <code>{ARQUIVO_MCP_PROJETO}</code> }} />
      </p>
      <div className="config-hooks__trecho">
        <textarea aria-label={t("componentes.conectarAntigravity.trechoMcp.texto")} readOnly rows={10} value={texto} onFocus={(evento) => evento.currentTarget.select()} />
        <button type="button" className="botao-claro" onClick={() => void copiar()}>
          {copiado ? t("comum.copiado.texto") : t("comum.copiarConfiguracao.texto")}
        </button>
      </div>
      <p className="config-hooks__seguranca">
        <Mensagem chave="frases.conectarAntigravity.tokenNoArquivoGlobal" parametros={{ codigo: <code>SKYLE_TOKEN</code> }} />
      </p>
      <span className="sr-only" aria-live="polite">{aviso}</span>
    </section>
  )
}
