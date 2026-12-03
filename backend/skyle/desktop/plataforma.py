# SPDX-License-Identifier: AGPL-3.0-or-later
"""O que muda de um sistema para outro, num lugar só.

O resto do aplicativo pede `atual()` e chama os métodos da plataforma: avisos nativos,
abrir pastas, trava da instância, idioma, iniciar com o sistema, backend do pywebview,
dependências que faltam e como aplicar uma atualização. Nenhum outro módulo do desktop
testa `sys.platform`.

- Windows: caixa de mensagem do Win32, toast nativo (WinRT) com botões, registro
  `HKCU\\...\\Run`, WebView2 (edgechromium) e instalador Inno Setup silencioso por usuário;
- macOS: `osascript`, Central de Notificações (NSUserNotification, com `osascript` de
  reserva), LaunchAgent em `~/Library/LaunchAgents`, Cocoa/WebKit e `.dmg`;
- Linux: zenity/kdialog, `notify-send` (org.freedesktop.Notifications) com ações,
  `~/.config/autostart` (XDG), GTK/WebKit (ou Qt) e AppImage.
"""

from __future__ import annotations

import logging
import os
import plistlib
import shlex
import shutil
import subprocess  # nosec B404
import sys
import threading
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import IO
from xml.sax.saxutils import escape, quoteattr  # nosec B406  # só monta XML, não lê

logger = logging.getLogger("skyle.desktop")

NOME = "Skyle"
ARGUMENTO_MINIMIZADO = "--minimizado"
ARGUMENTO_AGUARDAR = "--aguardar-pid"
CHAVE_RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"
ROTULO_MAC = "io.skyle.desktop"
# Nome do mutex que o instalador do Windows espera soltar antes de copiar os arquivos.
MUTEX_WINDOWS = "SkyleDesktopAplicativo"
# Identidade dos toasts do Windows, registrada em HKCU (sem pacote nem administrador).
AUMID_WINDOWS = "Skyle.Desktop"
CHAVE_AUMID = "Software\\Classes\\AppUserModelId\\" + AUMID_WINDOWS


@dataclass(frozen=True)
class Acao:
    """Botão do aviso nativo: o id volta para `ao_agir` quando a pessoa clica."""

    id: str
    rotulo: str


@dataclass(frozen=True)
class Dependencia:
    """O que falta para abrir a janela: chave do texto e parâmetros da mensagem."""

    chave: str
    detalhe: str = ""


@dataclass(frozen=True)
class ResultadoAtualizacao:
    """Depois de entregar o instalador ao sistema: fechar o Skyle ou mostrar instruções."""

    fechar: bool
    instrucoes: str | None = None


def _destacado(comando: list[str]) -> None:
    """Inicia um processo que sobrevive ao Skyle (sem console e sem herdar a sessão)."""
    opcoes: dict = {"close_fds": True, "stdin": subprocess.DEVNULL}
    if os.name == "nt":
        opcoes["creationflags"] = 0x00000008 | 0x00000200  # DETACHED | NEW_PROCESS_GROUP
    else:
        opcoes["start_new_session"] = True
    subprocess.Popen(comando, **opcoes)  # pylint: disable=consider-using-with  # nosec B603


def _valor_do_registro(winreg, chave, nome: str) -> str | None:  # noqa: ANN001
    """Valor de texto de uma chave do registro, ou None se não existir."""
    try:
        valor, _tipo = winreg.QueryValueEx(chave, nome)
    except OSError:
        return None
    return valor if isinstance(valor, str) else None


