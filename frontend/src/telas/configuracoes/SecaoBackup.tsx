// SPDX-License-Identifier: AGPL-3.0-or-later
import { Mensagem } from '../../i18n/Mensagem.tsx'
import { t, mensagensDinamicas, idiomaAtual } from '../../i18n/idioma.ts'
// Backup local (marco 1.0.0): último backup, "Fazer agora", modo de segredos, horário,
// destino e a lista de pacotes com download e restauração. A senha do modo criptografado
// entra por aqui e nunca volta do servidor.

import { useState } from 'react'
import { api } from '../../api/cliente.ts'
import { modoDemoAtivo } from '../../api/demo.ts'
import type { BackupAntigo, EstadoBackup, ModoSegredos, PacoteBackup, PastasDesktop, Restaurado } from '../../api/tipos.ts'
import { ConfirmarPastas } from '../../componentes/ConfirmarPastas.tsx'
import { useRecurso } from '../../api/useRecurso.ts'
import { tempoRelativo } from '../../util/tempo.ts'
import { useFormularioConfiguracao, useSalvamentoConfiguracoes } from './EdicaoConfiguracoes.tsx'

const buscar = (_chave: string, sinal: AbortSignal): Promise<EstadoBackup> => api.backup(sinal)

const MODOS: { id: ModoSegredos; nome: string; descricao: string }[] = mensagensDinamicas(() => ([
  {
    id: 'excluir',
    nome: t("configuracoes.backup.excluirOsSegredos.texto"),
    descricao:
      t("configuracoes.backup.padraoOPacoteSaiSemOTokenDoSkyle.texto"),
  },
  {
    id: 'criptografar',
    nome: t("configuracoes.backup.criptografarComSenha.texto"),
    descricao:
      t("configuracoes.backup.oPacoteInteiroECifradoAesGcmChaveDerivada.texto"),
  },
  {
    id: 'incluir',
    nome: t("configuracoes.backup.incluirSemCriptografia.texto"),
    descricao: t("configuracoes.backup.oPacoteLevaOsSegredosEmTextoAbertoQuem.texto"),
  },
]))

const SEGREDOS: Record<ModoSegredos, string> = mensagensDinamicas(() => ({
  excluir: t("configuracoes.backup.excluidos.texto"),
  criptografar: 'criptografado',
  incluir: t("configuracoes.backup.incluidos.texto"),
}))

const MOTIVOS: Record<string, string> = mensagensDinamicas(() => ({
  manual: t("configuracoes.backup.feitoAgora.texto"),
  diario: t("configuracoes.backup.diario.texto"),
  inicializacao: t("configuracoes.backup.naInicializacao.texto"),
  'antes-de-restaurar': t("configuracoes.backup.antesDeRestaurar.texto"),
}))

function tamanhoLegivel(bytes: number): string {
  if (bytes >= 1024 * 1024) return t("configuracoes.backup.mb.texto", { p0: (bytes / 1024 / 1024).toLocaleString(idiomaAtual(), { maximumFractionDigits: 1 }) })
  return t("configuracoes.backup.kb.texto", { p0: Math.max(1, Math.round(bytes / 1024)).toLocaleString(idiomaAtual()) })
}

function dataHora(iso: string): string {
  return new Date(iso).toLocaleString(idiomaAtual(), { dateStyle: 'short', timeStyle: 'short' })
}

/** Fuso deste navegador: nome IANA e deslocamento em minutos (o servidor usa o que conhecer). */
function fusoDoNavegador(): { fuso: string; deslocamento: number } {
  let fuso = 'UTC'
  try {
    fuso = Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC'
  } catch {
    // Navegador sem Intl completo: fica o deslocamento.
  }
  return { fuso, deslocamento: -new Date().getTimezoneOffset() }
}

type Situacao = { tipo: 'livre' } | { tipo: 'ocupado'; texto: string } | { tipo: 'ok' | 'erro'; mensagem: string }

function mensagemDe(motivo: unknown): string {
  return motivo instanceof Error ? motivo.message : t("comum.naoFoiPossivelConcluir.texto")
}

