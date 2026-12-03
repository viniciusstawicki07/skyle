# SPDX-License-Identifier: AGPL-3.0-or-later
"""Avisos nativos (fase 24, #134 e #135): regras, preferências, API e textos."""

# pylint: disable=redefined-outer-name  # padrão de fixtures do pytest

from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from skyle import avisos
from skyle.backup import servico as backup
from skyle.desktop import icone, notificacoes, plataforma
from skyle.models import Ator, Card, Coluna, Evento

SEGUNDA = datetime(2026, 11, 23, 15, 0, tzinfo=UTC)  # segunda, 12h em UTC-3


@pytest.fixture
def sessao(api: TestClient):
    """Sessão no banco do app de teste."""
    with Session(api.app.state.engine) as aberta:
        yield aberta


def _passada(sessao: Session, agora: datetime = SEGUNDA, **opcoes) -> avisos.Ciclo:
    sessao.expire_all()
    return avisos.ciclo(sessao, agora, fuso=UTC, **opcoes)


def _evento(sessao: Session, tipo: str, card: Card | None = None, **campos) -> None:
    sessao.add(
        Evento(
            projeto_id=campos.pop("projeto_id", card.projeto_id if card else None),
            card_id=card.id if card else None,
            ator=campos.pop("ator", Ator.CLAUDE),
            tipo=tipo,
            texto=campos.pop("texto", tipo),
        )
    )
    sessao.commit()


@pytest.fixture
def em_testes(api: TestClient, novo_card, sessao: Session) -> Callable[..., Card]:
    """Cria um card e simula o `skyle_done` de um agente."""

    def criar(titulo: str = "Exportar relatório", tipo: str = "feature", **campos) -> Card:
        criado = novo_card(titulo, tipo=tipo, **campos)
        card = sessao.get(Card, criado["id"])
        card.coluna = Coluna.TESTING
        card.em_testes_em = datetime.now(UTC)
        sessao.add(card)
        sessao.commit()
        _evento(sessao, "skyle_done", card, ator=Ator.CODEX)
        return card

    return criar


def test_primeira_passada_nao_avisa_o_historico(sessao, em_testes):
    em_testes()
    assert _passada(sessao).mostrar == []


def test_card_em_testes_vira_aviso_uma_vez_so(sessao, em_testes, projeto):
    _passada(sessao)
    card = em_testes("Exportar relatório")

    ciclo = _passada(sessao)
    assert len(ciclo.mostrar) == 1
    aviso = ciclo.mostrar[0]
    assert (aviso.categoria, aviso.numero, aviso.titulo) == ("testes", card.numero, card.titulo)
    assert (aviso.projeto, aviso.agente) == (projeto["nome"], "codex")
    assert ciclo.em_testes == 1
    # O mesmo evento de novo (outro skyle_done no mesmo card) não repete o aviso.
    _evento(sessao, "skyle_done", card)
    assert _passada(sessao).mostrar == []


def test_avisos_proximos_viram_um(sessao, em_testes, projeto):
    _passada(sessao)
    for titulo in ("Um", "Dois", "Três"):
        em_testes(titulo)
    ciclo = _passada(sessao)
    assert len(ciclo.mostrar) == 1
    grupo = ciclo.mostrar[0]
    assert (grupo.quantidade, grupo.projetos, grupo.agente) == (3, [projeto["nome"]], "codex")


def test_chave_geral_desligada_nao_mostra_nada_e_a_bandeja_conta(sessao, em_testes):
    _passada(sessao)
    avisos.salvar_config(sessao, avisos.ConfigAvisos(ligado=False))
    sessao.commit()
    em_testes()
    ciclo = _passada(sessao)
    assert ciclo.mostrar == [] and ciclo.retidos == 0
    assert ciclo.em_testes == 1


def test_silencio_segura_e_entrega_no_fim(sessao, em_testes):
    _passada(sessao)
    config = avisos.ConfigAvisos(silencio=True, silencio_de="22:00", silencio_ate="08:00")
    avisos.salvar_config(sessao, config)
    sessao.commit()
    noite = datetime(2026, 11, 24, 23, 30, tzinfo=UTC)
    em_testes("Um")
    em_testes("Dois")

    segurado = _passada(sessao, noite)
    assert segurado.mostrar == [] and segurado.retidos == 2
    assert segurado.em_testes == 2

    manha = _passada(sessao, noite + timedelta(hours=9))
    assert manha.retidos == 0
    assert [aviso.quantidade for aviso in manha.mostrar] == [2]


def test_silencio_que_passa_da_meia_noite():
    config = avisos.ConfigAvisos(silencio=True, silencio_de="22:00", silencio_ate="08:00")
    assert avisos.em_silencio(config, datetime(2026, 1, 1, 23, 0, tzinfo=UTC), UTC)
    assert avisos.em_silencio(config, datetime(2026, 1, 1, 7, 59, tzinfo=UTC), UTC)
    assert not avisos.em_silencio(config, datetime(2026, 1, 1, 8, 0, tzinfo=UTC), UTC)
    assert not avisos.em_silencio(config.model_copy(update={"silencio": False}), SEGUNDA, UTC)


