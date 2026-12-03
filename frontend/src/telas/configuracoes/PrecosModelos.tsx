// SPDX-License-Identifier: AGPL-3.0-or-later
import { Mensagem } from '../../i18n/Mensagem.tsx'
import { t, mensagensDinamicas, idiomaAtual } from '../../i18n/idioma.ts'
// Tabela de preços por modelo (Configurações > Fontes de uso): preço oficial de API,
// com a página e a data de onde veio, faixas por tamanho da entrada e o "sem preço
// público". Os preços são pesquisados por um agente; o servidor não acessa a internet.

import { useState } from 'react'
import { api } from '../../api/cliente.ts'
import type { ConsultaPrecos, PrecoModelo } from '../../api/tipos.ts'
import { useRecurso } from '../../api/useRecurso.ts'
import { dataCurta } from '../../util/tempo.ts'
import { useFormularioConfiguracao } from './EdicaoConfiguracoes.tsx'

const CAMPOS_PRECO = mensagensDinamicas(() => ([
  ['entrada', t("comum.entrada.texto")],
  ['saida', t("comum.saida.texto")],
  ['cache_lido', t("comum.cacheLido.texto")],
  ['cache_criado', t("configuracoes.precosModelos.cacheCriadoMin.texto")],
  ['cache_criado_1h', t("configuracoes.precosModelos.cacheCriadoH.texto")],
] as const))

type CampoPreco = (typeof CAMPOS_PRECO)[number][0]

const milhares = mensagensDinamicas(() => (new Intl.NumberFormat(idiomaAtual())))
const valorPreco = (valor: number | null) => (valor === null ? '—' : t("configuracoes.precosModelos.us.texto", { p0: valor.toLocaleString(idiomaAtual()) }))

const buscarPrecos = (_chave: string, sinal: AbortSignal): Promise<PrecoModelo[]> => api.precosDeModelos(sinal)
const buscarConsulta = (_chave: string, sinal: AbortSignal): Promise<ConsultaPrecos> => api.consultaDePrecos(sinal)

