# SPDX-License-Identifier: AGPL-3.0-or-later
"""Textos do aplicativo (bandeja e avisos), em pt-BR e en.

A interface web tem os próprios catálogos; aqui ficam só as mensagens que aparecem antes
da janela abrir ou fora dela. O idioma vem do sistema: português → pt-BR; o resto → en.
"""

from __future__ import annotations

import locale
import os

from skyle.desktop import plataforma

URL_WEBVIEW2 = "https://developer.microsoft.com/microsoft-edge/webview2/"

_TEXTOS: dict[str, dict[str, str]] = {
    "pt-BR": {
        "abrir": "Abrir o Skyle",
        "iniciar_com_sistema": "Iniciar com o sistema",
        "sair": "Sair",
        "dica": "Skyle: servidor em 127.0.0.1:{porta}",
        "titulo_porta": "Skyle: porta {porta} em uso",
        "porta_skyle": (
            "A porta {porta} já está sendo usada por outro Skyle{processo}.\n\n"
            "Se for o container Docker, pare-o antes de abrir o desktop, na pasta do "
            "docker-compose.yml:\n\n    docker compose down\n\n"
            "(sem -v: o volume com os dados continua guardado). "
            "O Skyle não troca de porta sozinho, porque os hooks e o MCP dos agentes "
            "usam 127.0.0.1:{porta}."
        ),
        "porta_outro": (
            "A porta {porta} está sendo usada por {processo}.\n\n"
            "Feche esse programa e abra o Skyle de novo. O Skyle não troca de porta "
            "sozinho, porque os hooks e o MCP dos agentes usam 127.0.0.1:{porta}."
        ),
        "processo_desconhecido": "outro programa (não foi possível descobrir qual)",
        "titulo_webview2": "Skyle: falta o WebView2",
        "sem_webview2": (
            "O Skyle desktop usa o Microsoft Edge WebView2 Runtime para mostrar a janela, "
            "e ele não foi encontrado neste computador.\n\n"
            "Instale o runtime pelo site oficial da Microsoft:\n{url}\n\n"
            "Abrir a página agora?"
        ),
        "titulo_erro": "Skyle: não foi possível iniciar",
        "erro_servidor": "O servidor não iniciou. Detalhes no log:\n{log}",
        "titulo_dependencia": "Skyle: falta um componente do sistema",
        "sem_cocoa": (
            "O Skyle não conseguiu carregar o WebKit do macOS ({detalhe}).\n\n"
            "Baixe o instalador de novo pela página de releases; se usar o código, "
            "instale as dependências com: pip install \"skyle[desktop]\""
        ),
        "sem_sessao_grafica": (
            "Não há sessão gráfica (DISPLAY ou WAYLAND_DISPLAY). Abra o Skyle de dentro do "
            "ambiente gráfico. Para usar sem janela, rode o servidor com: python -m skyle"
        ),
        "sem_gtk": (
            "O Skyle usa o GTK e o WebKitGTK do sistema para mostrar a janela, e eles não "
            "foram encontrados.\n\nInstale pelo gerenciador de pacotes:\n\n{detalhe}\n\n"
            "Depois, abra o Skyle de novo."
        ),
        "titulo_migracao": "Skyle: a atualização do banco falhou",
        "migracao_falhou": (
            "A versão {versao} precisava atualizar o banco de dados, e isso falhou:\n{erro}\n\n"
            "Nada foi perdido: o banco voltou exatamente ao estado de antes, e o Skyle não "
            "abriu para não trabalhar com dados pela metade.\n\n"
            "Backup feito antes da tentativa:\n{pacote}\n\n"
            "Para continuar usando o Skyle:\n"
            "1. Reinstale a versão que você usava (página de releases do Skyle).\n"
            "2. Abra-a: os dados continuam lá. Se faltar algo, use Configurações › Backup › "
            "Restaurar e escolha o pacote acima.\n\n"
            "Detalhes no log:\n{log}"
        ),
        "atualizar_para": "Atualizar para a {versao}",
        "titulo_atualizacao": "Skyle {versao} disponível",
        "aviso_atualizacao": (
            "Abra o Skyle e clique em Atualizar. Nada é instalado sem o seu clique."
        ),
        "dica_em_testes": "Skyle: {quantidade} esperando seu teste",
        "acao_revisar": "Revisar",
        "acao_abrir": "Abrir",
        "acao_dispensar": "Dispensar",
        "aviso_testes": "#{numero} em testes",
        "aviso_testes_varios": "{quantidade} cards em testes",
        "aviso_bug_aberto": "Bug #{numero} aberto",
        "aviso_bug_aberto_varios": "{quantidade} bugs abertos",
        "aviso_bug_corrigido": "Bug #{numero} corrigido",
        "aviso_bug_corrigido_varios": "{quantidade} bugs corrigidos",
        "aviso_versao": "Versão {versao} publicada",
        "aviso_versao_varios": "{quantidade} versões publicadas",
        "aviso_changelog": "CHANGELOG vermelho",
        "aviso_changelog_varios": "{quantidade} CHANGELOGs vermelhos",
        "aviso_backup": "Backup com falha",
        "corpo_backup": "Veja o motivo em Configurações › Backup.",
        "aviso_insight": "Insight de alerta",
        "aviso_insight_varios": "{quantidade} insights de alerta",
        "aviso_semana": "Resumo da semana",
        "corpo_semana": (
            "Concluídos na semana passada: {concluidos} · Esperando seu teste: {em_testes}"
        ),
        "aviso_teste": "Aviso de teste",
        "corpo_teste": "As notificações do Skyle estão funcionando.",
    },
    "en": {
        "abrir": "Open Skyle",
        "iniciar_com_sistema": "Start with the system",
        "sair": "Quit",
        "dica": "Skyle: server at 127.0.0.1:{porta}",
        "titulo_porta": "Skyle: port {porta} in use",
        "porta_skyle": (
            "Port {porta} is already used by another Skyle{processo}.\n\n"
            "If it is the Docker container, stop it before opening the desktop app, in the "
            "docker-compose.yml folder:\n\n    docker compose down\n\n"
            "(without -v: the data volume is kept). "
            "Skyle never switches ports on its own, because the agents' hooks and MCP "
            "use 127.0.0.1:{porta}."
        ),
        "porta_outro": (
            "Port {porta} is in use by {processo}.\n\n"
            "Close that program and open Skyle again. Skyle never switches ports on its "
            "own, because the agents' hooks and MCP use 127.0.0.1:{porta}."
        ),
        "processo_desconhecido": "another program (it was not possible to tell which)",
        "titulo_webview2": "Skyle: WebView2 is missing",
        "sem_webview2": (
            "Skyle desktop uses the Microsoft Edge WebView2 Runtime to show its window, "
            "and it was not found on this computer.\n\n"
            "Install the runtime from Microsoft's official page:\n{url}\n\n"
            "Open the page now?"
        ),
        "titulo_erro": "Skyle: could not start",
        "erro_servidor": "The server did not start. Details in the log:\n{log}",
        "titulo_dependencia": "Skyle: a system component is missing",
        "sem_cocoa": (
            "Skyle could not load macOS WebKit ({detalhe}).\n\n"
            "Download the installer again from the releases page; if you run from source, "
            "install the dependencies with: pip install \"skyle[desktop]\""
        ),
        "sem_sessao_grafica": (
            "There is no graphical session (DISPLAY or WAYLAND_DISPLAY). Open Skyle from the "
            "desktop environment. To use it without a window, run the server with: python -m skyle"
        ),
        "sem_gtk": (
            "Skyle uses the system's GTK and WebKitGTK to show its window, and they were not "
            "found.\n\nInstall them with your package manager:\n\n{detalhe}\n\n"
            "Then open Skyle again."
        ),
        "titulo_migracao": "Skyle: the database update failed",
        "migracao_falhou": (
            "Version {versao} needed to update the database, and it failed:\n{erro}\n\n"
            "Nothing was lost: the database went back exactly to how it was, and Skyle did not "
            "open so it never works with half-updated data.\n\n"
            "Backup made before the attempt:\n{pacote}\n\n"
            "To keep using Skyle:\n"
            "1. Reinstall the version you were using (Skyle releases page).\n"
            "2. Open it: your data is still there. If anything is missing, use Settings › "
            "Backup › Restore and pick the package above.\n\n"
            "Details in the log:\n{log}"
        ),
        "atualizar_para": "Update to {versao}",
        "titulo_atualizacao": "Skyle {versao} available",
        "aviso_atualizacao": (
            "Open Skyle and click Update. Nothing is installed without your click."
        ),
        "dica_em_testes": "Skyle: {quantidade} waiting for your test",
        "acao_revisar": "Review",
        "acao_abrir": "Open",
        "acao_dispensar": "Dismiss",
        "aviso_testes": "#{numero} ready to test",
        "aviso_testes_varios": "{quantidade} cards ready to test",
        "aviso_bug_aberto": "Bug #{numero} opened",
        "aviso_bug_aberto_varios": "{quantidade} bugs opened",
        "aviso_bug_corrigido": "Bug #{numero} fixed",
        "aviso_bug_corrigido_varios": "{quantidade} bugs fixed",
        "aviso_versao": "Version {versao} released",
        "aviso_versao_varios": "{quantidade} versions released",
        "aviso_changelog": "CHANGELOG turned red",
        "aviso_changelog_varios": "{quantidade} CHANGELOGs turned red",
        "aviso_backup": "Backup failed",
        "corpo_backup": "See why in Settings › Backup.",
        "aviso_insight": "Alert insight",
        "aviso_insight_varios": "{quantidade} alert insights",
        "aviso_semana": "Weekly summary",
        "corpo_semana": "Done last week: {concluidos} · Waiting for your test: {em_testes}",
        "aviso_teste": "Test notification",
        "corpo_teste": "Skyle notifications are working.",
    },
}


def idioma() -> str:
    """pt-BR para sistemas em português; en para os demais."""
    forcado = os.environ.get("SKYLE_IDIOMA", "").strip()
    if forcado in _TEXTOS:
        return forcado
    do_sistema = plataforma.atual().idioma()
    if do_sistema:
        return do_sistema
    nome = os.environ.get("LC_ALL") or os.environ.get("LANG") or (locale.getlocale()[0] or "")
    return "pt-BR" if nome.lower().startswith("pt") else "en"


def texto(chave: str, lingua: str | None = None, **parametros: object) -> str:
    """Texto na língua pedida (ou na do sistema), com os parâmetros aplicados."""
    catalogo = _TEXTOS.get(lingua or idioma(), _TEXTOS["en"])
    return catalogo[chave].format(url=URL_WEBVIEW2, **parametros)


def chaves(lingua: str) -> set[str]:
    """Chaves de um idioma (para os testes conferirem que os dois têm as mesmas)."""
    return set(_TEXTOS[lingua])
