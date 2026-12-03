// SPDX-License-Identifier: AGPL-3.0-or-later
import { t } from '../i18n/idioma.ts'
// A imagem do anexo vem de /api/anexos/{id}, que exige o token; por isso é
// baixada com fetch e exibida por um endereço local (blob:), liberado ao sair.

import { useEffect, useState } from 'react'
import { api } from '../api/cliente.ts'
import type { Anexo } from '../api/tipos.ts'

export function ImagemAnexo({ anexo, descricao }: { anexo: Anexo; descricao: string }) {
  const [endereco, setEndereco] = useState<{ id: number; url: string } | null>(null)

  useEffect(() => {
    if (typeof URL.createObjectURL !== 'function') return
    const controle = new AbortController()
    let criado: string | null = null
    api.imagemDoAnexo(anexo.id, controle.signal).then(
      (imagem) => {
        criado = URL.createObjectURL(imagem)
        setEndereco({ id: anexo.id, url: criado })
      },
      () => {
        // Sem a imagem, fica o espaço reservado.
      },
    )
    return () => {
      controle.abort()
      if (criado) URL.revokeObjectURL(criado)
    }
  }, [anexo.id])

  const url = endereco?.id === anexo.id ? endereco.url : null
  return (
    <figure className="anexo">
      {url ? (
        <a href={url} target="_blank" rel="noreferrer">
          <img src={url} alt={descricao} />
        </a>
      ) : (
        <span className="anexo__carregando">{t("componentes.imagemAnexo.carregandoImagem.texto")}</span>
      )}
    </figure>
  )
}
