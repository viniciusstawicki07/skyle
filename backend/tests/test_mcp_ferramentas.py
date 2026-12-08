# SPDX-License-Identifier: AGPL-3.0-or-later
"""Ferramentas do MCP, chamadas como Claude Code e Codex chamariam.

Roda cada teste nas duas eras do protocolo: "legacy" (handshake
`initialize`, 2025-11-25) e "auto" (2026-07-28, `clientInfo` no `_meta`).
"""

# pylint: disable=redefined-outer-name  # padrão de fixtures do pytest

from collections.abc import Awaitable, Callable

import pytest
from fastapi.testclient import TestClient
from mcp import Client
from mcp.types import Implementation
from sqlmodel import Session, select

from skyle.models import Ator, Card, Coluna, Evento, PassoCard, Projeto
from skyle.servicos import ConclusaoSoPeloUsuario, exigir_ator_para_coluna
from skyle.servidor_mcp import identificar_agente

Chamar = Callable[..., Awaitable[tuple[str, bool]]]


@pytest.mark.anyio
async def test_agente_cadastrado_completa_fluxo_mcp(api, projeto, chamar: Chamar):
    api.post('/api/agentes', json={'nome': 'Assistente Exemplo'})
    slug = projeto['slug']
    args = {'cliente': 'cliente-generico', 'agente': 'assistente-exemplo', 'projeto': slug}
    assert await chamar('skyle_start', titulo='Tarefa MCP', **args) == ('ok #1', False)
    assert _card(api, 1).agente_atual == 'assistente-exemplo'
    texto, erro = await chamar(
        'skyle_done', card=1, resumo='Implementado', proximo='Testar', **args
    )
    assert not erro, texto
    assert _card(api, 1).coluna == Coluna.TESTING
    resposta = api.get(f'/api/projetos/{slug}/cards')
    assert resposta.status_code == 200
    assert resposta.json()[0]['autor'] == 'assistente-exemplo'
    feed = api.get('/api/atividade', params={'ator': 'assistente-exemplo'})
    assert feed.status_code == 200
    assert feed.json()['eventos'][0]['ator'] == 'assistente-exemplo'


@pytest.fixture
def anyio_backend() -> str:
    """Os testes assíncronos rodam no asyncio."""
    return "asyncio"


@pytest.fixture(params=["legacy", "auto"])
def chamar(request: pytest.FixtureRequest, api: TestClient) -> Chamar:
    """Chama uma ferramenta e devolve (texto, é_erro)."""

    async def chamar_ferramenta(
        ferramenta: str, cliente: str = "claude-code", **argumentos
    ) -> tuple[str, bool]:
        async with Client(
            api.app.state.servidor_mcp,
            client_info=Implementation(name=cliente, version="1.0"),
            mode=request.param,
        ) as mcp:
            resultado = await mcp.call_tool(ferramenta, argumentos)
        textos = [bloco.text for bloco in resultado.content]
        return "".join(textos), resultado.is_error

    return chamar_ferramenta


def _card(api: TestClient, numero: int, slug: str = "catalogo-livros") -> Card:
    with Session(api.app.state.engine) as sessao:
        projeto = sessao.exec(select(Projeto).where(Projeto.slug == slug)).one()
        return sessao.exec(
            select(Card).where(Card.projeto_id == projeto.id, Card.numero == numero)
        ).one()


def _projeto(api: TestClient, slug: str = "catalogo-livros") -> Projeto:
    with Session(api.app.state.engine) as sessao:
        return sessao.exec(select(Projeto).where(Projeto.slug == slug)).one()


def _ultimo_evento(api: TestClient) -> Evento:
    with Session(api.app.state.engine) as sessao:
        return sessao.exec(select(Evento).order_by(Evento.id.desc())).first()


