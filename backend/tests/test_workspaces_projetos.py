# SPDX-License-Identifier: AGPL-3.0-or-later
"""CRUD de workspaces e projetos, resumo e estado da ilha."""

from fastapi.testclient import TestClient


def test_crud_de_workspace(api: TestClient) -> None:
    criado = api.post("/api/workspaces", json={"nome": "Trabalho", "cor": "#3B78E7"}).json()
    segundo = api.post("/api/workspaces", json={"nome": "Pessoal", "cor": "#2BB7A8"}).json()
    assert (criado["ordem"], segundo["ordem"]) == (0, 1)

    editado = api.patch(f"/api/workspaces/{criado['id']}", json={"nome": "Cooperativa"})
    assert editado.status_code == 200
    assert editado.json()["nome"] == "Cooperativa"
    assert editado.json()["cor"] == "#3B78E7"

    assert [w["nome"] for w in api.get("/api/workspaces").json()] == ["Cooperativa", "Pessoal"]

    assert api.delete(f"/api/workspaces/{criado['id']}").status_code == 204
    assert api.patch(f"/api/workspaces/{criado['id']}", json={"nome": "x"}).status_code == 404


def test_workspace_valida_cor_e_nulos(api: TestClient, workspace: dict) -> None:
    assert api.post("/api/workspaces", json={"nome": "X", "cor": "azul"}).status_code == 422
    assert api.post("/api/workspaces", json={"nome": " ", "cor": "#FFFFFF"}).status_code == 422
    resposta = api.patch(f"/api/workspaces/{workspace['id']}", json={"nome": None})
    assert resposta.status_code == 422


def test_workspace_com_projetos_nao_pode_ser_excluido(
    api: TestClient, workspace: dict, projeto: dict
) -> None:
    resposta = api.delete(f"/api/workspaces/{workspace['id']}")

    assert resposta.status_code == 409
    assert api.get(f"/api/projetos/{projeto['slug']}").status_code == 200


def test_crud_de_projeto(api: TestClient, workspace: dict, projeto: dict) -> None:
    assert projeto["slug"] == "catalogo-livros"
    assert projeto["tipo"] == "web"
    assert projeto["modo"] == "pasta"
    assert projeto["ilha"]["atividade"] == "ativo"
    assert projeto["ilha"]["estagio"] == 1

    editado = api.patch(
        "/api/projetos/catalogo-livros", json={"nome": "Notas", "versao": "1.4.2", "tipo": "mobile"}
    ).json()
    assert (editado["nome"], editado["versao"], editado["tipo"]) == ("Notas", "1.4.2", "mobile")

    lista = api.get("/api/projetos", params={"workspace_id": workspace["id"]}).json()
    assert [p["slug"] for p in lista] == ["catalogo-livros"]
    assert api.get("/api/projetos", params={"workspace_id": 999}).json() == []

    assert api.delete("/api/projetos/catalogo-livros").status_code == 204
    assert api.get("/api/projetos/catalogo-livros").status_code == 404


def test_projeto_valida_slug_workspace_e_duplicado(
    api: TestClient, workspace: dict, projeto: dict
) -> None:
    base = {"workspace_id": workspace["id"], "nome": "X"}
    assert api.post("/api/projetos", json=base | {"slug": "Com Espaço"}).status_code == 422
    assert api.post("/api/projetos", json=base | {"slug": "x", "tipo": "tv"}).status_code == 422
    sem_ws = api.post("/api/projetos", json=base | {"slug": "x", "workspace_id": 999})
    assert sem_ws.status_code == 422
    duplicado = api.post("/api/projetos", json=base | {"slug": projeto["slug"]})
    assert duplicado.status_code == 409
    assert api.patch("/api/projetos/catalogo-livros", json={"slug": "novo"}).status_code == 422


def test_onde_parei_editado_pela_interface_fica_com_autor_voce(
    api: TestClient, projeto: dict
) -> None:
    resposta = api.patch(
        f"/api/projetos/{projeto['slug']}",
        json={"onde_parei_resumo": "Importação pronta", "onde_parei_proximo": "Testar PDF"},
    ).json()

    assert resposta["onde_parei_resumo"] == "Importação pronta"
    assert resposta["onde_parei_autor"] == "voce"
    assert resposta["onde_parei_em"] is not None


