// SPDX-License-Identifier: AGPL-3.0-or-later
import { t, mensagensDinamicas } from '../../i18n/idioma.ts'
// Integrações git: token pessoal do GitHub e do GitLab, para a aba Commits dos
// projetos só com repositório. O token nunca volta do servidor: a tela mostra
// só os 4 últimos caracteres e limpa o campo depois de salvar.

import { useState } from 'react'
import { api } from '../../api/cliente.ts'
import { modoDemoAtivo } from '../../api/demo.ts'
import type { Integracao, Integracoes, ProvedorGit } from '../../api/tipos.ts'
import { useRecurso } from '../../api/useRecurso.ts'
import { useFormularioConfiguracao } from './EdicaoConfiguracoes.tsx'

const buscar = (_chave: string, sinal: AbortSignal): Promise<Integracoes> => api.integracoes(sinal)

const PROVEDORES: Record<ProvedorGit, { nome: string; dica: string }> = mensagensDinamicas(() => ({
  github: {
    nome: 'GitHub',
    dica: t("configuracoes.integracoes.useUmTokenFineGrainedSoDeLeituraAcesso.texto"),
  },
  gitlab: {
    nome: 'GitLab',
    dica: t("configuracoes.integracoes.useUmTokenPessoalSoDeLeituraComO.texto"),
  },
}))

function enderecoValido(valor: string): boolean {
  try {
    const url = new URL(valor)
    return url.protocol === 'https:' || url.protocol === 'http:'
  } catch {
    return false
  }
}

type Situacao = { tipo: 'livre' } | { tipo: 'ocupado' } | { tipo: 'ok' | 'erro'; mensagem: string }

