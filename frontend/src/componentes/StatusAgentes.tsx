// SPDX-License-Identifier: AGPL-3.0-or-later
import { t, mensagensDinamicas } from '../i18n/idioma.ts'
import { useStatusAgentes } from '../api/useStatusAgentes.ts'
import { descricaoDaConexao, estadoDaConexao, NOME_AGENTE } from '../util/statusAgentes.ts'

const ROTULO_ESTADO = mensagensDinamicas(() => ({
  recente: t('comum.conectado'),
  antigo: t("comum.semSinalRecente.texto"),
  nunca: t("componentes.statusAgentes.nuncaConectado.texto"),
  erro: t("componentes.statusAgentes.erroAoAtualizarStatus.texto"),
  verificando: t("componentes.statusAgentes.verificandoConexao.texto"),
} as const))

/** Uma linha por agente: bolinha de estado, nome e "MCP há 3 min · hooks há 1 min". */
export function StatusAgentes({ variante = 'lateral' }: { variante?: 'lateral' | 'painel' }) {
  const status = useStatusAgentes()
  const dados = status?.dados ?? null
  const agentes = dados?.agentes ?? [
    { agente: 'claude' as const, mcp_em: null, hooks_em: null },
    { agente: 'codex' as const, mcp_em: null, hooks_em: null },
    { agente: 'antigravity' as const, mcp_em: null, hooks_em: null },
  ]
  // Relógio do servidor no momento da leitura: o status é renovado a cada 30 s.
  const agora = dados ? Date.parse(dados.agora) : 0

  return (
    <ul className={`status-agentes status-agentes--${variante}`} aria-label={t("componentes.statusAgentes.conexaoDosAgentes.texto")}>
      {agentes.map((item) => {
        const estado = status?.erro ? 'erro' : dados ? estadoDaConexao(item, agora) : 'verificando'
        const descricao = status?.erro
          ? dados
            ? t("componentes.statusAgentes.aAtualizacaoFalhouUltimoResultado.texto", { p0: descricaoDaConexao(item, agora) })
            : t("componentes.statusAgentes.naoFoiPossivelVerificarOStatusAgora.texto")
          : dados
            ? descricaoDaConexao(item, agora)
            : t("componentes.statusAgentes.verificandoConexao.rotulo")
        return (
          <li key={item.agente} className="status-agentes__item" title={descricao}>
            <span
              className={`status-agentes__ponto status-agentes__ponto--${estado}`}
              role="img"
              aria-label={ROTULO_ESTADO[estado]}
            />
            <span className="status-agentes__texto">
              <span className="status-agentes__nome">{NOME_AGENTE[item.agente]}</span>
              <span className="status-agentes__detalhe">{descricao}</span>
            </span>
          </li>
        )
      })}
    </ul>
  )
}