def test_excluir_projeto_apaga_cards_e_eventos(api: TestClient, projeto: dict, novo_card) -> None:
    novo_card("Card que vai sumir")

    api.delete(f"/api/projetos/{projeto['slug']}")
    recriado = api.post(
        "/api/projetos",
        json={"workspace_id": projeto["workspace_id"], "slug": projeto["slug"], "nome": "Novo"},
    ).json()

    assert api.get(f"/api/projetos/{recriado['slug']}/cards").json() == []
    eventos = api.get(f"/api/projetos/{recriado['slug']}/eventos").json()
    assert [e["tipo"] for e in eventos] == ["projeto_criado"]


def test_resumo_traz_ilha_marco_colunas_e_bugs(api: TestClient, projeto: dict, novo_card) -> None:
    slug = projeto["slug"]
    marco = api.post(f"/api/projetos/{slug}/marcos", json={"nome": "v1", "versao_alvo": "1.0.0"})
    marco_id = marco.json()["id"]
    feito = novo_card("Feito", marco_id=marco_id)
    api.patch(f"/api/cards/{feito['id']}", json={"coluna": "done"})
    em_testes = novo_card("Em testes", marco_id=marco_id)
    api.patch(f"/api/cards/{em_testes['id']}", json={"coluna": "testing"})
    api.post(f"/api/projetos/{slug}/bugs", json={"titulo": "Quebra no login", "marco_id": None})

    resumo = api.get(f"/api/projetos/{slug}/resumo").json()

    assert resumo["projeto"]["slug"] == slug
    assert resumo["marco_atual"]["nome"] == "v1"
    assert (resumo["marco_atual"]["cards_concluidos"], resumo["marco_atual"]["cards_total"]) == (
        1,
        2,
    )
    assert resumo["ilha"] == {
        "atividade": "ativo",
        "estagio": 2,
        "progresso": 0.5,
        "farol_bug": True,
        "aguardando_voce": True,
        "marco_atual_id": marco_id,
    }
    assert resumo["colunas"] == {"todo": 1, "doing": 0, "testing": 1, "done": 1}
    assert resumo["bugs_abertos"] == 1


def test_modo_ideia_nao_tem_kanban(api: TestClient, novo_projeto, projeto: dict, novo_card) -> None:
    ideia = novo_projeto("app-de-receitas", modo="ideia")

    resposta = api.post(f"/api/projetos/{ideia['slug']}/cards", json={"titulo": "X"})
    assert resposta.status_code == 409
    assert resposta.json()["detail"] == "projeto em modo ideia não tem kanban"

    novo_card("Já tem card")
    virar_ideia = api.patch(f"/api/projetos/{projeto['slug']}", json={"modo": "ideia"})
    assert virar_ideia.status_code == 409

    promovida = api.patch(f"/api/projetos/{ideia['slug']}", json={"modo": "pasta"})
    assert promovida.json()["modo"] == "pasta"
    assert api.post(f"/api/projetos/{ideia['slug']}/cards", json={"titulo": "X"}).status_code == 201


def test_tipos_novos_e_variante_da_ilha(api: TestClient, projeto: dict) -> None:
    """Fase 24: tipos infra e jogo e a variante da ilha, com null de volta à automática."""
    slug = projeto["slug"]
    assert projeto["variante_ilha"] is None
    editado = api.patch(f"/api/projetos/{slug}", json={"tipo": "jogo", "variante_ilha": 2}).json()
    assert (editado["tipo"], editado["variante_ilha"]) == ("jogo", 2)
    assert editado["componentes"][0]["tipo"] == "jogo"
    assert api.patch(f"/api/projetos/{slug}", json={"tipo": "infra"}).json()["tipo"] == "infra"
    assert api.patch(f"/api/projetos/{slug}", json={"variante_ilha": 3}).status_code == 422
    assert api.patch(f"/api/projetos/{slug}", json={"variante_ilha": None}).json()["variante_ilha"] is None
