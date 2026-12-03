// SPDX-License-Identifier: AGPL-3.0-or-later
import { t, idiomaAtual, mensagensDinamicas } from '../../i18n/idioma.ts'
// Insights de uso (fase 14): limiares das regras, com o padrão documentado de cada
// um, e os tipos ignorados por projeto, que podem voltar a aparecer.

import { useState } from 'react'
import { api } from '../../api/cliente.ts'
import type { InsightIgnorado, LimiarInsight } from '../../api/tipos.ts'
import { useRecurso } from '../../api/useRecurso.ts'
import { useFormularioConfiguracao, useSalvamentoConfiguracoes } from './EdicaoConfiguracoes.tsx'

const buscarLimiares = (_chave: string, sinal: AbortSignal): Promise<LimiarInsight[]> => api.limiaresDeInsights(sinal)
const buscarIgnorados = (_chave: string, sinal: AbortSignal): Promise<InsightIgnorado[]> => api.insightsIgnorados(sinal)
const numero = mensagensDinamicas(() => (new Intl.NumberFormat(idiomaAtual(), { maximumFractionDigits: 2 })))

function FormularioLimiares({ limiares, aoSalvar }: { limiares: LimiarInsight[]; aoSalvar: () => void }) {
  const iniciais = () => Object.fromEntries(limiares.map((limiar) => [limiar.chave, String(limiar.valor)]))
  const [valores, setValores] = useState<Record<string, string>>(iniciais)
  const [base, setBase] = useState<Record<string, string>>(iniciais)
  const [salvando, setSalvando] = useState(false)
  const [erro, setErro] = useState<string | null>(null)
  const alterado = limiares.some((limiar) => valores[limiar.chave] !== base[limiar.chave])
  const convertidos = Object.fromEntries(
    Object.entries(valores).map(([chave, texto]) => [chave, Number(texto.replace(',', '.'))]),
  )
  const valido = Object.values(convertidos).every((valor) => Number.isFinite(valor) && valor > 0)

  const salvar = async (): Promise<boolean> => {
    if (!valido) {
      setErro(t("configuracoes.insights.cadaLimiarPrecisaSerUmNumeroMaiorQueZero.texto"))
      return false
    }
    setSalvando(true)
    setErro(null)
    try {
      await api.salvarLimiaresDeInsights(convertidos)
      const novosValores = Object.fromEntries(Object.entries(convertidos).map(([chave, valor]) => [chave, String(valor)]))
      setBase(novosValores)
      setValores(novosValores)
      aoSalvar()
      return true
    } catch (falha) {
      setErro(falha instanceof Error ? falha.message : t("comum.naoFoiPossivelSalvar.texto"))
      return false
    } finally {
      setSalvando(false)
    }
  }
  const salvandoGeral = useFormularioConfiguracao('limiares-insights', alterado, valido, salvar)

  return (
    <div className="limiares">
      <div className="limiares__grade">
        {limiares.map((limiar) => (
          <label key={limiar.chave} className="config-hooks__campo limiares__campo">
            <span>{limiar.descricao}</span>
            <span className="limiares__entrada">
              <input
                inputMode="decimal"
                value={valores[limiar.chave] ?? ''}
                aria-invalid={!valido}
                disabled={salvando || salvandoGeral}
                onChange={(evento) => setValores({ ...valores, [limiar.chave]: evento.target.value })}
              />
              <span className="texto-apoio">{limiar.unidade}</span>
            </span>
            <span className="texto-apoio">{t("frases.insights.padrao", { valor: numero.format(limiar.padrao), unidade: limiar.unidade })}</span>
          </label>
        ))}
      </div>
      {erro && <p className="aviso-erro" role="alert">{erro}</p>}
      <div className="limiares__botoes">
        <button
          type="button"
          className="botao-claro"
          disabled={salvando || salvandoGeral}
          onClick={() => setValores(Object.fromEntries(limiares.map((limiar) => [limiar.chave, String(limiar.padrao)])))}
        >
          {t("configuracoes.insights.voltarAosPadroes.texto")}</button>
      </div>
    </div>
  )
}

export function SecaoInsights() {
  const [limiares, recarregarLimiares] = useRecurso('limiares', buscarLimiares)
  const [ignorados, recarregarIgnorados] = useRecurso('ignorados', buscarIgnorados)
  const [erro, setErro] = useState<string | null>(null)
  const [salvo, setSalvo] = useState(false)
  const salvandoGeral = useSalvamentoConfiguracoes()

  const voltarAMostrar = async (id: number) => {
    setErro(null)
    try {
      await api.voltarAMostrarInsight(id)
      recarregarIgnorados()
    } catch (falha) {
      setErro(falha instanceof Error ? falha.message : t("configuracoes.insights.naoFoiPossivelDesfazer.texto"))
    }
  }

  return (
    <div className="secao-insights painel-branco">
      <p className="texto-apoio">
        {t("configuracoes.insights.regrasNoServidorRecalculadasACadaColetaDeTokens.texto")}</p>
      <h3 className="titulo-painel">{t("configuracoes.insights.limiares.texto")}</h3>
      {limiares.estado === 'carregando' && <p className="texto-apoio">{t("comum.carregando.texto")}</p>}
      {limiares.estado === 'erro' && <p className="aviso-erro">{t("frases.insights.naoFoiPossivelLerOsLimiares", { message: limiares.erro.message })}</p>}
      {limiares.estado === 'pronto' && (
        // A chave recria o formulário com os valores salvos depois de cada gravação.
        <FormularioLimiares key={limiares.dados.map((limiar) => limiar.valor).join('|')} limiares={limiares.dados}
          aoSalvar={() => {
            setSalvo(true)
            recarregarLimiares()
          }}
        />
      )}

      {salvo && <p className="texto-apoio" role="status">{t("configuracoes.insights.limiaresSalvosEInsightsRecalculados.texto")}</p>}

      <h3 className="titulo-painel">{t("configuracoes.insights.tiposIgnorados.texto")}</h3>
      {ignorados.estado === 'pronto' && ignorados.dados.length === 0 && (
        <p className="texto-apoio">{t("configuracoes.insights.nenhumIgnorarEsteTipoNumInsightEscondeAqueleTipo.texto")}</p>
      )}
      {ignorados.estado === 'pronto' && ignorados.dados.length > 0 && (
        <ul className="secao-insights__ignorados">
          {ignorados.dados.map((item) => (
            <li key={item.id}>
              <span>
                {item.nome_tipo} · <span className="texto-apoio">{item.projeto_nome ?? t("configuracoes.insights.foraDosProjetos.texto")}</span>
              </span>
              <button type="button" className="botao-claro botao-claro--pequeno" disabled={salvandoGeral} onClick={() => void voltarAMostrar(item.id)}>
                {t("configuracoes.insights.voltarAMostrar.texto")}</button>
            </li>
          ))}
        </ul>
      )}
      {erro && <p className="aviso-erro" role="alert">{erro}</p>}
    </div>
  )
}
