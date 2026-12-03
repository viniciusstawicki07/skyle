// SPDX-License-Identifier: AGPL-3.0-or-later
import { t } from '../../i18n/idioma.ts'
// Sobre: versão, modo (desktop ou Docker), pastas, banco, licença, código-fonte e README.

import { useEffect, useState } from 'react'
import { api } from '../../api/cliente.ts'
import type { Sobre } from '../../api/tipos.ts'
import { useRecurso } from '../../api/useRecurso.ts'
import { ponteDesktop, type PonteDesktop } from '../../util/desktop.ts'

const buscarSobre = (_chave: string, sinal: AbortSignal): Promise<Sobre> => api.sobre(sinal)

function usePonte(ativa: boolean): PonteDesktop | null {
  const [ponte, setPonte] = useState<PonteDesktop | null>(null)
  useEffect(() => {
    if (!ativa) return
    let vivo = true
    void ponteDesktop(1500).then((encontrada) => {
      if (vivo) setPonte(encontrada)
    })
    return () => {
      vivo = false
    }
  }, [ativa])
  return ponte
}

export function SecaoSobre() {
  const [recurso] = useRecurso('sobre', buscarSobre)
  const desktop = recurso.estado === 'pronto' && recurso.dados.modo === 'desktop'
  const ponte = usePonte(desktop)
  if (recurso.estado === 'carregando') return <p className="texto-apoio">{t("comum.carregando.texto")}</p>
  if (recurso.estado === 'erro') return <p className="aviso-erro">{t("configuracoes.sobre.naoFoiPossivelLerAsInformacoesDoServidor.texto")}</p>
  const sobre = recurso.dados
  return (
    <dl className="sobre painel-branco">
      <div>
        <dt>{t("configuracoes.sobre.versaoDoSkyle.texto")}</dt>
        <dd className="mono">v{sobre.versao}</dd>
      </div>
      <div>
        <dt>{t("configuracoes.sobre.modo.rotulo")}</dt>
        <dd>{desktop ? t("configuracoes.sobre.modoDesktop.texto") : t("configuracoes.sobre.modoServidor.texto")}</dd>
      </div>
      <div>
        <dt>{t("configuracoes.sobre.pastaDeDados.rotulo")}</dt>
        <dd>
          <span className="mono">{sobre.pasta_dados}</span>
          {ponte && (
            <button type="button" className="botao-claro sobre__abrir" onClick={() => void ponte.abrir_pasta_de_dados()}>
              {t("configuracoes.sobre.abrirPasta.texto")}</button>
          )}
        </dd>
      </div>
      <div>
        <dt>{t("configuracoes.sobre.pastaRaizNoSeuComputador.texto")}</dt>
        <dd className="mono">{sobre.raiz_host ?? t("configuracoes.sobre.naoConfigurada.texto")}</dd>
      </div>
      {!desktop && (
        <div>
          <dt>{t("configuracoes.sobre.pastaRaizNoContainer.texto")}</dt>
          <dd className="mono">{sobre.raiz_container ?? t("configuracoes.sobre.naoMontada.texto")}</dd>
        </div>
      )}
      <div>
        <dt>{t("configuracoes.sobre.ultimaVerificacao.rotulo")}</dt>
        <dd>{sobre.verificado_em ? new Date(sobre.verificado_em).toLocaleString() : t("configuracoes.sobre.nuncaVerificou.texto")}</dd>
      </div>
      {sobre.url_release && (
        <div>
          <dt>{t("configuracoes.sobre.release.rotulo")}</dt>
          <dd>
            <a href={sobre.url_release} target="_blank" rel="noreferrer">{t("configuracoes.sobre.abrirRelease.texto")}</a>
          </dd>
        </div>
      )}
      <div>
        <dt>{t("configuracoes.sobre.bancoDeDados.texto")}</dt>
        <dd className="mono">{sobre.banco}</dd>
      </div>
      <div>
        <dt>{t("configuracoes.sobre.licenca.rotulo")}</dt>
        <dd>
          <a href={sobre.url_licenca ?? '/LICENSE'} target="_blank" rel="noreferrer">
            {t("configuracoes.sobre.licencaNome.texto")}</a>
          <span className="mono"> ({sobre.licenca ?? 'AGPL-3.0-or-later'})</span>
          <span className="texto-apoio sobre__nota">{t("configuracoes.sobre.licencaNota.texto")}</span>
          <span className="sobre__links">
            <a href={sobre.url_marca ?? '/TRADEMARKS.md'} target="_blank" rel="noreferrer">
              {t("configuracoes.sobre.marca.texto")}</a>
            <a href={sobre.url_avisos_terceiros ?? '/THIRD-PARTY-NOTICES.md'} target="_blank" rel="noreferrer">
              {t("configuracoes.sobre.avisosTerceiros.texto")}</a>
          </span>
        </dd>
      </div>
      <div>
        <dt>{t("configuracoes.sobre.codigoFonte.rotulo")}</dt>
        <dd>
          {sobre.url_codigo_fonte
            ? <a href={sobre.url_codigo_fonte} target="_blank" rel="noreferrer" className="mono">{sobre.url_codigo_fonte}</a>
            : <span className="texto-apoio">{t("configuracoes.sobre.codigoFonteSemRepositorio.texto")}</span>}
        </dd>
      </div>
      <div>
        <dt>{t("configuracoes.sobre.documentacao.texto")}</dt>
        <dd>
          <a href={sobre.readme} target="_blank" rel="noreferrer">
            {t("configuracoes.sobre.readmeInstalacaoEConfiguracaoDoMcp.texto")}</a>
        </dd>
      </div>
    </dl>
  )
}
