// SPDX-License-Identifier: AGPL-3.0-or-later
import { t } from '../i18n/idioma.ts'
import type { Workspace } from '../api/tipos.ts'

interface AbasWorkspaceProps {
  workspaces: Workspace[]
  ativo: number
  aoEscolher: (id: number) => void
}

export function AbasWorkspace({ workspaces, ativo, aoEscolher }: AbasWorkspaceProps) {
  return (
    <div className="abas-workspace" role="tablist" aria-label={t("comum.workspaces.texto")}>
      {workspaces.map((workspace) => (
        <button
          key={workspace.id}
          type="button"
          role="tab"
          aria-selected={workspace.id === ativo}
          className="abas-workspace__aba"
          onClick={() => aoEscolher(workspace.id)}
        >
          <span className="abas-workspace__cor" style={{ background: workspace.cor }} />
          {workspace.nome}
        </button>
      ))}
    </div>
  )
}