async function baixar(nome: string) {
  const arquivo = await api.baixarBackup(nome)
  const url = URL.createObjectURL(arquivo)
  const link = document.createElement('a')
  link.href = url
  link.download = nome
  document.body.append(link)
  link.click()
  link.remove()
  window.setTimeout(() => URL.revokeObjectURL(url), 1_000)
}

function UltimoBackup({ estado }: { estado: EstadoBackup }) {
  const { ultimo, ultimo_ok: certo } = estado
  if (!ultimo) return <p className="texto-apoio">{t("configuracoes.backup.nenhumBackupFeitoAinda.texto")}</p>
  return (
    <div className="backup__ultimo">
      <span className={`etiqueta ${ultimo.ok ? 'etiqueta--ok' : 'etiqueta--erro'}`}>{ultimo.ok ? 'ok' : 'erro'}</span>
      <span>{t("frases.backup.ultimoBackup", { tempoRelativoem: tempoRelativo(ultimo.em), dataHoraem: dataHora(ultimo.em), valor: MOTIVOS[ultimo.motivo] ?? ultimo.motivo, valor2: ultimo.ok && ultimo.tamanho !== null && ` · ${tamanhoLegivel(ultimo.tamanho)}` })}</span>
      {!ultimo.ok && (
        <span className="backup__erro">
          {t('configuracoes.backup.erroComUltimoSucesso', { erro: ultimo.erro ?? '', sucesso: certo ? 'sim' : 'nao', quando: certo ? tempoRelativo(certo.em) : '' })}
        </span>
      )}
    </div>
  )
}

function Configuracao({ estado, aoMudar, ocupado }: { estado: EstadoBackup; aoMudar: (novo: EstadoBackup) => void; ocupado: boolean }) {
  const [modo, setModo] = useState<ModoSegredos>(estado.modo)
  const [horario, setHorario] = useState(estado.horario)
  const [base, setBase] = useState({ modo: estado.modo, horario: estado.horario })
  const [senha, setSenha] = useState('')
  const [situacao, setSituacao] = useState<Situacao>({ tipo: 'livre' })
  const demo = modoDemoAtivo()
  const precisaSenha = modo === 'criptografar' && !estado.tem_senha
  const alterado = modo !== base.modo || horario !== base.horario || Boolean(senha)
  const camposValidos = horario.length > 0 && (!precisaSenha || senha.length >= 8)
  const valido = camposValidos && !ocupado

  const salvar = async (): Promise<boolean> => {
    if (!valido) return false
    setSituacao({ tipo: 'ocupado', texto: t("comum.salvando.texto") })
    try {
      const novo = await api.salvarConfigBackup({
        modo,
        horario,
        ...fusoDoNavegador(),
        ...(senha ? { senha } : {}),
      })
      setSenha('')
      setBase({ modo, horario })
      aoMudar(novo)
      setSituacao({ tipo: 'ok', mensagem: t("configuracoes.backup.configuracaoSalva.texto") })
      return true
    } catch (motivo) {
      setSituacao({ tipo: 'erro', mensagem: mensagemDe(motivo) })
      return false
    }
  }
  const salvandoGeral = useFormularioConfiguracao('backup-config', alterado, valido, salvar)

  return (
    <div className="backup__config formulario">
      <fieldset className="backup__modos">
        <legend>{t("configuracoes.backup.segredosNoPacote.texto")}</legend>
        {MODOS.map((opcao) => (
          <label key={opcao.id} className="backup__modo">
            <input
              type="radio"
              name="modo-segredos"
              value={opcao.id}
              checked={modo === opcao.id}
              onChange={() => setModo(opcao.id)}
              disabled={demo || salvandoGeral || ocupado}
            />
            <span className="backup__modo-nome">{opcao.nome}</span>
            <span className="backup__modo-descricao">{opcao.descricao}</span>
          </label>
        ))}
      </fieldset>
      {modo === 'criptografar' && (
        <label>
          {estado.tem_senha ? t("configuracoes.backup.trocarASenhaDeixeVazioParaManterAAtual.texto") : t("configuracoes.backup.senhaDoBackupMinimoDeCaracteres.texto")}
          <input
            type="password"
            autoComplete="new-password"
            minLength={8}
            value={senha}
            onChange={(evento) => setSenha(evento.target.value)}
            required={precisaSenha}
            disabled={demo || salvandoGeral || ocupado}
          />
          <span className="texto-apoio">
            {t("configuracoes.backup.guardeASenhaTambemForaDoSkyleSemEla.texto")}</span>
        </label>
      )}
      {modo === 'incluir' && (
        <p className="aviso-erro" role="note">
          {t("configuracoes.backup.atencaoOTokenDoSkyleEOsTokensDo.texto")}</p>
      )}
      <label className="backup__horario">
        {t("configuracoes.backup.horarioDoBackupDiario.texto")}<input type="time" value={horario} onChange={(evento) => setHorario(evento.target.value)} required disabled={demo || salvandoGeral || ocupado} />
        <span className="texto-apoio">{t("frases.backup.noFusoSeOSkyleEstiverDesligadoNo", { fuso: estado.fuso, valor: estado.fuso !== fusoDoNavegador().fuso && t("configuracoes.backup.aoSalvarPassaASerODesteNavegador.texto", { p0: fusoDoNavegador().fuso }) })}</span>
      </label>
      {!camposValidos && <p className="aviso-erro" role="alert">{t("configuracoes.backup.informeUmHorarioValidoEParaAtivarACriptografia.texto")}</p>}
      {situacao.tipo === 'ok' && <p className="aviso-ok" role="status">{situacao.mensagem}</p>}
      {situacao.tipo === 'erro' && <p className="aviso-erro" role="alert">{situacao.mensagem}</p>}
    </div>
  )
}

