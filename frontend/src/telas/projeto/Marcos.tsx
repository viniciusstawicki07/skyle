// SPDX-License-Identifier: AGPL-3.0-or-later
import { t } from '../../i18n/idioma.ts'
// Marcos do projeto: criar, editar, ordenar, selecionar e concluir. O atual
// define o estágio da ilha; os demais abertos ficam planejados.

import { useEffect, useState, type FormEvent } from 'react'
import { api } from '../../api/cliente.ts'
import type { Componente, EventoDoWorkspace, Marco } from '../../api/tipos.ts'
import { useRecurso } from '../../api/useRecurso.ts'
import { eventoAlteraMarco } from '../../util/eventos.ts'
import { porcentagem } from '../../util/ilha.ts'
import { reordenarMarcos } from '../../util/marcos.ts'

interface MarcosProps {
  slug: string
  cor: string
  marcoAtualId: number | null
  eventosNovos?: EventoDoWorkspace[]
  aoMudar: () => void
  /** Multirepo (fase 15): versão-alvo opcional por componente. */
  componentes?: Componente[]
}

type CamposDoMarco = { nome: string; versao_alvo: string | null; versoes_componentes?: Record<string, string> }

/** "backend 1.4.0 · frontend 1.3.0" (só os componentes com versão-alvo). */
function versoesDoMarco(marco: Marco, componentes: Componente[]): string {
  return componentes
    .filter((item) => marco.versoes_componentes?.[String(item.id)])
    .map((item) => `${item.nome} ${marco.versoes_componentes?.[String(item.id)]}`)
    .join(' · ')
}

const buscarMarcos = (slug: string, sinal: AbortSignal) => api.marcos(slug, sinal)

function FormularioMarco({
  inicial,
  rotulo,
  aoEnviar,
  aoCancelar,
  componentes = [],
}: {
  inicial: { nome: string; versao_alvo: string; versoes_componentes?: Record<string, string> }
  rotulo: string
  aoEnviar: (campos: CamposDoMarco) => Promise<void>
  aoCancelar: () => void
  componentes?: Componente[]
}) {
  const [nome, setNome] = useState(inicial.nome)
  const [versao, setVersao] = useState(inicial.versao_alvo)
  const [versoes, setVersoes] = useState<Record<string, string>>(inicial.versoes_componentes ?? {})
  const [erro, setErro] = useState<string | null>(null)

  const enviar = async (evento: FormEvent) => {
    evento.preventDefault()
    if (!nome.trim()) return
    try {
      const campos: CamposDoMarco = { nome: nome.trim(), versao_alvo: versao.trim() || null }
      if (componentes.length > 1) {
        campos.versoes_componentes = Object.fromEntries(
          Object.entries(versoes)
            .map(([id, valor]) => [id, valor.trim()])
            .filter(([, valor]) => valor),
        )
      }
      await aoEnviar(campos)
    } catch (motivo) {
      setErro(motivo instanceof Error ? motivo.message : t("comum.naoFoiPossivelSalvarOMarco.texto"))
    }
  }

  return (
    <form className="marcos__formulario" onSubmit={enviar} aria-label={rotulo}>
      <input aria-label={t("projeto.marcos.nomeDoMarco.texto")} placeholder={t("projeto.marcos.nomeDoMarco.texto")} value={nome} onChange={(e) => setNome(e.target.value)} required />
      <input
        aria-label={t("projeto.marcos.versaoAlvo.texto")}
        placeholder={t("projeto.marcos.versaoAlvoOpcional.texto")}
        value={versao}
        onChange={(e) => setVersao(e.target.value)}
        className="mono"
      />
      {componentes.length > 1 &&
        componentes.map((item) => (
          <input
            key={item.id}
            aria-label={t("projeto.marcos.versaoAlvoDe.texto", { p0: item.nome })}
            placeholder={t("projeto.marcos.opcional.texto", { p0: item.nome })}
            value={versoes[String(item.id)] ?? ''}
            onChange={(e) => setVersoes((atuais) => ({ ...atuais, [String(item.id)]: e.target.value }))}
            className="mono"
          />
        ))}
      <button type="submit" className="botao-escuro botao-pequeno">
        {t("comum.salvar.texto")}</button>
      <button type="button" className="botao-claro botao-pequeno" onClick={aoCancelar}>
        {t("comum.cancelar.texto")}</button>
      {erro && <p className="aviso-erro">{erro}</p>}
    </form>
  )
}