@pytest.mark.anyio
async def test_lista_as_sete_ferramentas_com_descricao_curta(api: TestClient) -> None:
    async with Client(api.app.state.servidor_mcp) as mcp:
        ferramentas = (await mcp.list_tools()).tools

    assert {f.name for f in ferramentas} == {
        "skyle_start",
        "skyle_passo",
        "skyle_done",
        "next_bug",
        "skyle_card",
        "skyle_anexo",
        "add_card",
    }
    for ferramenta in ferramentas:
        assert len(ferramenta.description) <= 120
        assert ferramenta.output_schema is None


@pytest.mark.anyio
async def test_skyle_start_move_card_existente(api, projeto, chamar: Chamar) -> None:
    api.post(f"/api/projetos/{projeto['slug']}/marcos", json={"nome": "v1"})
    criado_sem_marco = api.post(
        f"/api/projetos/{projeto['slug']}/cards",
        json={"titulo": "Exportar PDF", "marco_id": None},
    ).json()

    assert await chamar("skyle_start", projeto=projeto["slug"], card=1) == (
        "ok #1 · tarefa · Exportar PDF",
        False,
    )

    card = _card(api, 1)
    assert (card.coluna, card.agente_atual) == (Coluna.DOING, Ator.CLAUDE)
    assert card.id == criado_sem_marco["id"] and card.marco_id is None
    assert card.iniciado_em is not None
    evento = _ultimo_evento(api)
    assert (evento.tipo, evento.ator, evento.card_id) == ("skyle_start", "claude", card.id)


@pytest.mark.anyio
async def test_skyle_start_cria_card_pelo_titulo(api, projeto, novo_card, chamar: Chamar) -> None:
    novo_card("Já existe")
    api.post(f"/api/projetos/{projeto['slug']}/marcos", json={"nome": "v1"})
    segundo = api.post(
        f"/api/projetos/{projeto['slug']}/marcos", json={"nome": "v2"}
    ).json()
    api.patch(f"/api/marcos/{segundo['id']}", json={"atual": True})

    resposta = await chamar(
        "skyle_start",
        cliente="codex-mcp-client",
        projeto=projeto["slug"],
        titulo="Login",
        passos=["  Conferir token  "],
    )

    assert resposta == ("ok #2", False)
    card = _card(api, 2)
    assert (card.titulo, card.coluna, card.autor, card.agente_atual) == (
        "Login",
        Coluna.DOING,
        Ator.CODEX,
        Ator.CODEX,
    )
    assert card.marco_id == segundo["id"]
    leitura = api.get(f"/api/projetos/{projeto['slug']}/cards").json()
    assert leitura[1]["passos"] == [{"texto": "Conferir token", "concluido": False}]


@pytest.mark.anyio
async def test_skyle_start_define_limites_e_normaliza_checklist(
    api, projeto, novo_card, chamar: Chamar
) -> None:
    novo_card("Checklist")
    passos = [f"  Passo {numero}  " for numero in range(1, 8)]
    passos[-1] = f"  {'x' * 120}  "

    texto, falhou = await chamar("skyle_start", projeto=projeto["slug"], card=1, passos=passos)
    assert texto.startswith("ok #1 · tarefa · Checklist\nchecklist 0/7:\n[ ] 1. Passo 1\n")
    assert not falhou
    card = api.get(f"/api/projetos/{projeto['slug']}/cards").json()[0]
    assert card["passos"] == [
        {"texto": f"Passo {numero}", "concluido": False} for numero in range(1, 7)
    ] + [{"texto": "x" * 120, "concluido": False}]

    eventos_antes = api.get(f"/api/projetos/{projeto['slug']}/eventos").json()
    invalidos = [
        (passos + ["Oitavo"], "erro: a checklist aceita no máximo 7 passos"),
        (["válido", "  "], "erro: passo 2 vazio"),
        (["x" * 121], "erro: passo 1 excede 120 caracteres"),
    ]
    for checklist, erro in invalidos:
        assert await chamar(
            "skyle_start", projeto=projeto["slug"], card=1, passos=checklist
        ) == (erro, True)

    card_depois = api.get(f"/api/projetos/{projeto['slug']}/cards").json()[0]
    assert card_depois["passos"] == card["passos"]
    assert api.get(f"/api/projetos/{projeto['slug']}/eventos").json() == eventos_antes


