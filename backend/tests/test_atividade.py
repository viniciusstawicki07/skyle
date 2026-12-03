# SPDX-License-Identifier: AGPL-3.0-or-later
"""Contrato do feed de atividade, incluindo cursores e eventos globais."""

from datetime import UTC, datetime, timedelta
import json

from fastapi.testclient import TestClient
from sqlmodel import Session, select

from skyle.atividade import registrar_mudancas_observadas
from skyle.models import Ator, Evento, Projeto, SnapshotAtividade
from skyle.verificacao import ResultadoVerificacao, Verificacao, verificar_pasta
from skyle import verificacao


def _adicionar_evento(
    api: TestClient,
    *,
    tipo: str,
    em: datetime,
    projeto_id: int | None = None,
    card_id: int | None = None,
    ator: Ator = Ator.CODEX,
) -> int:
    with Session(api.app.state.engine) as sessao:
        evento = Evento(
            projeto_id=projeto_id,
            card_id=card_id,
            ator=ator,
            tipo=tipo,
            texto="evento de teste",
            em=em,
        )
        sessao.add(evento)
        sessao.commit()
        sessao.refresh(evento)
        return evento.id


def _resultado(
    *,
    selo: str,
    tags: set[str] | None = None,
    versoes: set[str] | None = None,
    disponivel: bool = True,
    motivo: str | None = None,
) -> ResultadoVerificacao:
    resultado = ResultadoVerificacao(
        selo=selo,
        disponivel=disponivel,
        verificacoes=(
            [
                Verificacao(
                    chave="formato",
                    titulo="Formato",
                    estado="aviso",
                    mensagem=motivo,
                    itens=[],
                )
            ]
            if motivo
            else []
        ),
    )
    resultado.observar_atividade(
        tags,
        "abc123",
        frozenset(versoes) if versoes is not None else None,
    )
    return resultado


def test_feed_cursor_preserva_janela_filtros_e_ate_exclusivo(
    api: TestClient, workspace: dict, novo_projeto
) -> None:
    slug = "a" + "b" * 62 + "c"
    projeto = novo_projeto(slug)
    card = api.post(f"/api/projetos/{slug}/cards", json={"titulo": "Cursor"}).json()
    instante = datetime.now(UTC)
    id_primeiro = _adicionar_evento(
        api, tipo="a" * 40, em=instante, projeto_id=projeto["id"], card_id=card["id"]
    )
    id_segundo = _adicionar_evento(
        api, tipo="a" * 40, em=instante, projeto_id=projeto["id"], card_id=card["id"]
    )
    id_fim = _adicionar_evento(
        api,
        tipo="a" * 40,
        em=instante + timedelta(minutes=1),
        projeto_id=projeto["id"],
    )

    filtros = {
        "workspace_id": workspace["id"],
        "projeto": slug,
        "ator": "codex",
        "tipo": "a" * 40,
        "desde": (instante - timedelta(minutes=1)).isoformat(),
        "ate": (instante + timedelta(minutes=1)).isoformat(),
        "limite": 1,
    }
    primeira = api.get("/api/atividade", params=filtros)
    assert primeira.status_code == 200, primeira.text
    pagina1 = primeira.json()
    assert [e["id"] for e in pagina1["eventos"]] == [id_segundo]
    assert pagina1["eventos"][0]["url"] == f"/projetos/{slug}/kanban?card_id={card['id']}"
    assert pagina1["proximo_cursor"]
    assert len(pagina1["proximo_cursor"]) > 256

    segunda = api.get(
        "/api/atividade",
        params=filtros | {"cursor": pagina1["proximo_cursor"]},
    )
    assert segunda.status_code == 200, segunda.text
    assert [e["id"] for e in segunda.json()["eventos"]] == [id_primeiro]
    assert segunda.json()["proximo_cursor"] is None
    assert id_fim not in [e["id"] for e in pagina1["eventos"] + segunda.json()["eventos"]]

    alterado = api.get(
        "/api/atividade",
        params=filtros | {"cursor": pagina1["proximo_cursor"], "tipo": "outro_tipo"},
    )
    assert alterado.status_code == 422


