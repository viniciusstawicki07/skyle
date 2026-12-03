# SPDX-License-Identifier: AGPL-3.0-or-later
"""Busca global, sincronização FTS5 e limite de latência HTTP."""

from __future__ import annotations

import logging
from pathlib import Path
from statistics import median
from time import perf_counter

from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlmodel import Session, select

from skyle.busca import buscar
from skyle.config import Ambiente
from skyle.db import criar_engine, migrar
from skyle.models import Bug, Card, Workspace

_LOGGER = logging.getLogger(__name__)


def _buscar_http(api: TestClient, consulta: str) -> dict:
    resposta = api.get("/api/busca", params={"q": consulta})
    assert resposta.status_code == 200, resposta.text
    return resposta.json()


def test_busca_http_exige_token_e_tolera_sintaxe_e_numeros_extremos(
    api: TestClient, cliente: TestClient
) -> None:
    nao_autenticado = cliente.get(
        "/api/busca",
        params={"q": "autenticacao"},
        headers={"Authorization": "Bearer invalido"},
    )
    assert nao_autenticado.status_code == 401
    assert _buscar_http(api, '" OR NEAR((*) --') == {
        "itens": [],
        "consulta": '" OR NEAR((*) --',
    }
    assert _buscar_http(api, "   !!! ") == {"itens": [], "consulta": "!!!"}
    assert _buscar_http(api, "#9223372036854775808") == {
        "itens": [],
        "consulta": "#9223372036854775808",
    }
    numero_longo = "9" * 200
    assert _buscar_http(api, numero_longo) == {"itens": [], "consulta": numero_longo}


def test_busca_http_trata_acentos_prefixos_typos_numeros_e_descricao_bug(
    api: TestClient, novo_projeto
) -> None:
    projeto = novo_projeto(
        "busca-principal",
        nome="Skyle",
        descricao="Painel de autenticação e métricas",
    )
    segundo = novo_projeto("busca-secundaria", nome="Segundo projeto")
    bug_resp = api.post(
        "/api/projetos/busca-principal/bugs",
        json={
            "titulo": "Falha ao salvar autenticação",
            "descricao": "A sessão expira durante o fluxo de login.",
            "passos": "Reproduzir a falha ao renovar a credencial",
            "esperado": "Token preservado",
            "obtido": "Sessão encerrada",
        },
    )
    assert bug_resp.status_code == 201, bug_resp.text
    bug_id = bug_resp.json()["card"]["id"]
    card_resp = api.post(
        "/api/projetos/busca-secundaria/cards",
        json={"titulo": "Casa de teste", "descricao": "Teste de busca"},
    )
    assert card_resp.status_code == 201, card_resp.text

    acentos = _buscar_http(api, "autenticacao")
    assert acentos["consulta"] == "autenticacao"
    assert any(item["tipo"] == "projeto" for item in acentos["itens"])
    assert any(item["tipo"] == "bug" for item in acentos["itens"])
    assert any(item["tipo"] == "bug" for item in _buscar_http(api, "autentica")["itens"])
    item_bug = next(
        item
        for item in _buscar_http(api, "renovar credencial")["itens"]
        if item["tipo"] == "bug"
    )
    assert item_bug["id"] == bug_id
    assert item_bug["url"] == f"/projetos/busca-principal/bugs?card_id={bug_id}"
    assert any(item["tipo"] == "bug" for item in _buscar_http(api, "autenticcao")["itens"])
    assert any(item["tipo"] == "projeto" for item in _buscar_http(api, "skile")["itens"])
    assert any(item["titulo"] == "Casa de teste" for item in _buscar_http(api, "caxa")["itens"])
    itens_numero = _buscar_http(api, "#1")["itens"]
    assert len([item for item in itens_numero if item["numero"] == 1]) == 2
    assert {item["projeto_slug"] for item in itens_numero} >= {
        projeto["slug"], segundo["slug"]
    }

    atualizado = api.patch(
        f"/api/bugs/{bug_id}",
        json={"esperado": "Fluxo corrigido com renovação segura"},
    )
    assert atualizado.status_code == 200, atualizado.text
    busca_nova = api.get("/api/busca", params={"q": "renovação segura"})
    assert any(item["id"] == bug_id for item in busca_nova.json()["itens"])


