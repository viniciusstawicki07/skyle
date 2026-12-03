# SPDX-License-Identifier: AGPL-3.0-or-later
"""Rotas e campos da fase 5: limite em andamento, nota do agente, painéis da home."""

from datetime import UTC, datetime

from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlmodel import Session, select

from skyle.config import Ambiente
from skyle.db import criar_engine, migrar
from skyle.models import Ator, Card, Evento, Projeto
from skyle.servicos import entregar_card


def test_limite_em_andamento_padrao_e_editavel(api: TestClient, projeto: dict) -> None:
    rota = f"/api/projetos/{projeto['slug']}"
    assert projeto["limite_em_andamento"] == 3

    assert api.patch(rota, json={"limite_em_andamento": 5}).json()["limite_em_andamento"] == 5
    assert api.patch(rota, json={"limite_em_andamento": 0}).status_code == 422
    assert api.patch(rota, json={"limite_em_andamento": None}).status_code == 422


def test_visiveis_em_concluido_padrao_e_editavel(api: TestClient, projeto: dict) -> None:
    """Cards visíveis na coluna "Concluído": padrão 5, de 1 a 200."""
    assert projeto["visiveis_concluido"] == 5
    rota = f"/api/projetos/{projeto['slug']}"
    assert api.patch(rota, json={"visiveis_concluido": 12}).json()["visiveis_concluido"] == 12
    assert api.patch(rota, json={"visiveis_concluido": 0}).status_code == 422
    assert api.patch(rota, json={"visiveis_concluido": None}).status_code == 422


def test_skyle_done_guarda_a_nota_do_agente_no_card(
    api: TestClient, projeto: dict, novo_card
) -> None:
    card = novo_card()
    with Session(api.app.state.engine) as sessao:
        alvo_projeto = sessao.exec(select(Projeto).where(Projeto.slug == projeto["slug"])).one()
        entregar_card(
            sessao,
            alvo_projeto,
            sessao.get(Card, card["id"]),
            Ator.CLAUDE,
            resumo="Como testar: exporte a nota 1042.",
            proximo="Revisar.",
            changelog=None,
        )
        sessao.commit()

    lido = api.get(f"/api/projetos/{projeto['slug']}/cards").json()[0]
    assert lido["nota_agente"] == "Como testar: exporte a nota 1042."


def test_patch_sem_mudanca_nao_gera_evento_de_reordenacao(
    api: TestClient, projeto: dict, novo_card
) -> None:
    card = novo_card()
    rota_eventos = f"/api/projetos/{projeto['slug']}/eventos"
    antes = len(api.get(rota_eventos).json())

    api.patch(f"/api/cards/{card['id']}", json={"coluna": "todo"})
    api.patch(f"/api/cards/{card['id']}", json={"posicao": 0})

    assert len(api.get(rota_eventos).json()) == antes


def test_eventos_filtrados_por_card(api: TestClient, projeto: dict, novo_card) -> None:
    primeiro = novo_card("A")
    novo_card("B")
    api.patch(f"/api/cards/{primeiro['id']}", json={"coluna": "doing"})

    eventos = api.get(
        f"/api/projetos/{projeto['slug']}/eventos", params={"card_id": primeiro["id"]}
    ).json()

    assert [e["tipo"] for e in eventos] == ["card_movido", "card_criado"]
    assert {e["card_id"] for e in eventos} == {primeiro["id"]}


def test_atividade_do_workspace_com_o_projeto(
    api: TestClient, workspace: dict, novo_projeto
) -> None:
    novo_projeto("a")
    novo_projeto("b")
    outro_ws = api.post("/api/workspaces", json={"nome": "Outro", "cor": "#3B78E7"}).json()
    api.post("/api/projetos", json={"workspace_id": outro_ws["id"], "slug": "fora", "nome": "Fora"})
    api.post("/api/projetos/b/cards", json={"titulo": "Card"})

    eventos = api.get(f"/api/workspaces/{workspace['id']}/eventos", params={"limite": 2}).json()

    assert [(e["tipo"], e["projeto_slug"]) for e in eventos] == [
        ("card_criado", "b"),
        ("projeto_criado", "b"),
    ]
    assert eventos[0]["projeto_nome"] == "B"
    assert api.get("/api/workspaces/999/eventos").status_code == 404


def test_atividade_do_workspace_pagina_por_id_e_isola_workspace(
    api: TestClient, workspace: dict, novo_projeto
) -> None:
    projeto_a = novo_projeto("a")
    with Session(api.app.state.engine) as sessao:
        id_projeto_a = sessao.exec(
            select(Projeto.id).where(Projeto.slug == projeto_a["slug"])
        ).one()
        cursor = sessao.exec(
            select(Evento.id)
            .where(Evento.projeto_id == id_projeto_a)
            .order_by(Evento.id.desc())
            .limit(1)
        ).one()

    api.post("/api/projetos/a/cards", json={"titulo": "A"})
    projeto_b = novo_projeto("b")
    api.post(f"/api/projetos/{projeto_b['slug']}/cards", json={"titulo": "B"})
    outro_workspace = api.post(
        "/api/workspaces", json={"nome": "Outro", "cor": "#3B78E7"}
    ).json()
    projeto_fora = api.post(
        "/api/projetos",
        json={"workspace_id": outro_workspace["id"], "slug": "fora", "nome": "Fora"},
    ).json()
    api.post(f"/api/projetos/{projeto_fora['slug']}/cards", json={"titulo": "Fora"})

    with Session(api.app.state.engine) as sessao:
        ids_esperados = sessao.exec(
            select(Evento.id)
            .join(Projeto, Projeto.id == Evento.projeto_id)
            .where(Projeto.workspace_id == workspace["id"], Evento.id > cursor)
            .order_by(Evento.id)
        ).all()

    eventos = api.get(
        f"/api/workspaces/{workspace['id']}/eventos", params={"desde": cursor}
    ).json()

    assert [evento["id"] for evento in eventos] == ids_esperados
    assert [evento["id"] for evento in eventos] == sorted(evento["id"] for evento in eventos)
    assert {evento["projeto_slug"] for evento in eventos} == {"a", "b"}
    assert api.get(
        f"/api/workspaces/{workspace['id']}/eventos", params={"desde": ids_esperados[-1]}
    ).json() == []
    assert api.get(
        f"/api/workspaces/{workspace['id']}/eventos", params={"desde": -1}
    ).status_code == 422


