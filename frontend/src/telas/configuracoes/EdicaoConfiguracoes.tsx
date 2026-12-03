// SPDX-License-Identifier: AGPL-3.0-or-later
import { t } from '../../i18n/idioma.ts'
/* eslint-disable react-refresh/only-export-components -- provedor e hooks formam a API da edição por seção. */
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { registrarProtecaoNavegacao } from '../../rotas.ts'

interface FormularioRegistrado {
  alterado: boolean
  valido: boolean
  salvar: () => Promise<boolean>
}

interface ContextoEdicao {
  registrar: (id: string, formulario: FormularioRegistrado | null) => void
  salvando: boolean
}

const Contexto = createContext<ContextoEdicao | null>(null)

/** Registra um formulário da seção ativa para a única ação de salvar da página. */
export function useFormularioConfiguracao(
  id: string,
  alterado: boolean,
  valido: boolean,
  salvar: () => Promise<boolean>,
): boolean {
  const contexto = useContext(Contexto)
  const registrar = contexto?.registrar
  const salvarAtual = useRef(salvar)

  useEffect(() => {
    salvarAtual.current = salvar
  }, [salvar])

  useEffect(() => {
    if (!registrar) return
    registrar(id, { alterado, valido, salvar: () => salvarAtual.current() })
    return () => registrar(id, null)
  }, [alterado, id, registrar, valido])
  return contexto?.salvando ?? false
}

export function useSalvamentoConfiguracoes(): boolean {
  return useContext(Contexto)?.salvando ?? false
}

export function EdicaoConfiguracoes({ children }: { children: ReactNode }) {
  const [formularios, setFormularios] = useState<Map<string, FormularioRegistrado>>(() => new Map())
  const [salvando, setSalvando] = useState(false)
  const [mensagem, setMensagem] = useState<{ texto: string; erro: boolean } | null>(null)

  const registrar = useCallback((id: string, formulario: FormularioRegistrado | null) => {
    setFormularios((atuais) => {
      const novos = new Map(atuais)
      if (formulario?.alterado) novos.set(id, formulario)
      else novos.delete(id)
      return novos
    })
  }, [])

  const contexto = useMemo(() => ({ registrar, salvando }), [registrar, salvando])
  const alterados = [...formularios.values()].filter((formulario) => formulario.alterado)
  const haAlteracoes = alterados.length > 0
  const podeSalvar = alterados.length > 0 && alterados.every((formulario) => formulario.valido)
  const tinhaAlteracoes = useRef(false)

  useEffect(() => {
    if (!tinhaAlteracoes.current && haAlteracoes) setMensagem(null)
    tinhaAlteracoes.current = haAlteracoes
  }, [haAlteracoes])

  useEffect(() => {
    if (!haAlteracoes) return
    const liberar = registrarProtecaoNavegacao(() => {
      if (salvando) {
        window.alert(t("configuracoes.edicaoConfiguracoes.salvamentoEmAndamentoAguardeAConclusaoAntesDeSair.texto"))
        return false
      }
      return window.confirm(t("configuracoes.edicaoConfiguracoes.haAlteracoesNaoSalvasDesejaDescartaLasESair.texto"))
    })
    const antesDeSair = (evento: BeforeUnloadEvent) => {
      evento.preventDefault()
      evento.returnValue = ''
    }
    window.addEventListener('beforeunload', antesDeSair)
    return () => {
      liberar()
      window.removeEventListener('beforeunload', antesDeSair)
    }
  }, [haAlteracoes, salvando])

  const salvar = async () => {
    if (salvando || !podeSalvar) return
    setSalvando(true)
    setMensagem(null)
    const resultados = await Promise.all(
      alterados.map((formulario) => formulario.salvar().catch(() => false)),
    )
    const todosSalvos = resultados.every(Boolean)
    setMensagem({
      texto: todosSalvos ? t("comum.alteracoesSalvas.texto") : t("configuracoes.edicaoConfiguracoes.algumasAlteracoesNaoForamSalvasConfiraOsErrosDesta.texto"),
      erro: !todosSalvos,
    })
    setSalvando(false)
  }

  return (
    <Contexto.Provider value={contexto}>
      {children}
      {(alterados.length > 0 || salvando) && (
        <div className="configuracoes-skyle__salvar">
          <span className="texto-apoio" role="status">
            {salvando
              ? t("configuracoes.edicaoConfiguracoes.salvandoAlteracoes.texto")
              : podeSalvar
                ? t('configuracoes.edicao.alteracoesPendentes', { count: alterados.length })
                : t("configuracoes.edicaoConfiguracoes.reviseOsCamposIndicadosAntesDeSalvar.texto")}
          </span>
          <button type="button" className="botao-escuro" disabled={!podeSalvar || salvando} onClick={() => void salvar()}>
            {salvando ? t("comum.salvando.texto") : t("comum.salvarAlteracoes.texto")}
          </button>
        </div>
      )}
      {mensagem && (
        <p className={mensagem.erro ? 'aviso-erro' : 'aviso-ok'} role={mensagem.erro ? 'alert' : 'status'}>
          {mensagem.texto}
        </p>
      )}
    </Contexto.Provider>
  )
}