class Plataforma:
    """Comportamento comum; cada sistema troca o que for diferente."""

    nome = "base"
    # Backend do pywebview (None = deixa o pywebview escolher).
    gui: str | None = None
    # Fechar a janela destrói o navegador embutido (e a memória dele) e a bandeja cria outro
    # ao abrir. Só onde o laço do pywebview pode recomeçar no mesmo processo; nos outros
    # sistemas, fechar esconde a janela, como antes (#142).
    recria_janela = False

    # ----- Avisos e pastas -----

    def avisar(self, titulo: str, mensagem: str, pergunta: bool = False) -> bool:
        """Mensagem fora da janela; com `pergunta`, devolve se a resposta foi Sim."""
        del pergunta
        if sys.stderr is not None:
            print(f"{titulo}\n\n{mensagem}", file=sys.stderr)
        return False

    def notificar(  # pylint: disable=too-many-arguments,too-many-positional-arguments
        self,
        titulo: str,
        corpo: str,
        acoes: list[Acao],
        ao_agir: Callable[[str], None],
        icone: Path | None = None,
    ) -> bool:
        """Aviso nativo com botões; `ao_agir` recebe o id do botão ou "abrir" (clique no aviso).

        Devolve False quando este sistema não tem como mostrar o aviso.
        """
        del titulo, corpo, acoes, ao_agir, icone
        return False

    def abrir(self, caminho: str) -> bool:
        """Abre uma pasta ou arquivo com o programa padrão do sistema."""
        try:
            _destacado([self._abridor(), caminho])
        except OSError:
            return False
        return True

    def _abridor(self) -> str:
        return "xdg-open"

    # ----- Instância e idioma -----

    def travar(self, arquivo: IO[bytes]) -> bool:
        """Trava exclusiva e não bloqueante; o sistema solta se o processo morrer."""
        import fcntl  # pylint: disable=import-outside-toplevel,import-error

        try:
            fcntl.flock(arquivo.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            return False
        return True

    def marcar_em_execucao(self) -> None:
        """Sinal para o instalador saber que o Skyle está aberto (só o Windows usa)."""

    def idioma(self) -> str | None:
        """Idioma da interface do sistema, se o sistema disser; None = usar LANG."""
        return None

    # ----- Iniciar com o sistema -----

    def comando_de_inicio(self) -> list[str]:
        """Como reabrir este Skyle: o executável instalado ou `python -m skyle.desktop`."""
        if getattr(sys, "frozen", False) or "__compiled__" in globals():
            return [self.executavel_instalado(), ARGUMENTO_MINIMIZADO]
        return [sys.executable, "-m", "skyle.desktop", ARGUMENTO_MINIMIZADO]

    def executavel_instalado(self) -> str:
        """Caminho estável do executável (o AppImage muda isso no Linux)."""
        return sys.executable

    def inicio_ativo(self) -> bool:
        """Se o Skyle está configurado para iniciar com o sistema."""
        return self._arquivo_de_inicio().is_file()

    def definir_inicio(self, ligar: bool, comando: list[str] | None = None) -> None:
        """Liga ou desliga o início com o sistema, sem administrador."""
        arquivo = self._arquivo_de_inicio()
        if ligar:
            arquivo.parent.mkdir(parents=True, exist_ok=True)
            arquivo.write_bytes(self._conteudo_de_inicio(comando or self.comando_de_inicio()))
        else:
            arquivo.unlink(missing_ok=True)

    def _arquivo_de_inicio(self) -> Path:
        base = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
        return Path(base) / "autostart" / "skyle.desktop"

    def _conteudo_de_inicio(self, comando: list[str]) -> bytes:
        return (
            "[Desktop Entry]\n"
            "Type=Application\n"
            f"Name={NOME}\n"
            f"Exec={shlex.join(comando)}\n"
            "X-GNOME-Autostart-enabled=true\n"
            "Terminal=false\n"
        ).encode("utf-8")

    def inicio_em_dia(self, comando: list[str] | None = None) -> bool:
        """Se o início com o sistema já aponta para este comando."""
        try:
            gravado = self._arquivo_de_inicio().read_bytes()
        except OSError:
            return False
        return gravado == self._conteudo_de_inicio(comando or self.comando_de_inicio())

    def atualizar_inicio(self) -> None:
        """Se o início com o sistema está ligado e o caminho mudou, regrava com o atual.

        Depois de uma atualização (ou de mover o AppImage), o comando continua certo. Só
        grava quando muda: gravar a entrada de início a cada abertura é o padrão que os
        antivírus por comportamento tratam como programa se fixando no sistema.
        """
        if self.inicio_ativo() and not self.inicio_em_dia():
            self.definir_inicio(True)

    # ----- Janela -----

    def dependencia_faltando(self) -> Dependencia | None:
        """O que falta para abrir a janela; None se está tudo certo."""
        return None

    # ----- Atualização -----

    def padrao_do_instalador(self) -> str:
        """Fim do nome do arquivo da release para este sistema."""
        raise NotImplementedError

    def aplicar_atualizacao(self, arquivo: Path, reabrir: list[str]) -> ResultadoAtualizacao:
        """Entrega o instalador conferido ao sistema."""
        raise NotImplementedError


class Windows(Plataforma):
    """Windows 10 e 11."""

    nome = "windows"
    gui = "edgechromium"
    recria_janela = True

    def __init__(self) -> None:
        self._mutex = None
        # (toast, token do evento) dos últimos avisos e o notificador, criado uma vez só.
        self._toasts: list = []
        self._notificador = None
        self._aumid_registrado = False

    def _registrar_aumid(self, icone: Path | None) -> None:
        """Nome e ícone dos toasts, por usuário: sem isso o Windows não sabe quem avisa."""
        if self._aumid_registrado:
            return
        import winreg  # pylint: disable=import-outside-toplevel,import-error

        desejado = {"DisplayName": NOME}
        if icone is not None:
            desejado["IconUri"] = str(icone)
        # Só escreve no registro quando falta ou mudou algo (a cada abertura, só lê).
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, CHAVE_AUMID) as chave:
                gravado = {nome: _valor_do_registro(winreg, chave, nome) for nome in desejado}
        except OSError:
            gravado = {}
        if gravado != desejado:
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, CHAVE_AUMID) as chave:
                for nome, valor in desejado.items():
                    winreg.SetValueEx(chave, nome, 0, winreg.REG_SZ, valor)
        self._aumid_registrado = True

    def notificar(  # pylint: disable=too-many-arguments,too-many-positional-arguments,too-many-locals
        self,
        titulo: str,
        corpo: str,
        acoes: list[Acao],
        ao_agir: Callable[[str], None],
        icone: Path | None = None,
    ) -> bool:
        try:
            # pylint: disable=import-outside-toplevel,import-error
            from winrt.windows.data.xml.dom import XmlDocument
            from winrt.windows.ui.notifications import (
                ToastActivatedEventArgs,
                ToastNotification,
                ToastNotificationManager,
            )
        except ImportError:
            logger.info("toast do Windows indisponível (pacotes winrt ausentes)")
            return False
        try:
            self._registrar_aumid(icone)
        except OSError:
            logger.warning("não foi possível registrar o nome dos avisos do Windows")
        documento = XmlDocument()
        documento.load_xml(xml_do_toast(titulo, corpo, acoes))
        toast = ToastNotification(documento)

        def ativado(_remetente, argumentos) -> None:
            try:
                escolha = ToastActivatedEventArgs._from(argumentos).arguments  # pylint: disable=protected-access
            except Exception:  # pylint: disable=broad-exception-caught
                escolha = "abrir"
            ao_agir(escolha or "abrir")

        token = toast.add_activated(ativado)
        # Guarda as últimas referências: sem elas o Python solta o toast e o clique se perde.
        # Ao descartar um antigo, solta também o evento: cada toast com o evento preso e um
        # notificador novo por aviso deixavam handles para trás (soak da fase 27, #170).
        self._toasts.append((toast, token))
        while len(self._toasts) > 20:
            antigo, antigo_token = self._toasts.pop(0)
            try:
                antigo.remove_activated(antigo_token)
            except Exception:  # pylint: disable=broad-exception-caught  # o toast já foi solto
                pass
        try:
            if self._notificador is None:
                self._notificador = ToastNotificationManager.create_toast_notifier_with_id(
                    AUMID_WINDOWS
                )
            self._notificador.show(toast)
        except OSError:
            logger.exception("o Windows recusou o aviso")
            return False
        return True

    def avisar(self, titulo: str, mensagem: str, pergunta: bool = False) -> bool:
        import ctypes  # pylint: disable=import-outside-toplevel

        estilo = 0x10 | (0x04 if pergunta else 0x00)  # ícone de erro; Sim/Não ou OK
        return ctypes.windll.user32.MessageBoxW(None, mensagem, titulo, estilo) == 6

    def abrir(self, caminho: str) -> bool:
        try:
            os.startfile(caminho)  # pylint: disable=no-member  # nosec B606
        except OSError:
            return False
        return True

    def travar(self, arquivo: IO[bytes]) -> bool:
        import msvcrt  # pylint: disable=import-outside-toplevel,import-error

        try:
            arquivo.seek(0)
            msvcrt.locking(arquivo.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            return False
        return True

    def marcar_em_execucao(self) -> None:
        import ctypes  # pylint: disable=import-outside-toplevel

        # Mantido aberto até o processo sair; o Inno Setup (AppMutex) espera por ele.
        self._mutex = ctypes.windll.kernel32.CreateMutexW(None, False, MUTEX_WINDOWS)

    def idioma(self) -> str | None:
        try:
            import ctypes  # pylint: disable=import-outside-toplevel

            codigo = ctypes.windll.kernel32.GetUserDefaultUILanguage()
        except (AttributeError, OSError):
            return None
        # Idioma primário 0x16 = português.
        return "pt-BR" if codigo & 0x3FF == 0x16 else "en"

    def inicio_ativo(self) -> bool:
        import winreg  # pylint: disable=import-outside-toplevel,import-error

        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, CHAVE_RUN) as chave:
                winreg.QueryValueEx(chave, NOME)
        except OSError:
            return False
        return True

    def inicio_em_dia(self, comando: list[str] | None = None) -> bool:
        import winreg  # pylint: disable=import-outside-toplevel,import-error

        linha = subprocess.list2cmdline(comando or self.comando_de_inicio())
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, CHAVE_RUN) as chave:
                return _valor_do_registro(winreg, chave, NOME) == linha
        except OSError:
            return False

    def definir_inicio(self, ligar: bool, comando: list[str] | None = None) -> None:
        import winreg  # pylint: disable=import-outside-toplevel,import-error

        comando = comando or self.comando_de_inicio()
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER, CHAVE_RUN, 0, winreg.KEY_SET_VALUE | winreg.KEY_QUERY_VALUE
        ) as chave:
            if ligar:
                linha = subprocess.list2cmdline(comando)
                winreg.SetValueEx(chave, NOME, 0, winreg.REG_SZ, linha)
            else:
                try:
                    winreg.DeleteValue(chave, NOME)
                except FileNotFoundError:
                    pass

    def dependencia_faltando(self) -> Dependencia | None:
        from skyle.desktop import webview2  # pylint: disable=import-outside-toplevel

        if webview2.versao_instalada() is None:
            return Dependencia("sem_webview2")
        return None

    def padrao_do_instalador(self) -> str:
        return "-windows-x64-setup.exe"

    def aplicar_atualizacao(self, arquivo: Path, reabrir: list[str]) -> ResultadoAtualizacao:
        # Por usuário e silencioso; /REABRIR faz o instalador abrir o Skyle no fim.
        del reabrir
        _destacado(
            [
                str(arquivo),
                "/VERYSILENT",
                "/SUPPRESSMSGBOXES",
                "/NORESTART",
                "/CURRENTUSER",
                "/REABRIR",
            ]
        )
        return ResultadoAtualizacao(fechar=True)


