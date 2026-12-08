// SPDX-License-Identifier: AGPL-3.0-or-later
import { Mensagem } from '../../i18n/Mensagem.tsx'
import { t } from '../../i18n/idioma.ts'
// Agentes: status da conexão, hooks de presença e o script que os instala.

import { useState } from 'react'
import { ConectarAgentes } from '../../componentes/ConectarAgentes.tsx'
import { ConectarAntigravity } from '../../componentes/ConectarAntigravity.tsx'
import { CadastroAgentes, IntegracoesOpcionais } from '../../componentes/IntegracoesOpcionais.tsx'
import { sistemaPosix } from '../../util/configuracaoHooks.ts'

export const COMANDO_INSTALAR_HOOKS = '.\\scripts\\instalar-hooks-presenca.ps1'

export function SecaoAgentes() {
  const [copiado, setCopiado] = useState(false)
  const posix = sistemaPosix()
  const comando = posix ? 'sh scripts/instalar-hooks-presenca.sh' : COMANDO_INSTALAR_HOOKS
  const copiar = async () => {
    try {
      await navigator.clipboard.writeText(comando)
      setCopiado(true)
    } catch {
      setCopiado(false)
    }
  }
  return (
    <>
      <CadastroAgentes />
      <IntegracoesOpcionais />
      <ConectarAgentes />
      <ConectarAntigravity />
      <section className="config-hooks painel-branco" aria-labelledby="instalar-hooks-titulo">
        <div className="config-hooks__cabecalho">
          <div>
            <div className="rotulo-secao">{t("configuracoes.agentes.atalho.texto")}</div>
            <h3 id="instalar-hooks-titulo" className="titulo-secao">{t("configuracoes.agentes.instalarOsHooksPeloScript.texto")}</h3>
          </div>
          <span className="config-hooks__selo">{posix ? t('hooks.posix') : t("configuracoes.agentes.powershell.texto")}</span>
        </div>
        <p className="config-hooks__intro">
          {posix ? t('hooks.instalacaoPosix') : <><Mensagem chave="frases.agentes.naPastaDoSkyleEsteComandoMesclaOs" parametros={{ codigo: <code>{t("configuracoes.agentes.agenteClaude.texto")}</code>, codigo2: <code>{t("configuracoes.agentes.agenteCodex.texto")}</code>, codigo3: <code>{t("configuracoes.agentes.remover.texto")}</code>, codigo4: <code>{t("configuracoes.agentes.agenteTodos.texto")}</code>, codigo5: <code>{t("configuracoes.agentes.simular.texto")}</code> }} /></>}</p>
        <div className="token-acesso__copiar">
          <input
            className="mono"
            readOnly
            aria-label={t("configuracoes.agentes.comandoParaInstalarOsHooks.texto")}
            value={comando}
            onFocus={(evento) => evento.currentTarget.select()}
          />
          <button type="button" className="botao-claro" onClick={() => void copiar()}>
            {copiado ? t("comum.copiado.texto") : t("comum.copiar.texto")}
          </button>
        </div>
      </section>
    </>
  )
}