def test_feed_semeia_cursor_global_e_retorna_token_trocado_no_incremental(
    api: TestClient, workspace: dict, projeto: dict
) -> None:
    _adicionar_evento(
        api,
        tipo="token_trocado",
        em=datetime.now(UTC),
        ator=Ator.SISTEMA,
    )
    semente = api.get("/api/atividade", params={"semente_cursor": "true"})
    assert semente.status_code == 200
    assert semente.json()["eventos"] == []
    cursor_id = int(semente.json()["proximo_cursor"])

    token_id = _adicionar_evento(
        api,
        tipo="token_trocado",
        em=datetime.now(UTC),
        ator=Ator.SISTEMA,
    )
    projeto_id = _adicionar_evento(
        api,
        tipo="commit_ligado",
        em=datetime.now(UTC),
        projeto_id=projeto["id"],
    )
    lote = api.get(
        "/api/atividade", params={"workspace_id": workspace["id"], "apos_id": cursor_id}
    )
    assert lote.status_code == 200, lote.text
    eventos = lote.json()["eventos"]
    assert [evento["id"] for evento in eventos] == [token_id, projeto_id]
    assert eventos[0]["url"] == "/configuracoes/token"
    assert eventos[0]["projeto_id"] is None
    assert eventos[1]["url"] == f"/projetos/{projeto['slug']}/commits"
    assert int(lote.json()["proximo_cursor"]) == projeto_id

    filtros_semente = api.get(
        "/api/atividade", params={"semente_cursor": "true", "workspace_id": workspace["id"]}
    )
    assert filtros_semente.status_code == 422


def test_feed_exige_autenticacao(cliente: TestClient) -> None:
    assert cliente.get("/api/atividade").status_code == 401


def test_evento_skyle_done_oferece_commit_calculado_sem_shell_arbitrario(
    api: TestClient, projeto: dict
) -> None:
    card = api.post(
        f"/api/projetos/{projeto['slug']}/cards",
        json={"titulo": "Corrigir acentuação $(perigo); revisão!"},
    ).json()
    _adicionar_evento(
        api,
        tipo="skyle_done",
        em=datetime.now(UTC),
        projeto_id=projeto["id"],
        card_id=card["id"],
    )

    resposta = api.get("/api/atividade", params={"projeto": projeto["slug"], "tipo": "skyle_done"})

    assert resposta.status_code == 200
    comando = resposta.json()["eventos"][0]["comando_commit"]
    assert comando == (
        f'git commit -m "chore: {projeto["slug"]} #{card["numero"]} '
        "Corrigir acentuação perigo revisão"
        '"'
    )
    assert all(caractere not in comando for caractere in ("$", "(", ")", ";", "!"))


def test_snapshot_persiste_tags_sem_changelog_e_nao_emite_baseline(
    api: TestClient, projeto: dict
) -> None:
    with Session(api.app.state.engine) as sessao:
        projeto_model = sessao.get(Projeto, projeto["id"])
        registrar_mudancas_observadas(
            sessao,
            projeto_model,
            _resultado(selo="cinza", tags={"v0.1.0"}, disponivel=False),
        )
        tipos = sessao.exec(
            select(Evento.tipo).where(
                Evento.projeto_id == projeto["id"],
                Evento.tipo.in_(("tag_criada", "versao_publicada", "selo_alterado")),
            )
        ).all()
        assert tipos == []

    # Uma nova sessão simula reinício do processo; uma tag nova não precisa de HEAD novo.
    with Session(api.app.state.engine) as sessao:
        projeto_model = sessao.get(Projeto, projeto["id"])
        registrar_mudancas_observadas(
            sessao,
            projeto_model,
            _resultado(selo="cinza", tags={"v0.1.0", "v0.2.0"}, disponivel=False),
        )

    with Session(api.app.state.engine) as sessao:
        eventos = sessao.exec(
            select(Evento).where(
                Evento.projeto_id == projeto["id"], Evento.tipo == "tag_criada"
            )
        ).all()
        assert [(evento.tipo, evento.texto) for evento in eventos] == [
            ("tag_criada", "Tag v0.2.0 criada")
        ]
        snapshot = sessao.get(SnapshotAtividade, projeto["id"])
        estado = json.loads(snapshot.estado)

        # Uma leitura temporariamente indisponível não limpa tags nem selo conhecidos.
        registrar_mudancas_observadas(
            sessao,
            sessao.get(Projeto, projeto["id"]),
            _resultado(selo="cinza", tags=None, disponivel=False),
        )
        sessao.refresh(snapshot)
        estado_depois = json.loads(snapshot.estado)
        assert estado_depois["tags"] == estado["tags"]