/** Confirmação da restauração, com a senha quando o pacote é criptografado. */
function ConfirmarRestauracao({
  descricao,
  criptografado,
  aoConfirmar,
  aoCancelar,
  ocupado,
}: {
  descricao: string
  criptografado: boolean
  aoConfirmar: (senha?: string) => void
  aoCancelar: () => void
  ocupado: boolean
}) {
  const [senha, setSenha] = useState('')
  return (
    <form
      className="backup__confirmar"
      onSubmit={(evento) => {
        evento.preventDefault()
        aoConfirmar(senha || undefined)
      }}
    >
      <p><Mensagem chave="frases.backup.restaurarTodosOsDadosAtuaisSeraoTrocadosPelos" parametros={{ destaque: <strong>{descricao}</strong> }} /></p>
      {criptografado && (
        <label>
          {t("configuracoes.backup.senhaDoPacote.texto")}<input type="password" autoComplete="off" value={senha} onChange={(evento) => setSenha(evento.target.value)} />
        </label>
      )}
      <div className="linha-botoes">
        <button type="submit" className="botao-vermelho" disabled={ocupado}>
          {t("configuracoes.backup.restaurar.rotulo")}</button>
        <button type="button" className="botao-claro" onClick={aoCancelar} disabled={ocupado}>
          {t("comum.cancelar.texto")}</button>
      </div>
    </form>
  )
}