class MacOS(Plataforma):
    """macOS 12 ou mais novo."""

    nome = "macos"
    gui = "cocoa"

    def _abridor(self) -> str:
        return "open"

    def avisar(self, titulo: str, mensagem: str, pergunta: bool = False) -> bool:
        super().avisar(titulo, mensagem)
        botoes = '{"Não", "Sim"}' if pergunta else '{"OK"}'
        roteiro = (
            f"display dialog {_aspas_applescript(mensagem)} with title "
            f"{_aspas_applescript(titulo)} buttons {botoes} default button 1 with icon caution"
        )
        try:
            saida = subprocess.run(  # nosec B603 B607
                ["osascript", "-e", roteiro], capture_output=True, text=True, check=False
            )
        except OSError:
            return False
        return pergunta and "Sim" in saida.stdout

    def notificar(  # pylint: disable=too-many-arguments,too-many-positional-arguments
        self,
        titulo: str,
        corpo: str,
        acoes: list[Acao],
        ao_agir: Callable[[str], None],
        icone: Path | None = None,
    ) -> bool:
        del icone
        if _notificar_cocoa(titulo, corpo, acoes, ao_agir):
            return True
        # Reserva sem botões: o aviso aparece, mas o clique não volta para o Skyle.
        roteiro = (
            f"display notification {_aspas_applescript(corpo)} with title "
            f"{_aspas_applescript(titulo)}"
        )
        try:
            subprocess.run(  # nosec B603 B607
                ["osascript", "-e", roteiro], capture_output=True, check=False, timeout=10
            )
        except (OSError, subprocess.TimeoutExpired):
            return False
        return True

    def executavel_instalado(self) -> str:
        # Dentro de Skyle.app/Contents/MacOS: o caminho do pacote é estável depois de arrastar
        # para Aplicativos, e o LaunchAgent chama o executável de dentro dele.
        return sys.executable

    def _arquivo_de_inicio(self) -> Path:
        return Path.home() / "Library" / "LaunchAgents" / f"{ROTULO_MAC}.plist"

    def _conteudo_de_inicio(self, comando: list[str]) -> bytes:
        return plistlib.dumps({"Label": ROTULO_MAC, "ProgramArguments": comando, "RunAtLoad": True})

    def dependencia_faltando(self) -> Dependencia | None:
        try:
            import AppKit  # noqa: F401  # pylint: disable=import-outside-toplevel,import-error,unused-import
            import WebKit  # noqa: F401  # pylint: disable=import-outside-toplevel,import-error,unused-import
        except ImportError as erro:
            return Dependencia("sem_cocoa", str(erro))
        return None

    def padrao_do_instalador(self) -> str:
        return "-macos-arm64.dmg"

    def aplicar_atualizacao(self, arquivo: Path, reabrir: list[str]) -> ResultadoAtualizacao:
        # Sem assinatura, o macOS não deixa trocar o app sozinho: abre o .dmg conferido e
        # explica o resto (arrastar para Aplicativos e abrir de novo).
        del reabrir
        self.abrir(str(arquivo))
        return ResultadoAtualizacao(fechar=False, instrucoes="instrucoes_dmg")


