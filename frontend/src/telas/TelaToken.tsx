// SPDX-License-Identifier: AGPL-3.0-or-later
import { Mensagem } from '../i18n/Mensagem.tsx'
import { t } from '../i18n/idioma.ts'
import { useState, type FormEvent } from 'react'
import simbolo from '../../../docs/marca/skyle-mark.svg'
import { tokenValido } from '../api/cliente.ts'

interface TelaTokenProps {
  aoEntrar: (token: string) => void
  aoEntrarDemo: () => void
}

export function TelaToken({ aoEntrar, aoEntrarDemo }: TelaTokenProps) {
  const [token, setToken] = useState('')
  const [estado, setEstado] = useState<'livre' | 'conferindo' | 'recusado' | 'falhou'>('livre')

  const enviar = async (evento: FormEvent) => {
    evento.preventDefault()
    const valor = token.trim()
    if (!valor) return
    setEstado('conferindo')
    try {
      if (await tokenValido(valor)) {
        aoEntrar(valor)
      } else {
        setEstado('recusado')
      }
    } catch {
      setEstado('falhou')
    }
  }

  return (
    <main className="tela-token">
      <form className="tela-token__cartao" onSubmit={enviar}>
        <img src={simbolo} alt="" width={72} height={72} />
        <h1 className="marca-nome marca-nome--grande">skyle</h1>
        <p className="tela-token__frase">{t("token.saibaOndeParouEmTodosOsProjetos.texto")}</p>
        <label className="tela-token__campo">
          <span>{t("comum.tokenDeAcesso.texto")}</span>
          <input
            type="password"
            autoComplete="current-password"
            value={token}
            onChange={(evento) => setToken(evento.target.value)}
            placeholder={t("token.coleOTokenAqui.texto")}
          />
        </label>
        <p className="texto-apoio"><Mensagem chave="frases.token.oSkyleGeraOTokenNaPrimeiraExecucao" parametros={{ codigo: <code>{t("comum.dockerComposeLogsSkyle.texto")}</code> }} /></p>
        {estado === 'recusado' && <p className="aviso-erro" role="alert">{t("token.tokenRecusadoPeloServidor.texto")}</p>}
        {estado === 'falhou' && (
          <p className="aviso-erro" role="alert">{t("comum.naoFoiPossivelFalarComOServidor.texto")}</p>
        )}
        <button type="submit" className="botao-escuro" disabled={estado === 'conferindo'}>
          {estado === 'conferindo' ? t("token.conferindo.texto") : t("token.entrar.texto")}
        </button>
        <button type="button" className="tela-token__demo" onClick={aoEntrarDemo}>
          {t("comum.explorarDemonstracao.texto")}</button>
      </form>
    </main>
  )
}
