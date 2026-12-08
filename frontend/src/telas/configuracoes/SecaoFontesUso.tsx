// SPDX-License-Identifier: AGPL-3.0-or-later
import { t, mensagensDinamicas, idiomaAtual } from '../../i18n/idioma.ts'
// Fontes de uso: de onde o Skyle lê os tokens dos agentes (transcritos do Claude
// Code, sessões do Codex e log do ai-memory), os tokens dos últimos 7 dias por agente,
// sempre separados por tipo, e a tabela de preços por modelo. Só números e metadados:
// nenhum texto das conversas.

import { useState } from 'react'
import { api } from '../../api/cliente.ts'
import type { FonteUso, FontesUso, TotalDoAgente } from '../../api/tipos.ts'
import { useRecurso } from '../../api/useRecurso.ts'
import { tempoRelativo } from '../../util/tempo.ts'
import { UsoPorProjeto } from './UsoPorProjeto.tsx'

const buscarFontes = (_chave: string, sinal: AbortSignal): Promise<FontesUso> => api.fontesDeUso(sinal)

const NOME_AGENTE: Record<string, string> = mensagensDinamicas(() => ({ claude: t("comum.claudeCode.texto"), codex: t("comum.codex.texto"), antigravity: t("comum.antigravity.texto"), 'ai-memory': 'ai-memory' }))
const numero = mensagensDinamicas(() => (new Intl.NumberFormat(idiomaAtual())))
const compacto = mensagensDinamicas(() => (new Intl.NumberFormat(idiomaAtual(), { notation: 'compact', maximumFractionDigits: 1 })))
const dolares = mensagensDinamicas(() => (new Intl.NumberFormat(idiomaAtual(), { style: 'currency', currency: 'USD', maximumFractionDigits: 2 })))

function CartaoFonte({ fonte, aoReimportar }: { fonte: FonteUso; aoReimportar: () => void }) {
  return (
    <article className="fonte-uso" aria-labelledby={`fonte-${fonte.fonte}`}>
      <div className="fonte-uso__topo">
        <h3 id={`fonte-${fonte.fonte}`} className="fonte-uso__nome">{fonte.nome}</h3>
        <span className={`etiqueta ${fonte.ligada ? 'etiqueta--ok' : 'etiqueta--neutra'}`}>
          {fonte.ligada ? t('comum.ligada') : t('comum.desligada')}
        </span>
      </div>
      {fonte.ligada ? (
        <dl className="fonte-uso__dados">
          <div>
            <dt>{t("configuracoes.fontesUso.ultimaLeitura.texto")}</dt>
            <dd>{fonte.lido_em ? tempoRelativo(fonte.lido_em) : t("configuracoes.fontesUso.aindaNaoLeu.texto")}</dd>
          </div>
          <div>
            <dt>{t("configuracoes.fontesUso.ultimoArquivoLido.texto")}</dt>
            <dd className="mono">{fonte.ultimo_arquivo ?? '—'}</dd>
          </div>
          <div>
            <dt>{t("configuracoes.fontesUso.sessoesImportadas.texto")}</dt>
            <dd>{numero.format(fonte.sessoes)}</dd>
          </div>
          <div>
            <dt>{fonte.tokens_disponiveis ? t("configuracoes.fontesUso.mensagensComUso.texto") : t("configuracoes.fontesUso.chamadasDeLlm.texto")}</dt>
            <dd>{numero.format(fonte.mensagens)}</dd>
          </div>
        </dl>
      ) : (
        <p className="texto-apoio">{t("frases.fontesUso.semAPastaMontadaAFonteFicaDesligada", { motivo: fonte.motivo })}</p>
      )}
      {!fonte.tokens_disponiveis && fonte.ligada && (
        <p className="texto-apoio">{t("configuracoes.fontesUso.estaVersaoRegistraSoAsChamadasDeConsolidacaoOs.texto")}</p>
      )}
      {fonte.erro && <p className="aviso-erro">{fonte.erro}</p>}
      {fonte.ligada && (
        <button type="button" className="botao-claro" onClick={aoReimportar}>
          {t("configuracoes.fontesUso.reimportar.texto")}</button>
      )}
    </article>
  )
}

