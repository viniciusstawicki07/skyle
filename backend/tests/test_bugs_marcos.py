# SPDX-License-Identifier: AGPL-3.0-or-later
"""Bugs, anexos e marcos."""

from fastapi.testclient import TestClient
from apoio_imagens import PNG


def test_criar_bug_cria_card_e_detalhes(api: TestClient, projeto: dict) -> None:
    resposta = api.post(
        f"/api/projetos/{projeto['slug']}/bugs",
        json={
            "titulo": "PDF em branco",
            "severidade": "alta",
            "passos": "1. Exportar\n2. Abrir",
            "esperado": "Nota no PDF",
            "obtido": "Página vazia",
        },
    )

    assert resposta.status_code == 201
    bug = resposta.json()
    assert bug["card"]["tipo"] == "bug"
    assert bug["card"]["coluna"] == "todo"
    assert (bug["severidade"], bug["obtido"], bug["causa"]) == ("alta", "Página vazia", None)
    assert bug["anexos"] == []


def test_lista_de_bugs_abertos_primeiro_por_severidade(api: TestClient, projeto: dict) -> None:
    rota = f"/api/projetos/{projeto['slug']}/bugs"
    baixa = api.post(rota, json={"titulo": "Baixa", "severidade": "baixa"}).json()
    alta_fechado = api.post(rota, json={"titulo": "Alta fechado", "severidade": "alta"}).json()
    api.post(rota, json={"titulo": "Média", "severidade": "media"})
    api.post(rota, json={"titulo": "Alta", "severidade": "alta"})
    api.patch(f"/api/cards/{alta_fechado['card']['id']}", json={"coluna": "done"})

    titulos = [b["card"]["titulo"] for b in api.get(rota).json()]
    abertos = [b["card"]["titulo"] for b in api.get(rota, params={"abertos": True}).json()]

    assert titulos == ["Alta", "Média", "Baixa", "Alta fechado"]
    assert abertos == ["Alta", "Média", "Baixa"]
    assert baixa["card"]["numero"] == 1


def test_editar_bug(api: TestClient, projeto: dict, novo_card) -> None:
    bug = api.post(f"/api/projetos/{projeto['slug']}/bugs", json={"titulo": "X"}).json()
    card_id = bug["card"]["id"]

    editado = api.patch(
        f"/api/bugs/{card_id}", json={"titulo": "Novo", "severidade": "baixa", "causa": "Cache"}
    ).json()

    assert (editado["card"]["titulo"], editado["severidade"], editado["causa"]) == (
        "Novo",
        "baixa",
        "Cache",
    )
    assert api.patch(f"/api/bugs/{novo_card()['id']}", json={"causa": "X"}).status_code == 404
    assert api.patch(f"/api/bugs/{card_id}", json={"severidade": "critica"}).status_code == 422


def test_anexar_e_baixar_imagem(api: TestClient, projeto: dict, ambiente) -> None:
    bug = api.post(f"/api/projetos/{projeto['slug']}/bugs", json={"titulo": "X"}).json()
    card_id = bug["card"]["id"]

    resposta = api.post(
        f"/api/cards/{card_id}/anexos",
        files={"arquivo": ("print.png", PNG, "application/octet-stream")},
    )

    assert resposta.status_code == 201
    anexo = resposta.json()
    assert anexo["mime"] == "image/png"
    baixado = api.get(f"/api/anexos/{anexo['id']}")
    assert baixado.content == PNG
    assert baixado.headers["content-type"] == "image/png"
    assert baixado.headers["x-content-type-options"] == "nosniff"
    lista = api.get(f"/api/projetos/{projeto['slug']}/bugs").json()
    assert [a["id"] for a in lista[0]["anexos"]] == [anexo["id"]]

    api.delete(f"/api/projetos/{projeto['slug']}")
    assert not any((ambiente.data_dir / "anexos").iterdir())


def test_anexo_recusa_o_que_nao_e_imagem_ou_e_grande(api: TestClient, novo_card) -> None:
    rota = f"/api/cards/{novo_card()['id']}/anexos"

    svg = api.post(rota, files={"arquivo": ("x.svg", b"<svg onload='x'/>", "image/svg+xml")})
    grande = api.post(
        rota, files={"arquivo": ("x.png", PNG + b"\x00" * (10 * 1024 * 1024), "image/png")}
    )

    assert svg.status_code == 415
    assert grande.status_code == 413
    assert api.get("/api/anexos/999").status_code == 404