export function Marcos({ slug, cor, marcoAtualId, eventosNovos = [], aoMudar, componentes = [] }: MarcosProps) {
  const [recurso, recarregar] = useRecurso(slug, buscarMarcos)
  const [editando, setEditando] = useState<number | 'novo' | null>(null)
  const [erro, setErro] = useState<string | null>(null)
  const [definindoAtualId, setDefinindoAtualId] = useState<number | null>(null)

  useEffect(() => {
    if (eventosNovos.some((evento) => evento.projeto_slug === slug && eventoAlteraMarco(evento))) recarregar()
  }, [eventosNovos, slug, recarregar])

  const depois = () => {
    setEditando(null)
    recarregar()
    aoMudar()
  }

  const executar = async (acao: () => Promise<unknown>) => {
    setErro(null)
    try {
      await acao()
      depois()
    } catch (motivo) {
      setErro(motivo instanceof Error ? motivo.message : t("projeto.marcos.naoFoiPossivelAlterarOMarco.texto"))
    }
  }

  const definirAtual = async (marco: Marco) => {
    setErro(null)
    setDefinindoAtualId(marco.id)
    try {
      await api.editarMarco(marco.id, { atual: true })
      depois()
    } catch (motivo) {
      setErro(motivo instanceof Error ? motivo.message : t("projeto.marcos.naoFoiPossivelDefinirOMarcoAtual.texto"))
    } finally {
      setDefinindoAtualId(null)
    }
  }

  const marcos = recurso.estado === 'pronto' ? recurso.dados : []

  return (
    <section className="marcos painel-branco" aria-label={t("projeto.marcos.marcos.texto")}>
      <div className="marcos__topo">
        <h2 className="titulo-secao">{t("projeto.marcos.marcos.texto")}</h2>
        {editando !== 'novo' && (
          <button type="button" className="botao-claro botao-pequeno" onClick={() => setEditando('novo')}>
            {t("projeto.marcos.novoMarco.texto")}</button>
        )}
      </div>
      {editando === 'novo' && (
        <FormularioMarco
          rotulo={t("projeto.marcos.novoMarco.rotulo")}
          inicial={{ nome: '', versao_alvo: '' }}
          componentes={componentes}
          aoCancelar={() => setEditando(null)}
          aoEnviar={async (campos) => {
            await api.criarMarco(slug, campos)
            depois()
          }}
        />
      )}
      {erro && (
        <p className="aviso-erro" role="alert">
          {erro}
        </p>
      )}
      {definindoAtualId !== null && (
        <span className="sr-only" role="status" aria-live="polite">
          {t("projeto.marcos.definindoOMarcoAtual.texto")}</span>
      )}
      {recurso.estado === 'pronto' && marcos.length === 0 && editando !== 'novo' && (
        <p className="texto-apoio">{t("projeto.marcos.nenhumMarcoAindaOProgressoDoMarcoAtualFaz.texto")}</p>
      )}
      <ol className="marcos__lista">
        {marcos.map((marco, indice) => {
          const concluido = marco.concluido_em !== null
          const atual = typeof marco.atual === 'boolean' ? marco.atual : marco.id === marcoAtualId
          if (editando === marco.id) {
            return (
              <li key={marco.id} className="marcos__item">
                <FormularioMarco
                  rotulo={t("comum.editar.comValores", { p0: marco.nome })}
                  inicial={{
                    nome: marco.nome,
                    versao_alvo: marco.versao_alvo ?? '',
                    versoes_componentes: marco.versoes_componentes,
                  }}
                  componentes={componentes}
                  aoCancelar={() => setEditando(null)}
                  aoEnviar={async (campos) => {
                    await api.editarMarco(marco.id, campos)
                    depois()
                  }}
                />
              </li>
            )
          }
          return (
            <li
              key={marco.id}
              className={`marcos__item${atual ? ' marcos__item--atual' : ''}${concluido ? ' marcos__item--concluido' : ''}`}
            >
              <div className="marcos__ordem">
                <button
                  type="button"
                  aria-label={t("comum.subir.texto", { p0: marco.nome })}
                  disabled={indice === 0}
                  onClick={() =>
                    void executar(() =>
                      Promise.all(
                        reordenarMarcos(marcos, indice, -1).map(([id, ordem]) => api.editarMarco(id, { ordem })),
                      ),
                    )
                  }
                >
                  ↑
                </button>
                <button
                  type="button"
                  aria-label={t("comum.descer.texto", { p0: marco.nome })}
                  disabled={indice === marcos.length - 1}
                  onClick={() =>
                    void executar(() =>
                      Promise.all(
                        reordenarMarcos(marcos, indice, 1).map(([id, ordem]) => api.editarMarco(id, { ordem })),
                      ),
                    )
                  }
                >
                  ↓
                </button>
              </div>
              <div className="marcos__info">
                <div className="marcos__nome">
                  {marco.versao_alvo && <span className="mono">{marco.versao_alvo}</span>} {marco.nome}
                  {concluido ? (
                    <span className="etiqueta etiqueta--ok">{t("comum.concluido.texto")}</span>
                  ) : atual ? (
                    <span className="etiqueta etiqueta--aguardando">{t("comum.atual.texto")}</span>
                  ) : (
                    <span className="etiqueta">{t("projeto.marcos.planejado.texto")}</span>
                  )}
                </div>
                {componentes.length > 1 && versoesDoMarco(marco, componentes) && (
                  <div className="texto-apoio mono">{versoesDoMarco(marco, componentes)}</div>
                )}
                <div className="marcos__progresso">
                  <span className="barra">
                    <span className="barra__preenchida" style={{ width: `${porcentagem(marco.progresso)}%`, background: cor }} />
                  </span>
                  <span className="mono texto-apoio">{t("frases.marcos.de", { cardsconcluidos: marco.cards_concluidos, cardstotal: marco.cards_total })}</span>
                </div>
              </div>
              <div className="marcos__acoes">
                <button type="button" className="botao-claro botao-pequeno" onClick={() => setEditando(marco.id)}>
                  {t("comum.editar.texto")}</button>
                {!concluido && !atual && (
                  <button
                    type="button"
                    className="botao-claro botao-pequeno"
                    disabled={definindoAtualId !== null}
                    aria-busy={definindoAtualId === marco.id}
                    onClick={() => void definirAtual(marco)}
                  >
                    {t("projeto.marcos.definirComoAtual.texto")}</button>
                )}
                <button
                  type="button"
                  className="botao-claro botao-pequeno"
                  onClick={() => void executar(() => api.editarMarco(marco.id, { concluido: !concluido }))}
                >
                  {concluido ? t("comum.reabrir.texto") : t("projeto.marcos.concluir.texto")}
                </button>
              </div>
            </li>
          )
        })}
      </ol>
    </section>
  )
}
