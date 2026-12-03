// SPDX-License-Identifier: AGPL-3.0-or-later
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import '@fontsource/bricolage-grotesque/latin-600.css'
import '@fontsource/bricolage-grotesque/latin-700.css'
import '@fontsource/bricolage-grotesque/latin-800.css'
import '@fontsource/dm-sans/latin-400.css'
import '@fontsource/dm-sans/latin-500.css'
import '@fontsource/dm-sans/latin-600.css'
import '@fontsource/dm-sans/latin-700.css'
import '@fontsource/jetbrains-mono/latin-500.css'
import '../../docs/marca/tokens.css'
import './styles.css'
import './acabamento.css'
import './conforto.css'
import './tema.css'
import { App } from './App.tsx'
import { aplicarTema } from './util/tema.ts'
import { aplicarAnimacoes, pausarQuandoEscondida, pausarQuandoOcioso } from './util/animacoes.ts'
import { recarregarSeFaltarArquivo } from './util/recarregar.ts'
import { acompanharFocoDaJanela } from './util/desktop.ts'
import { aplicarIdioma } from './i18n/idioma.ts'

aplicarTema()
aplicarAnimacoes()
pausarQuandoEscondida()
pausarQuandoOcioso()
recarregarSeFaltarArquivo()
void acompanharFocoDaJanela()
aplicarIdioma()

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <App />
  </StrictMode>,
)
