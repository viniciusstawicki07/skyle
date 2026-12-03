// SPDX-License-Identifier: AGPL-3.0-or-later
import { fireEvent, render, screen } from '@testing-library/react'
import { consultaDoPeriodo, type EscolhaPeriodo } from '../util/uso.ts'
import { FiltroPeriodo } from './FiltroPeriodo.tsx'

describe('Filtro de período', () => {
  it('oferece "Desde o início" só onde a tela aceita', () => {
    const { rerender } = render(<FiltroPeriodo escolha={{ tipo: 'dias', dias: 7 }} aoMudar={() => {}} />)
    expect(screen.queryByRole('button', { name: 'Desde o início' })).not.toBeInTheDocument()

    const aoMudar = vi.fn<(escolha: EscolhaPeriodo) => void>()
    rerender(<FiltroPeriodo escolha={{ tipo: 'dias', dias: 7 }} aoMudar={aoMudar} permitirTodo />)
    fireEvent.click(screen.getByRole('button', { name: 'Desde o início' }))
    expect(aoMudar).toHaveBeenCalledWith({ tipo: 'todo' })

    rerender(<FiltroPeriodo escolha={{ tipo: 'todo' }} aoMudar={aoMudar} permitirTodo />)
    expect(screen.getByRole('button', { name: 'Desde o início' })).toHaveAttribute('aria-pressed', 'true')
  })

  it('pede todo o período ao servidor', () => {
    expect(consultaDoPeriodo({ tipo: 'todo' })).toBe('todo=true')
  })
})
