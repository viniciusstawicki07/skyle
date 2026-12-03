// SPDX-License-Identifier: AGPL-3.0-or-later
import '@testing-library/jest-dom/vitest'
import { cleanup, configure, getConfig, prettyDOM } from '@testing-library/react'
import { afterEach, vi } from 'vitest'
import { esquecerAtualizacao } from '../api/atualizacao.ts'
import { esquecerStatusAgentes } from '../api/useStatusAgentes.ts'

// Os testes existentes descrevem a interface padrão; os testes de idioma variam isto explicitamente.
Object.defineProperty(navigator, 'languages', { configurable: true, get: () => ['pt-BR'] })

// As telas encadeiam algumas buscas à API falsa; 1 s (padrão) fica justo com a máquina ocupada.
configure({
  asyncUtilTimeout: 3000,
  // Enquanto um findBy/waitFor tenta de novo (a cada 50 ms e a cada mudança no DOM), cada
  // tentativa que falha montava a página inteira em texto (prettyDOM) só para descartar.
  // Com a máquina ocupada, isso roubava a CPU da própria tela e estourava o tempo do teste.
  // O DOM continua no erro final: no tempo esgotado, o waitFor chama isto fora do polling.
  getElementError(mensagem, container) {
    const emPolling = (getConfig() as { _disableExpensiveErrorDiagnostics?: boolean })._disableExpensiveErrorDiagnostics
    const pagina = emPolling || !container ? '' : `

${prettyDOM(container)}`
    const erro = new Error(`${mensagem ?? ''}${pagina}`)
    erro.name = 'TestingLibraryElementError'
    return erro
  },
})

// As telas carregadas sob demanda (React.lazy, fase 15) são importadas aqui, antes dos
// testes: sem isso, o primeiro teste de cada arquivo a abrir uma delas pagava, dentro do
// próprio tempo limite, a transformação do módulo pelo Vite, e estourava com a máquina ocupada.
await Promise.all([
  import('../telas/TelaConfiguracoes.tsx'),
  import('../telas/TelaAtividade.tsx'),
  import('../telas/TelaSessao.tsx'),
  import('../componentes/PaletaComandos.tsx'),
  import('../telas/projeto/AbaEstatisticas.tsx'),
])

afterEach(() => {
  cleanup()
  esquecerStatusAgentes()
  esquecerAtualizacao()
  vi.unstubAllGlobals()
  vi.useRealTimers()
  localStorage.clear()
  window.history.replaceState(null, '', '/')
})