function CartaoProvedor({
  provedor,
  dados,
  aoMudar,
}: {
  provedor: ProvedorGit
  dados: Integracao
  aoMudar: (novos: Integracoes) => void
}) {
  const { nome, dica } = PROVEDORES[provedor]
  const [token, setToken] = useState('')
  const [instancia, setInstancia] = useState(dados.url ?? 'https://gitlab.com')
  const [situacao, setSituacao] = useState<Situacao>({ tipo: 'livre' })
  const [conexao, setConexao] = useState<'nao-verificada' | 'conectado' | 'erro'>('nao-verificada')
  const [confirmandoRemocao, setConfirmandoRemocao] = useState(false)
  const demo = modoDemoAtivo()
  const ocupado = situacao.tipo === 'ocupado'
  const enderecoMudou = provedor === 'gitlab' && instancia.trim() !== (dados.url ?? 'https://gitlab.com')
  const instanciaValida = provedor !== 'gitlab' || enderecoValido(instancia.trim())
  const alterado = Boolean(token.trim()) || (provedor === 'gitlab' && instancia.trim() !== (dados.url ?? 'https://gitlab.com'))
  const formularioValido = token.trim().length >= 8 && instanciaValida && !ocupado && !confirmandoRemocao

  const executar = async (acao: () => Promise<string | null>) => {
    setSituacao({ tipo: 'ocupado' })
    try {
      const mensagem = await acao()
      setSituacao(mensagem ? { tipo: 'ok', mensagem } : { tipo: 'livre' })
    } catch (motivo) {
      setSituacao({ tipo: 'erro', mensagem: motivo instanceof Error ? motivo.message : t("comum.naoFoiPossivelConcluir.texto") })
    }
  }

  const salvar = async (): Promise<boolean> => {
    if (!token.trim() || !instanciaValida || ocupado || confirmandoRemocao) return false
    setSituacao({ tipo: 'ocupado' })
    try {
      const campos = provedor === 'gitlab' ? { token: token.trim(), url: instancia.trim() } : { token: token.trim() }
      aoMudar(await api.salvarIntegracao(provedor, campos))
      setToken('')
      setConexao('nao-verificada')
      setSituacao({ tipo: 'ok', mensagem: t("configuracoes.integracoes.tokenSalvo.texto") })
      return true
    } catch (motivo) {
      setSituacao({ tipo: 'erro', mensagem: motivo instanceof Error ? motivo.message : t("comum.naoFoiPossivelSalvar.texto") })
      return false
    }
  }
  const salvandoGeral = useFormularioConfiguracao(`integracao-${provedor}`, alterado, formularioValido, salvar)

  const testar = () =>
    void executar(async () => {
      try {
        const resultado = await api.testarIntegracao(provedor)
        if (!resultado.ok) throw new Error(resultado.mensagem)
        setConexao('conectado')
        return t("configuracoes.integracoes.conexaoOk.texto", { p0: resultado.mensagem })
      } catch (motivo) {
        setConexao('erro')
        throw motivo
      }
    })

  const remover = () =>
    void executar(async () => {
      aoMudar(await api.removerIntegracao(provedor))
      setConexao('nao-verificada')
      setConfirmandoRemocao(false)
      return t("configuracoes.integracoes.tokenRemovido.texto")
    })

  return (
    <section className="integracao formulario" role="group" aria-labelledby={`integracao-${provedor}`}>
      <div className="integracao__topo">
        <h3 id={`integracao-${provedor}`} className="integracao__nome">{nome}</h3>
        <span className={`etiqueta ${conexao === 'conectado' ? 'etiqueta--ok' : conexao === 'erro' ? 'etiqueta--erro' : 'etiqueta--neutra'}`}>
          {conexao === 'conectado' ? t('comum.conectado') : conexao === 'erro' ? t("configuracoes.integracoes.erroDeConexao.texto") : t("configuracoes.integracoes.conexaoNaoTestadaNestaTela.texto")}
        </span>
      </div>
      <p className="texto-apoio">{t("frases.integracoes.estaIndicacaoDeConexaoSoMudaAposTestar", { valor: dados.configurado ? t("configuracoes.integracoes.tokenSalvoFinal.texto", { p0: dados.final }) : t("configuracoes.integracoes.nenhumTokenSalvo.texto") })}</p>
      <p className="config-hooks__intro">{dica}</p>
      {provedor === 'gitlab' && (
        <label>
          {t("configuracoes.integracoes.enderecoDaInstancia.texto")}<input
            className="mono"
            value={instancia}
            onChange={(evento) => setInstancia(evento.target.value)}
            placeholder={t("configuracoes.integracoes.httpsGitlabCom.texto")}
            spellCheck={false}
            autoCapitalize="off"
            aria-invalid={!instanciaValida}
            disabled={demo || salvandoGeral || confirmandoRemocao}
          />
          {!instanciaValida && <span className="texto-apoio">{t("configuracoes.integracoes.informeUmEnderecoValidoIncluindoHttpOuHttps.texto")}</span>}
          {enderecoMudou && !token.trim() && <span className="texto-apoio">{t("configuracoes.integracoes.paraSalvarOutroEnderecoInformeTambemUmTokenDo.texto")}</span>}
        </label>
      )}
      <label>
        {dados.configurado ? t("configuracoes.integracoes.trocarOTokenDo.texto", { p0: nome }) : t("configuracoes.integracoes.tokenDo.texto", { p0: nome })}
        <input
          className="mono"
          type="password"
          autoComplete="off"
          spellCheck={false}
          value={token}
          onChange={(evento) => setToken(evento.target.value)}
          placeholder={dados.configurado ? t("configuracoes.integracoes.informeSomenteParaTrocarOToken.texto") : t("configuracoes.integracoes.coleOTokenAqui.texto")}
          disabled={demo || salvandoGeral || confirmandoRemocao}
          minLength={8}
        />
      </label>
      <div className="linha-botoes">
        <button type="button" className="botao-claro" disabled={demo || ocupado || salvandoGeral || !dados.configurado} onClick={testar}>
          {t("configuracoes.integracoes.testarConexao.texto")}</button>
      </div>
      {situacao.tipo === 'ok' && <p className="aviso-ok" role="status">{situacao.mensagem}</p>}
      {situacao.tipo === 'erro' && <p className="aviso-erro" role="alert">{situacao.mensagem}</p>}
      <section className="integracao__cuidado" aria-label={t("configuracoes.integracoes.zonaDeCuidadoDo.texto", { p0: nome })}>
        <h4>{t("comum.zonaDeCuidado.texto")}</h4>
        <p className="texto-apoio">{t("configuracoes.integracoes.removerOTokenImpedeNovasConsultasDeRepositoriosPelo.texto")}</p>
        {!confirmandoRemocao ? (
        <button type="button" className="botao-vermelho" disabled={demo || ocupado || salvandoGeral || alterado || !dados.configurado} onClick={() => setConfirmandoRemocao(true)}>
            {t("configuracoes.integracoes.removerToken.texto")}</button>
        ) : (
          <div className="integracao__confirmar" role="alertdialog" aria-label={t("configuracoes.integracoes.confirmarRemocaoDoTokenDo.texto", { p0: nome })}>
            <p>{t("frases.integracoes.removerOTokenDoOsRepositoriosDesseProvedor", { nome: nome })}</p>
            <div className="linha-botoes">
              <button type="button" className="botao-vermelho" disabled={ocupado || salvandoGeral} onClick={remover}>{t("comum.confirmarRemocao.texto")}</button>
              <button type="button" className="botao-claro" disabled={ocupado || salvandoGeral} onClick={() => setConfirmandoRemocao(false)}>{t("comum.cancelar.texto")}</button>
            </div>
          </div>
        )}
      </section>
    </section>
  )
}

export function SecaoIntegracoes({ provedor }: { provedor: ProvedorGit }) {
  const [recurso] = useRecurso('integracoes', buscar)
  const [atual, setAtual] = useState<Integracoes | null>(null)

  if (recurso.estado === 'carregando') return <p className="texto-apoio">{t("comum.carregando.texto")}</p>
  if (recurso.estado === 'erro') return <p className="aviso-erro">{t("configuracoes.integracoes.naoFoiPossivelLerAsIntegracoes.texto")}</p>
  const dados = atual ?? recurso.dados

  return (
    <div className="integracoes">
      <p className="config-hooks__intro">
        {t("configuracoes.integracoes.projetosSoComRepositorioLeemOsCommitsPelaApi.texto")}</p>
      {modoDemoAtivo() && <p className="config-hooks__ajuda">{t("comum.indisponivelNaDemonstracao.texto")}</p>}
      <CartaoProvedor provedor={provedor} dados={dados[provedor]} aoMudar={setAtual} />
    </div>
  )
}
