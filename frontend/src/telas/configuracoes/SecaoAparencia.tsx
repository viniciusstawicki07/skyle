// SPDX-License-Identifier: AGPL-3.0-or-later
import { useId, type KeyboardEvent, type ReactNode } from 'react'
import { t, escolherIdioma, lerPreferenciaIdioma, detectarIdioma, NOMES_IDIOMAS, IDIOMAS_DISPONIVEIS, useIdioma } from '../../i18n/idioma.ts'
import { escolherTema, OPCOES_TEMA, useTema } from '../../util/tema.ts'
import { escolherAnimacoes, useAnimacoes } from '../../util/animacoes.ts'

interface Opcao<T extends string> {
  id: T
  nome: string
  descricao: string
  amostra?: ReactNode
}

function Cartoes<T extends string>({ nome, titulo, ajuda, opcoes, valor, aoMudar }: {
  nome: string
  titulo: string
  ajuda: string
  opcoes: Opcao<T>[]
  valor: T
  aoMudar: (valor: T) => void
}) {
  const id = useId()
  function navegar(evento: KeyboardEvent<HTMLInputElement>, indice: number) {
    const direcoes: Record<string, number> = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }
    let proximo: number
    if (evento.key === 'Home') proximo = 0
    else if (evento.key === 'End') proximo = opcoes.length - 1
    else if (evento.key in direcoes) proximo = (indice + direcoes[evento.key] + opcoes.length) % opcoes.length
    else return
    evento.preventDefault()
    const grupo = evento.currentTarget.closest('[role="radiogroup"]')
    grupo?.querySelectorAll<HTMLInputElement>('input')[proximo]?.focus()
    aoMudar(opcoes[proximo].id)
  }
  return (
    <div className="aparencia__secao" role="radiogroup" aria-labelledby={`${id}-titulo`} aria-describedby={`${id}-ajuda`}>
      <h3 id={`${id}-titulo`} className="titulo-secao">{titulo}</h3>
      <p id={`${id}-ajuda`} className="texto-apoio aparencia__ajuda">{ajuda}</p>
      <div className="aparencia__opcoes">
        {opcoes.map((opcao, indice) => (
          <label key={opcao.id} className={`aparencia__opcao aparencia__opcao--${opcao.id}`}>
            <input type="radio" name={nome} value={opcao.id} checked={valor === opcao.id}
              tabIndex={valor === opcao.id ? 0 : -1}
              aria-labelledby={`${id}-${opcao.id}-nome`} aria-describedby={`${id}-${opcao.id}-descricao`}
              onChange={() => aoMudar(opcao.id)} onKeyDown={evento => navegar(evento, indice)} />
            {opcao.amostra}
            <span id={`${id}-${opcao.id}-nome`} className="aparencia__nome">{opcao.nome}</span>
            <span id={`${id}-${opcao.id}-descricao`} className="aparencia__descricao">{opcao.descricao}</span>
          </label>
        ))}
      </div>
    </div>
  )
}

function ChaveAnimacoes() {
  const id = useId()
  const ligadas = useAnimacoes()
  return (
    <div className="aparencia__secao">
      <h3 id={`${id}-titulo`} className="titulo-secao">{t('configuracoes.aparencia.animacoes.titulo')}</h3>
      <p id={`${id}-ajuda`} className="texto-apoio aparencia__ajuda">{t('configuracoes.aparencia.animacoes.ajuda')}</p>
      <button type="button" className="chave" role="switch" aria-checked={ligadas} aria-describedby={`${id}-ajuda`}
        onClick={() => escolherAnimacoes(!ligadas)}>
        <span className="chave__trilho" aria-hidden="true"><span /></span>
        {t('configuracoes.aparencia.animacoes.chave')}
      </button>
    </div>
  )
}

/** Preferências locais e imediatas, sem participar dos formulários que exigem salvar. */
export function SecaoAparencia() {
  const { preferencia, tema } = useTema()
  useIdioma()
  return (
    <section className="aparencia painel-branco">
      <Cartoes nome="tema" titulo={t('configuracoes.aparencia.tema.titulo')} ajuda={t('configuracoes.aparencia.tema.ajuda')}
        valor={preferencia} aoMudar={escolherTema}
        opcoes={OPCOES_TEMA.map(opcao => ({ ...opcao,
          descricao: opcao.id === 'sistema' ? t('configuracoes.aparencia.agora', { nome: OPCOES_TEMA.find(o => o.id === tema)!.nome }) : opcao.descricao,
          amostra: <span className="aparencia__amostra" aria-hidden="true" />,
        }))} />
      <Cartoes nome="idioma" titulo={t('configuracoes.aparencia.idioma.titulo')} ajuda={t('configuracoes.aparencia.idioma.ajuda')}
        valor={lerPreferenciaIdioma()} aoMudar={escolherIdioma}
        opcoes={[
          { id: 'sistema', nome: t('idioma.sistema'), descricao: t('configuracoes.aparencia.agora', { nome: t(NOMES_IDIOMAS[detectarIdioma()]) }) },
          ...IDIOMAS_DISPONIVEIS.map(id => ({ id, nome: t(NOMES_IDIOMAS[id]), descricao: t('configuracoes.aparencia.idioma.nesteNavegador') })),
        ]} />
      <ChaveAnimacoes />
    </section>
  )
}
