// SPDX-License-Identifier: AGPL-3.0-or-later
import { render } from '@testing-library/react'
import { Island, type IslandProps } from './Island.tsx'
import { agenteTrabalhando, varianteDoProjeto } from '../util/ilha.ts'
import type { PresencaAgente } from '../api/tipos.ts'

function desenhar(props: IslandProps) {
  const { container } = render(<Island {...props} />)
  const raiz = container.querySelector<HTMLElement>('.ilha')!
  const opacidade = (parte: string) =>
    [...container.querySelectorAll(`[data-parte="${parte}"]`)].map((el) => el.getAttribute('opacity'))
  const cor = (parte: string) => container.querySelector(`[data-parte="${parte}"]`)!.getAttribute('data-cor')
  return { raiz, opacidade, cor }
}

describe('Island', () => {
  it.each([
    { stage: 1, andaime: ['1'], predio: ['0'], cidade: ['0', '0'] },
    { stage: 2, andaime: ['0'], predio: ['1'], cidade: ['0', '0'] },
    { stage: 3, andaime: ['0'], predio: ['1'], cidade: ['1', '1'] },
  ] as const)('estágio $stage mostra as construções certas', ({ stage, andaime, predio, cidade }) => {
    const ilha = desenhar({ stage })

    expect(ilha.raiz).toHaveAttribute('data-stage', String(stage))
    expect(ilha.opacidade('andaime')).toEqual(andaime)
    expect(ilha.opacidade('predio')).toEqual(predio)
    expect(ilha.opacidade('cidade')).toEqual(cidade)
  })

  it.each([
    { heat: 'hot', grama: '#86CF6E', cachoeira: '1', nuvens: '0' },
    { heat: 'warm', grama: '#B3D27F', cachoeira: '0', nuvens: '0' },
    { heat: 'cold', grama: '#C9D1CB', cachoeira: '0', nuvens: '1' },
  ] as const)('calor $heat muda vegetação, cachoeira e nuvens', ({ heat, grama, cachoeira, nuvens }) => {
    const ilha = desenhar({ heat })

    expect(ilha.cor('grama')).toBe(grama)
    expect(ilha.opacidade('cachoeira')).toEqual([cachoeira])
    expect(ilha.opacidade('nuvens')).toEqual([nuvens])
  })

  it('pinta pelos tokens da paleta, sem filtro no elemento (#141)', () => {
    const { container } = render(<Island heat="cold" />)
    const raiz = container.querySelector<HTMLElement>('.ilha')!

    expect(raiz.style.filter).toBe('')
    expect(raiz).toHaveAttribute('data-heat', 'cold')
    expect(container.querySelector<SVGElement>('[data-parte="grama"]')!.style.fill).toBe('var(--sk-ilha-c-c9d1cb, #C9D1CB)')
  })

  it('cada peça animada fica numa camada própria, fora do desenho parado', () => {
    const { container } = render(<Island kind="infra" stage={2} variante={1} agente="claude" bug />)
    const desenho = container.querySelector('.ilha__desenho')!

    expect(desenho.querySelector('[class*="ilh-"]')).toBeNull()
    for (const classe of ['ilh-agua', 'ilh-passaro', 'ilh-moinho', 'ilh-led', 'ilh-antena', 'ilh-faisca', 'ilh-farol']) {
      const pecas = [...container.querySelectorAll(`.${classe}`)]
      expect(pecas.length, classe).toBeGreaterThan(0)
      pecas.forEach((peca) => expect(peca).toHaveClass('ilh-camada'))
    }
  })

  it('acende o farol só com bug aberto', () => {
    expect(desenhar({ bug: true }).opacidade('farol')).toEqual(['1'])
    expect(desenhar({ bug: false }).opacidade('farol')).toEqual(['0'])
  })

  it.each([
    { kind: 'web', face: '#2BB7A8' },
    { kind: 'mobile', face: '#4C8DF6' },
    { kind: 'desktop', face: '#8B7CF6' },
    { kind: 'reverse', face: '#5A6B80' },
  ] as const)('tipo $kind pinta os prédios', ({ kind, face }) => {
    expect(desenhar({ kind }).cor('predio-face')).toBe(face)
  })

  it.each([
    { kind: 'infra', parte: 'datacenter', face: '#3F6680' },
    { kind: 'jogo', parte: 'castelo', face: '#D27650' },
  ] as const)('tipo $kind troca o prédio por $parte', ({ kind, parte, face }) => {
    const { container } = render(<Island kind={kind} stage={2} />)

    expect(container.querySelector('[data-parte="predio"]')).toBeNull()
    const construcao = container.querySelector(`[data-parte="${parte}"]`)!
    expect(construcao).toHaveAttribute('opacity', '1')
    expect(construcao.querySelector('[data-parte="predio-face"]')).toHaveAttribute('data-cor', face)
  })

  it('anima LEDs e antena do data center e a bandeira do castelo', () => {
    const infra = render(<Island kind="infra" stage={2} />).container
    expect(infra.querySelectorAll('.ilh-led')).toHaveLength(3)
    expect(infra.querySelector('.ilh-antena')).not.toBeNull()
    const jogo = render(<Island kind="jogo" stage={2} />).container
    expect(jogo.querySelector('.ilh-bandeira')).not.toBeNull()
  })

  it('peça escondida não ganha animação', () => {
    const { container } = render(<Island kind="jogo" stage={1} heat="cold" />)

    expect(container.querySelector('.ilh-bandeira')).toBeNull()
    expect(container.querySelector('.ilh-agua')).toBeNull()
    expect(container.querySelector('.ilh-passaro')).toBeNull()
    expect(container.querySelector('.ilh-farol')).toBeNull()
    expect(container.querySelector('.ilh-guindaste')).not.toBeNull()
    expect(container.querySelector('.ilh-nuvens')).not.toBeNull()
  })

  it.each([
    { variante: 0, pinheiros: 6, redondas: 0, moinho: false, casinha: false },
    { variante: 1, pinheiros: 0, redondas: 4, moinho: true, casinha: false },
    { variante: 2, pinheiros: 4, redondas: 0, moinho: false, casinha: true },
  ] as const)('variante $variante muda a vegetação', ({ variante, pinheiros, redondas, moinho, casinha }) => {
    const { container } = render(<Island variante={variante} stage={2} />)

    expect(container.querySelectorAll('[data-parte="pinheiro"]')).toHaveLength(pinheiros)
    expect(container.querySelectorAll('[data-parte="arvore-redonda"]')).toHaveLength(redondas)
    expect(Boolean(container.querySelector('.ilh-moinho'))).toBe(moinho)
    expect(container.querySelectorAll('.ilh-fumaca')).toHaveLength(casinha ? 3 : 0)
    expect(Boolean(container.querySelector('[data-parte="plantacao"]'))).toBe(casinha)
  })

  it('a variante 0 mantém os pinheiros da arte original', () => {
    const { container } = render(<Island />)
    const primeiros = [...container.querySelectorAll('[data-parte="pinheiro"] polygon')].slice(0, 2)

    expect(primeiros.map((el) => el.getAttribute('points'))).toEqual(['41,96 48,76 55,96', '48,76 55,96 48,96'])
  })

  it.each([
    { agente: 'claude', classe: 'ilh-faiscas--claude' },
    { agente: 'codex', classe: 'ilh-faiscas--codex' },
    { agente: 'gemini', classe: 'ilh-faiscas--outro' },
  ])('faíscas na cor de $agente', ({ agente, classe }) => {
    const { container } = render(<Island agente={agente} />)

    expect(container.querySelector('[data-parte="faiscas"]')).toHaveClass(classe)
    expect(container.querySelectorAll('.ilh-faisca')).toHaveLength(3)
  })

  it('sem agente trabalhando, nada de faíscas', () => {
    const { container } = render(<Island />)

    expect(container.querySelector('[data-parte="faiscas"]')).toBeNull()
  })

  it('usa os padrões do mockup sem props', () => {
    const ilha = desenhar({})

    expect(ilha.raiz).toHaveAttribute('data-stage', '2')
    expect(ilha.raiz).toHaveAttribute('data-heat', 'hot')
    expect(ilha.raiz).toHaveAttribute('data-kind', 'web')
    expect(ilha.opacidade('farol')).toEqual(['0'])
  })

  it('é decorativa para leitores de tela', () => {
    const { container } = render(<Island />)

    expect(container.querySelector('svg')).toHaveAttribute('aria-hidden', 'true')
  })
})

describe('variante e agente da ilha', () => {
  it('a variante padrão sai do id e a escolhida vence', () => {
    expect([1, 2, 3, 4].map((id) => varianteDoProjeto({ id }))).toEqual([1, 2, 0, 1])
    expect(varianteDoProjeto({ id: 4, variante_ilha: null })).toBe(1)
    expect(varianteDoProjeto({ id: 4, variante_ilha: 2 })).toBe(2)
  })

  it('pega só a sessão ativa do projeto', () => {
    const base = { projeto_slug: 'x', card_id: null, evento: 'PreToolUse', ferramenta: null, arquivo: null, em: '2026-11-24T10:00:00Z' }
    const presencas: PresencaAgente[] = [
      { ...base, projeto_id: 1, agente: 'codex', ativa: false },
      { ...base, projeto_id: 2, agente: 'claude', ativa: true },
    ]
    expect(agenteTrabalhando(presencas, 1)).toBeNull()
    expect(agenteTrabalhando(presencas, 2)).toBe('claude')
  })
})
