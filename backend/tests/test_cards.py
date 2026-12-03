# SPDX-License-Identifier: AGPL-3.0-or-later
"""Cards: numeração por projeto, movimentação e a regra "só você conclui"."""

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from skyle.models import (
    Anexo,
    Ator,
    Bug,
    Card,
    Coluna,
    CommitCard,
    Evento,
    PassoCard,
    Projeto,
    TipoCard,
    UsoMensagem,
    UsoTempo,
    agora,
)
from skyle.servicos import ConclusaoSoPeloUsuario, criar_card, mover_card


def _colunas(api: TestClient, slug: str) -> dict[str, list[int]]:
    agrupado: dict[str, list[int]] = {c.value: [] for c in Coluna}
    for card in api.get(f"/api/projetos/{slug}/cards").json():
        agrupado[card["coluna"]].append(card["numero"])
    return agrupado


def test_numeracao_sequencial_por_projeto(api: TestClient, novo_projeto, novo_card) -> None:
    outro = novo_projeto("outro")

    numeros = [novo_card(f"Card {i}")["numero"] for i in range(3)]
    bug = api.post("/api/projetos/catalogo-livros/bugs", json={"titulo": "Bug"}).json()
    do_outro = api.post(f"/api/projetos/{outro['slug']}/cards", json={"titulo": "X"}).json()

    assert numeros == [1, 2, 3]
    assert bug["card"]["numero"] == 4
    assert do_outro["numero"] == 1


def test_numero_nunca_e_reaproveitado(api: TestClient, novo_card) -> None:
    novo_card("1")
    ultimo = novo_card("2")
    # Sem rota de exclusão de card: apaga direto no banco para simular.
    with Session(api.app.state.engine) as sessao:
        sessao.delete(sessao.get(Card, ultimo["id"]))
        sessao.commit()

    assert novo_card("3")["numero"] == 3


def test_card_novo_entra_no_fim_de_a_fazer(novo_card) -> None:
    primeiro = novo_card("A")
    segundo = novo_card("B", tipo="feature", descricao="Detalhe")

    assert (primeiro["coluna"], primeiro["posicao"]) == ("todo", 0)
    assert (segundo["posicao"], segundo["tipo"], segundo["autor"]) == (1, "feature", "voce")
    assert segundo["descricao"] == "Detalhe"


def test_mover_entre_colunas_reordena_e_carimba_horarios(
    api: TestClient, projeto: dict, novo_card
) -> None:
    slug = projeto["slug"]
    cards = [novo_card(t) for t in ("A", "B", "C")]

    api.patch(f"/api/cards/{cards[0]['id']}", json={"coluna": "doing"})
    movido = api.patch(f"/api/cards/{cards[2]['id']}", json={"coluna": "doing", "posicao": 0})

    assert movido.status_code == 200
    assert movido.json()["iniciado_em"] is not None
    assert _colunas(api, slug) == {"todo": [2], "doing": [3, 1], "testing": [], "done": []}
    posicoes = {c["numero"]: c["posicao"] for c in api.get(f"/api/projetos/{slug}/cards").json()}
    assert posicoes == {2: 0, 3: 0, 1: 1}

    em_testes = api.patch(f"/api/cards/{cards[0]['id']}", json={"coluna": "testing"}).json()
    assert em_testes["em_testes_em"] is not None


def test_reordenar_na_mesma_coluna(api: TestClient, projeto: dict, novo_card) -> None:
    cards = [novo_card(t) for t in ("A", "B", "C")]

    api.patch(f"/api/cards/{cards[2]['id']}", json={"posicao": 0})
    assert _colunas(api, projeto["slug"])["todo"] == [3, 1, 2]

    api.patch(f"/api/cards/{cards[2]['id']}", json={"coluna": "todo"})
    assert _colunas(api, projeto["slug"])["todo"] == [3, 1, 2]

    api.patch(f"/api/cards/{cards[0]['id']}", json={"posicao": 99})
    assert _colunas(api, projeto["slug"])["todo"] == [3, 2, 1]


def test_usuario_conclui_e_reabre(api: TestClient, novo_card) -> None:
    card = novo_card()

    concluido = api.patch(f"/api/cards/{card['id']}", json={"coluna": "done"}).json()
    assert concluido["coluna"] == "done"
    assert concluido["concluido_em"] is not None

    reaberto = api.patch(f"/api/cards/{card['id']}", json={"coluna": "doing"}).json()
    assert reaberto["concluido_em"] is None
    assert reaberto["reaberto_vezes"] == 1

    api.patch(f"/api/cards/{card['id']}", json={"coluna": "testing"})
    devolvido = api.patch(f"/api/cards/{card['id']}", json={"coluna": "todo"}).json()
    assert devolvido["reaberto_vezes"] == 2


