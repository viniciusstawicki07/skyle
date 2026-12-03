// SPDX-License-Identifier: AGPL-3.0-or-later
import { t } from '../../i18n/idioma.ts'
// Tempo das tarefas na aba Estatísticas (fase 15): partes do período, tempo ativo
// mediano por card e por agente, tokens por minuto ativo, tempo por modelo e esforço
// e as ferramentas que mais tomam tempo. Só números e nomes.

import type { LadoBenchmark, TempoProjeto, TokensPorMinuto } from '../../api/tipos.ts'
import { BarraTempo, FerramentasTempo, TempoPorComponente } from '../../componentes/BarraTempo.tsx'
import { PARTES_ATIVAS, duracao } from '../../util/tempoTarefas.ts'
import { NOME_AGENTE, porcentagem, tokensCurtos } from '../../util/uso.ts'

function PorMinuto({ valores }: { valores: TokensPorMinuto | null }) {
  if (!valores) return <span className="texto-apoio">{t("projeto.tempoEstatisticas.semTempoAtivoSuficiente.texto")}</span>
  return (
    <span className="mono">{t("frases.tempoEstatisticas.entradaNovaSaidaCacheLidoCacheCriado", { tokensCurtosentrada: tokensCurtos(valores.entrada), tokensCurtossaida: tokensCurtos(valores.saida), tokensCurtoscachelido: tokensCurtos(valores.cache_lido), tokensCurtoscachecriado: tokensCurtos(valores.cache_criado) })}</span>
  )
}

export function TempoDoPeriodo({ tempo }: { tempo: TempoProjeto }) {
  if (tempo.partes.ativo + tempo.partes.pausa === 0) {
    return <p className="texto-apoio">{t("projeto.tempoEstatisticas.nenhumTrechoDeTempoNoPeriodo.texto")}</p>
  }
  return (
    <div className="tempo-estatisticas">
      <BarraTempo partes={tempo.partes} rotulo={t("projeto.tempoEstatisticas.tempoDoProjetoNoPeriodo.texto")} />
      <p className="texto-apoio">{t("projeto.tempoEstatisticas.porAgenteEntramSomenteOsTrechosDeTempoRegistrados.texto")}</p>
      <dl className="tempo-estatisticas__medianas">
        <div>
          <dt>{t("projeto.tempoEstatisticas.tempoAtivoMedianoPorCard.texto")}</dt>
          <dd className="mono">
            {duracao(tempo.mediana_ativo_card)} <span className="texto-apoio">{t("frases.tempoEstatisticas.n", { ncards: tempo.n_cards })}</span>
          </dd>
        </div>
        {tempo.agentes.filter((agente) => agente.n > 0).map((agente) => (
          <div key={agente.agente}>
            <dt>{t("frases.tempoEstatisticas.porCard", { valor: NOME_AGENTE[agente.agente] })}</dt>
            <dd className="mono">
              {duracao(agente.mediana_ativo)} <span className="texto-apoio">{t("frases.tempoEstatisticas.n.n", { n: agente.n })}</span>
            </dd>
          </div>
        ))}
        <div className="tempo-estatisticas__largo">
          <dt>{t("projeto.tempoEstatisticas.tokensPorMinutoAtivo.texto")}</dt>
          <dd>
            <PorMinuto valores={tempo.por_minuto} />
          </dd>
        </div>
      </dl>
      <TempoPorComponente itens={tempo.por_componente} rotulo={t("projeto.tempoEstatisticas.tempoAtivoPorComponente.texto")} />
    </div>
  )
}

export function TempoPorModelo({ tempo }: { tempo: TempoProjeto }) {
  return (
    <div className="tempo-estatisticas">
      {tempo.modelos.length === 0 ? (
        <p className="texto-apoio">{t("projeto.tempoEstatisticas.nenhumModeloComTempoNoPeriodo.texto")}</p>
      ) : (
        <ul className="ferramentas-tempo" aria-label={t("projeto.tempoEstatisticas.tempoAtivoPorModeloEEsforco.texto")}>
          {tempo.modelos.map((item) => (
            <li key={`${item.agente}-${item.modelo}-${item.esforco}`}>
              <span className="ferramentas-tempo__nome">
                <span className={`etiqueta-agente etiqueta-agente--${item.agente}`}>{NOME_AGENTE[item.agente] ?? item.agente}</span>{' '}
                <span className="mono">{item.modelo ?? t("comum.semModelo.texto")}</span>
                {item.esforco && <span className="texto-apoio">{t("frases.tempoEstatisticas.esforco", { esforco: item.esforco })}</span>}
              </span>
              <span className="ferramentas-tempo__valor">{t("frases.tempoEstatisticas.modelo", { duracaoativo: duracao(item.partes.ativo), porcentagem: porcentagem(item.partes.ativo ? item.partes.modelo / item.partes.ativo : null) })}</span>
            </li>
          ))}
        </ul>
      )}
      <div className="rotulo-secao">{t("projeto.tempoEstatisticas.ferramentasQueMaisTomamTempo.texto")}</div>
      {tempo.ferramentas.length === 0 ? (
        <p className="texto-apoio">{t("projeto.tempoEstatisticas.nenhumaFerramentaNoPeriodo.texto")}</p>
      ) : (
        <FerramentasTempo ferramentas={tempo.ferramentas} rotulo={t("projeto.tempoEstatisticas.ferramentasPorTempoNoPeriodo.texto")} />
      )}
    </div>
  )
}

/** Divisão do tempo ativo de cada agente no benchmark: modelo, ferramentas e espera. */
export function DivisaoBenchmark({ lados }: { lados: LadoBenchmark[] }) {
  const comTempo = lados.filter((lado) => lado.mediana_minutos_ativos !== null && lado.mediana_minutos_ativos !== undefined)
  if (comTempo.length === 0) return null
  return (
    <div className="benchmark__metrica">
      <div className="benchmark__nome">{t("projeto.tempoEstatisticas.divisaoDoTempoAtivo.texto")}</div>
      {comTempo.map((lado) => {
        const fracoes = { modelo: lado.fracao_modelo ?? 0, ferramenta: lado.fracao_ferramenta ?? 0, usuario: lado.fracao_usuario ?? 0 }
        const texto = PARTES_ATIVAS.map((parte) => `${parte.nome} ${porcentagem(fracoes[parte.campo])}`).join(', ')
        return (
          <div key={lado.agente} className="benchmark__linha">
            <span className="benchmark__agente">{NOME_AGENTE[lado.agente]}</span>
            <span className="barra-tempo__trilho benchmark__divisao" role="img" aria-label={`${NOME_AGENTE[lado.agente]}: ${texto}`}>
              {PARTES_ATIVAS.map((parte) =>
                fracoes[parte.campo] > 0 ? (
                  <span key={parte.campo} className={`barra-tempo__parte ${parte.classe}`} style={{ width: `${fracoes[parte.campo] * 100}%` }} />
                ) : null,
              )}
            </span>
            <span className="mono benchmark__valor">
              {porcentagem(fracoes.modelo)} / {porcentagem(fracoes.ferramenta)} / {porcentagem(fracoes.usuario)}
            </span>
          </div>
        )
      })}
      <p className="texto-apoio">{t("projeto.tempoEstatisticas.modeloFerramentasEsperandoVoce.texto")}</p>
    </div>
  )
}