function ListaPacotes({
  pacotes,
  aoRestaurar,
  ocupado,
}: {
  pacotes: PacoteBackup[]
  aoRestaurar: (pacote: PacoteBackup, senha?: string) => void
  ocupado: boolean
}) {
  const [confirmando, setConfirmando] = useState<string | null>(null)
  const [erro, setErro] = useState<string | null>(null)
  const demo = modoDemoAtivo()
  if (pacotes.length === 0) return <p className="texto-apoio">{t("configuracoes.backup.nenhumPacoteNaPastaDeDestino.texto")}</p>
  return (
    <div className="backup__pacotes">
      <table className="tabela-uso">
        <thead>
          <tr>
            <th scope="col">{t("configuracoes.backup.data.texto")}</th>
            <th scope="col">{t("configuracoes.backup.motivo.texto")}</th>
            <th scope="col">{t("configuracoes.backup.tamanho.texto")}</th>
            <th scope="col">{t("configuracoes.backup.segredos.texto")}</th>
            <th scope="col"><span className="sr-only">{t("configuracoes.backup.acoes.texto")}</span></th>
          </tr>
        </thead>
        <tbody>
          {pacotes.map((pacote) => (
            <tr key={pacote.nome}>
              <td>
                <span title={pacote.nome}>{dataHora(pacote.criado_em)}</span>
              </td>
              <td>{MOTIVOS[pacote.motivo] ?? pacote.motivo}</td>
              <td>{tamanhoLegivel(pacote.tamanho)}</td>
              <td>{pacote.valido ? SEGREDOS[pacote.segredos ?? 'excluir'] : t("configuracoes.backup.ilegivel.texto")}</td>
              <td className="backup__acoes">
                <button
                  type="button"
                  className="botao-claro botao-pequeno"
                  disabled={demo}
                  onClick={() => void baixar(pacote.nome).catch((motivo) => setErro(mensagemDe(motivo)))}
                >
                  {t("configuracoes.backup.baixar.texto")}</button>
                <button
                  type="button"
                  className="botao-claro botao-pequeno"
                  disabled={demo || ocupado || !pacote.valido}
                  onClick={() => setConfirmando(pacote.nome)}
                >
                  {t("configuracoes.backup.restaurar.rotulo")}</button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {confirmando && (
        <ConfirmarRestauracao
          descricao={t("configuracoes.backup.oPacoteDe.texto", { p0: dataHora(pacotes.find((pacote) => pacote.nome === confirmando)?.criado_em ?? '') })}
          criptografado={pacotes.find((pacote) => pacote.nome === confirmando)?.segredos === 'criptografar'}
          ocupado={ocupado}
          aoCancelar={() => setConfirmando(null)}
          aoConfirmar={(senha) => {
            const pacote = pacotes.find((item) => item.nome === confirmando)
            if (pacote) aoRestaurar(pacote, senha)
          }}
        />
      )}
      {erro && <p className="aviso-erro" role="alert">{erro}</p>}
    </div>
  )
}

function BackupsAntigos({
  arquivos,
  erro,
  ocupado,
  desatualizado,
  aoRemover,
  aoAtualizar,
}: {
  arquivos: BackupAntigo[]
  erro: string | null
  ocupado: boolean
  desatualizado: boolean
  aoRemover: (arquivos: BackupAntigo[]) => Promise<void>
  aoAtualizar: () => Promise<void>
}) {
  const [confirmados, setConfirmados] = useState<BackupAntigo[] | null>(null)
  const demo = modoDemoAtivo()
  const total = arquivos.reduce((soma, arquivo) => soma + arquivo.tamanho, 0)

  return (
    <section className="backup__antigos" aria-labelledby="backup-antigos-titulo">
      <h3 className="backup__subtitulo" id="backup-antigos-titulo">{t("configuracoes.backup.backupsAntigosDeDesenvolvimento.texto")}</h3>
      <p className="texto-apoio"><Mensagem chave="frases.backup.copiasSQLiteDeSegurancaAnterioresAMigracoesSeparadas" parametros={{ codigo: <code>{t("configuracoes.backup.faseSqlite.texto")}</code>, codigo2: <code>{t("configuracoes.backup.antesSqlite.texto")}</code>, codigo3: <code>{t("configuracoes.backup.backups.texto")}</code> }} /></p>
      {erro && <p className="aviso-erro" role="alert">{t("frases.backup.naoFoiPossivelListarOsBackupsAntigos", { erro: erro })}</p>}
      {(desatualizado || erro) && (
        <p className="backup__aviso" role="note">
          {t("configuracoes.backup.aListaPrecisaSerAtualizadaAntesDeOutraRemocao.texto")}<button type="button" className="botao-claro botao-pequeno" disabled={ocupado} onClick={() => void aoAtualizar()}>
            {t("configuracoes.backup.atualizarLista.texto")}</button>
        </p>
      )}
      {!erro && !desatualizado && arquivos.length === 0 && <p className="texto-apoio">{t("configuracoes.backup.nenhumBackupAntigoElegivel.texto")}</p>}
      {!erro && !desatualizado && arquivos.length > 0 && (
        <>
          <ul className="backup__antigos-lista">
            {arquivos.map((arquivo) => (
              <li key={arquivo.nome}>
                <span className="backup__antigo-nome"><code>{arquivo.nome}</code><time dateTime={arquivo.modificado_em}>{dataHora(arquivo.modificado_em)}</time></span>
                <span>{tamanhoLegivel(arquivo.tamanho)}</span>
              </li>
            ))}
          </ul>
          <p className="backup__antigos-total">{t("frases.backup.total", { length: arquivos.length, tamanhoLegiveltotal: tamanhoLegivel(total) })}</p>
          <button
            type="button"
            className="botao-vermelho"
            disabled={demo || ocupado || Boolean(erro) || desatualizado}
            onClick={() => setConfirmados([...arquivos])}
          >
            {t("configuracoes.backup.removerBackupsAntigos.texto")}</button>
        </>
      )}
      {confirmados && (
        <div className="backup__confirmar" role="alertdialog" aria-label={t("configuracoes.backup.confirmarRemocaoDeBackupsAntigos.texto")}>
          <p>{t("frases.backup.removerOsArquivosListadosAbaixoEssaAcaoNao", { length: confirmados.length, tamanhoLegivel: tamanhoLegivel(
              confirmados.reduce((soma, arquivo) => soma + arquivo.tamanho, 0),
            ) })}</p>
          <ul className="backup__antigos-confirmados">
            {confirmados.map((arquivo) => <li key={arquivo.nome}><code>{arquivo.nome}</code></li>)}
          </ul>
          <div className="linha-botoes">
            <button
              type="button"
              className="botao-vermelho"
              disabled={demo || ocupado}
              onClick={() => void aoRemover(confirmados).finally(() => setConfirmados(null))}
            >
              {t("comum.confirmarRemocao.texto")}</button>
            <button type="button" className="botao-claro" disabled={ocupado} onClick={() => setConfirmados(null)}>
              {t("comum.cancelar.texto")}</button>
          </div>
        </div>
      )}
    </section>
  )
}

function EnviarPacote({ aoRestaurar, ocupado }: { aoRestaurar: (arquivo: File, senha?: string) => void; ocupado: boolean }) {
  const [arquivo, setArquivo] = useState<File | null>(null)
  const [confirmando, setConfirmando] = useState(false)
  const demo = modoDemoAtivo()
  return (
    <div className="backup__enviar">
      <label className="backup__arquivo">
        {t("configuracoes.backup.restaurarDeUmArquivo.texto")}<input
          type="file"
          accept=".zip,application/zip"
          disabled={demo || ocupado}
          onChange={(evento) => {
            setArquivo(evento.target.files?.[0] ?? null)
            setConfirmando(false)
          }}
        />
      </label>
      {arquivo && !confirmando && (
        <button type="button" className="botao-claro" disabled={demo || ocupado} onClick={() => setConfirmando(true)}>{t("frases.backup.restaurar", { name: arquivo.name })}</button>
      )}
      {arquivo && confirmando && (
        <ConfirmarRestauracao
          descricao={arquivo.name}
          criptografado
          ocupado={ocupado}
          aoCancelar={() => setConfirmando(false)}
          aoConfirmar={(senha) => aoRestaurar(arquivo, senha)}
        />
      )}
      {arquivo && confirmando && (
        <p className="texto-apoio">{t("configuracoes.backup.seOPacoteNaoForCriptografadoDeixeASenha.texto")}</p>
      )}
    </div>
  )
}

export function SecaoBackup() {
  const [recurso, recarregar] = useRecurso('backup', buscar)
  const [atual, setAtual] = useState<EstadoBackup | null>(null)
  const [situacao, setSituacao] = useState<Situacao>({ tipo: 'livre' })
  const [snapshotAntigosDesatualizado, setSnapshotAntigosDesatualizado] = useState(false)
  const [pastasDoBackup, setPastasDoBackup] = useState<Partial<PastasDesktop> | null>(null)
  const salvandoGeral = useSalvamentoConfiguracoes()

  if (recurso.estado === 'carregando') return <p className="texto-apoio">{t("comum.carregando.texto")}</p>
  if (recurso.estado === 'erro') return <p className="aviso-erro">{t("configuracoes.backup.naoFoiPossivelLerOBackup.texto")}</p>
  const estado = atual ?? recurso.dados
  const demo = modoDemoAtivo()
  const ocupado = situacao.tipo === 'ocupado' || salvandoGeral

  const fazerAgora = async () => {
    setSituacao({ tipo: 'ocupado', texto: t("configuracoes.backup.fazendoOBackup.texto") })
    try {
      setAtual(await api.fazerBackup())
      setSnapshotAntigosDesatualizado(false)
      setSituacao({ tipo: 'ok', mensagem: t("configuracoes.backup.backupFeito.texto") })
    } catch (motivo) {
      setSituacao({ tipo: 'erro', mensagem: mensagemDe(motivo) })
      recarregar()
    }
  }

  const restaurar = async (acao: () => Promise<Restaurado>) => {
    setSituacao({ tipo: 'ocupado', texto: t("configuracoes.backup.restaurandoOEstadoAtualViraUmBackupAntes.texto") })
    try {
      const resultado = await acao()
      const aviso = resultado.token_trocado
        ? t("configuracoes.backup.oTokenVoltouASerODoPacoteEntre.texto")
        : ''
      const sugeridas = resultado.pastas_sugeridas ?? {}
      if (Object.keys(sugeridas).length > 0) {
        // O pacote trouxe pastas que existem aqui: pergunta antes de recarregar (#124).
        setSituacao({ tipo: 'ok', mensagem: t('configuracoes.backup.restauradoConfirmePastas', { nome: resultado.nome, aviso }) })
        setPastasDoBackup(sugeridas)
        return
      }
      setSituacao({ tipo: 'ok', mensagem: t("configuracoes.backup.restauradoRecarregandoAPagina.texto", { p0: resultado.nome, p1: aviso }) })
      window.setTimeout(() => window.location.reload(), resultado.token_trocado ? 4_000 : 1_500)
    } catch (motivo) {
      setSituacao({ tipo: 'erro', mensagem: mensagemDe(motivo) })
    }
  }

  const atualizarListaAntigos = async () => {
    setSituacao({ tipo: 'ocupado', texto: t("configuracoes.backup.atualizandoListaDeBackupsAntigos.texto") })
    try {
      setAtual(await api.backup())
      setSnapshotAntigosDesatualizado(false)
      setSituacao({ tipo: 'ok', mensagem: t("configuracoes.backup.listaDeBackupsAntigosAtualizada.texto") })
    } catch (motivo) {
      setAtual((anterior) => anterior && {
        ...anterior,
        backups_antigos: [],
        backups_antigos_erro: t("configuracoes.backup.atualizeAListaAntesDeTentarOutraRemocao.texto"),
      })
      setSnapshotAntigosDesatualizado(true)
      setSituacao({ tipo: 'erro', mensagem: t("configuracoes.backup.naoFoiPossivelAtualizarALista.texto", { p0: mensagemDe(motivo) }) })
    }
  }

  const removerBackupsAntigos = async (arquivos: BackupAntigo[]) => {
    setSituacao({ tipo: 'ocupado', texto: t("configuracoes.backup.removendoBackupsAntigosConfirmados.texto") })
    setSnapshotAntigosDesatualizado(true)
    try {
      const resultado = await api.removerBackupsAntigos(arquivos)
      const mensagem = resultado.falhas.length
        ? t("configuracoes.backup.removidosNaoFoiPossivelRemover.texto", { p0: resultado.removidos.length, p1: resultado.falhas.map((falha) => falha.nome).join(', ') })
        : t('configuracoes.backup.antigosRemovidos', { count: resultado.removidos.length, tamanho: tamanhoLegivel(resultado.bytes_removidos) })
      const atualizada = await atualizarListaAntigosSemStatus()
      setSituacao({
        tipo: resultado.falhas.length || !atualizada ? 'erro' : 'ok',
        mensagem: atualizada ? mensagem : t("configuracoes.backup.naoFoiPossivelAtualizarAListaAtualizeAntesDe.texto", { p0: mensagem }),
      })
    } catch (motivo) {
      setSituacao({ tipo: 'erro', mensagem: mensagemDe(motivo) })
      const atualizada = await atualizarListaAntigosSemStatus()
      if (!atualizada) {
        setSituacao({ tipo: 'erro', mensagem: t("configuracoes.backup.aListaTambemNaoPodeSerAtualizada.texto", { p0: mensagemDe(motivo) }) })
      }
    }
  }

  const atualizarListaAntigosSemStatus = async (): Promise<boolean> => {
    try {
      setAtual(await api.backup())
      setSnapshotAntigosDesatualizado(false)
      return true
    } catch {
      setAtual((anterior) => anterior && {
        ...anterior,
        backups_antigos: [],
        backups_antigos_erro: t("configuracoes.backup.atualizeAListaAntesDeTentarOutraRemocao.texto"),
      })
      setSnapshotAntigosDesatualizado(true)
      return false
    }
  }

  return (
    <div className="backup painel-branco">
      <p className="config-hooks__intro"><Mensagem chave="frases.backup.umPacoteZipComOBancoEOs" parametros={{ codigo: <code>{t("configuracoes.backup.docsGuiaBackupMd.texto")}</code> }} /></p>
      {demo && <p className="config-hooks__ajuda">{t("comum.indisponivelNaDemonstracao.texto")}</p>}
      <UltimoBackup estado={estado} />
      <div className="linha-botoes">
        <button type="button" className="botao-escuro" disabled={demo || ocupado} onClick={() => void fazerAgora()}>
          {t("configuracoes.backup.fazerAgora.texto")}</button>
        {!estado.automatico && <span className="texto-apoio">{t("configuracoes.backup.backupAutomaticoDesligadoSkyleBackupAutomatico.texto")}</span>}
      </div>
      {situacao.tipo === 'ocupado' && <p className="texto-apoio" role="status">{situacao.texto}</p>}
      {situacao.tipo === 'ok' && <p className="aviso-ok" role="status">{situacao.mensagem}</p>}
      {situacao.tipo === 'erro' && <p className="aviso-erro" role="alert">{situacao.mensagem}</p>}
      {pastasDoBackup && <ConfirmarPastas sugeridas={pastasDoBackup} aoTerminar={() => window.location.reload()} />}

      <h3 className="backup__subtitulo">{t("configuracoes.backup.destino.texto")}</h3>
      <p className="mono backup__destino">{estado.destino}</p>
      {estado.mesmo_lugar_dos_dados && (
        <p className="backup__aviso" role="note"><Mensagem chave="frases.backup.oBackupFicaNoMesmoVolumeDosDados" parametros={{ codigo: <code>{t("configuracoes.backup.skylePastaBackup.texto")}</code>, codigo2: <code>{t("configuracoes.backup.env.texto")}</code>, codigo3: <code>{t("configuracoes.backup.dockerComposeUpD.texto")}</code> }} /></p>
      )}

      <h3 className="backup__subtitulo">{t("configuracoes.backup.configuracao.texto")}</h3>
      <Configuracao estado={estado} aoMudar={setAtual} ocupado={situacao.tipo === 'ocupado'} />

      <section className="backup__cuidado" aria-labelledby="backup-cuidado-titulo">
        <h3 id="backup-cuidado-titulo">{t("comum.zonaDeCuidado.texto")}</h3>
        <p className="texto-apoio">{t("configuracoes.backup.restaurarSubstituiOsDadosAtuaisRemoverCopiasAntigasApaga.texto")}</p>
        <h4 className="backup__subtitulo">{t("configuracoes.backup.pacotes.texto")}</h4>
        <ListaPacotes
          pacotes={estado.pacotes}
          ocupado={ocupado}
          aoRestaurar={(pacote, senha) => void restaurar(() => api.restaurarBackup(pacote.nome, senha))}
        />
        <BackupsAntigos
          arquivos={estado.backups_antigos}
          erro={estado.backups_antigos_erro}
          ocupado={ocupado}
          desatualizado={snapshotAntigosDesatualizado}
          aoRemover={removerBackupsAntigos}
          aoAtualizar={atualizarListaAntigos}
        />
        <EnviarPacote
          ocupado={ocupado}
          aoRestaurar={(arquivo, senha) => void restaurar(() => api.restaurarBackupEnviado(arquivo, senha))}
        />
      </section>
    </div>
  )
}
