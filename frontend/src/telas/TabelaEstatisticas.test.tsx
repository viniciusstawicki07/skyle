// SPDX-License-Identifier: AGPL-3.0-or-later
import { fireEvent, render, screen, within } from '@testing-library/react'
import { TabelaEstatisticas } from './TabelaEstatisticas.tsx'

it('ordena valores numéricos nas duas direções, preserva o total e deixa ausentes no fim', () => {
  render(<TabelaEstatisticas><thead><tr><th>Projeto</th><th>Custo</th></tr></thead><tbody>
    <tr><th scope="row">Alto</th><td data-ordem={1.2}>US$ 1,20</td></tr>
    <tr><th scope="row">Ausente</th><td data-ordem={null}>—</td></tr>
    <tr><th scope="row">Baixo</th><td data-ordem={1.11}>US$ 1,11</td></tr>
  </tbody><tfoot><tr><th>Total</th><td>US$ 2,31</td></tr></tfoot></TabelaEstatisticas>)
  const nomes = () => screen.getAllByRole('row').slice(1, -1).map((r) => within(r).getByRole('rowheader').textContent)
  fireEvent.click(screen.getByRole('button', { name: /Custo/ }))
  expect(nomes()).toEqual(['Baixo', 'Alto', 'Ausente'])
  expect(screen.getByRole('columnheader', { name: /Custo/ })).toHaveAttribute('aria-sort', 'ascending')
  fireEvent.click(screen.getByRole('button', { name: /Custo/ }))
  expect(nomes()).toEqual(['Alto', 'Baixo', 'Ausente'])
  expect(screen.getAllByRole('row').at(-1)).toHaveTextContent('Total')
})