def _preparar_dados_legados(engine) -> tuple[tuple[int, int, int], dict[str, int]]:
    migrar(engine, "0013")
    with Session(engine) as sessao:
        workspace = Workspace(nome="Busca", cor="#2BB7A8")
        sessao.add(workspace)
        sessao.commit()
        # O schema 0013 não contém as preferências da 0020.
        projeto_id = sessao.execute(text("""
            INSERT INTO projeto (
                workspace_id, slug, nome, descricao, tipo, modo, ultimo_numero_card, criado_em
            ) VALUES (
                :workspace, 'legado-busca', 'Projeto legado', 'Autenticação preservada',
                'web', 'ideia', 0, '2026-10-13 12:00:00.000000'
            ) RETURNING id
        """), {'workspace': workspace.id}).scalar_one()
        sessao.commit()
        # SQL direto: o modelo atual tem colunas de migrações posteriores à 0013.
        card_id = sessao.execute(
            text(
                """INSERT INTO card (
                    projeto_id, numero, tipo, titulo, descricao, coluna, posicao, autor,
                    changelog_confirmado, changelog_dispensado, reaberto_vezes, criado_em
                ) VALUES (
                    :projeto_id, 24, 'bug', 'Falha obsoleta', 'Descrição antes da migração',
                    'todo', 0, 'voce', 0, 0, 0, '2026-10-13 12:00:00.000000'
                ) RETURNING id"""
            ),
            {"projeto_id": projeto_id},
        ).scalar_one()
        sessao.commit()
        sessao.add(
            Bug(
                card_id=card_id,
                passos="Passos herdados",
                esperado="Credencial preservada",
                obtido="Falha antiga",
            )
        )
        sessao.commit()
        ids = (workspace.id, projeto_id, card_id)
        contagens_antes = {
            nome: sessao.execute(text(f"SELECT COUNT(*) FROM {nome}")).scalar_one()
            for nome in ("workspace", "projeto", "card", "bug")
        }
    return ids, contagens_antes


def test_migration_backfill_sync_e_cascatas_preservam_tabelas(
    tmp_path: Path,
) -> None:
    ambiente = Ambiente(data_dir=tmp_path / "dados", static_dir=tmp_path / "interface")
    engine = criar_engine(ambiente)
    try:
        ids, contagens_antes = _preparar_dados_legados(engine)
        migrar(engine, "0014")
        copias = list((tmp_path / "dados" / "backups").glob("antes-0013-0014-*.sqlite"))
        assert len(copias) == 1
        # As consultas da aplicação usam os modelos atuais após a migração legada.
        migrar(engine)
        with Session(engine) as sessao:
            contagens_depois = {
                nome: sessao.execute(text(f"SELECT COUNT(*) FROM {nome}")).scalar_one()
                for nome in ("workspace", "projeto", "card", "bug")
            }
            assert contagens_depois == contagens_antes
            bug_busca = buscar(sessao, "credencial preservada", 20)["itens"]
            assert any(item["tipo"] == "bug" and item["numero"] == 24 for item in bug_busca)
            transposta = buscar(sessao, "proejto", 20)["itens"]
            assert any(item["tipo"] == "projeto" for item in transposta)

            sessao.execute(
                text("UPDATE bug SET esperado=:esperado WHERE card_id=:id"),
                {"esperado": "Senha protegida", "id": ids[2]},
            )
            sessao.commit()
            assert any(
                item["id"] == ids[2] for item in buscar(sessao, "senha protegida", 20)["itens"]
            )
            assert not buscar(sessao, "credencial preservada", 20)["itens"]

            sessao.execute(
                text("UPDATE card SET titulo=:titulo WHERE id=:id"),
                {"titulo": "Falha atualizada", "id": ids[2]},
            )
            sessao.commit()
            atualizado = buscar(sessao, "falha atualizada", 20)["itens"]
            assert any(item["id"] == ids[2] for item in atualizado)
            assert not buscar(sessao, "obsoleta", 20)["itens"]

            sessao.execute(text("DELETE FROM bug WHERE card_id=:id"), {"id": ids[2]})
            sessao.commit()
            assert not buscar(sessao, "senha protegida", 20)["itens"]
            assert any(item["id"] == ids[2] for item in buscar(sessao, "descrição", 20)["itens"])

            sessao.execute(text("DELETE FROM card WHERE id=:id"), {"id": ids[2]})
            sessao.commit()
            assert buscar(sessao, "falha atualizada", 20)["itens"] == []

            # SQL direto: o modelo atual tem colunas de migrações posteriores à 0014.
            sessao.execute(
                text(
                    """INSERT INTO card (
                        projeto_id, numero, tipo, titulo, descricao, coluna, posicao, autor,
                        changelog_confirmado, changelog_dispensado, reaberto_vezes, criado_em
                    ) VALUES (
                        :projeto_id, 25, 'tarefa', 'Card de cascata', 'Busca de cascata',
                        'todo', 1, 'voce', 0, 0, 0, '2026-10-13 12:00:00.000000'
                    )"""
                ),
                {"projeto_id": ids[1]},
            )
            sessao.commit()

            sessao.execute(text("DELETE FROM projeto WHERE id=:id"), {"id": ids[1]})
            sessao.commit()
            assert buscar(sessao, "card de cascata", 20)["itens"] == []
            assert buscar(sessao, "projeto legado", 20)["itens"] == []
            assert sessao.execute(text("PRAGMA integrity_check")).scalar_one() == "ok"
            assert sessao.execute(text("PRAGMA foreign_key_check")).all() == []
    finally:
        engine.dispose()


