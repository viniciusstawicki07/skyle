// SPDX-License-Identifier: AGPL-3.0-or-later
import { t } from '../../i18n/idioma.ts'
import { useCallback, useEffect, useState, type FormEvent } from 'react'
import { api } from '../../api/cliente.ts'
import type { Bug, Evento, Severidade } from '../../api/tipos.ts'
import { useRecurso } from '../../api/useRecurso.ts'
import { AtoresCard } from '../../componentes/AtoresCard.tsx'
import { CommitsDoCard } from '../../componentes/CommitsDoCard.tsx'
import { UsoDoCard } from '../../componentes/UsoDoCard.tsx'
import { InsightsDoCard } from '../../componentes/InsightsDoCard.tsx'
import { ImagemAnexo } from '../../componentes/ImagemAnexo.tsx'
import { autorDe } from '../../util/autores.ts'
import { imagensDaAreaDeTransferencia, NOME_SEVERIDADE, statusDoBug } from '../../util/bugs.ts'
import { tempoRelativo } from '../../util/tempo.ts'

interface BugDetalheProps {
  slug: string
  bug: Bug
  aoMudar: () => void
}

async function buscarHistorico(chave: string, sinal: AbortSignal): Promise<Evento[]> {
  const [slug, cardId] = chave.split('\n')
  const eventos = await api.eventos(slug, Number(cardId), sinal)
  return [...eventos].reverse()
}

function EdicaoDoBug({ bug, aoSalvar, aoCancelar }: { bug: Bug; aoSalvar: () => void; aoCancelar: () => void }) {
  const [campos, setCampos] = useState({
    titulo: bug.card.titulo,
    severidade: bug.severidade,
    passos: bug.passos,
    esperado: bug.esperado,
    obtido: bug.obtido,
    causa: bug.causa ?? '',
  })
  const [erro, setErro] = useState<string | null>(null)
  const mudar = (campo: keyof typeof campos) => (evento: { target: { value: string } }) =>
    setCampos((atuais) => ({ ...atuais, [campo]: evento.target.value }))

  const salvar = async (evento: FormEvent) => {
    evento.preventDefault()
    try {
      await api.editarBug(bug.card.id, { ...campos, causa: campos.causa.trim() || null })
      aoSalvar()
    } catch (motivo) {
      setErro(motivo instanceof Error ? motivo.message : t("comum.naoFoiPossivelSalvar.texto"))
    }
  }

  return (
    <form className="formulario" onSubmit={salvar}>
      <label>
        {t("comum.titulo.texto")}<input value={campos.titulo} onChange={mudar('titulo')} required />
      </label>
      <label>
        {t("comum.severidade.texto")}<select value={campos.severidade} onChange={mudar('severidade')}>
          {(['alta', 'media', 'baixa'] as Severidade[]).map((nivel) => (
            <option key={nivel} value={nivel}>
              {NOME_SEVERIDADE[nivel]}
            </option>
          ))}
        </select>
      </label>
      <label>
        {t("comum.passosParaReproduzir.texto")}<textarea rows={4} value={campos.passos} onChange={mudar('passos')} />
      </label>
      <label>
        {t("comum.esperado.texto")}<textarea rows={2} value={campos.esperado} onChange={mudar('esperado')} />
      </label>
      <label>
        {t("comum.obtido.texto")}<textarea rows={2} value={campos.obtido} onChange={mudar('obtido')} />
      </label>
      <label>
        {t("projeto.bugDetalhe.causa.texto")}<textarea rows={2} value={campos.causa} onChange={mudar('causa')} />
      </label>
      {erro && <p className="aviso-erro">{erro}</p>}
      <div className="linha-botoes">
        <button type="submit" className="botao-escuro">
          {t("comum.salvar.texto")}</button>
        <button type="button" className="botao-claro" onClick={aoCancelar}>
          {t("comum.cancelar.texto")}</button>
      </div>
    </form>
  )
}

