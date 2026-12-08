// SPDX-License-Identifier: AGPL-3.0-or-later
import type { Ator } from '../api/tipos.ts'
import { autorDe } from '../util/autores.ts'

/** Ponto colorido com o nome do autor (você, Claude, Codex ou Antigravity). */
export function SeloAutor({ ator }: { ator: Ator }) {
  const autor = autorDe(ator)
  return (
    <span className="selo-autor">
      <span className="ponto" style={{ background: autor.cor }} />
      {autor.nome}
    </span>
  )
}

/** Avatar quadrado com a inicial do autor; com `nomeado`, ganha o nome no tooltip. */
export function AvatarAutor({ ator, nomeado = false }: { ator: Ator; nomeado?: boolean }) {
  const autor = autorDe(ator)
  return (
    <span
      className="avatar-autor"
      style={{ background: autor.fundo, color: autor.texto }}
      title={nomeado ? autor.nome : undefined}
      aria-hidden="true"
    >
      {autor.inicial}
    </span>
  )
}

/** Avatares pequenos sobrepostos (cartões do Kanban), com o nome de cada um no tooltip. */
export function PilhaAutores({ atores, rotulo }: { atores: Ator[]; rotulo: string }) {
  return (
    <span className="pilha-autores" role="img" aria-label={rotulo}>
      {atores.map((ator) => <AvatarAutor key={ator} ator={ator} nomeado />)}
    </span>
  )
}