class Linux(Plataforma):
    """Linux com sessão gráfica (X11 ou Wayland)."""

    nome = "linux"
    gui = "gtk"

    def avisar(self, titulo: str, mensagem: str, pergunta: bool = False) -> bool:
        super().avisar(titulo, mensagem)
        for programa, argumentos in (
            (
                "zenity",
                ["--question" if pergunta else "--error", "--title", titulo, "--text", mensagem],
            ),
            ("kdialog", ["--title", titulo, "--yesno" if pergunta else "--error", mensagem]),
        ):
            caminho = shutil.which(programa)
            if caminho is None:
                continue
            try:
                resultado = subprocess.run([caminho, *argumentos], check=False)  # nosec B603
            except OSError:
                continue
            return pergunta and resultado.returncode == 0
        return False

    def notificar(  # pylint: disable=too-many-arguments,too-many-positional-arguments
        self,
        titulo: str,
        corpo: str,
        acoes: list[Acao],
        ao_agir: Callable[[str], None],
        icone: Path | None = None,
    ) -> bool:
        programa = shutil.which("notify-send")
        if programa is None:
            logger.info("notify-send não encontrado: sem avisos nativos")
            return False
        base = [programa, "--app-name", NOME]
        if icone is not None:
            base += ["--icon", str(icone)]
        botoes = [f"--action={acao.id}={acao.rotulo}" for acao in acoes]

        def esperar_clique() -> None:
            # libnotify 0.7.9+: com --action e --wait, imprime o id do botão clicado.
            try:
                saida = subprocess.run(  # nosec B603
                    [*base, "--wait", *botoes, titulo, corpo],
                    capture_output=True,
                    text=True,
                    check=False,
                    timeout=3600,
                )
            except (OSError, subprocess.TimeoutExpired):
                return
            if saida.returncode != 0:
                # notify-send antigo, sem ações: o aviso sai sem botões.
                subprocess.run([*base, titulo, corpo], check=False)  # nosec B603
                return
            escolha = (saida.stdout or "").strip()
            if escolha:
                ao_agir(escolha)

        threading.Thread(target=esperar_clique, name="skyle-aviso-linux", daemon=True).start()
        return True

    def executavel_instalado(self) -> str:
        # Dentro de um AppImage, sys.executable aponta para a montagem temporária;
        # $APPIMAGE é o arquivo de verdade, que continua no mesmo lugar.
        return os.environ.get("APPIMAGE") or sys.executable

    def dependencia_faltando(self) -> Dependencia | None:
        if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
            return Dependencia("sem_sessao_grafica")
        if _gtk_disponivel():
            self.gui = "gtk"
            return None
        if _qt_disponivel():
            self.gui = "qt"
            return None
        return Dependencia("sem_gtk", _comandos_gtk())

    def padrao_do_instalador(self) -> str:
        return "-linux-x86_64.AppImage"

    def aplicar_atualizacao(self, arquivo: Path, reabrir: list[str]) -> ResultadoAtualizacao:
        instalado = os.environ.get("APPIMAGE")
        if not instalado:
            return ResultadoAtualizacao(fechar=False, instrucoes="instrucoes_appimage_manual")
        # O AppImage é um arquivo só: troca no mesmo lugar (mesma pasta, troca atômica),
        # mantendo o caminho que o início com o sistema usa.
        destino = Path(instalado)
        provisorio = destino.with_name(destino.name + ".novo")
        shutil.copyfile(arquivo, provisorio)
        provisorio.chmod(0o755)
        os.replace(provisorio, destino)
        _destacado([str(destino), *reabrir])
        return ResultadoAtualizacao(fechar=True)