def test_atividade_do_workspace_limita_cursor_a_200_sem_perder_o_backlog(
    api: TestClient, workspace: dict, novo_projeto
) -> None:
    projeto = novo_projeto("longo")
    with Session(api.app.state.engine) as sessao:
        id_projeto = sessao.exec(
            select(Projeto.id).where(Projeto.slug == projeto["slug"])
        ).one()
        cursor = sessao.exec(
            select(Evento.id)
            .where(Evento.projeto_id == id_projeto)
            .order_by(Evento.id.desc())
            .limit(1)
        ).one()
        sessao.add_all(
            Evento(
                projeto_id=id_projeto,
                ator=Ator.VOCE,
                tipo="teste_cursor",
                texto=f"Evento {numero}",
            )
            for numero in range(205)
        )
        sessao.commit()
        ids_esperados = sessao.exec(
            select(Evento.id)
            .where(Evento.projeto_id == id_projeto, Evento.id > cursor)
            .order_by(Evento.id)
        ).all()

    primeira_pagina = api.get(
        f"/api/workspaces/{workspace['id']}/eventos",
        params={"desde": cursor, "limite": 200},
    ).json()
    segunda_pagina = api.get(
        f"/api/workspaces/{workspace['id']}/eventos",
        params={"desde": primeira_pagina[-1]["id"], "limite": 200},
    ).json()

    assert len(primeira_pagina) == 200
    assert len(segunda_pagina) == 5
    assert [evento["id"] for evento in primeira_pagina + segunda_pagina] == ids_esperados
    assert api.get(
        f"/api/workspaces/{workspace['id']}/eventos",
        params={"desde": cursor, "limite": 201},
    ).status_code == 422


def test_aguardando_voce_lista_cards_em_testes_do_workspace(
    api: TestClient, workspace: dict, novo_projeto
) -> None:
    for slug in ("a", "b"):
        novo_projeto(slug)
        for titulo in ("Em testes", "A fazer"):
            rota = f"/api/projetos/{slug}/cards"
            card = api.post(rota, json={"titulo": f"{titulo} {slug}"}).json()
            if titulo == "Em testes":
                api.patch(f"/api/cards/{card['id']}", json={"coluna": "testing"})

    itens = api.get(f"/api/workspaces/{workspace['id']}/aguardando").json()

    assert [(i["projeto_slug"], i["card"]["titulo"]) for i in itens] == [
        ("a", "Em testes a"),
        ("b", "Em testes b"),
    ]
    assert itens[0]["card"]["coluna"] == "testing"


def test_migracao_0003_preserva_dados_existentes(tmp_path) -> None:
    ambiente = Ambiente(data_dir=tmp_path, static_dir=tmp_path)
    engine = criar_engine(ambiente)
    try:
        _migrar_com_dados(engine)
    finally:
        engine.dispose()


def _migrar_com_dados(engine) -> None:
    migrar(engine, "0002")
    agora = datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S.%f")
    with engine.begin() as conexao:
        conexao.execute(
            text(
                "INSERT INTO workspace (id, nome, cor, ordem, criado_em) "
                "VALUES (1, 'W', '#000000', 0, :t)"
            ),
            {"t": agora},
        )
        conexao.execute(
            text(
                "INSERT INTO projeto (id, workspace_id, slug, nome, descricao, tipo, modo, "
                "ultimo_numero_card, criado_em) VALUES (1, 1, 'p', 'P', '', 'web', 'pasta', 1, :t)"
            ),
            {"t": agora},
        )
        conexao.execute(
            text(
                "INSERT INTO card (id, projeto_id, numero, tipo, titulo, descricao, coluna, "
                "posicao, "
                "autor, changelog_confirmado, criado_em, reaberto_vezes) "
                "VALUES (1, 1, 1, 'tarefa', 'C', '', 'todo', 0, 'voce', 0, :t, 0)"
            ),
            {"t": agora},
        )

    migrar(engine)

    with engine.connect() as conexao:
        assert conexao.execute(text("SELECT count(*) FROM card")).scalar() == 1
        assert conexao.execute(text("SELECT limite_em_andamento FROM projeto")).scalar() == 3
        assert conexao.execute(text("SELECT nota_agente FROM card")).scalar() is None
        assert conexao.execute(text("PRAGMA foreign_keys")).scalar() == 1
