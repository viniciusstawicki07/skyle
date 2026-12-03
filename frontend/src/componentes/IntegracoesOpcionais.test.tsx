// SPDX-License-Identifier: AGPL-3.0-or-later
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { api } from '../api/cliente.ts'
import { CadastroAgentes, IntegracoesOpcionais } from './IntegracoesOpcionais.tsx'
import { SeloAutor } from './SeloAutor.tsx'

beforeEach(() => {
  vi.spyOn(api, "opcionais").mockResolvedValue({ ai_memory: true })
  vi.spyOn(api, "salvarOpcionais").mockResolvedValue({ ai_memory: false })
  vi.spyOn(api, "agentes").mockResolvedValue([
    { id: 'claude', nome: 'Claude Code', presenca: true, uso: true },
    { id: 'assistente-exemplo', nome: 'Assistente Exemplo', presenca: false, uso: false },
  ])
})

afterEach(() => vi.restoreAllMocks())

it('permite desligar memória globalmente com confirmação de salvamento', async () => {
  render(<IntegracoesOpcionais />)
  fireEvent.click(await screen.findByRole('checkbox', { name: 'Permitir ai-memory' }))
  await waitFor(() => expect(api.salvarOpcionais).toHaveBeenCalledWith(false))
  expect(await screen.findByText('Integração salva.')).toBeInTheDocument()
  expect(screen.queryByText('Memória não cadastrada')).not.toBeInTheDocument()
})

it('explica capacidades e informa o identificador MCP do agente cadastrado', async () => {
  vi.spyOn(api, "cadastrarAgente").mockResolvedValue({ id: 'novo-agente', nome: 'Novo Agente', presenca: false, uso: false })
  render(<CadastroAgentes />)
  expect(await screen.findByText(/MCP; presença e uso indisponíveis/)).toBeInTheDocument()
  fireEvent.change(screen.getByLabelText('Nome do agente'), { target: { value: 'Novo Agente' } })
  fireEvent.click(screen.getByRole('button', { name: 'Cadastrar agente' }))
  expect(await screen.findByRole('status')).toHaveTextContent('agente="novo-agente"')
})

it('exibe autoria de agentes adicionais usando tokens neutros', () => {
  render(<><SeloAutor ator="assistente-exemplo" /><SeloAutor ator="constructor" /></>)
  expect(screen.getByText('assistente-exemplo')).toBeInTheDocument()
  expect(screen.getByText('constructor')).toBeInTheDocument()
})