/** Antigravity sem fonte de uso: o transcrito não traz modelo nem pasta (fase 28). */
function FonteAntigravity() {
  return (
    <article className="fonte-uso" aria-labelledby="fonte-antigravity">
      <div className="fonte-uso__topo">
        <h3 id="fonte-antigravity" className="fonte-uso__nome">{t("comum.antigravity.texto")}</h3>
        <span className="etiqueta etiqueta--neutra">{t("configuracoes.fontesUso.indisponivel.texto")}</span>
      </div>
      <p className="texto-apoio">{t("configuracoes.fontesUso.antigravitySemFonte.texto")}</p>
    </article>
  )
}

function TabelaAgentes({ dias, linhas }: { dias: number; linhas: TotalDoAgente[] }) {
  if (linhas.length === 0) return <p className="texto-apoio">{t("frases.fontesUso.nenhumUsoNosUltimosDias", { dias: dias })}</p>
  return (
    <table className="tabela-uso">
      <caption>{t("frases.fontesUso.ultimosDiasPorAgente", { dias: dias })}</caption>
      <thead>
        <tr>
          <th scope="col">{t("comum.agente.texto")}</th>
          <th scope="col">{t("comum.entradaNova.texto")}</th>
          <th scope="col">{t("comum.saida.texto")}</th>
          <th scope="col">{t("comum.raciocinioJaNaSaida.texto")}</th>
          <th scope="col">{t("comum.cacheLido.texto")}</th>
          <th scope="col">{t("comum.cacheCriado.texto")}</th>
          <th scope="col">{t("comum.custoEquivalenteEmApi.texto")}</th>
        </tr>
      </thead>
      <tbody>
        {linhas.map((linha) => (
          <tr key={linha.agente}>
            <th scope="row">{NOME_AGENTE[linha.agente] ?? linha.agente}</th>
            {linha.tokens_disponiveis ? (
              <>
                {(['entrada', 'saida', 'raciocinio', 'cache_lido', 'cache_criado'] as const).map((campo) => (
                  <td key={campo} title={numero.format(linha[campo])}>
                    {compacto.format(linha[campo])}
                  </td>
                ))}
              </>
            ) : (
              <td colSpan={5}>{t("frases.fontesUso.chamadasTokensIndisponiveis", { valor: numero.format(linha.mensagens) })}</td>
            )}
            <td>
              {linha.custo !== null ? dolares.format(linha.custo) : '—'}
              {linha.modelos_sem_preco.length > 0 && (
                <span className="tabela-uso__nota">{t("frases.fontesUso.semPrecoTokensForaDoCusto", { valor: linha.modelos_sem_preco.join(', '), valor2: compacto.format(linha.tokens_sem_preco) })}</span>
              )}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}

export function SecaoFontesUso() {
  const [fontes, recarregarFontes] = useRecurso('uso-fontes', buscarFontes)
  const [aviso, setAviso] = useState<string | null>(null)

  if (fontes.estado === 'carregando') return <p className="texto-apoio">{t("comum.carregando.texto")}</p>
  if (fontes.estado === 'erro') return <p className="aviso-erro">{t("configuracoes.fontesUso.naoFoiPossivelLerAsFontesDeUso.texto")}</p>
  const dados = fontes.dados

  const reimportar = async (fonte: FonteUso) => {
    try {
      await api.reimportarFonte(fonte.fonte)
      setAviso(t("configuracoes.fontesUso.reimportandoOHistoricoERelidoEmSegundoPlanoSem.texto", { p0: fonte.nome }))
      recarregarFontes()
    } catch (motivo) {
      setAviso(motivo instanceof Error ? motivo.message : t("configuracoes.fontesUso.naoFoiPossivelReimportar.texto"))
    }
  }

  return (
    <div className="fontes-uso painel-branco">
      <p className="texto-apoio">
        {t("configuracoes.fontesUso.oSkyleLeOsRegistrosQueOsAgentesJa.texto")}</p>
      {dados.coletando && <p className="texto-apoio" role="status">{t("configuracoes.fontesUso.lendoOsRegistros.texto")}</p>}
      {aviso && <p className="texto-apoio" role="status">{aviso}</p>}
      <div className="fontes-uso__lista">
        {dados.fontes.map((fonte) => (
          <CartaoFonte key={fonte.fonte} fonte={fonte} aoReimportar={() => void reimportar(fonte)} />
        ))}
        <FonteAntigravity />
      </div>
      <TabelaAgentes dias={dados.dias} linhas={dados.por_agente} />
      <UsoPorProjeto />
    </div>
  )
}