@pytest.mark.anyio
async def test_skyle_start_preserva_omissao_e_reinicia_ou_limpa_checklist(
    api, projeto, novo_card, chamar: Chamar
) -> None:
    novo_card("Checklist")
    await chamar("skyle_start", projeto=projeto["slug"], card=1, passos=["Primeiro", "Segundo"])
    await chamar("skyle_passo", projeto=projeto["slug"], card=1, n=1)

    assert await chamar("skyle_start", projeto=projeto["slug"], card=1) == (
        "ok #1 · tarefa · Checklist\nchecklist 1/2:\n[x] 1. Primeiro\n[ ] 2. Segundo",
        False,
    )
    card = api.get(f"/api/projetos/{projeto['slug']}/cards").json()[0]
    assert card["passos"] == [
        {"texto": "Primeiro", "concluido": True},
        {"texto": "Segundo", "concluido": False},
    ]

    await chamar("skyle_start", projeto=projeto["slug"], card=1, passos=[" Novo ", "Outro"])
    card = api.get(f"/api/projetos/{projeto['slug']}/cards").json()[0]
    assert card["passos"] == [
        {"texto": "Novo", "concluido": False},
        {"texto": "Outro", "concluido": False},
    ]

    await chamar("skyle_start", projeto=projeto["slug"], card=1, passos=[])
    card = api.get(f"/api/projetos/{projeto['slug']}/cards").json()[0]
    assert card["passos"] == []


@pytest.mark.anyio
async def test_skyle_passo_idempotente_com_progresso_e_evento_minimo(
    api, projeto, novo_card, chamar: Chamar
) -> None:
    novo_card("Checklist")
    await chamar("skyle_start", projeto=projeto["slug"], card=1, passos=["A", "B", "C"])

    esperado = ("ok #1 1/3", False)
    assert await chamar("skyle_passo", projeto=projeto["slug"], card=1, n=2) == esperado
    assert await chamar("skyle_passo", projeto=projeto["slug"], card=1, n=2) == esperado
    assert (await chamar("skyle_passo", projeto=projeto["slug"], card=1, n=0)) == (
        "erro: n deve ser 1 ou maior",
        True,
    )
    assert (await chamar("skyle_passo", projeto=projeto["slug"], card=1, n=4)) == (
        "erro: passo 4 não existe no card #1",
        True,
    )

    with Session(api.app.state.engine) as sessao:
        eventos = sessao.exec(select(Evento).where(Evento.tipo == "skyle_passo")).all()
        passos = sessao.exec(select(PassoCard).where(PassoCard.card_id == _card(api, 1).id)).all()
    assert len(eventos) == 1
    assert (eventos[0].ator, eventos[0].texto, eventos[0].card_id) == (
        Ator.CLAUDE,
        "#1 passo 2 concluído",
        _card(api, 1).id,
    )
    assert [(item.ordem, item.concluido) for item in passos] == [
        (1, False),
        (2, True),
        (3, False),
    ]
    assert api.get(f"/api/projetos/{projeto['slug']}/cards").json()[0]["passos"][1] == {
        "texto": "B",
        "concluido": True,
    }


