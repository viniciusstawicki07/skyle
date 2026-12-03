// SPDX-License-Identifier: AGPL-3.0-or-later
import { Mensagem } from '../i18n/Mensagem.tsx'
import { t } from '../i18n/idioma.ts'
import { useState } from 'react'
import { api, salvarToken } from '../api/cliente.ts'
import { modoDemoAtivo } from '../api/demo.ts'
import { comandoVariavelToken } from '../util/token.ts'

type Estado =
  | { tipo: 'parado' }
  | { tipo: 'confirmando' }
  | { tipo: 'gerando' }
  | { tipo: 'gerado'; token: string }
  | { tipo: 'erro'; mensagem: string }

function LinhaCopiavel({ rotulo, valor, id }: { rotulo: string; valor: string; id: string }) {
  const [copiado, setCopiado] = useState(false)
  const copiar = async () => {
    try {
      await navigator.clipboard.writeText(valor)
      setCopiado(true)
    } catch {
      setCopiado(false)
    }
  }
  return (
    <div className="token-acesso__linha">
      <label htmlFor={id}>{rotulo}</label>
      <div className="token-acesso__copiar">
        <input id={id} className="mono" readOnly value={valor} onFocus={(evento) => evento.currentTarget.select()} />
        <button type="button" className="botao-claro" aria-label={t("componentes.tokenAcesso.copiar.texto", { p0: rotulo.toLowerCase() })} onClick={() => void copiar()}>
          {copiado ? t("comum.copiado.texto") : t("comum.copiar.texto")}
        </button>
      </div>
    </div>
  )
}

/** Troca o token de acesso. Configuração global: vale para todos os projetos. */
export function TokenAcesso() {
  const [estado, setEstado] = useState<Estado>({ tipo: 'parado' })
  const demo = modoDemoAtivo()

  const gerar = async () => {
    setEstado({ tipo: 'gerando' })
    try {
      const { token } = await api.rotacionarToken()
      // Este navegador passa a usar o token novo na próxima chamada, sem sair.
      salvarToken(token)
      setEstado({ tipo: 'gerado', token })
    } catch {
      setEstado({ tipo: 'erro', mensagem: t("componentes.tokenAcesso.naoFoiPossivelGerarOTokenOAtualContinua.texto") })
    }
  }

  return (
    <section className="token-acesso painel-branco" aria-label={t("componentes.tokenAcesso.rotacaoDoTokenDeAcesso.texto")}>
      <p className="config-hooks__intro">
        {t("componentes.tokenAcesso.oMesmoTokenProtegeAApiOMcpE.texto")}</p>

      {demo && <p className="config-hooks__ajuda">{t("comum.indisponivelNaDemonstracao.texto")}</p>}

      {!demo && (estado.tipo === 'parado' || estado.tipo === 'erro') && (
        <div className="linha-botoes">
          <button type="button" className="botao-vermelho" onClick={() => setEstado({ tipo: 'confirmando' })}>
            {t("componentes.tokenAcesso.gerarNovoToken.texto")}</button>
          {estado.tipo === 'erro' && <span className="aviso-erro" role="alert">{estado.mensagem}</span>}
        </div>
      )}

      {(estado.tipo === 'confirmando' || estado.tipo === 'gerando') && (
        <div className="token-acesso__confirmacao" role="alertdialog" aria-labelledby="token-acesso-aviso">
          <p id="token-acesso-aviso"><Mensagem chave="frases.tokenAcesso.paraAAPIOMCPEOsHooks" parametros={{ destaque: <strong>{t("componentes.tokenAcesso.oTokenAtualDeixaDeFuncionarNaHora.texto")}</strong>, codigo: <code>SKYLE_TOKEN</code> }} /></p>
          <div className="linha-botoes">
            <button type="button" className="botao-escuro" disabled={estado.tipo === 'gerando'} onClick={() => void gerar()}>
              {estado.tipo === 'gerando' ? t("componentes.tokenAcesso.gerando.texto") : t("componentes.tokenAcesso.gerarEInvalidarOAtual.texto")}
            </button>
            <button
              type="button"
              className="botao-claro"
              disabled={estado.tipo === 'gerando'}
              onClick={() => setEstado({ tipo: 'parado' })}
            >
              {t("comum.cancelar.texto")}</button>
          </div>
        </div>
      )}

      {estado.tipo === 'gerado' && (
        <div className="token-acesso__novo">
          <p className="aviso-ok" role="status">
            {t("componentes.tokenAcesso.tokenNovoGeradoEleApareceSoAgoraCopieAntes.texto")}</p>
          <LinhaCopiavel id="token-acesso-valor" rotulo={t("componentes.tokenAcesso.tokenNovo.texto")} valor={estado.token} />
          <LinhaCopiavel
            id="token-acesso-comando"
            rotulo={t("componentes.tokenAcesso.comandoParaAtualizarAVariavelPowershell.texto")}
            valor={comandoVariavelToken(estado.token)}
          />
          <p className="config-hooks__intro">
            {t("componentes.tokenAcesso.depoisDeRodarOComandoReinicieClaudeCodeE.texto")}</p>
          <div className="linha-botoes">
            <button type="button" className="botao-claro" onClick={() => setEstado({ tipo: 'parado' })}>
              {t("componentes.tokenAcesso.jaCopieiEsconder.texto")}</button>
          </div>
        </div>
      )}
    </section>
  )
}