def test_editar_campos_do_card(api: TestClient, projeto: dict, novo_card) -> None:
    card = novo_card()
    marco = api.post(f"/api/projetos/{projeto['slug']}/marcos", json={"nome": "v1"}).json()

    editado = api.patch(
        f"/api/cards/{card['id']}",
        json={"titulo": "Novo", "marco_id": marco["id"], "changelog_linha": "- Nova (#1)"},
    ).json()

    assert (editado["titulo"], editado["marco_id"]) == ("Novo", marco["id"])
    assert editado["changelog_linha"] == "- Nova (#1)"
    assert api.patch(f"/api/cards/{card['id']}", json={"marco_id": None}).json()["marco_id"] is None


def test_criacao_usa_marco_atual_se_omitido_e_respeita_null_explicito(
    api: TestClient, projeto: dict, novo_card
) -> None:
    slug = projeto["slug"]
    concluido = api.post(
        f"/api/projetos/{slug}/marcos", json={"nome": "Concluído", "ordem": 0}
    ).json()
    api.patch(f"/api/marcos/{concluido['id']}", json={"concluido": True})
    v1 = api.post(f"/api/projetos/{slug}/marcos", json={"nome": "v1", "ordem": 2}).json()
    mesmo = api.post(
        f"/api/projetos/{slug}/marcos", json={"nome": "Mesmo ordem", "ordem": 2}
    ).json()
    planejado = api.post(
        f"/api/projetos/{slug}/marcos", json={"nome": "Ordem inicial", "ordem": 1}
    ).json()
    assert v1["atual"] is True
    assert mesmo["atual"] is False
    assert planejado["atual"] is False
    api.patch(f"/api/marcos/{planejado['id']}", json={"atual": True})

    implicito = novo_card("Com marco")
    sem_marco = api.post(
        f"/api/projetos/{slug}/cards", json={"titulo": "Sem marco", "marco_id": None}
    ).json()
    bug = api.post(f"/api/projetos/{slug}/bugs", json={"titulo": "Bug do formulário"}).json()

    assert implicito["marco_id"] == planejado["id"]
    assert sem_marco["marco_id"] is None
    assert bug["card"]["marco_id"] == planejado["id"]


def test_marco_de_outro_projeto_e_recusado(api: TestClient, novo_projeto, novo_card) -> None:
    outro = novo_projeto("outro")
    marco = api.post(f"/api/projetos/{outro['slug']}/marcos", json={"nome": "v1"}).json()
    card = novo_card()

    resposta = api.patch(f"/api/cards/{card['id']}", json={"marco_id": marco["id"]})

    assert resposta.status_code == 422
    corpo = {"titulo": "X", "marco_id": marco["id"]}
    assert api.post("/api/projetos/catalogo-livros/cards", json=corpo).status_code == 422


def test_validacoes_do_card(api: TestClient, novo_card) -> None:
    card = novo_card()
    rota = f"/api/cards/{card['id']}"
    assert api.patch(rota, json={"coluna": "arquivado"}).status_code == 422
    assert api.patch(rota, json={"posicao": -1}).status_code == 422
    assert api.patch(rota, json={"titulo": None}).status_code == 422
    assert api.patch(rota, json={"agente_atual": "claude"}).status_code == 422
    assert api.patch("/api/cards/999", json={"titulo": "X"}).status_code == 404
    assert api.post("/api/projetos/nao-existe/cards", json={"titulo": "X"}).status_code == 404


def test_virar_bug_cria_os_detalhes(api: TestClient, projeto: dict, novo_card) -> None:
    card = novo_card()

    api.patch(f"/api/cards/{card['id']}", json={"tipo": "bug"})

    bugs = api.get(f"/api/projetos/{projeto['slug']}/bugs").json()
    assert [b["card"]["id"] for b in bugs] == [card["id"]]
    assert bugs[0]["severidade"] == "media"