@pytest.mark.anyio
async def test_checklists_isoladas_por_projeto_e_done_conclui_restantes(
    api, projeto, novo_projeto, chamar: Chamar
) -> None:
    slug_a = projeto["slug"]
    outro = novo_projeto("outro-projeto")
    card_a = api.post(f"/api/projetos/{slug_a}/cards", json={"titulo": "A"}).json()
    card_b = api.post(f"/api/projetos/{outro['slug']}/cards", json={"titulo": "B"}).json()
    assert card_a["numero"] == card_b["numero"] == 1
    await chamar("skyle_start", projeto=slug_a, card=1, passos=["A1", "A2"])
    await chamar("skyle_start", projeto=outro["slug"], card=1, passos=["B1", "B2"])

    assert await chamar("skyle_passo", projeto=slug_a, card=1, n=1) == ("ok #1 1/2", False)
    assert (await chamar("skyle_passo", projeto=slug_a, card=2, n=1)) == (
        "erro: card #2 não existe",
        True,
    )
    cards_a = api.get(f"/api/projetos/{slug_a}/cards").json()
    cards_b = api.get(f"/api/projetos/{outro['slug']}/cards").json()
    assert cards_a[0]["passos"] == [
        {"texto": "A1", "concluido": True},
        {"texto": "A2", "concluido": False},
    ]
    assert cards_b[0]["passos"] == [
        {"texto": "B1", "concluido": False},
        {"texto": "B2", "concluido": False},
    ]

    resposta = await chamar(
        "skyle_done", projeto=slug_a, card=1, resumo="Pronto.", proximo="Revisar."
    )
    assert resposta == ("ok #1 · sem entrada no CHANGELOG", False)
    finalizados = api.get(f"/api/projetos/{slug_a}/cards").json()[0]["passos"]
    assert finalizados == [
        {"texto": "A1", "concluido": True},
        {"texto": "A2", "concluido": True},
    ]


@pytest.mark.anyio
async def test_skyle_done_grava_onde_parei_e_changelog(
    api, projeto, novo_card, chamar: Chamar
) -> None:
    novo_card("Exportar PDF")
    await chamar("skyle_start", projeto=projeto["slug"], card=1)

    resposta = await chamar(
        "skyle_done",
        projeto=projeto["slug"],
        card=1,
        resumo="Exportação em PDF pronta.",
        proximo="Testar com notas canceladas.",
        changelog="- Exportação de notas em PDF (#1)",
    )

    assert resposta == ("ok #1", False)
    card = _card(api, 1)
    assert (card.coluna, card.changelog_linha) == (
        Coluna.TESTING,
        "- Exportação de notas em PDF (#1)",
    )
    assert card.em_testes_em is not None and card.concluido_em is None
    alvo = _projeto(api)
    assert (alvo.onde_parei_resumo, alvo.onde_parei_proximo, alvo.onde_parei_autor) == (
        "Exportação em PDF pronta.",
        "Testar com notas canceladas.",
        "claude",
    )
    evento = _ultimo_evento(api)
    assert (evento.tipo, evento.ator) == ("skyle_done", "claude")
    assert "Exportação em PDF pronta." in evento.texto
    assert "Próximo: Testar com notas canceladas." in evento.texto
    resumo = api.get(f"/api/projetos/{projeto['slug']}/resumo").json()
    assert resumo["ilha"]["aguardando_voce"] is True


@pytest.mark.anyio
async def test_skyle_done_sem_changelog_avisa(projeto, novo_card, chamar: Chamar) -> None:
    novo_card()

    resposta = await chamar(
        "skyle_done", projeto=projeto["slug"], card=1, resumo="Feito.", proximo="Revisar."
    )

    assert resposta == ("ok #1 · sem entrada no CHANGELOG", False)


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("ferramenta", "argumentos", "esperado"),
    [
        ("skyle_start", {"projeto": "catalogo-livros", "card": 99}, "erro: card #99 não existe"),
        ("skyle_start", {"projeto": "catalogo-livros"}, "erro: informe card ou titulo"),
        (
            "skyle_start",
            {"projeto": "nao-existe", "card": 1},
            "erro: projeto nao-existe não existe",
        ),
        (
            "skyle_done",
            {"projeto": "catalogo-livros", "card": 99, "resumo": "x", "proximo": "y"},
            "erro: card #99 não existe",
        ),
        (
            "skyle_done",
            {"projeto": "catalogo-livros", "card": 1, "resumo": " ", "proximo": "y"},
            "erro: resumo vazio",
        ),
        (
            "add_card",
            {"projeto": "catalogo-livros", "titulo": "X", "tipo": "epico"},
            "erro: tipo epico inválido; use feature, bug ou tarefa",
        ),
        ("next_bug", {"projeto": "nao-existe"}, "erro: projeto nao-existe não existe"),
    ],
)
async def test_erros_em_uma_linha(
    novo_card, chamar: Chamar, ferramenta, argumentos, esperado
) -> None:
    novo_card()  # cria o projeto catalogo-livros com o card #1

    assert await chamar(ferramenta, **argumentos) == (esperado, True)


