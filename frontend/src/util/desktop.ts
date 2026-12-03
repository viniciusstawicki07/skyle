// SPDX-License-Identifier: AGPL-3.0-or-later
import { useEffect, useState } from 'react'

// Ponte com o aplicativo desktop (pywebview). No navegador comum ela não existe e
// tudo aqui devolve null: a interface segue igual à do Docker.

export interface PonteDesktop {
  token: () => Promise<string | null>
  escolher_pasta: () => Promise<string | null>
  abrir_pasta_de_dados: () => Promise<boolean>
  abrir_arquivo?: (caminho: string) => Promise<boolean>
  /** Foco da janela, para o silêncio dos avisos "com a janela do Skyle em foco" (fase 24). */
  foco?: (emFoco: boolean) => Promise<boolean>
}

declare global {
  interface Window {
    pywebview?: { api?: Partial<PonteDesktop> }
  }
}

function ponteCompleta(): PonteDesktop | null {
  const api = window.pywebview?.api
  if (api && typeof api.token === 'function') return api as PonteDesktop
  return null
}

/** Espera o pywebview injetar a ponte (evento `pywebviewready`), por até `espera` ms. */
export function ponteDesktop(espera = 3000): Promise<PonteDesktop | null> {
  const pronta = ponteCompleta()
  if (pronta) return Promise.resolve(pronta)
  return new Promise((resolver) => {
    const concluir = () => {
      window.clearTimeout(limite)
      window.removeEventListener('pywebviewready', concluir)
      resolver(ponteCompleta())
    }
    const limite = window.setTimeout(concluir, espera)
    window.addEventListener('pywebviewready', concluir)
  })
}

/** Conta ao aplicativo desktop quando a janela ganha ou perde o foco; nada fora dele. */
export async function acompanharFocoDaJanela(): Promise<void> {
  if ((await modoDoServidor()) !== 'desktop') return
  const ponte = await ponteDesktop(5000)
  const foco = ponte?.foco
  if (!foco) return
  const informar = () => {
    void foco(document.visibilityState === 'visible' && document.hasFocus()).catch(() => undefined)
  }
  window.addEventListener('focus', informar)
  window.addEventListener('blur', informar)
  document.addEventListener('visibilitychange', informar)
  informar()
}

/** Modo do servidor pelo /health (sem token): 'desktop', 'servidor' ou null se não respondeu. */
export async function modoDoServidor(): Promise<string | null> {
  try {
    const resposta = await fetch('/health')
    if (!resposta.ok) return null
    const corpo = (await resposta.json()) as { modo?: unknown }
    return typeof corpo.modo === 'string' ? corpo.modo : null
  } catch {
    return null
  }
}

/** Token entregue pelo aplicativo desktop; null fora dele. */
export async function tokenDoDesktop(): Promise<string | null> {
  if ((await modoDoServidor()) !== 'desktop') return null
  const ponte = await ponteDesktop()
  if (!ponte) return null
  try {
    return await ponte.token()
  } catch {
    return null
  }
}

let modoEmCache: Promise<string | null> | null = null

/** Modo do servidor lido uma vez por carregamento da página. */
function modoUmaVez(): Promise<string | null> {
  modoEmCache ??= modoDoServidor()
  return modoEmCache
}

/** Se a interface está dentro do aplicativo desktop (false até saber). */
export function useModoDesktop(): boolean {
  const [desktop, setDesktop] = useState(false)
  useEffect(() => {
    let vivo = true
    void modoUmaVez().then((modo) => {
      if (vivo) setDesktop(modo === 'desktop')
    })
    return () => {
      vivo = false
    }
  }, [])
  return desktop
}

/** Só para os testes: esquece o modo lido. */
export function esquecerModo(): void {
  modoEmCache = null
}
