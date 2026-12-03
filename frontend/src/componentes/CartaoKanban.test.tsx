// SPDX-License-Identifier: AGPL-3.0-or-later
import { fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import type { PresencaAgente } from '../api/tipos.ts'
import { umCard } from '../test/apiFalsa.ts'
import { CartaoKanban } from './CartaoKanban.tsx'
import { DetalheCard } from './DetalheCard.tsx'

describe('checklist e presença no kanban', () => {
  it('o controle de recolhimento isola Enter e Espaço do sensor de teclado do arraste', () => {
    const aoAlternar = vi.fn()
    const aoPropagarTecla = vi.fn()
    render(
      <div onKeyDown={aoPropagarTecla}>
        <CartaoKanban card={umCard({ id: 7, numero: 7 })} aoAlternarRecolhimento={aoAlternar} />
      </div>,
    )

    const controle = screen.getByRole('button', { name: 'Recolher card #7' })
    fireEvent.keyDown(controle, { key: 'Enter' })
    fireEvent.keyDown(controle, { key: ' ' })

    expect(aoAlternar).not.toHaveBeenCalled()
    expect(aoPropagarTecla).not.toHaveBeenCalled()
    expect(controle).toHaveAttribute('aria-expanded', 'true')
  })

  it('mostra a contagem de passos e agente parado quando o sinal expirou ou não chegou', () => {
    const card = umCard({
      coluna: 'doing',
      agente_atual: 'claude',
      passos: [{ texto: 'Preparar a tela', concluido: true }, { texto: 'Revisar o fluxo', concluido: false }],
    })

    render(<CartaoKanban card={card} presencas={[]} />)

    expect(screen.getByText('1/2 passos')).toBeInTheDocument()
    expect(screen.getByText('Claude')).toBeInTheDocument()
    expect(screen.getByText('parado')).toBeInTheDocument()
    expect(screen.getByText('sem sinal recente')).toBeInTheDocument()
  })

  it('mostra atividade com ferramenta e arquivo quando a sessão está ativa no card', () => {
    const card = umCard({ id: 7, projeto_id: 3, coluna: 'doing', agente_atual: 'codex' })
    const presenca: PresencaAgente = {
      projeto_id: 3,
      projeto_slug: 'skyle',
      agente: 'codex',
      card_id: 7,
      evento: 'PostToolUse',
      ferramenta: 'Edit',
      arquivo: 'App.tsx',
      em: new Date().toISOString(),
      ativa: true,
    }

    render(<CartaoKanban card={card} presencas={[presenca]} />)

    expect(screen.getByText('trabalhando')).toBeInTheDocument()
    expect(screen.getByText('Edit · App.tsx')).toBeInTheDocument()
  })

  it('sem hooks, mostra o agente trabalhando pela última chamada MCP no card', () => {
    const card = umCard({ id: 8, projeto_id: 3, coluna: 'doing', agente_atual: 'claude' })
    const presenca: PresencaAgente = {
      projeto_id: 3,
      projeto_slug: 'skyle',
      agente: 'claude',
      card_id: 8,
      evento: 'MCP',
      ferramenta: 'skyle_passo',
      arquivo: null,
      em: new Date().toISOString(),
      ativa: true,
    }

    render(<CartaoKanban card={card} presencas={[presenca]} />)

    expect(screen.getByText('trabalhando')).toBeInTheDocument()
    expect(screen.getByText('via MCP · passo concluído')).toBeInTheDocument()
    expect(screen.queryByText('sem sinal recente')).not.toBeInTheDocument()
  })

  it('lista checklist somente para leitura no detalhe e expõe progresso e estados', () => {
    const card = umCard({ passos: [
      { texto: 'Mapear a ilha', concluido: true },
      { texto: 'Ajustar as nuvens', concluido: true },
      { texto: 'Conferir o motion', concluido: false },
    ] })

    render(<DetalheCard card={card} marcos={[]} aoFechar={() => {}} aoMudar={() => {}} />)

    expect(screen.getByText('2/3')).toBeInTheDocument()
    expect(screen.getByText('Mapear a ilha')).toBeInTheDocument()
    expect(screen.getByText('Ajustar as nuvens')).toBeInTheDocument()
    expect(screen.getByText('Conferir o motion')).toBeInTheDocument()
    expect(document.querySelectorAll('.detalhe-card__passo--feito')).toHaveLength(2)
  })

  it('separa quem criou dos agentes que trabalharam no card e no detalhe', () => {
    const card = umCard({ autor: 'voce', participantes: ['claude', 'codex'] })
    const renderizado = render(<CartaoKanban card={card} marco="1.5.0 Conforto" />)

    // Expandido: marco no cabeçalho e "Criado por" e "Trabalharam" numa linha só, com tooltip.
    expect(screen.getByText('1.5.0 Conforto')).toBeInTheDocument()
    expect(screen.getByRole('img', { name: 'Criado por Você' })).toBeInTheDocument()
    const trabalharam = screen.getByRole('img', { name: 'Trabalharam: Claude, Codex' })
    expect([...trabalharam.children].map((avatar) => avatar.getAttribute('title'))).toEqual(['Claude', 'Codex'])
    expect(trabalharam.textContent).toBe('CX')
    renderizado.rerender(<CartaoKanban card={card} marco="1.5.0 Conforto" recolhido />)

    // Recolhido: o rodapé leva o marco, quem trabalhou e o horário.
    expect(screen.getByText('1.5.0 Conforto')).toBeInTheDocument()
    expect(screen.getByRole('img', { name: 'Criado por Você; trabalharam: Claude, Codex' }).textContent).toBe('VCX')
    expect(document.querySelector('.kanban-card__rodape time')).not.toBeNull()
    renderizado.unmount()

    render(<DetalheCard card={card} marcos={[]} aoFechar={() => {}} aoMudar={() => {}} />)
    expect(screen.getByLabelText(/Criado por Você\. Trabalharam: Claude, Codex/)).toBeInTheDocument()
    expect(screen.getByText('Criado por')).toBeInTheDocument()
    expect(screen.getByText('Trabalharam')).toBeInTheDocument()
  })
})
