# SPDX-License-Identifier: AGPL-3.0-or-later
"""Janela do desktop (#142): fechar destrói o navegador embutido e a bandeja abre outro.

O pywebview é trocado por um falso que registra as janelas criadas e "fecha" cada uma
quando o teste manda; o laço das janelas roda numa thread, como o principal do app.
"""

# pylint: disable=redefined-outer-name,protected-access

import threading
import time

import pytest

from skyle.desktop import aplicativo as modulo
from skyle.desktop.aplicativo import ENDERECO, Aplicativo


class JanelaFalsa:
    """Janela do pywebview: guarda a URL e o evento de fechar."""

    def __init__(self, url: str, hidden: bool) -> None:
        self.url = url
        self.hidden = hidden
        self.mostrada = 0
        self.destruida = False
        self._fechar = []

        class Eventos:  # pylint: disable=too-few-public-methods
            """disable=too-few-public-methods."""
            def __init__(self, lista):
                self.closing = Inscricao(lista)

        self.events = Eventos(self._fechar)

    def show(self):
        """Conta as vezes que a bandeja trouxe a janela."""
        self.mostrada += 1

    def restore(self):
        """Sai do minimizado (nada a fazer no falso)."""

    def hide(self):
        """Esconde, como no fechar antigo."""
        self.hidden = True

    def destroy(self):
        """Destruída pelo Sair."""
        self.destruida = True

    def tentar_fechar(self) -> bool:
        """Pergunta aos ouvintes de `closing`; algum veta devolvendo False."""
        return all(ouvinte() for ouvinte in self._fechar)


class Inscricao:  # pylint: disable=too-few-public-methods
    """disable=too-few-public-methods."""
    def __init__(self, lista):
        self._lista = lista

    def __iadd__(self, ouvinte):
        self._lista.append(ouvinte)
        return self


class WebviewFalso:
    """`create_window` registra; `start` bloqueia até o teste fechar a janela."""

    def __init__(self) -> None:
        self.janelas: list[JanelaFalsa] = []
        self.inicios = 0
        self._fechada = threading.Event()

    def create_window(self, _titulo, url, **opcoes):
        """Cria e registra a janela."""
        janela = JanelaFalsa(url, opcoes.get("hidden", False))
        self.janelas.append(janela)
        return janela

    def start(self, **_opcoes):
        """Bloqueia até o teste fechar a janela."""
        self.inicios += 1
        self._fechada.wait()
        self._fechada.clear()

    def fechar(self, janela: JanelaFalsa) -> bool:
        """Fecha a janela se ninguém vetar; devolve se fechou."""
        if janela.tentar_fechar():
            self._fechada.set()
            return True
        return False


class Plataforma:  # pylint: disable=too-few-public-methods
    """disable=too-few-public-methods."""
    gui = None

    def __init__(self, recria: bool) -> None:
        self.recria_janela = recria


def esperar(condicao, limite: float = 5.0) -> None:
    """Espera a condição ficar verdadeira, com limite."""
    fim = time.monotonic() + limite
    while time.monotonic() < fim:
        if condicao():
            return
        time.sleep(0.01)
    raise AssertionError("a condição não aconteceu a tempo")


@pytest.fixture
def montar(monkeypatch, tmp_path):
    """Cria o aplicativo com o pywebview falso e roda o laço numa thread."""
    monkeypatch.setattr(modulo.config_desktop, "pasta_de_dados", lambda: tmp_path)

    def criar(recria: bool, minimizado: bool = False):
        app = Aplicativo(minimizado=minimizado)
        app.plataforma = Plataforma(recria)
        webview = WebviewFalso()
        laco = threading.Thread(target=app._laco_das_janelas, args=(webview,), daemon=True)
        laco.start()
        return app, webview, laco

    return criar


def test_fechar_destroi_a_janela_e_a_bandeja_cria_outra(montar):
    app, webview, laco = montar(recria=True)
    esperar(lambda: app.janela is not None)
    primeira = app.janela

    assert webview.fechar(primeira)  # fechar não é vetado: o navegador sai da memória
    esperar(lambda: app.janela is None)
    assert laco.is_alive()  # o app continua, só na bandeja

    app.mostrar()  # bandeja ou segunda instância
    esperar(lambda: app.janela is not None and app.janela is not primeira)
    assert len(webview.janelas) == 2
    assert app.janela.url == ENDERECO + "/"
    assert webview.inicios == 2

    app.sair()
    webview.fechar(app.janela)
    laco.join(5)
    assert not laco.is_alive()


def test_aviso_com_a_janela_fechada_abre_direto_na_tela_pedida(montar):
    app, webview, laco = montar(recria=True)
    esperar(lambda: app.janela is not None)
    webview.fechar(app.janela)
    esperar(lambda: app.janela is None)

    app.abrir_rota("/revisar")
    esperar(lambda: app.janela is not None)
    assert app.janela.url == ENDERECO + "/revisar"
    app.sair()
    webview.fechar(app.janela)
    laco.join(5)


def test_minimizado_nao_cria_janela_ate_pedirem(montar):
    app, webview, laco = montar(recria=True, minimizado=True)
    time.sleep(0.2)
    assert not webview.janelas  # início com o sistema: nada de navegador na memória

    app.mostrar()
    esperar(lambda: app.janela is not None)
    assert app.janela.hidden is False
    app.sair()
    webview.fechar(app.janela)
    laco.join(5)


def test_sair_com_a_janela_fechada_encerra_o_laco(montar):
    app, webview, laco = montar(recria=True)
    esperar(lambda: app.janela is not None)
    webview.fechar(app.janela)
    esperar(lambda: app.janela is None)

    app.sair()
    laco.join(5)
    assert not laco.is_alive()


def test_sem_recriar_fechar_so_esconde(montar):
    app, webview, laco = montar(recria=False)
    esperar(lambda: app.janela is not None)
    janela = app.janela

    assert not webview.fechar(janela)  # vetado: a janela fica, escondida
    assert janela.hidden is True
    app.mostrar()
    assert janela.mostrada == 1

    app.sair()
    assert janela.destruida
    webview.fechar(janela)
    laco.join(5)
    assert len(webview.janelas) == 1