export function BugDetalhe({ slug, bug, aoMudar }: BugDetalheProps) {
  const { card } = bug
  const [historico, recarregarHistorico] = useRecurso(`${slug}\n${card.id}`, buscarHistorico)
  const [editando, setEditando] = useState(false)
  const [envio, setEnvio] = useState<{ estado: 'livre' | 'enviando' } | { estado: 'erro'; mensagem: string }>({
    estado: 'livre',
  })
  const [erroAcao, setErroAcao] = useState<string | null>(null)

  const atualizar = useCallback(() => {
    aoMudar()
    recarregarHistorico()
  }, [aoMudar, recarregarHistorico])

  const enviarImagens = useCallback(
    async (arquivos: File[]) => {
      if (arquivos.length === 0) return
      setEnvio({ estado: 'enviando' })
      try {
        for (const arquivo of arquivos) {
          await api.anexar(card.id, arquivo, arquivo.name || 'print.png')
        }
        setEnvio({ estado: 'livre' })
        atualizar()
      } catch (motivo) {
        setEnvio({ estado: 'erro', mensagem: motivo instanceof Error ? motivo.message : t("projeto.bugDetalhe.falhaNoEnvio.texto") })
      }
    },
    [card.id, atualizar],
  )

  useEffect(() => {
    const aoColar = (evento: ClipboardEvent) => {
      const imagens = imagensDaAreaDeTransferencia(evento.clipboardData)
      if (imagens.length === 0) return
      evento.preventDefault()
      void enviarImagens(imagens)
    }
    window.addEventListener('paste', aoColar)
    return () => window.removeEventListener('paste', aoColar)
  }, [enviarImagens])

  const moverPara = async (coluna: 'done' | 'todo') => {
    setErroAcao(null)
    try {
      await api.editarCard(card.id, { coluna })
      atualizar()
    } catch (motivo) {
      setErroAcao(motivo instanceof Error ? motivo.message : t("projeto.bugDetalhe.naoFoiPossivelMoverOBug.texto"))
    }
  }

  return (
    <section className="bug-detalhe painel-branco" aria-label={t("projeto.bugDetalhe.detalheDoBug.texto", { p0: card.numero })}>
      <div className="bug-detalhe__topo">
        <span className={`severidade severidade--${bug.severidade}`}>{NOME_SEVERIDADE[bug.severidade]}</span>
        <span className={`status-bug status-bug--${card.coluna}`}>{statusDoBug(card)}</span>
        <span className="mono texto-apoio">#{card.numero}</span>
        <div className="bug-detalhe__acoes">
          {!editando && (
            <button type="button" className="botao-claro" onClick={() => setEditando(true)}>
              {t("comum.editar.texto")}</button>
          )}
          {(card.coluna === 'testing' || card.coluna === 'done') && (
            <button type="button" className="botao-claro" onClick={() => void moverPara('todo')}>
              {t("comum.reabrir.texto")}</button>
          )}
          {card.coluna === 'testing' && (
            <button type="button" className="botao-verde" onClick={() => void moverPara('done')}>
              {t("projeto.bugDetalhe.testeiConcluir.texto")}</button>
          )}
        </div>
      </div>
      {erroAcao && (
        <p className="aviso-erro" role="alert">
          {erroAcao}
        </p>
      )}

      {editando ? (
        <EdicaoDoBug
          bug={bug}
          aoCancelar={() => setEditando(false)}
          aoSalvar={() => {
            setEditando(false)
            atualizar()
          }}
        />
      ) : (
        <>
          <h2 className="bug-detalhe__titulo">{card.titulo}</h2>
          {card.descricao && <p className="bug-detalhe__descricao">{card.descricao}</p>}
          <div className="bug-detalhe__grade">
            <div className="caixa-cinza">
              <div className="rotulo-secao">{t("comum.passosParaReproduzir.texto")}</div>
              <div className="texto-quebrado">{bug.passos || '—'}</div>
            </div>
            <div className="caixa-cinza bug-detalhe__esperado">
              <div>
                <div className="rotulo-secao">{t("comum.esperado.texto")}</div>
                <div className="texto-quebrado">{bug.esperado || '—'}</div>
              </div>
              <div>
                <div className="rotulo-secao">{t("comum.obtido.texto")}</div>
                <div className="texto-quebrado">{bug.obtido || '—'}</div>
              </div>
            </div>
          </div>
          <div className="bug-detalhe__causa">
            <strong>{t("projeto.bugDetalhe.causa.rotulo")}</strong> {bug.causa || t("projeto.bugDetalhe.aindaNaoInvestigada.texto")}
          </div>
        </>
      )}

      <AtoresCard card={card} className="bug-detalhe__atores" />

      <div className="bug-detalhe__anexos">
        {bug.anexos.map((anexo, indice) => (
          <ImagemAnexo key={anexo.id} anexo={anexo} descricao={t("projeto.bugDetalhe.printDoBug.texto", { p0: indice + 1, p1: card.numero })} />
        ))}
        <label className="zona-print">
          <span>
            {envio.estado === 'enviando'
              ? t("projeto.bugDetalhe.enviandoImagem.texto")
              : t("projeto.bugDetalhe.coleUmPrintComCtrlVOuCliquePara.texto")}
          </span>
          <input
            type="file"
            accept="image/png,image/jpeg,image/gif,image/webp"
            onChange={(evento) => {
              void enviarImagens([...(evento.target.files ?? [])])
              evento.target.value = ''
            }}
          />
        </label>
        {envio.estado === 'erro' && (
          <p className="aviso-erro" role="alert">
            {envio.mensagem}
          </p>
        )}
      </div>

      <CommitsDoCard cardId={card.id} />
      <InsightsDoCard cardId={card.id} />
      <UsoDoCard cardId={card.id} />

      <div className="historico">
        <div className="rotulo-secao">{t("projeto.bugDetalhe.historico.texto")}</div>
        {historico.estado === 'pronto' &&
          historico.dados.map((evento) => (
            <div key={evento.id} className="historico__item">
              <span className="ponto historico__ponto" style={{ background: autorDe(evento.ator).cor }} />
              <div>
                <strong>{autorDe(evento.ator).nome}</strong> <span className="historico__texto">{evento.texto}</span>
                <div className="texto-apoio">{tempoRelativo(evento.em)}</div>
              </div>
            </div>
          ))}
      </div>
    </section>
  )
}
