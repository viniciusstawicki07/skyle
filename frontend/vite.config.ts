// SPDX-License-Identifier: AGPL-3.0-or-later
import { fileURLToPath } from 'node:url'
import react from '@vitejs/plugin-react'
import { searchForWorkspaceRoot } from 'vite'
import { defineConfig } from 'vitest/config'

// changeOrigin: o backend só aceita o Host 127.0.0.1:8420 (proteção contra DNS rebinding).
const backend = { target: 'http://127.0.0.1:8420', changeOrigin: true }
// Tokens e símbolo vêm direto de docs/marca/, fonte única da marca.
const marca = fileURLToPath(new URL('../docs/marca', import.meta.url))

export default defineConfig({
  plugins: [react()],
  server: {
    host: '127.0.0.1',
    port: 5173,
    proxy: {
      '/health': backend,
      '/api': backend,
      '/mcp': backend,
      '/docs': backend,
      '/openapi.json': backend,
    },
    fs: { allow: [searchForWorkspaceRoot(process.cwd()), marca] },
  },
  test: {
    environment: 'jsdom',
    globals: true,
    setupFiles: ['./src/test/setup.ts'],
    // Os testes de tela são presos à CPU (jsdom). Com um worker por núcleo lógico eles disputam
    // a CPU entre si e qualquer pico da máquina estoura os 5 s; com metade, o total fica igual
    // (cerca de 30 s) e cada teste leva metade do tempo.
    maxWorkers: '50%',
    // O teste de contraste lê o tokens.css como texto (?raw); sem isto o Vitest o entrega vazio.
    css: { include: [/tokens\.css/] },
  },
})
