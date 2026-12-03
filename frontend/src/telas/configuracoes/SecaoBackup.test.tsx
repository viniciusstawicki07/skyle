// SPDX-License-Identifier: AGPL-3.0-or-later
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { App } from '../../App.tsx'
import { entrarEm, instalarApiFalsa, umEstadoBackup, umProjeto, umResumo } from '../../test/apiFalsa.ts'

function abrir(caminho: string, backup = umEstadoBackup()) {
  const projeto = umProjeto()
  const falsa = instalarApiFalsa({ projetos: [projeto], resumos: [umResumo(projeto)], backup })
  entrarEm(caminho)
  render(<App />)
  return falsa
}

const secao = async () => {
  const titulo = await screen.findByRole('heading', { name: 'Backup' })
  return titulo.closest('section') as HTMLElement
}

describe('Configurações › Backup', () => {
  it('mostra o último backup, o destino e os pacotes', async () => {
    abrir('/configuracoes/backup')
    const painel = await secao()
    expect(await within(painel).findByText(/Último backup há 1 h/)).toBeInTheDocument()
    expect(within(painel).getByText('/backups')).toBeInTheDocument()
    expect(within(painel).getByRole('cell', { name: 'diário' })).toBeInTheDocument()
    expect(within(painel).getByRole('cell', { name: 'excluídos' })).toBeInTheDocument()
    expect(within(painel).queryByText(/mesmo volume dos dados/)).not.toBeInTheDocument()
  })

  it('avisa quando o backup fica no mesmo volume dos dados', async () => {
    abrir('/configuracoes/backup', umEstadoBackup({ mesmo_lugar_dos_dados: true, destino: '/data/backups' }))
    const painel = await secao()
    expect(await within(painel).findByText(/mesmo volume dos dados/)).toBeInTheDocument()
  })

  it('"Fazer agora" chama a API e mostra o resultado', async () => {
    const falsa = abrir('/configuracoes/backup')
    const painel = await secao()
    fireEvent.click(await within(painel).findByRole('button', { name: 'Fazer agora' }))
    expect(await within(painel).findByText('Backup feito.')).toBeInTheDocument()
    expect(falsa.chamadas.some((chamada) => chamada.caminho === '/api/backup/agora')).toBe(true)
  })

  it('o modo criptografado pede senha e explica onde ela fica', async () => {
    const falsa = abrir('/configuracoes/backup')
    const painel = await secao()
    fireEvent.click(await within(painel).findByRole('radio', { name: /Criptografar com senha/ }))
    expect(within(painel).getByText(/a senha fica guardada nesta máquina/)).toBeInTheDocument()
    fireEvent.change(within(painel).getByLabelText(/Senha do backup/), { target: { value: 'senha comprida' } })
    fireEvent.click(screen.getByRole('button', { name: 'Salvar alterações' }))
    expect(await within(painel).findByText('Configuração salva.')).toBeInTheDocument()
    const chamada = falsa.chamadas.find((item) => item.caminho === '/api/backup/config')
    expect(chamada?.corpo).toMatchObject({ modo: 'criptografar', senha: 'senha comprida', horario: '03:00' })
  })

  it('restaurar pede confirmação antes de chamar a API', async () => {
    const falsa = abrir('/configuracoes/backup')
    const painel = await secao()
    const linha = (await within(painel).findByRole('cell', { name: 'diário' })).closest('tr') as HTMLElement
    fireEvent.click(within(linha).getByRole('button', { name: 'Restaurar' }))
    expect(within(painel).getByText(/Todos os dados atuais serão trocados/)).toBeInTheDocument()
    expect(falsa.chamadas.some((chamada) => chamada.caminho === '/api/backup/restaurar')).toBe(false)
    fireEvent.click(within(painel).getByRole('button', { name: 'Cancelar' }))
    await waitFor(() => expect(within(painel).queryByText(/Todos os dados atuais/)).not.toBeInTheDocument())
  })

  it('lista os backups antigos e só remove o snapshot depois de confirmar', async () => {
    const antigo = {
      nome: 'fase-0012.sqlite',
      tamanho: 2_048,
      modificado_em: '2026-10-20T03:00:00+00:00',
      modificado_ns: '1792465200000000000',
      identidade: '1:abcd',
    }
    const falsa = abrir(
      '/configuracoes/backup',
      umEstadoBackup({ backups_antigos: [antigo] }),
    )
    const painel = await secao()
    expect(within(painel).getByText('fase-0012.sqlite')).toBeInTheDocument()
    expect(within(painel).getByText(/Total: 1 arquivo · 2 KB/)).toBeInTheDocument()
    expect(falsa.chamadas.some((chamada) => chamada.caminho === '/api/backup/desenvolvimento/remover')).toBe(false)

    fireEvent.click(within(painel).getByRole('button', { name: 'Remover backups antigos' }))
    const confirmacao = within(painel).getByRole('alertdialog', { name: 'Confirmar remoção de backups antigos' })
    expect(within(confirmacao).getByText(/Essa ação não pode ser desfeita/)).toBeInTheDocument()
    fireEvent.click(within(confirmacao).getByRole('button', { name: 'Cancelar' }))
    expect(falsa.chamadas.some((chamada) => chamada.caminho === '/api/backup/desenvolvimento/remover')).toBe(false)

    fireEvent.click(within(painel).getByRole('button', { name: 'Remover backups antigos' }))
    fireEvent.click(within(painel).getByRole('button', { name: 'Confirmar remoção' }))
    expect(await within(painel).findByText(/1 backup antigo removido/)).toBeInTheDocument()
    const chamada = falsa.chamadas.find((item) => item.caminho === '/api/backup/desenvolvimento/remover')
    expect(chamada?.corpo).toEqual({ confirmar: true, arquivos: [antigo] })
    expect(await within(painel).findByText('Nenhum backup antigo elegível.')).toBeInTheDocument()
  })

  it('atualiza a lista quando o snapshot confirmado mudou', async () => {
    const antigo = {
      nome: 'antes-0015-0016.sqlite',
      tamanho: 1_024,
      modificado_em: '2026-10-20T03:00:00+00:00',
      modificado_ns: '1792465200000000000',
      identidade: '1:bcde',
    }
    const novo = { ...antigo, nome: 'fase-0017.sqlite' }
    const falsa = abrir('/configuracoes/backup', umEstadoBackup({ backups_antigos: [antigo] }))
    const painel = await secao()
    fireEvent.click(within(painel).getByRole('button', { name: 'Remover backups antigos' }))
    falsa.banco.backup.backups_antigos.push(novo)
    fireEvent.click(within(painel).getByRole('button', { name: 'Confirmar remoção' }))

    expect(await within(painel).findByRole('alert')).toHaveTextContent(/a lista mudou/)
    expect(await within(painel).findByText('fase-0017.sqlite')).toBeInTheDocument()
    expect(within(painel).getByRole('button', { name: 'Remover backups antigos' })).toBeEnabled()
  })

  it('preserva o resultado da remoção quando a atualização posterior falha', async () => {
    const antigo = {
      nome: 'fase-0018.sqlite',
      tamanho: 2_048,
      modificado_em: '2026-10-20T03:00:00+00:00',
      modificado_ns: '1792465200000000000',
      identidade: '1:cdef',
    }
    const falsa = abrir('/configuracoes/backup', umEstadoBackup({ backups_antigos: [antigo] }))
    const painel = await secao()
    const implementarFetch = falsa.fetch.getMockImplementation()
    let remocaoConcluida = false
    falsa.fetch.mockImplementation(async (entrada, init) => {
      const url = new URL(String(entrada), 'http://localhost')
      const metodo = init?.method ?? 'GET'
      if (remocaoConcluida && url.pathname === '/api/backup' && metodo === 'GET') {
        return Response.json({ detail: 'falha de leitura' }, { status: 500 })
      }
      const resposta = await implementarFetch!(entrada, init)
      if (url.pathname === '/api/backup/desenvolvimento/remover' && metodo === 'POST') {
        remocaoConcluida = true
      }
      return resposta
    })

    fireEvent.click(within(painel).getByRole('button', { name: 'Remover backups antigos' }))
    fireEvent.click(within(painel).getByRole('button', { name: 'Confirmar remoção' }))

    expect(await within(painel).findByText(/1 backup antigo removido.*Não foi possível atualizar a lista/)).toBeInTheDocument()
    expect(within(painel).queryByText('fase-0018.sqlite')).not.toBeInTheDocument()
    expect(within(painel).getByRole('button', { name: 'Atualizar lista' })).toBeEnabled()
    expect(within(painel).queryByRole('button', { name: 'Remover backups antigos' })).not.toBeInTheDocument()
  })
})

describe('Aviso do backup na home', () => {
  it('aparece quando o último backup falhou e leva à seção Backup', async () => {
    abrir('/', umEstadoBackup({ alerta: 'o último backup falhou' }))
    fireEvent.click(await screen.findByRole('button', { name: /Backup: o último backup falhou/ }))
    expect(window.location.pathname).toBe('/configuracoes/backup')
  })

  it('não aparece com o backup em dia', async () => {
    abrir('/')
    await screen.findByRole('heading', { name: 'Onde parei' })
    expect(screen.queryByRole('button', { name: /Backup:/ })).not.toBeInTheDocument()
  })
})
