# SPDX-License-Identifier: AGPL-3.0-or-later
"""Aplicativo desktop: servidor no mesmo processo, janela pywebview e ícone na bandeja.

Fechar a janela só a esconde: o servidor continua no ar porque o MCP e os hooks dos
agentes dependem dele. Só "Sair", na bandeja, para tudo. O que muda entre Windows, macOS
e Linux fica em `plataforma`; este módulo não testa o sistema.
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
import threading
import time
import webbrowser
from logging.handlers import RotatingFileHandler
from pathlib import Path

import uvicorn
from sqlmodel import Session

from skyle import atualizacao, config_desktop, db
from skyle.app import criar_app
from skyle.atualizacao_aplicar import Aplicador, Entrega
from skyle.config import MODO_DESKTOP, PORTA_PADRAO, Ambiente
from skyle.desktop import autostart, plataforma, porta, textos
from skyle.desktop.instancia import Instancia, pedir_janela
from skyle.desktop.notificacoes import Notificador

logger = logging.getLogger("skyle.desktop")
# A porta é sempre a 8420. SKYLE_PORT existe só para testar o executável ao lado de um
# Skyle que já está no ar (por exemplo, o container); o aplicativo nunca a troca sozinho.
PORTA = int(os.environ.get("SKYLE_PORT", str(PORTA_PADRAO)))
ENDERECO = f"http://{porta.HOST}:{PORTA}"
_ESPERA_INICIO = 60
_ESPERA_ANTERIOR = 60
_INTERVALO_AVISO = 600


def avisar(titulo: str, mensagem: str, pergunta: bool = False) -> bool:
    """Caixa de mensagem nativa; com `pergunta`, devolve se a resposta foi Sim."""
    logger.warning("%s: %s", titulo, mensagem.replace("\n", " "))
    return plataforma.atual().avisar(titulo, mensagem, pergunta)


def configurar_log(pasta: Path) -> Path:
    """Log rotativo em <dados>/logs/skyle.log (no executável não há console)."""
    pasta.mkdir(parents=True, exist_ok=True)
    arquivo = pasta / "skyle.log"
    manipulador = RotatingFileHandler(arquivo, maxBytes=2_000_000, backupCount=3, encoding="utf-8")
    manipulador.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    raiz = logging.getLogger()
    raiz.setLevel(logging.INFO)
    raiz.addHandler(manipulador)
    if sys.stderr is not None:
        raiz.addHandler(logging.StreamHandler())
    return arquivo


def esperar_anterior(pid: int | None, limite: float = _ESPERA_ANTERIOR) -> None:
    """Depois de uma atualização, espera o Skyle antigo sair antes de pegar a instância."""
    if not pid:
        return
    try:
        import psutil  # pylint: disable=import-outside-toplevel
    except ImportError:
        time.sleep(3)
        return
    final = time.monotonic() + limite
    while time.monotonic() < final and psutil.pid_exists(pid):
        time.sleep(0.3)


# ---------- Servidor ----------


class Servidor:
    """Uvicorn numa thread, recriável com as pastas novas (mesma porta)."""

    def __init__(self, instalar=None, preparar=None) -> None:
        self.ambiente: Ambiente | None = None
        self._uvicorn: uvicorn.Server | None = None
        self._thread: threading.Thread | None = None
        self._app = None
        self._trava = threading.Lock()
        self._instalar = instalar
        self._preparar = preparar

    @property
    def token(self) -> str | None:
        """Token atual (muda depois de uma importação)."""
        estado = getattr(self._app, "state", None)
        return getattr(estado, "token", None)

    @property
    def app(self):
        """O app FastAPI em uso (para a bandeja ler a situação da atualização)."""
        return self._app

    def iniciar(self) -> bool:
        """Sobe o servidor e espera ele aceitar conexões."""
        self.ambiente = Ambiente.carregar(MODO_DESKTOP)
        app = criar_app(self.ambiente)
        app.state.reiniciar = self.pedir_reinicio
        app.state.padrao_instalador = plataforma.atual().padrao_do_instalador()
        if self._instalar is not None:
            app.state.aplicador = Aplicador(
                self.ambiente.data_dir, app.state.backup.fazer, self._instalar
            )
        if self._preparar is not None:
            self._preparar(app)
        configuracao = uvicorn.Config(
            app,
            host=porta.HOST,
            port=PORTA,
            log_config=None,
            timeout_graceful_shutdown=5,
        )
        servidor = uvicorn.Server(configuracao)
        thread = threading.Thread(target=servidor.run, name="skyle-servidor", daemon=True)
        self._app, self._uvicorn, self._thread = app, servidor, thread
        thread.start()
        limite = time.monotonic() + _ESPERA_INICIO
        while time.monotonic() < limite:
            if servidor.started:
                return True
            if not thread.is_alive():
                return False
            time.sleep(0.1)
        return False

    def parar(self) -> None:
        """Para o servidor e espera a thread terminar."""
        if self._uvicorn is not None:
            self._uvicorn.should_exit = True
        if self._thread is not None:
            self._thread.join(timeout=20)

    def pedir_reinicio(self) -> None:
        """Chamado pela API: reinicia depois de responder ao pedido."""
        threading.Thread(target=self._reiniciar, name="skyle-reinicio", daemon=True).start()

    def _reiniciar(self) -> None:
        time.sleep(0.5)
        with self._trava:
            self.parar()
            if not self.iniciar():
                logger.error("o servidor não voltou depois do reinício")


# ---------- Ponte com a interface ----------


class Ponte:
    """Funções que a interface chama por `window.pywebview.api`.

    Só respondem quando a janela está no próprio Skyle: se um link levar a janela para
    outro site, ele não consegue ler o token.
    """

    def __init__(self, aplicativo: Aplicativo) -> None:
        self._aplicativo = aplicativo

    def token(self) -> str | None:
        """Token de acesso, para a interface entrar sem colar o token."""
        if not self._aplicativo.no_skyle():
            return None
        return self._aplicativo.servidor.token

    def escolher_pasta(self) -> str | None:
        """Diálogo nativo de pasta; None se cancelar."""
        if not self._aplicativo.no_skyle():
            return None
        return self._aplicativo.escolher_pasta()

    def abrir_pasta_de_dados(self) -> bool:
        """Abre a pasta de dados no gerenciador de arquivos do sistema."""
        if not self._aplicativo.no_skyle():
            return False
        return plataforma.atual().abrir(str(self._aplicativo.data_dir))

    def foco(self, em_foco: bool) -> bool:
        """A interface avisa quando a janela ganha ou perde o foco (silêncio dos avisos)."""
        if not self._aplicativo.no_skyle():
            return False
        self._aplicativo.em_foco = bool(em_foco)
        return True

    def abrir_arquivo(self, caminho: str) -> bool:
        """Abre o instalador baixado (o `.dmg` no macOS), só dentro da pasta de atualizações."""
        if not self._aplicativo.no_skyle():
            return False
        pasta = (self._aplicativo.data_dir / "atualizacoes").resolve()
        alvo = Path(caminho).resolve()
        if pasta not in alvo.parents or not alvo.is_file():
            return False
        return plataforma.atual().abrir(str(alvo))


# ---------- Aplicativo ----------


class Aplicativo:  # pylint: disable=too-many-instance-attributes
    """Janela, bandeja e servidor."""

    def __init__(self, minimizado: bool) -> None:
        self.minimizado = minimizado
        self.plataforma = plataforma.atual()
        self.servidor = Servidor(instalar=self.instalar_atualizacao, preparar=self._preparar_app)
        self.janela = None
        self.icone = None
        self.saindo = False
        self.data_dir = config_desktop.pasta_de_dados()
        self._avisada: str | None = None
        self.em_foco = False
        self.notificador: Notificador | None = None
        self._lingua = "en"
        self._contagem: int | None = None
        self._imagem_bandeja = None
        # Pedido de janela nova (bandeja, segunda instância, aviso) com a janela fechada.
        self._pedido = threading.Event()
        self._rota = "/"

    def no_skyle(self) -> bool:
        """Se a janela está mostrando o próprio Skyle."""
        try:
            atual = self.janela.get_current_url() if self.janela is not None else None
        except Exception:  # pylint: disable=broad-exception-caught
            return False
        return bool(atual) and (atual == ENDERECO or atual.startswith(ENDERECO + "/"))

    def mostrar(self) -> None:
        """Traz a janela para a frente; fechada, pede uma janela nova ao laço principal."""
        janela = self.janela
        if janela is None:
            self._pedir_janela("/")
            return
        try:
            janela.show()
            janela.restore()
        except Exception:  # pylint: disable=broad-exception-caught
            # A janela acabou de fechar: a próxima volta do laço abre outra.
            self._pedir_janela("/")

    def _pedir_janela(self, rota: str) -> None:
        self._rota = rota
        self._pedido.set()

    def escolher_pasta(self) -> str | None:
        """Diálogo nativo de pasta, aberto sobre a janela."""
        import webview  # pylint: disable=import-outside-toplevel

        escolhida = self.janela.create_file_dialog(webview.FileDialog.FOLDER)
        if not escolhida:
            return None
        return str(escolhida[0] if isinstance(escolhida, (list, tuple)) else escolhida)

    def _ao_fechar(self) -> bool:
        """Fechar a janela não para o Skyle; quem para o servidor é o Sair da bandeja.

        Onde a plataforma permite, a janela fecha de verdade e o navegador embutido sai
        da memória; o servidor, o MCP, os hooks, a bandeja e os avisos seguem rodando, e a
        bandeja cria outra janela ao abrir. Nos outros sistemas, só esconde.
        """
        if self.saindo:
            return True
        self.em_foco = False
        if self.plataforma.recria_janela:
            return True
        self.janela.hide()
        return False

    # ----- Avisos nativos -----

    def _preparar_app(self, app) -> None:
        """A cada (re)início do servidor, a API passa a enxergar o notificador."""
        app.state.notificador = self.notificador

    def _engine(self):
        app = self.servidor.app
        return getattr(getattr(app, "state", None), "engine", None)

    def abrir_rota(self, caminho: str) -> None:
        """Mostra a janela numa tela do Skyle, sem recarregar a interface."""
        if self.janela is None:
            self._pedir_janela(caminho)
            return
        self.mostrar()
        if self.no_skyle():
            self.janela.evaluate_js(
                f"window.history.pushState(null, '', {caminho!r});"
                "window.dispatchEvent(new PopStateEvent('popstate'))"
            )
        else:
            self.janela.load_url(ENDERECO + caminho)

    def _ao_agir(self, acao: str) -> None:
        """Clique num aviso: Revisar abre a tela Revisar; o corpo do aviso abre o Skyle."""
        if acao == "revisar":
            self.abrir_rota("/revisar")
        elif acao == "abrir":
            self.mostrar()

    def _contar(self, quantidade: int) -> None:
        """Contagem de cards em testes no ícone e na dica da bandeja."""
        if self.icone is None or quantidade == self._contagem:
            return
        from skyle.desktop.icone import com_contagem  # pylint: disable=import-outside-toplevel

        self._contagem = quantidade
        logger.info("bandeja: %s cards esperando teste", quantidade)
        self.icone.icon = com_contagem(self._imagem_bandeja, quantidade)
        dica = textos.texto("dica", self._lingua, porta=PORTA)
        if quantidade > 0:
            dica = textos.texto("dica_em_testes", self._lingua, quantidade=quantidade)
        self.icone.title = dica

    def _criar_notificador(self, lingua: str) -> None:
        from skyle.desktop.icone import gravar_png  # pylint: disable=import-outside-toplevel

        try:
            icone = gravar_png(self.data_dir / "icone-avisos.png")
        except OSError:
            icone = None
        self.notificador = Notificador(
            self._engine,
            lingua,
            em_foco=lambda: self.em_foco,
            ao_agir=self._ao_agir,
            ao_contar=self._contar,
            icone=icone,
        )

    def sair(self) -> None:
        """Para a bandeja, a janela e o servidor."""
        self.saindo = True
        if self.icone is not None:
            self.icone.stop()
        if self.janela is not None:
            self.janela.destroy()
        self._pedido.set()

    # ----- Atualização -----

    def instalar_atualizacao(self, arquivo: Path) -> Entrega:
        """Entrega o instalador conferido ao sistema e, se for o caso, fecha o Skyle."""
        reabrir = [
            self.plataforma.executavel_instalado(),
            plataforma.ARGUMENTO_AGUARDAR,
            str(os.getpid()),
        ]
        resultado = self.plataforma.aplicar_atualizacao(arquivo, reabrir)
        if resultado.fechar:
            # Responde ao pedido da interface antes de fechar servidor e janela.
            threading.Timer(1.0, self.sair).start()
        return Entrega(fechar=resultado.fechar, instrucoes=resultado.instrucoes)

    def _situacao(self) -> atualizacao.Situacao | None:
        app = self.servidor.app
        if app is None:
            return None
        try:
            with Session(app.state.engine) as sessao:
                return atualizacao.situacao(sessao, MODO_DESKTOP, app.state.padrao_instalador)
        except Exception:  # pylint: disable=broad-exception-caught
            return None

    def _atualizar_pela_bandeja(self) -> None:
        """Mesmo fluxo do botão "Atualizar" da interface; a janela mostra o progresso."""
        self.mostrar()
        app = self.servidor.app
        situacao = self._situacao()
        if app is None or situacao is None or not situacao.pode_atualizar:
            return
        with Session(app.state.engine) as sessao:
            release = atualizacao.ler_cache(sessao).release or {}
        app.state.aplicador.iniciar(release, app.state.padrao_instalador)

    def _avisar_atualizacoes(self, lingua: str) -> None:
        """Notificação da bandeja uma vez por versão nova."""
        while not self.saindo:
            situacao = self._situacao()
            if (
                situacao is not None
                and situacao.estado == atualizacao.DISPONIVEL
                and situacao.versao_nova != self._avisada
                and self.icone is not None
            ):
                self._avisada = situacao.versao_nova
                primeira = (situacao.resumo or "").strip().splitlines()
                corpo = primeira[0].lstrip("-* #") if primeira else ""
                try:
                    self.icone.notify(
                        f"{corpo}\n{textos.texto('aviso_atualizacao', lingua)}".strip(),
                        textos.texto("titulo_atualizacao", lingua, versao=situacao.versao_nova),
                    )
                    self.icone.update_menu()
                except Exception:  # pylint: disable=broad-exception-caught
                    logger.info("a bandeja deste sistema não mostra notificações")
            time.sleep(_INTERVALO_AVISO)

    # ----- Bandeja -----

    def _alternar_inicio(self) -> None:
        try:
            autostart.definir(not autostart.ativo())
        except OSError:
            logger.exception("não foi possível mudar o início com o sistema")

    def _criar_bandeja(self, lingua: str) -> None:
        import pystray  # pylint: disable=import-outside-toplevel

        from skyle.desktop.icone import desenhar  # pylint: disable=import-outside-toplevel

        def tem_atualizacao(_item) -> bool:
            situacao = self._situacao()
            return bool(situacao and situacao.pode_atualizar)

        def rotulo_atualizacao(_item) -> str:
            situacao = self._situacao()
            versao = situacao.versao_nova if situacao else ""
            return textos.texto("atualizar_para", lingua, versao=versao or "")

        menu = pystray.Menu(
            pystray.MenuItem(textos.texto("abrir", lingua), self.mostrar, default=True),
            pystray.MenuItem(
                rotulo_atualizacao, self._atualizar_pela_bandeja, visible=tem_atualizacao
            ),
            pystray.MenuItem(
                textos.texto("iniciar_com_sistema", lingua),
                self._alternar_inicio,
                checked=lambda _item: autostart.ativo(),
            ),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(textos.texto("sair", lingua), self.sair),
        )
        self._imagem_bandeja = desenhar(64)
        self.icone = pystray.Icon(
            "skyle", self._imagem_bandeja, textos.texto("dica", lingua, porta=PORTA), menu
        )
        self.icone.run_detached()
        threading.Thread(
            target=self._avisar_atualizacoes, args=(lingua,), name="skyle-aviso", daemon=True
        ).start()

    # ----- Fluxo -----

    def _faltando(self, lingua: str) -> bool:
        """Avisa sobre WebView2, GTK/WebKit etc.; True se não dá para abrir a janela."""
        falta = self.plataforma.dependencia_faltando()
        if falta is None:
            return False
        if falta.chave == "sem_webview2":
            if avisar(
                textos.texto("titulo_webview2", lingua),
                textos.texto("sem_webview2", lingua),
                pergunta=True,
            ):
                webbrowser.open(textos.URL_WEBVIEW2)
            return True
        avisar(
            textos.texto("titulo_dependencia", lingua),
            textos.texto(falta.chave, lingua, detalhe=falta.detalhe),
        )
        return True

    def _erro_ao_iniciar(self, lingua: str, log: Path) -> None:
        falha = db.ler_falha(self.data_dir)
        if falha is not None:
            avisar(
                textos.texto("titulo_migracao", lingua),
                textos.texto(
                    "migracao_falhou",
                    lingua,
                    versao=falha.get("versao", ""),
                    erro=falha.get("erro", ""),
                    pacote=falha.get("pacote") or falha.get("copia") or "-",
                    log=log,
                ),
            )
            return
        avisar(textos.texto("titulo_erro", lingua), textos.texto("erro_servidor", lingua, log=log))

    def executar(self, aguardar_pid: int | None = None) -> int:
        """Fluxo completo; devolve o código de saída."""
        import webview  # pylint: disable=import-outside-toplevel

        log = configurar_log(self.data_dir / "logs")
        lingua = textos.idioma()
        self._lingua = lingua
        self._criar_notificador(lingua)
        esperar_anterior(aguardar_pid)
        instancia = Instancia(self.data_dir)
        if not instancia.adquirir():
            pedir_janela(self.data_dir)
            return 0
        self.plataforma.marcar_em_execucao()
        try:
            if self._faltando(lingua):
                return 1
            if not porta.livre(PORTA):
                avisar(textos.texto("titulo_porta", lingua, porta=PORTA), _mensagem_porta(lingua))
                return 1
            if not self.servidor.iniciar():
                self.servidor.parar()
                self._erro_ao_iniciar(lingua, log)
                return 1
            try:
                # Depois de uma atualização, o início com o sistema aponta para o caminho atual.
                self.plataforma.atualizar_inicio()
            except OSError:
                logger.warning("não foi possível regravar o início com o sistema")
            self._criar_bandeja(lingua)
            self.notificador.iniciar()
            instancia.escutar(self.mostrar)
            self._laco_das_janelas(webview)
            return 0
        finally:
            if self.notificador is not None:
                self.notificador.parar()
            if self.icone is not None:
                self.icone.stop()
            self.servidor.parar()
            instancia.liberar()


    def _laco_das_janelas(self, webview) -> None:
        """Abre a janela e, onde ela é destruída ao fechar, espera o pedido da próxima.

        O `webview.start` volta quando a última janela fecha. Enquanto não houver janela, o
        Skyle fica só na bandeja, sem navegador embutido na memória (#142).
        """
        recria = self.plataforma.recria_janela
        if self.minimizado and recria and not self._esperar_pedido():
            return
        oculta = self.minimizado and not recria
        while True:
            self._pedido.clear()
            self.janela = webview.create_window(
                "Skyle",
                ENDERECO + self._rota,
                js_api=Ponte(self),
                width=1280,
                height=820,
                min_size=(900, 600),
                hidden=oculta,
                text_select=True,
            )
            self.janela.events.closing += self._ao_fechar
            # Sem modo privado: tema, idioma e o token da interface ficam entre as aberturas.
            webview.start(
                gui=self.plataforma.gui,
                private_mode=False,
                storage_path=str(self.data_dir / "webview"),
            )
            self.janela = None
            self.em_foco = False
            self._rota = "/"
            if self.saindo or not recria or not self._esperar_pedido():
                return
            oculta = False

    def _esperar_pedido(self) -> bool:
        """Bloqueia até a bandeja, a segunda instância ou um aviso pedir a janela."""
        self._pedido.wait()
        return not self.saindo


def _mensagem_porta(lingua: str) -> str:
    ocupante = porta.quem_usa(PORTA)
    processo = porta.descrever_processo(ocupante)
    if ocupante.skyle:
        detalhe = f" ({ocupante.versao}{', ' + processo if processo else ''})"
        return textos.texto("porta_skyle", lingua, porta=PORTA, processo=detalhe)
    return textos.texto(
        "porta_outro",
        lingua,
        porta=PORTA,
        processo=processo or textos.texto("processo_desconhecido", lingua),
    )


def main(argumentos: list[str] | None = None) -> int:
    """Entrada do executável e de `python -m skyle.desktop`."""
    leitor = argparse.ArgumentParser(prog="skyle-desktop", description="Skyle desktop")
    leitor.add_argument(
        autostart.ARGUMENTO_MINIMIZADO, action="store_true", help="abre só na bandeja"
    )
    leitor.add_argument(
        plataforma.ARGUMENTO_AGUARDAR,
        dest="aguardar_pid",
        type=int,
        default=None,
        help="espera este processo sair (usado depois de uma atualização)",
    )
    opcoes = leitor.parse_args(argumentos)
    return Aplicativo(minimizado=opcoes.minimizado).executar(opcoes.aguardar_pid)