@pytest.mark.anyio
async def test_next_bug_por_severidade_e_antiguidade(api, projeto, chamar: Chamar) -> None:
    rota = f"/api/projetos/{projeto['slug']}/bugs"
    api.post(rota, json={"titulo": "Cor errada", "severidade": "baixa"})
    api.post(
        rota,
        json={
            "titulo": "PDF em branco",
            "severidade": "alta",
            "passos": "1. Abrir nota\n\n2. Exportar PDF\n3. Abrir o arquivo",
        },
    )
    api.post(rota, json={"titulo": "Login cai", "severidade": "alta"})
    api.post(rota, json={"titulo": "Lento", "severidade": "media"})
    fechado = api.post(rota, json={"titulo": "Em testes", "severidade": "alta"}).json()
    api.patch(f"/api/cards/{fechado['card']['id']}", json={"coluna": "testing"})

    primeiro = await chamar("next_bug", projeto=projeto["slug"])
    assert primeiro == ("#2 alta · PDF em branco\n1. Abrir nota\n2. Exportar PDF", False)
    card = _card(api, 2)
    assert (card.coluna, card.agente_atual) == (Coluna.DOING, Ator.CLAUDE)
    assert _ultimo_evento(api).tipo == "next_bug"

    seguintes = [(await chamar("next_bug", projeto=projeto["slug"]))[0] for _ in range(4)]
    assert seguintes == ["#3 alta · Login cai", "#4 media · Lento", "#1 baixa · Cor errada", ""]


@pytest.mark.anyio
async def test_next_bug_liga_bug_legado_ao_marco_atual_ao_pega_lo(
    api, projeto, chamar: Chamar
) -> None:
    api.post(
        f"/api/projetos/{projeto['slug']}/marcos", json={"nome": "v1"}
    ).json()
    marco = api.post(
        f"/api/projetos/{projeto['slug']}/marcos", json={"nome": "v2"}
    ).json()
    api.patch(f"/api/marcos/{marco['id']}", json={"atual": True})
    legado = api.post(
        f"/api/projetos/{projeto['slug']}/bugs",
        json={"titulo": "Bug importado", "marco_id": None},
    ).json()
    assert legado["card"]["marco_id"] is None

    assert (await chamar("next_bug", projeto=projeto["slug"]))[0] == "#1 media · Bug importado"
    assert _card(api, 1).marco_id == marco["id"]


@pytest.mark.anyio
async def test_next_bug_vazio_sem_bugs(projeto, novo_card, chamar: Chamar) -> None:
    novo_card("Tarefa que não é bug")

    assert await chamar("next_bug", projeto=projeto["slug"]) == ("", False)


@pytest.mark.anyio
async def test_add_card_cria_em_a_fazer(api, projeto, chamar: Chamar) -> None:
    api.post(
        f"/api/projetos/{projeto['slug']}/marcos", json={"nome": "v1"}
    ).json()
    marco = api.post(
        f"/api/projetos/{projeto['slug']}/marcos", json={"nome": "v2"}
    ).json()
    api.patch(f"/api/marcos/{marco['id']}", json={"atual": True})
    assert await chamar("add_card", projeto=projeto["slug"], titulo="Paginação") == ("ok #1", False)
    assert _card(api, 1).marco_id == marco["id"]
    resposta = await chamar("add_card", projeto=projeto["slug"], titulo="Erro 500", tipo="bug")
    assert resposta == ("ok #2", False)

    card = _card(api, 1)
    assert (card.coluna, card.tipo, card.autor) == (Coluna.TODO, "tarefa", Ator.CLAUDE)
    bugs = api.get(f"/api/projetos/{projeto['slug']}/bugs").json()
    assert [b["card"]["numero"] for b in bugs] == [2]


