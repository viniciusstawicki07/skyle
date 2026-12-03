// SPDX-License-Identifier: AGPL-3.0-or-later
// Prepara o app para o vídeo: modo demonstração (dados fictícios, só em memória), tema
// escuro e o idioma da composição. Acrescenta dois projetos fictícios ao workspace de
// demonstração para o mapa ter mais ilhas.
import { atenderDemo, iniciarModoDemo, modoDemoAtivo } from '../../../frontend/src/api/demo.ts'
import { escolherIdioma, idiomaAtual } from '../../../frontend/src/i18n/idioma.ts'
import { aplicarTema } from '../../../frontend/src/util/tema.ts'
import { TEXTOS, type Idioma } from '../textos.ts'

let preparado = false

export function prepararApp(idioma: Idioma): void {
  const alvo = idioma === 'en' ? 'en' : 'pt-BR'
  if (idiomaAtual() !== alvo) escolherIdioma(alvo)
  aplicarTema('escuro')
  if (preparado && modoDemoAtivo()) return
  preparado = true
  iniciarModoDemo()
  for (const projeto of TEXTOS[idioma].projetosExtras) {
    void atenderDemo('POST', '/api/projetos', {
      corpo: { ...projeto, modo: 'repo', workspace_id: 7001, descricao: '' },
    })
  }
}