def test_participantes_em_cards_bugs_e_aguardando_preservam_autor_e_deduplicam(  # pylint: disable=too-many-locals
    api: TestClient, projeto: dict, novo_card
) -> None:
    rota_bugs = f"/api/projetos/{projeto['slug']}/bugs"
    criado = api.post(rota_bugs, json={"titulo": "Bug compartilhado"}).json()
    card_id = criado["card"]["id"]
    sem_trabalho = novo_card("Ainda sem trabalho")

    assert criado["card"]["autor"] == "voce"
    assert criado["card"]["participantes"] == []

    with Session(api.app.state.engine) as sessao:
        card = sessao.get(Card, card_id)
        card.agente_atual = Ator.CODEX
        sessao.add_all(
            [
                Evento(
                    projeto_id=projeto["id"], card_id=card_id, ator=Ator.CLAUDE,
                    tipo="skyle_start", texto="trabalho iniciado",
                ),
                Evento(
                    projeto_id=projeto["id"], card_id=card_id, ator=Ator.CLAUDE,
                    tipo="skyle_passo", texto="passo repetido",
                ),
                Evento(
                    projeto_id=projeto["id"], card_id=sem_trabalho["id"], ator=Ator.CLAUDE,
                    tipo="card_criado", texto="criado, sem trabalho de agente",
                ),
                UsoMensagem(
                    chave="a" * 64, fonte="claude", agente="claude", sessao_hash="b" * 64,
                    em=agora(), projeto_id=projeto["id"], card_id=card_id,
                ),
                UsoMensagem(
                    chave="c" * 64, fonte="codex", agente="codex", sessao_hash="d" * 64,
                    em=agora(), projeto_id=projeto["id"], card_id=card_id,
                ),
                UsoTempo(
                    chave="e" * 64, fonte="claude", agente="claude", sessao_hash="f" * 64,
                    inicio_em=agora(), fim_em=agora(), segundos=1, parte="modelo",
                    projeto_id=projeto["id"], card_id=card_id,
                ),
            ]
        )
        sessao.commit()

    participantes = ["claude", "codex"]
    lista = api.get(f"/api/projetos/{projeto['slug']}/cards").json()
    card_listado = next(item for item in lista if item["id"] == card_id)
    sem_agentes = next(item for item in lista if item["id"] == sem_trabalho["id"])
    assert card_listado["autor"] == "voce"
    assert card_listado["agente_atual"] == "codex"
    assert card_listado["participantes"] == participantes
    assert sem_agentes["participantes"] == []

    editado = api.patch(f"/api/cards/{card_id}", json={"titulo": "Bug atualizado"}).json()
    assert editado["autor"] == "voce"
    assert editado["participantes"] == participantes
    bug = next(item for item in api.get(rota_bugs).json() if item["card"]["id"] == card_id)
    assert bug["card"]["participantes"] == participantes

    em_testes = api.patch(f"/api/cards/{card_id}", json={"coluna": "testing"}).json()
    aguardando = api.get(f"/api/workspaces/{projeto['workspace_id']}/aguardando").json()
    card_aguardando = next(item["card"] for item in aguardando if item["card"]["id"] == card_id)
    assert em_testes["participantes"] == participantes
    assert card_aguardando["participantes"] == participantes


@pytest.mark.parametrize("agente", [Ator.CLAUDE, Ator.CODEX, Ator.SISTEMA])
def test_agente_nunca_conclui_card(api: TestClient, projeto: dict, novo_card, agente) -> None:
    card_criado = novo_card()
    with Session(api.app.state.engine) as sessao:
        projeto_db = sessao.exec(select(Projeto).where(Projeto.slug == projeto["slug"])).one()
        card = sessao.get(Card, card_criado["id"])

        with pytest.raises(ConclusaoSoPeloUsuario):
            mover_card(sessao, projeto_db, card, Coluna.DONE, agente)
        with pytest.raises(ConclusaoSoPeloUsuario):
            criar_card(sessao, projeto_db, "X", TipoCard.TAREFA, agente, coluna=Coluna.DONE)

        mover_card(sessao, projeto_db, card, Coluna.TESTING, agente)
        assert card.coluna == Coluna.TESTING


@pytest.mark.parametrize("autor", [Ator.VOCE, Ator.CLAUDE, Ator.CODEX, Ator.SISTEMA])
def test_exclui_card_de_qualquer_autor_e_nao_reaproveita_o_numero(api, novo_card, autor):
    card = novo_card("Card para exclusão")
    with Session(api.app.state.engine) as sessao:
        registro = sessao.get(Card, card["id"])
        registro.autor = autor
        sessao.add(registro)
        sessao.commit()

    resposta = api.delete(f"/api/cards/{card['id']}")
    assert resposta.status_code == 204
    assert all(c["id"] != card["id"] for c in api.get("/api/projetos/catalogo-livros/cards").json())
    assert novo_card("Outro")["numero"] == card["numero"] + 1
    eventos = api.get("/api/projetos/catalogo-livros/eventos").json()
    assert any(e["tipo"] == "card_excluido" and "Card para exclusão" in e["texto"] for e in eventos)
    busca = api.get("/api/busca", params={"q": "exclusão"}).json()
    assert all(item["id"] != card["id"] for item in busca["itens"])


