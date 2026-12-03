// SPDX-License-Identifier: AGPL-3.0-or-later
// Depois de uma versão nova, uma janela aberta (ou o cache do WebView2) ainda pode estar com
// o index.html antigo, que aponta para arquivos que não existem mais. O Vite avisa com
// `vite:preloadError`; a página recarrega uma vez para buscar a versão nova, em vez de
// ficar cinza. A marca na sessão evita um laço se o arquivo faltar de verdade.

const CHAVE = 'skyle.recarregouPorVersao'

/** Marca a recarga na sessão e diz se ela já tinha acontecido (sem armazenamento: não recarrega). */
function jaRecarregou(janela: Window): boolean {
  try {
    const marcada = janela.sessionStorage.getItem(CHAVE) === '1'
    janela.sessionStorage.setItem(CHAVE, '1')
    return marcada
  } catch {
    return true
  }
}

export function recarregarSeFaltarArquivo(janela: Window = window): void {
  janela.addEventListener('vite:preloadError', (evento) => {
    if (jaRecarregou(janela)) return
    evento.preventDefault()
    janela.location.reload()
  })
  // Carregou certo: uma falha futura (outra versão nova) pode recarregar de novo.
  janela.setTimeout(() => {
    try {
      janela.sessionStorage.removeItem(CHAVE)
    } catch {
      // sem armazenamento: nada a limpar
    }
  }, 10_000)
}