def xml_do_toast(titulo: str, corpo: str, acoes: list[Acao]) -> str:
    """XML do toast do Windows: título, texto e botões (Dispensar fecha pelo sistema)."""
    botoes = []
    for acao in acoes:
        if acao.id == "dispensar":
            botoes.append(
                f'<action content={quoteattr(acao.rotulo)} arguments="dismiss" '
                'activationType="system"/>'
            )
        else:
            botoes.append(
                f"<action content={quoteattr(acao.rotulo)} arguments={quoteattr(acao.id)} "
                'activationType="foreground"/>'
            )
    return (
        '<toast launch="abrir" activationType="foreground">'
        '<visual><binding template="ToastGeneric">'
        f"<text>{escape(titulo)}</text><text>{escape(corpo)}</text>"
        "</binding></visual>"
        f"<actions>{''.join(botoes)}</actions></toast>"
    )


_DELEGADO_MAC: dict[str, object] = {}


def _notificar_cocoa(
    titulo: str, corpo: str, acoes: list[Acao], ao_agir: Callable[[str], None]
) -> bool:
    """Central de Notificações pelo PyObjC (vem com o pywebview no macOS), com botões."""
    try:
        # pylint: disable=import-outside-toplevel,import-error
        import Foundation
        import objc
    except ImportError:
        return False
    centro = Foundation.NSUserNotificationCenter.defaultUserNotificationCenter()
    if centro is None:
        return False
    if _DELEGADO_MAC.get("delegado") is None:

        class Delegado(Foundation.NSObject):
            """Recebe o clique (no aviso ou no botão principal)."""

            def userNotificationCenter_didActivateNotification_(  # noqa: N802
                self, _centro, aviso
            ):  # pylint: disable=invalid-name
                """Clique no aviso ou no botão principal."""
                # 2 = NSUserNotificationActivationTypeActionButtonClicked
                escolha = "revisar" if aviso.activationType() == 2 else "abrir"
                retorno = _DELEGADO_MAC.get("ao_agir")
                if callable(retorno):
                    retorno(escolha)

            def userNotificationCenter_shouldPresentNotification_(  # noqa: N802
                self, _centro, _aviso
            ):  # pylint: disable=invalid-name
                """Mostra o aviso mesmo com o Skyle em primeiro plano."""
                return objc.YES

        _DELEGADO_MAC["delegado"] = Delegado.alloc().init()
        centro.setDelegate_(_DELEGADO_MAC["delegado"])
    _DELEGADO_MAC["ao_agir"] = ao_agir
    aviso = Foundation.NSUserNotification.alloc().init()
    aviso.setTitle_(titulo)
    aviso.setInformativeText_(corpo)
    principal = next((acao for acao in acoes if acao.id != "dispensar"), None)
    fechar = next((acao for acao in acoes if acao.id == "dispensar"), None)
    aviso.setHasActionButton_(principal is not None)
    if principal is not None:
        aviso.setActionButtonTitle_(principal.rotulo)
    if fechar is not None:
        aviso.setOtherButtonTitle_(fechar.rotulo)
    centro.deliverNotification_(aviso)
    return True