def test_snapshot_emite_versao_e_qualquer_transicao_de_selo(
    api: TestClient, projeto: dict
) -> None:
    with Session(api.app.state.engine) as sessao:
        projeto_model = sessao.get(Projeto, projeto["id"])
        registrar_mudancas_observadas(
            sessao,
            projeto_model,
            _resultado(selo="verde", tags={"v0.1.0"}, versoes={"0.1.0"}),
        )

    with Session(api.app.state.engine) as sessao:
        projeto_model = sessao.get(Projeto, projeto["id"])
        registrar_mudancas_observadas(
            sessao,
            projeto_model,
            _resultado(
                selo="amarelo",
                tags={"v0.1.0", "v0.2.0"},
                versoes={"0.1.0", "0.2.0"},
                motivo="seção sem data",
            ),
        )

    with Session(api.app.state.engine) as sessao:
        eventos = sessao.exec(
            select(Evento).where(
                Evento.projeto_id == projeto["id"],
                Evento.tipo.in_(("tag_criada", "versao_publicada", "selo_alterado")),
            )
        ).all()
        assert {evento.tipo for evento in eventos} == {
            "tag_criada",
            "versao_publicada",
            "selo_alterado",
        }
        transicao = next(evento.texto for evento in eventos if evento.tipo == "selo_alterado")
        assert "verde para amarelo" in transicao
        assert "seção sem data" in transicao

        registrar_mudancas_observadas(
            sessao,
            sessao.get(Projeto, projeto["id"]),
            _resultado(selo="verde", tags={"v0.1.0", "v0.2.0"}, versoes={"0.1.0", "0.2.0"}),
        )
        eventos = sessao.exec(
            select(Evento).where(
                Evento.projeto_id == projeto["id"], Evento.tipo == "selo_alterado"
            )
        ).all()
        transicoes = [evento.texto for evento in eventos if evento.tipo == "selo_alterado"]
        assert len(transicoes) == 2
        assert any("amarelo para verde" in texto for texto in transicoes)


def test_tag_nova_sem_changelog_e_observada_com_head_inalterado(
    api: TestClient,
    projeto: dict,
    tmp_path,
    monkeypatch,
) -> None:
    pasta = tmp_path / "repo-sem-changelog"
    pasta.mkdir()
    tags = {"v0.1.0"}
    monkeypatch.setattr(verificacao.git, "eh_repositorio", lambda _pasta: True)
    monkeypatch.setattr(verificacao.git, "tags_observadas", lambda _pasta: set(tags))
    monkeypatch.setattr(verificacao.git, "hash_do_head", lambda _pasta: "head-inalterado")
    monkeypatch.setattr(verificacao, "_ler_changelog_da_pasta", lambda _pasta: None)

    with Session(api.app.state.engine) as sessao:
        projeto_model = sessao.get(Projeto, projeto["id"])
        primeira, _ = verificar_pasta(pasta, projeto_model, [])
        assert primeira.disponivel is False
        assert primeira.snapshot_atividade()[0] is True
        registrar_mudancas_observadas(sessao, projeto_model, primeira)

    tags.add("v0.2.0")
    with Session(api.app.state.engine) as sessao:
        projeto_model = sessao.get(Projeto, projeto["id"])
        segunda, _ = verificar_pasta(pasta, projeto_model, [])
        registrar_mudancas_observadas(sessao, projeto_model, segunda)

    with Session(api.app.state.engine) as sessao:
        novas = sessao.exec(
            select(Evento).where(
                Evento.projeto_id == projeto["id"], Evento.tipo == "tag_criada"
            )
        ).all()
        assert [evento.texto for evento in novas] == ["Tag v0.2.0 criada"]