def test_busca_http_fica_abaixo_de_100ms_com_5000_cards(
    api: TestClient, projeto: dict
) -> None:
    agora = "2026-10-13 12:00:00.000000"
    especial = 2500
    with Session(api.app.state.engine) as sessao:
        sessao.execute(
            text(
                """INSERT INTO card (
                    projeto_id, numero, tipo, titulo, descricao, coluna, posicao,
                    autor, changelog_confirmado, changelog_dispensado,
                    reaberto_vezes, criado_em
                ) VALUES (
                    :projeto_id, :numero, :tipo, :titulo, :descricao, :coluna,
                    :posicao, :autor, :changelog_confirmado,
                    :changelog_dispensado, :reaberto_vezes, :criado_em
                )"""
            ),
            [
                {
                    "projeto_id": projeto["id"],
                    "numero": numero,
                    "tipo": "feature",
                    "titulo": (
                        "Autenticação segura da paleta"
                        if numero == especial
                        else f"Tarefa de benchmark {numero}"
                    ),
                    "descricao": (
                        "Registro sintético para benchmark global com critérios de aceitação, "
                        "fluxo de execução, comportamento esperado, validação da implementação "
                        "e referência ao índice FTS5."
                    ),
                    "coluna": "todo",
                    "posicao": numero,
                    "autor": "voce",
                    "changelog_confirmado": False,
                    "changelog_dispensado": False,
                    "reaberto_vezes": 0,
                    "criado_em": agora,
                }
                for numero in range(1, 5001)
            ],
        )
        sessao.commit()
        total = sessao.exec(
            select(Card.id).where(Card.projeto_id == projeto["id"])
        ).all()
        assert len(total) == 5000

    consultas = {
        "exata": "autenticação",
            "typo": "autentikacao",
        "numero": "#2500",
    }
    for nome, consulta in consultas.items():
        primeira = api.get("/api/busca", params={"q": consulta, "limite": 20})
        assert primeira.status_code == 200, primeira.text
        assert primeira.json()["itens"]
        amostras = []
        for _ in range(10):
            inicio = perf_counter()
            resposta = api.get("/api/busca", params={"q": consulta, "limite": 20})
            amostras.append((perf_counter() - inicio) * 1000)
            assert resposta.status_code == 200, resposta.text
            assert resposta.json()["itens"]
        _LOGGER.info(
            "Busca HTTP com 5000 cards, %s: mediana=%.2f ms, máximo=%.2f ms",
            nome,
            median(amostras),
            max(amostras),
        )
        assert max(amostras) < 100, f"{nome}: máximo {max(amostras):.2f} ms"

    resultado_numero = api.get("/api/busca", params={"q": "#2500"}).json()["itens"]
    assert len(resultado_numero) == 1
    assert resultado_numero[0]["numero"] == 2500