function OrigemPreco({ preco }: { preco: PrecoModelo }) {
  if (!preco.fonte && !preco.consultado_em) return <p className="preco-modelo__origem">{t("configuracoes.precosModelos.semFonteRegistrada.texto")}</p>
  return (
    <p className="preco-modelo__origem">
      {preco.fonte && (
        <><Mensagem chave="frases.precosModelos.fonte" parametros={{ link: <a href={preco.fonte} target="_blank" rel="noreferrer">
            {preco.fonte.replace(/^https:\/\//, '')}
          </a> }} /></>
      )}
      {preco.fonte && preco.consultado_em && ' · '}
      {preco.consultado_em && <>{t("frases.precosModelos.consultadoEm", { dataCurtaconsultadoem: dataCurta(preco.consultado_em) })}</>}
    </p>
  )
}

function LinhaPreco({ preco, aoSalvar }: { preco: PrecoModelo; aoSalvar: () => void }) {
  const iniciais = (): Record<CampoPreco, string> => ({
    entrada: preco.entrada?.toString() ?? '',
    saida: preco.saida?.toString() ?? '',
    cache_lido: preco.cache_lido?.toString() ?? '',
    cache_criado: preco.cache_criado?.toString() ?? '',
    cache_criado_1h: preco.cache_criado_1h?.toString() ?? '',
  })
  const [valores, setValores] = useState<Record<CampoPreco, string>>(iniciais)
  const [base, setBase] = useState<Record<CampoPreco, string>>(iniciais)
  const [mensagem, setMensagem] = useState<string | null>(null)
  const alterado = CAMPOS_PRECO.some(([campo]) => valores[campo] !== base[campo])
  const valoresValidos = CAMPOS_PRECO.every(([campo]) => {
    const texto = valores[campo].trim()
    if (!texto) return true
    const numero = Number(texto.replace(',', '.'))
    return Number.isFinite(numero) && numero >= 0
  })

  const salvar = async (): Promise<boolean> => {
    const paraNumero = (texto: string) => (texto.trim() === '' ? null : Number(texto.replace(',', '.')))
    const { modelo, raciocinio_como_saida, sem_preco_publico, fonte, consultado_em, faixas } = preco
    try {
      await api.salvarPreco(modelo, {
        raciocinio_como_saida,
        sem_preco_publico,
        fonte,
        consultado_em,
        faixas,
        entrada: paraNumero(valores.entrada),
        saida: paraNumero(valores.saida),
        cache_lido: paraNumero(valores.cache_lido),
        cache_criado: paraNumero(valores.cache_criado),
        cache_criado_1h: paraNumero(valores.cache_criado_1h),
      })
      setMensagem('Salvo.')
      setBase({ ...valores })
      aoSalvar()
      return true
    } catch (motivo) {
      setMensagem(motivo instanceof Error ? motivo.message : t("comum.naoFoiPossivelSalvar.texto"))
      return false
    }
  }
  const salvandoGeral = useFormularioConfiguracao(`preco-${preco.modelo}`, alterado, valoresValidos, salvar)

  return (
    <section className="preco-modelo" aria-label={t("configuracoes.precosModelos.precosDe.texto", { p0: preco.modelo })}>
      <span className="preco-modelo__nome mono">
        {preco.modelo}
        {preco.sem_preco_publico && <span className="etiqueta etiqueta--neutra">{t("configuracoes.precosModelos.semPrecoPublico.texto")}</span>}
      </span>
      {preco.sem_preco_publico ? (
        <p className="texto-apoio preco-modelo__largo">
          {t("configuracoes.precosModelos.naoHaPrecoDeApiParaEsteModeloOs.texto")}</p>
      ) : (
        <>
          {CAMPOS_PRECO.map(([campo, rotulo]) => (
            <label key={campo}>
              {rotulo}
              <input
                inputMode="decimal"
                value={valores[campo]}
                placeholder="—"
                aria-label={t("configuracoes.precosModelos.deUsPorMilhao.texto", { p0: rotulo, p1: preco.modelo })}
                aria-invalid={!valoresValidos}
                disabled={salvandoGeral}
                onChange={(evento) => setValores((atuais) => ({ ...atuais, [campo]: evento.target.value }))}
              />
            </label>
          ))}
          {!valoresValidos && <p className="aviso-erro preco-modelo__largo" role="alert">{t("configuracoes.precosModelos.informeValoresMaioresOuIguaisAZeroOuDeixe.texto")}</p>}
        </>
      )}
      {mensagem && (
        <span className="texto-apoio" role="status">
          {mensagem}
        </span>
      )}
      {preco.faixas.map((faixa) => (
        <p key={faixa.acima_de} className="preco-modelo__faixa">{t("frases.precosModelos.requisicaoComMaisDeTokensDeEntradaEntrada", { valor: milhares.format(faixa.acima_de), valorPrecoentrada: valorPreco(faixa.entrada), valorPrecosaida: valorPreco(faixa.saida), valorPrecocachelido: valorPreco(faixa.cache_lido), valorPrecocachecriado: valorPreco(faixa.cache_criado) })}</p>
      ))}
      {!preco.sem_preco_publico && preco.raciocinio_como_saida && preco.saida !== null && (
        <p className="preco-modelo__faixa">{t("configuracoes.precosModelos.raciocinioCobradoComoSaidaJaIncluidoNela.texto")}</p>
      )}
      <OrigemPreco preco={preco} />
    </section>
  )
}

function AtualizarPrecos() {
  const [aberto, setAberto] = useState(false)
  const [consulta] = useRecurso('uso-precos-consulta', buscarConsulta)
  const dados = consulta.estado === 'pronto' ? consulta.dados : null
  return (
    <div className="atualizar-precos">
      <button
        type="button"
        className="botao-claro"
        aria-expanded={aberto}
        aria-controls="consulta-precos"
        onClick={() => setAberto((atual) => !atual)}
      >
        {t("configuracoes.precosModelos.atualizarPrecos.texto")}</button>
      {aberto && (
        <div id="consulta-precos" className="atualizar-precos__painel">
          <p><Mensagem chave="frases.precosModelos.ultimaConsulta" parametros={{ destaque: <strong>{dados?.consultado_em ? dataCurta(dados.consultado_em) : 'nenhuma'}</strong> }} /></p>
          {dados && dados.fontes.length > 0 && (
            <ul aria-label={t("configuracoes.precosModelos.paginasOficiaisDePrecos.texto")}>
              {dados.fontes.map((fonte) => (
                <li key={fonte}>
                  <a href={fonte} target="_blank" rel="noreferrer">
                    {fonte}
                  </a>
                </li>
              ))}
            </ul>
          )}
          <p className="texto-apoio">
            {t("configuracoes.precosModelos.aPesquisaEFeitaPorUmAgenteNessasPaginas.texto")}</p>
        </div>
      )}
    </div>
  )
}

export function PrecosModelos({ aoSalvar }: { aoSalvar: () => void }) {
  const [precos, recarregar] = useRecurso('uso-precos', buscarPrecos)
  return (
    <>
      <div className="fontes-uso__titulo-precos">
        <h3 className="fontes-uso__subtitulo">{t("configuracoes.precosModelos.precosPorModelo.texto")}</h3>
        <AtualizarPrecos />
      </div>
      <p className="texto-apoio">
        {t("configuracoes.precosModelos.precoOficialDeApiEmDolaresPorMilhaoDe.texto")}</p>
      {precos.estado === 'carregando' && <p className="texto-apoio" role="status">{t("configuracoes.precosModelos.carregandoPrecos.texto")}</p>}
      {precos.estado === 'erro' && (
        <div className="aviso-erro" role="alert">
          <p>{t("frases.precosModelos.naoFoiPossivelCarregarOsPrecos", { message: precos.erro.message })}</p>
          <button type="button" className="botao-claro" onClick={recarregar}>{t("comum.tentarNovamente.texto")}</button>
        </div>
      )}
      {precos.estado === 'pronto' && precos.dados.length === 0 && (
        <p className="texto-apoio">{t("configuracoes.precosModelos.osModelosAparecemAquiDepoisDaPrimeiraLeitura.texto")}</p>
      )}
      {precos.estado === 'pronto' &&
        precos.dados.map((preco) => (
          <LinhaPreco
            key={preco.modelo}
            preco={preco}
            aoSalvar={() => {
              recarregar()
              aoSalvar()
            }}
          />
        ))}
    </>
  )
}

export function SecaoPrecos() {
  return (
    <div className="precos-modelos painel-branco">
      <PrecosModelos aoSalvar={() => undefined} />
    </div>
  )
}
