// SPDX-License-Identifier: AGPL-3.0-or-later
import { Mensagem } from '../i18n/Mensagem.tsx'
import { t } from '../i18n/idioma.ts'
import { useEffect, useState, type FormEvent } from 'react'
import simbolo from '../../../docs/marca/skyle-mark.svg'
import { CORES_WORKSPACE } from '../util/workspaces.ts'
import { modoDoServidor } from '../util/desktop.ts'
import { ImportacaoDesktop } from './ImportacaoDesktop.tsx'


const CONFIG_CLAUDE =
  t("componentes.primeiroAcesso.claudeMcpAddTransportHttpScopeUserSkyleHttp.texto")
const CONFIG_CODEX = t("componentes.primeiroAcesso.mcpServersSkyleUrlHttpMcpBearerTokenEnv.texto")

interface PrimeiroAcessoProps {
  etapa: 'workspace' | 'mcp'
  token: string | null
  aoCriarWorkspace: (nome: string, cor: string) => Promise<void>
  aoConcluir: () => void
}

export function PrimeiroAcesso({ etapa, token, aoCriarWorkspace, aoConcluir }: PrimeiroAcessoProps) {
  // Na versão desktop, o primeiro início também oferece importar um backup do Docker.
  const [desktop, setDesktop] = useState(false)
  useEffect(() => {
    if (etapa !== 'workspace') return
    let ativo = true
    void modoDoServidor().then((modo) => {
      if (ativo) setDesktop(modo === 'desktop')
    })
    return () => {
      ativo = false
    }
  }, [etapa])
  const [nome, setNome] = useState('')
  const [cor, setCor] = useState<string>(CORES_WORKSPACE[0].valor)
  const [mostrarToken, setMostrarToken] = useState(false)
  const [enviando, setEnviando] = useState(false)
  const [erro, setErro] = useState<string | null>(null)
  const [copiado, setCopiado] = useState<string | null>(null)

  const enviar = async (evento: FormEvent) => {
    evento.preventDefault()
    const nomeLimpo = nome.trim()
    if (!nomeLimpo || enviando) return
    setEnviando(true)
    setErro(null)
    try {
      await aoCriarWorkspace(nomeLimpo, cor)
    } catch (motivo) {
      setErro(motivo instanceof Error ? motivo.message : t("componentes.primeiroAcesso.naoFoiPossivelCriarOWorkspace.texto"))
    } finally {
      setEnviando(false)
    }
  }

  const copiar = async (conteudo: string, item: string) => {
    try {
      await navigator.clipboard.writeText(conteudo)
      setCopiado(item)
    } catch {
      setCopiado(null)
    }
  }

  return (
    <section className="primeiro-acesso painel-branco" aria-labelledby="primeiro-acesso-titulo">
      <div className="primeiro-acesso__marca" aria-hidden="true">
        <img className="primeiro-acesso__simbolo" src={simbolo} alt="" width={44} height={44} />
        <span className="primeiro-acesso__passo">{etapa === 'workspace' ? t("componentes.primeiroAcesso.de.texto") : t("componentes.primeiroAcesso.de.rotulo")}</span>
      </div>

      {etapa === 'workspace' ? (
        <>
          <p className="rotulo-secao">{t("componentes.primeiroAcesso.primeirosPassos.texto")}</p>
          <h1 className="titulo-secao" id="primeiro-acesso-titulo">{t("componentes.primeiroAcesso.crieSeuPrimeiroWorkspace.texto")}</h1>
          <p className="primeiro-acesso__apoio">
            {t("componentes.primeiroAcesso.workspacesAgrupamProjetosNoArquipelagoVocePodeMudarO.texto")}</p>
          <form className="primeiro-acesso__formulario" onSubmit={enviar}>
            <label htmlFor="primeiro-workspace-nome">{t("componentes.primeiroAcesso.nomeDoWorkspace.texto")}</label>
            <input
              id="primeiro-workspace-nome"
              autoComplete="organization"
              maxLength={80}
              value={nome}
              onChange={(evento) => setNome(evento.target.value)}
              placeholder={t("componentes.primeiroAcesso.porExemploPessoal.texto")}
              required
            />
            <fieldset className="primeiro-acesso__cores">
              <legend>{t("componentes.primeiroAcesso.corDeIdentificacao.texto")}</legend>
              {CORES_WORKSPACE.map((item) => (
                <label key={item.valor} className={cor === item.valor ? 'primeiro-acesso__cor primeiro-acesso__cor--ativa' : 'primeiro-acesso__cor'}>
                  <input
                    type="radio"
                    name="workspace-cor"
                    value={item.valor}
                    checked={cor === item.valor}
                    onChange={() => setCor(item.valor)}
                  />
                  <span className="primeiro-acesso__amostra" style={{ background: item.valor }} aria-hidden="true" />
                  {item.nome}
                </label>
              ))}
            </fieldset>
            {erro && <p className="aviso-erro" role="alert">{erro}</p>}
            <button type="submit" className="botao-escuro" disabled={enviando || !nome.trim()}>
              {enviando ? t("componentes.primeiroAcesso.criando.texto") : t("comum.criarWorkspace.texto")}
            </button>
          </form>
          {desktop && (
            <div className="primeiro-acesso__importar">
              <p className="rotulo-secao">{t("desktop.importacao.vindoDoDocker.texto")}</p>
              <ImportacaoDesktop aoConcluir={() => window.location.assign('/')} />
            </div>
          )}
        </>
      ) : (
        <>
          <p className="rotulo-secao">{t("componentes.primeiroAcesso.workspacePronto.texto")}</p>
          <h1 className="titulo-secao" id="primeiro-acesso-titulo">{t("componentes.primeiroAcesso.conecteClaudeCodeECodex.texto")}</h1>
          <p className="primeiro-acesso__apoio"><Mensagem chave="frases.primeiroAcesso.guardeEsteTokenNaVariavelDeAmbienteE" parametros={{ codigo: <code>SKYLE_TOKEN</code> }} /></p>
          {token ? (
            <div className="primeiro-acesso__token">
              <label htmlFor="primeiro-acesso-token">{t("componentes.primeiroAcesso.tokenAutenticado.texto")}</label>
              <div className="primeiro-acesso__token-linha">
                <input
                  id="primeiro-acesso-token"
                  type={mostrarToken ? 'text' : 'password'}
                  value={token}
                  readOnly
                  autoComplete="off"
                />
                <button type="button" className="botao-claro" aria-pressed={mostrarToken} onClick={() => setMostrarToken(!mostrarToken)}>
                  {mostrarToken ? t("componentes.primeiroAcesso.ocultar.texto") : t("componentes.primeiroAcesso.mostrar.texto")}
                </button>
              </div>
            </div>
          ) : (
            <p className="texto-apoio"><Mensagem chave="frases.primeiroAcesso.consulteOTokenEm" parametros={{ codigo: <code>{t("comum.dockerComposeLogsSkyle.texto")}</code> }} /></p>
          )}
          <div className="primeiro-acesso__configuracoes">
            <section aria-labelledby="primeiro-acesso-claude">
              <div className="primeiro-acesso__config-cabecalho">
                <h2 id="primeiro-acesso-claude">Claude Code</h2>
                <button type="button" className="botao-claro" onClick={() => void copiar(CONFIG_CLAUDE, 'claude')}>
                  {copiado === 'claude' ? t("comum.copiado.texto") : t("componentes.primeiroAcesso.copiarComando.texto")}
                </button>
              </div>
              <pre className="bloco-codigo"><code>{CONFIG_CLAUDE}</code></pre>
            </section>
            <section aria-labelledby="primeiro-acesso-codex">
              <div className="primeiro-acesso__config-cabecalho">
                <h2 id="primeiro-acesso-codex">Codex</h2>
                <button type="button" className="botao-claro" onClick={() => void copiar(CONFIG_CODEX, 'codex')}>
                  {copiado === 'codex' ? t("comum.copiado.texto") : t("comum.copiarConfiguracao.texto")}
                </button>
              </div>
              <pre className="bloco-codigo"><code>{CONFIG_CODEX}</code></pre>
            </section>
          </div>
          <p className="primeiro-acesso__seguranca"><Mensagem chave="frases.primeiroAcesso.oSkyleSoAceitaConexoesLocaisEmMantenha" parametros={{ codigo: <code>127.0.0.1:8420</code> }} /></p>
          <button type="button" className="botao-escuro" onClick={aoConcluir}>{t("componentes.primeiroAcesso.irParaOPainel.texto")}</button>
        </>
      )}
    </section>
  )
}