def test_janela_em_foco_descarta(sessao, em_testes):
    _passada(sessao)
    em_testes()
    assert _passada(sessao, em_foco=True).mostrar == []
    assert _passada(sessao).mostrar == []


def test_tipo_desligado_e_bug_corrigido(sessao, em_testes):
    _passada(sessao)
    avisos.salvar_config(sessao, avisos.ConfigAvisos(testes=False))
    sessao.commit()
    em_testes("Feature")
    bug = em_testes("Botão quebrado", tipo="bug")
    mostrar = _passada(sessao).mostrar
    assert [(a.categoria, a.motivo, a.numero) for a in mostrar] == [("bug", "corrigido", bug.numero)]


def test_bug_aberto_por_agente(sessao, novo_card):
    _passada(sessao)
    criado = novo_card("Tela em branco", tipo="bug")
    card = sessao.get(Card, criado["id"])
    _evento(sessao, "card_criado", card, ator=Ator.CLAUDE)
    _evento(sessao, "card_criado", card, ator=Ator.VOCE)
    mostrar = _passada(sessao).mostrar
    assert [(a.categoria, a.motivo, a.agente) for a in mostrar] == [("bug", "aberto", "claude")]


def test_workspaces_escolhidos(sessao, em_testes, workspace):
    _passada(sessao)
    avisos.salvar_config(sessao, avisos.ConfigAvisos(workspaces=[workspace["id"] + 1]))
    sessao.commit()
    em_testes()
    assert _passada(sessao).mostrar == []


def test_versao_pela_tag_e_pelo_changelog_avisa_uma_vez(sessao, projeto):
    _passada(sessao)
    _evento(sessao, "tag_criada", projeto_id=projeto["id"], ator=Ator.SISTEMA, texto="Tag v1.4.0 criada")
    _evento(
        sessao,
        "versao_publicada",
        projeto_id=projeto["id"],
        ator=Ator.SISTEMA,
        texto="Versão 1.4.0 publicada no CHANGELOG",
    )
    mostrar = _passada(sessao).mostrar
    assert [(a.categoria, a.versao, a.projeto) for a in mostrar] == [
        ("versao", "1.4.0", projeto["nome"])
    ]


def test_alertas_changelog_vermelho_e_backup(sessao, projeto, monkeypatch):
    _passada(sessao)
    _evento(
        sessao,
        "selo_alterado",
        projeto_id=projeto["id"],
        ator=Ator.SISTEMA,
        texto="Selo do CHANGELOG mudou de verde para vermelho: data inválida",
    )
    _evento(
        sessao,
        "selo_alterado",
        projeto_id=projeto["id"],
        ator=Ator.SISTEMA,
        texto="Selo do CHANGELOG mudou de vermelho para verde: todas as verificações passaram",
    )
    falha = backup.Registro(em="2026-11-24T03:00:00+00:00", ok=False, motivo="diario", erro="x")
    monkeypatch.setattr(backup, "ultimo", lambda _sessao: falha)
    mostrar = _passada(sessao).mostrar
    assert sorted(a.motivo for a in mostrar) == ["backup", "changelog"]
    assert _passada(sessao).mostrar == []


def test_resumo_da_semana_na_segunda_uma_vez(sessao, em_testes):
    _passada(sessao)
    avisos.salvar_config(sessao, avisos.ConfigAvisos(semana=True))
    sessao.commit()
    card = em_testes()
    card.coluna = Coluna.DONE
    card.concluido_em = SEGUNDA - timedelta(days=2)
    sessao.add(card)
    sessao.commit()

    domingo = _passada(sessao, SEGUNDA - timedelta(days=1))
    assert all(aviso.categoria != "semana" for aviso in domingo.mostrar)
    segunda = _passada(sessao)
    resumo = [a for a in segunda.mostrar if a.categoria == "semana"]
    assert [(a.concluidos, a.em_testes) for a in resumo] == [(1, 0)]
    assert _passada(sessao, SEGUNDA + timedelta(hours=1)).mostrar == []


def test_api_de_preferencias_no_docker(api: TestClient):
    estado = api.get("/api/avisos").json()
    assert estado["disponivel"] is False and estado["sistema"] is None
    assert estado["config"]["semana"] is False and estado["config"]["ligado"] is True
    novo = estado["config"] | {"silencio": True, "silencio_de": "21:30", "workspaces": [1]}
    assert api.put("/api/avisos", json=novo).json()["config"]["silencio_de"] == "21:30"
    assert api.put("/api/avisos", json=novo | {"silencio_de": "25:00"}).status_code == 422
    assert api.post("/api/avisos/teste").status_code == 409


