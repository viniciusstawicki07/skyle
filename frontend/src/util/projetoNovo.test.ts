// SPDX-License-Identifier: AGPL-3.0-or-later
import {
  comandosDeCommit,
  nomeDePasta,
  nomeDoRepositorio,
  slugificar,
  urlDeRepositorioValida,
} from './projetoNovo.ts'

describe('sugestões do modal Adicionar projeto', () => {
  it.each([
    ['Bot Exemplo (v2)', 'bot-exemplo-v2'],
    ['Ação Fácil', 'acao-facil'],
    ['  --x--  ', 'x'],
  ])('slugificar(%j) = %j', (texto, slug) => {
    expect(slugificar(texto)).toBe(slug)
  })

  it('transforma nome de pasta em nome de projeto', () => {
    expect(nomeDePasta('bot-exemplo')).toBe('Bot Exemplo')
    expect(nomeDePasta('controle_ativos')).toBe('Controle Ativos')
    expect(nomeDePasta('OrcamentoDemo')).toBe('OrcamentoDemo')
  })

  it('tira o nome do repositório da URL', () => {
    expect(nomeDoRepositorio('https://github.com/stawix/bot-exemplo.git')).toBe('bot-exemplo')
    expect(nomeDoRepositorio('git@gitlab.com:grupo/app')).toBe('app')
    expect(urlDeRepositorioValida('https://github.com/stawix/skyle')).toBe(true)
    expect(urlDeRepositorioValida('github.com/stawix/skyle')).toBe(false)
  })

  it('monta os comandos sem executar nada', () => {
    expect(comandosDeCommit(['.skyle.toml', 'AGENTS.md'])).toBe(
      'git add .skyle.toml AGENTS.md\ngit commit -m "chore: liga o projeto ao Skyle"',
    )
  })
})