def test_marcos_com_progresso_e_conclusao(api: TestClient, projeto: dict, novo_card) -> None:
    slug = projeto["slug"]
    # Marco novo entra no topo, mas não substitui o atual que foi criado primeiro.
    v2 = api.post(f"/api/projetos/{slug}/marcos", json={"nome": "v2"}).json()
    v1 = api.post(f"/api/projetos/{slug}/marcos", json={"nome": "v1", "versao_alvo": "1.0.0"})
    v1 = v1.json()
    assert v1["ordem"] == 0
    assert (v2["atual"], v1["atual"]) == (True, False)
    ordens = {m["id"]: m["ordem"] for m in api.get(f"/api/projetos/{slug}/marcos").json()}
    assert ordens == {v1["id"]: 0, v2["id"]: 1}

    for titulo in ("A", "B", "C", "D"):
        card = novo_card(titulo)
        assert card["marco_id"] == v2["id"]
        if titulo != "D":
            api.patch(f"/api/cards/{card['id']}", json={"coluna": "done"})

    marcos = api.get(f"/api/projetos/{slug}/marcos").json()
    marco_v2 = next(marco for marco in marcos if marco["id"] == v2["id"])
    assert (marco_v2["cards_concluidos"], marco_v2["cards_total"]) == (3, 4)
    assert marco_v2["progresso"] == 0.75
    assert api.get(f"/api/projetos/{slug}").json()["ilha"]["estagio"] == 3

    concluido = api.patch(f"/api/marcos/{v1['id']}", json={"concluido": True}).json()
    assert concluido["concluido_em"] is not None
    ilha = api.get(f"/api/projetos/{slug}").json()["ilha"]
    assert (ilha["marco_atual_id"], ilha["estagio"]) == (v2["id"], 3)

    reaberto = api.patch(f"/api/marcos/{v1['id']}", json={"concluido": False}).json()
    assert reaberto["concluido_em"] is None
    assert not reaberto["atual"]
    assert api.patch("/api/marcos/999", json={"nome": "X"}).status_code == 404


def test_selecao_do_marco_atual_preserva_cards_e_avanca_ao_concluir(
    api: TestClient, projeto: dict, novo_card
) -> None:
    rota = f"/api/projetos/{projeto['slug']}/marcos"
    primeiro = api.post(rota, json={"nome": "v1"}).json()
    segundo = api.post(rota, json={"nome": "v2"}).json()
    card_primeiro = novo_card("Já ligado ao v1")
    assert card_primeiro["marco_id"] == primeiro["id"]

    selecionado = api.patch(f"/api/marcos/{segundo['id']}", json={"atual": True})
    assert selecionado.status_code == 200
    assert selecionado.json()["atual"] is True
    resumo = api.get(f"/api/projetos/{projeto['slug']}").json()
    assert resumo["ilha"]["marco_atual_id"] == segundo["id"]
    assert api.get(f"/api/projetos/{projeto['slug']}/cards").json()[0]["marco_id"] == primeiro["id"]

    # Edição de ordem e nome não troca a seleção explícita.
    api.patch(f"/api/marcos/{primeiro['id']}", json={"nome": "v1 renomeado", "ordem": 0})
    card_novo = novo_card("Já ligado ao v2")
    assert card_novo["marco_id"] == segundo["id"]
    resumo = api.get(f"/api/projetos/{projeto['slug']}").json()
    assert resumo["ilha"]["marco_atual_id"] == segundo["id"]

    concluido = api.patch(f"/api/marcos/{segundo['id']}", json={"concluido": True}).json()
    assert concluido["concluido_em"] is not None and not concluido["atual"]
    resumo = api.get(f"/api/projetos/{projeto['slug']}").json()
    assert resumo["ilha"]["marco_atual_id"] == primeiro["id"]
    reaberto = api.patch(f"/api/marcos/{segundo['id']}", json={"concluido": False}).json()
    assert reaberto["concluido_em"] is None and not reaberto["atual"]


def test_marco_concluido_nao_pode_ser_atual_e_null_e_invalido(
    api: TestClient, projeto: dict
) -> None:
    rota = f"/api/projetos/{projeto['slug']}/marcos"
    atual = api.post(rota, json={"nome": "v1"}).json()
    futuro = api.post(rota, json={"nome": "v2"}).json()
    api.patch(f"/api/marcos/{atual['id']}", json={"concluido": True})

    assert api.patch(f"/api/marcos/{atual['id']}", json={"atual": True}).status_code == 409
    assert api.patch(f"/api/marcos/{futuro['id']}", json={"atual": None}).status_code == 422


def test_marco_novo_entra_no_topo_e_ordem_explicita_e_respeitada(
    api: TestClient, projeto: dict, novo_projeto
) -> None:
    slug = projeto["slug"]
    api.post(f"/api/projetos/{slug}/marcos", json={"nome": "0.1.0"})
    api.post(f"/api/projetos/{slug}/marcos", json={"nome": "0.2.0"})
    novo = api.post(f"/api/projetos/{slug}/marcos", json={"nome": "0.3.0"}).json()
    outro = novo_projeto("outro")
    api.post(f"/api/projetos/{outro['slug']}/marcos", json={"nome": "x"})

    nomes = [m["nome"] for m in api.get(f"/api/projetos/{slug}/marcos").json()]
    assert nomes == ["0.3.0", "0.2.0", "0.1.0"]
    assert novo["ordem"] == 0
    assert api.get(f"/api/projetos/{outro['slug']}/marcos").json()[0]["ordem"] == 0

    explicito = api.post(f"/api/projetos/{slug}/marcos", json={"nome": "fim", "ordem": 9}).json()
    assert explicito["ordem"] == 9
    assert [m["nome"] for m in api.get(f"/api/projetos/{slug}/marcos").json()][-1] == "fim"