@pytest.mark.anyio
async def test_projeto_ideia_nao_aceita_card(novo_projeto, chamar: Chamar) -> None:
    ideia = novo_projeto("receitas", modo="ideia")

    resposta = await chamar("add_card", projeto=ideia["slug"], titulo="X")

    assert resposta == ("erro: projeto em modo ideia não tem kanban", True)


@pytest.mark.anyio
async def test_cliente_desconhecido_precisa_informar_agente(
    api, projeto, chamar: Chamar
) -> None:
    slug = projeto["slug"]

    sem_agente = await chamar("add_card", cliente="cursor", projeto=slug, titulo="X")
    assert sem_agente == (
        "erro: agente não identificado; informe agente=claude, agente=codex ou agente=antigravity",
        True,
    )

    voce = await chamar("add_card", cliente="cursor", projeto=slug, titulo="X", agente="voce")
    assert voce == ("erro: agente voce desconhecido; use claude, codex ou antigravity", True)

    codex = await chamar("add_card", cliente="cursor", projeto=slug, titulo="X", agente="Codex")
    assert codex == ("ok #1", False)
    assert _card(api, 1).autor == Ator.CODEX


@pytest.mark.anyio
async def test_client_info_prevalece_sobre_o_parametro(api, projeto, chamar: Chamar) -> None:
    resposta = await chamar(
        "add_card", cliente="claude-code", projeto=projeto["slug"], titulo="X", agente="codex"
    )

    assert resposta == ("ok #1", False)
    assert _card(api, 1).autor == Ator.CLAUDE


@pytest.mark.parametrize("cliente", ["claude-code", "codex-mcp-client", "Codex"])
def test_agente_identificado_pelo_mcp_nunca_conclui(cliente: str) -> None:
    ator = identificar_agente(cliente, None)

    assert ator in (Ator.CLAUDE, Ator.CODEX)
    with pytest.raises(ConclusaoSoPeloUsuario):
        exigir_ator_para_coluna(Coluna.DONE, ator)


@pytest.mark.anyio
async def test_ciclo_do_agente_para_em_testes(api, projeto, chamar: Chamar) -> None:
    slug = projeto["slug"]
    await chamar("add_card", projeto=slug, titulo="Fluxo completo")
    await chamar("skyle_start", projeto=slug, card=1)
    await chamar("skyle_done", projeto=slug, card=1, resumo="Feito.", proximo="Testar.")
    await chamar("skyle_start", projeto=slug, card=1)
    await chamar("skyle_done", projeto=slug, card=1, resumo="Feito.", proximo="Testar.")

    card = _card(api, 1)
    assert card.coluna == Coluna.TESTING
    assert card.concluido_em is None
    assert card.reaberto_vezes == 1


@pytest.mark.anyio
async def test_skyle_start_diz_como_citar_quando_o_projeto_tem_prefixo(api, projeto, chamar: Chamar):
    slug = projeto['slug']
    api.patch(f'/api/projetos/{slug}', json={'prefixo_cards': 'SK'})
    texto, erro = await chamar('skyle_start', projeto=slug, titulo='Com prefixo')
    assert not erro
    assert texto == 'ok #1; cite nos commits e no CHANGELOG como (SK-1)'
    texto, _ = await chamar('skyle_start', projeto=slug, card=1)
    assert texto.splitlines()[1] == 'cite nos commits e no CHANGELOG como (SK-1)'