def _aspas_applescript(texto: str) -> str:
    return '"' + texto.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _gtk_disponivel() -> bool:
    try:
        import gi  # pylint: disable=import-outside-toplevel,import-error

        gi.require_version("Gtk", "3.0")
        for versao in ("4.1", "4.0"):
            try:
                gi.require_version("WebKit2", versao)
                break
            except ValueError:
                continue
        else:
            return False
        from gi.repository import Gtk, WebKit2  # noqa: F401  # pylint: disable=import-outside-toplevel,import-error,unused-import
    except (ImportError, ValueError):
        return False
    return True


def _qt_disponivel() -> bool:
    try:
        import qtpy  # noqa: F401  # pylint: disable=import-outside-toplevel,import-error,unused-import
        from qtpy import QtWebEngineWidgets  # noqa: F401  # pylint: disable=import-outside-toplevel,import-error,unused-import
    except Exception:  # pylint: disable=broad-exception-caught  # qtpy levanta tipos próprios
        return False
    return True


def _comandos_gtk() -> str:
    """Comando de instalação do GTK/WebKit para as famílias de distribuição mais comuns."""
    return (
        "Debian/Ubuntu: sudo apt install gir1.2-gtk-3.0 gir1.2-webkit2-4.1\n"
        "Fedora: sudo dnf install gtk3 webkit2gtk4.1\n"
        "Arch: sudo pacman -S gtk3 webkit2gtk-4.1"
    )


def para(sistema: str) -> Plataforma:
    """A plataforma de um `sys.platform` (os testes pedem as três)."""
    if sistema == "win32":
        return Windows()
    if sistema == "darwin":
        return MacOS()
    return Linux()


_ATUAL: Plataforma | None = None


def atual() -> Plataforma:
    """A plataforma deste computador (uma instância por processo)."""
    global _ATUAL  # pylint: disable=global-statement
    if _ATUAL is None:
        _ATUAL = para(sys.platform)
    return _ATUAL