@pytest.mark.usefixtures("projeto")
def test_excluir_card_remove_filhos_e_preserva_historico_de_uso(api):
    resposta_bug = api.post(
        "/api/projetos/catalogo-livros/bugs",
        json={"titulo": "Exclusão com dependências card81"},
    )
    card = resposta_bug.json()["card"]
    card_id = card["id"]
    atualizado = api.patch(
        f"/api/cards/{card_id}", json={"passos": ["Passo que será removido"]}
    )
    assert atualizado.status_code == 200

    now = agora()
    caminho_anexo = api.app.state.ambiente.data_dir / "anexos" / "card81.png"
    caminho_anexo.parent.mkdir(parents=True, exist_ok=True)
    caminho_anexo.write_bytes(b"imagem de teste")
    with Session(api.app.state.engine) as sessao:
        projeto = sessao.exec(select(Projeto).where(Projeto.slug == "catalogo-livros")).one()
        sessao.add_all(
            [
                Anexo(card_id=card_id, arquivo="card81.png", mime="image/png"),
                CommitCard(
                    projeto_id=projeto.id,
                    card_id=card_id,
                    hash="a" * 40,
                    hash_curto="a" * 7,
                    titulo="commit do card",
                    autor="Codex",
                    em=now,
                ),
                Evento(
                    projeto_id=projeto.id,
                    card_id=card_id,
                    ator=Ator.CLAUDE,
                    tipo="skyle_start",
                    texto="histórico ligado ao card",
                ),
                UsoMensagem(
                    chave="1" * 64,
                    fonte="claude",
                    agente="claude",
                    sessao_hash="2" * 64,
                    em=now,
                    projeto_id=projeto.id,
                    card_id=card_id,
                ),
                UsoTempo(
                    chave="4" * 64,
                    fonte="claude",
                    agente="claude",
                    sessao_hash="3" * 64,
                    inicio_em=now,
                    fim_em=now,
                    parte="modelo",
                    projeto_id=projeto.id,
                    card_id=card_id,
                ),
            ]
        )
        sessao.commit()

    assert api.delete(f"/api/cards/{card_id}").status_code == 204
    with Session(api.app.state.engine) as sessao:
        assert sessao.get(Bug, card_id) is None
        assert sessao.exec(select(PassoCard).where(PassoCard.card_id == card_id)).all() == []
        assert sessao.exec(select(Anexo).where(Anexo.card_id == card_id)).all() == []
        assert sessao.exec(select(CommitCard).where(CommitCard.card_id == card_id)).all() == []
        historico = sessao.exec(
            select(Evento).where(Evento.texto == "histórico ligado ao card")
        ).one()
        uso_mensagem = sessao.exec(
            select(UsoMensagem).where(UsoMensagem.chave == "1" * 64)
        ).one()
        uso_tempo = sessao.exec(select(UsoTempo).where(UsoTempo.chave == "4" * 64)).one()
        assert historico.card_id is None
        assert uso_mensagem.card_id is None
        assert uso_tempo.card_id is None
    assert not caminho_anexo.exists()


@pytest.mark.usefixtures("projeto")
def test_cria_com_descricao_e_passos_e_edita_mantendo_os_concluidos(api):
    card = api.post(
        "/api/projetos/catalogo-livros/cards",
        json={"titulo": "Com passos", "descricao": "Detalhes", "passos": ["Um", "Dois"]},
    ).json()
    assert card["descricao"] == "Detalhes"
    assert [p["texto"] for p in card["passos"]] == ["Um", "Dois"]

    with Session(api.app.state.engine) as sessao:
        passo = sessao.exec(select(PassoCard).where(PassoCard.texto == "Um")).one()
        passo.concluido = True
        sessao.add(passo)
        sessao.commit()
    editado = api.patch(f"/api/cards/{card['id']}", json={"passos": ["Um", "Três"]}).json()
    passos = [(p["texto"], p["concluido"]) for p in editado["passos"]]
    assert passos == [("Um", True), ("Três", False)]
    longo = api.post(
        "/api/projetos/catalogo-livros/cards", json={"titulo": "X", "passos": ["a"] * 8}
    )
    assert longo.status_code == 422