def test_api_envia_aviso_de_teste_pelo_notificador(api: TestClient, em_testes):
    card = em_testes("Exportar relatório")
    recebidos = []

    class Falso:
        sistema = "windows"

        def preferencias_mudaram(self):
            recebidos.append("mudou")

        def testar(self, aviso):
            recebidos.append(aviso)

    api.app.state.notificador = Falso()
    assert api.get("/api/avisos").json()["disponivel"] is True
    assert api.post("/api/avisos/teste").status_code == 202
    assert recebidos[-1].numero == card.numero
    config = api.get("/api/avisos").json()["config"]
    api.put("/api/avisos", json=config | {"ligado": False})
    assert "mudou" in recebidos
    assert api.post("/api/avisos/teste").status_code == 409


def test_textos_so_com_card_projeto_e_agente():
    aviso = avisos.Aviso(
        categoria="testes", chave="x", projeto="Catálogo", numero=7, titulo="Exportar", agente="claude"
    )
    assert notificacoes.formatar(aviso, "pt-BR") == ("#7 em testes", "Catálogo · Exportar · Claude")
    assert notificacoes.formatar(aviso, "en") == ("#7 ready to test", "Catálogo · Exportar · Claude")
    grupo = avisos.agrupar([aviso, avisos.Aviso(**(vars(aviso) | {"chave": "y", "projeto": "Outro"}))])
    assert notificacoes.formatar(grupo[0], "pt-BR") == ("2 cards em testes", "Catálogo, Outro · Claude")
    assert [a.id for a in notificacoes.acoes(aviso, "pt-BR")] == ["revisar", "dispensar"]
    alerta = avisos.Aviso(categoria="alertas", chave="b", motivo="backup")
    assert notificacoes.formatar(alerta, "pt-BR")[0] == "Backup com falha"
    assert [a.id for a in notificacoes.acoes(alerta, "pt-BR")] == ["abrir", "dispensar"]


def test_xml_do_toast_escapa_e_dispensa_pelo_sistema():
    xml = plataforma.xml_do_toast(
        "#7 <em testes>",
        'A & "B"',
        [plataforma.Acao("revisar", "Revisar"), plataforma.Acao("dispensar", "Dispensar")],
    )
    assert "<text>#7 &lt;em testes&gt;</text>" in xml
    assert "A &amp; \"B\"" in xml
    assert 'arguments="revisar" activationType="foreground"' in xml
    assert 'arguments="dismiss" activationType="system"' in xml


def test_plataformas_sem_avisos_nao_quebram(monkeypatch):
    monkeypatch.setattr(plataforma.shutil, "which", lambda _nome: None)
    assert plataforma.para("linux").notificar("t", "c", [], print) is False


def test_contagem_no_icone_da_bandeja():
    base = icone.desenhar(64)
    assert icone.com_contagem(base, 0) is base
    marcado = icone.com_contagem(base, 18)
    assert marcado.size == base.size and marcado.tobytes() != base.tobytes()
    assert icone.com_contagem(base, 150).tobytes() != marcado.tobytes()


def test_toast_do_windows_reusa_o_notificador_e_solta_os_eventos(monkeypatch):
    """#170: um notificador novo por aviso e os eventos presos deixavam handles para trás."""
    import sys  # pylint: disable=import-outside-toplevel
    import types  # pylint: disable=import-outside-toplevel

    criados, soltos = [], []

    class Toast:  # pylint: disable=missing-class-docstring
        def __init__(self, _documento):
            self.token = len(criados)

        def add_activated(self, _funcao):  # pylint: disable=missing-function-docstring
            return self.token

        def remove_activated(self, token):  # pylint: disable=missing-function-docstring
            soltos.append(token)

    class Notificador:  # pylint: disable=missing-class-docstring,too-few-public-methods
        def show(self, _toast):  # pylint: disable=missing-function-docstring
            return None

    class Gerente:  # pylint: disable=missing-class-docstring,too-few-public-methods
        @staticmethod
        def create_toast_notifier_with_id(_aumid):  # pylint: disable=missing-function-docstring
            criados.append(1)
            return Notificador()

    class Documento:  # pylint: disable=missing-class-docstring,too-few-public-methods
        def load_xml(self, _xml):  # pylint: disable=missing-function-docstring
            return None

    dom = types.SimpleNamespace(XmlDocument=Documento)
    avisos_winrt = types.SimpleNamespace(
        ToastActivatedEventArgs=object, ToastNotification=Toast, ToastNotificationManager=Gerente
    )
    monkeypatch.setitem(sys.modules, "winrt.windows.data.xml.dom", dom)
    monkeypatch.setitem(sys.modules, "winrt.windows.ui.notifications", avisos_winrt)
    windows = plataforma.Windows()
    monkeypatch.setattr(windows, "_registrar_aumid", lambda _icone: None)
    for _ in range(25):
        assert windows.notificar("t", "c", [], print) is True
    assert len(criados) == 1
    assert len(soltos) == 5
    assert len(windows._toasts) == 20  # pylint: disable=protected-access
