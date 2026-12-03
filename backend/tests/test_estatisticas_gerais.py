# SPDX-License-Identifier: AGPL-3.0-or-later
"""Contrato da visão geral: janelas, cobertura, métricas e exportação."""

# pylint: disable=redefined-outer-name  # padrão das fixtures do pytest

import csv
import io
import zipfile
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from apoio_estatisticas import evento_teste, gravar_uso_tempo, uso_mensagem_teste
from skyle.estatisticas_diarias import reconstruir_diarios
from skyle.models import (
    Ator,
    Card,
    Coluna,
    CommitCard,
    Evento,
    PrecoModelo,
    Projeto,
    TipoCard,
    UsoSessao,
)

ATE = datetime.now(UTC).replace(microsecond=0) - timedelta(seconds=1)
DESDE = ATE - timedelta(days=14)


def _uso(
    api: TestClient,
    projeto_id: int | None,
    quando: datetime,
    **campos: Any,
) -> None:
    """Grava uma linha numérica sem passar pelo coletor de uso."""
    with Session(api.app.state.engine) as sessao:
        sessao.add(uso_mensagem_teste(projeto_id, quando, **campos))
        sessao.commit()


def _tempo(
    api: TestClient,
    projeto_id: int,
    card_id: int,
    inicio: datetime,
    fim: datetime,
    *,
    agente: str = "claude",
) -> None:
    gravar_uso_tempo(
        api,
        inicio,
        fim,
        fonte=agente,
        agente=agente,
        projeto_id=projeto_id,
        card_id=card_id,
    )


def _parametros(desde: datetime = DESDE, ate: datetime = ATE) -> dict[str, str]:
    return {"desde": desde.isoformat(), "ate": ate.isoformat()}


def _resumo(api: TestClient, **parametros) -> dict:
    with Session(api.app.state.engine) as sessao:
        reconstruir_diarios(sessao)
        sessao.commit()
    resposta = api.get("/api/estatisticas-gerais", params=parametros or _parametros())
    assert resposta.status_code == 200, resposta.text
    return resposta.json()


def _ler_csv_secao(api: TestClient, secao: str) -> list[dict[str, str]]:
    resposta = api.get(
        "/api/estatisticas-gerais/exportar",
        params=_parametros() | {"secao": secao},
    )
    assert resposta.status_code == 200, resposta.text
    conteudo = resposta.content.decode("utf-8-sig")
    return list(csv.DictReader(io.StringIO(conteudo)))


def test_periodo_semiaberto_compara_janela_anterior_e_preco_sem_duplicar_raciocinio(
    api: TestClient, projeto: dict
):
    projeto_id = projeto["id"]
    _uso(api, projeto_id, DESDE, entrada=100, saida=200, raciocinio=50,
         cache_lido=300, cache_criado=400)
    _uso(api, projeto_id, ATE - timedelta(seconds=1), entrada=200, saida=300,
         raciocinio=75, cache_lido=500, cache_criado=600)
    _uso(api, projeto_id, DESDE + timedelta(days=5), entrada=75)
    _uso(api, projeto_id, ATE, entrada=900)
    _uso(api, projeto_id, DESDE - timedelta(days=1), entrada=50)
    with Session(api.app.state.engine) as sessao:
        sessao.add(
            PrecoModelo(
                modelo="modelo-teste",
                entrada=2,
                saida=10,
                cache_lido=0.5,
                cache_criado=3,
                raciocinio_como_saida=True,
            )
        )
        sessao.commit()

    dados = _resumo(api, **_parametros())
    atual = dados["totais"]["tokens"]
    anterior = dados["totais_anterior"]["tokens"]
    assert datetime.fromisoformat(dados["periodo"]["desde"].replace("Z", "+00:00")) == DESDE
    assert datetime.fromisoformat(dados["periodo"]["ate"].replace("Z", "+00:00")) == ATE
    assert datetime.fromisoformat(
        dados["periodo_anterior"]["desde"].replace("Z", "+00:00")
    ) == DESDE - timedelta(days=14)
    assert atual["mensagens"] == 3
    assert atual["entrada"] == 375
    assert atual["saida"] == 500
    assert atual["raciocinio"] == 125
    assert "total" not in atual
    assert atual["custo"] == pytest.approx(
        (375 * 2 + 500 * 10 + 800 * 0.5 + 1000 * 3) / 1_000_000
    )
    assert anterior["entrada"] == 50
    assert dados["cobertura_anterior"]["uso_tokens"] is True
    assert dados["variacoes"]["entrada"]["percentual"] == 650
    for quantidade in (7, 14, 30):
        faixa = _resumo(api, dias=quantidade)
        assert faixa["periodo"]["dias"] == quantidade
        assert faixa["periodo_anterior"]["dias"] == quantidade


def test_projeto_so_fica_parado_apos_mais_de_trinta_dias(
    api: TestClient,
    projeto: dict,
    monkeypatch: pytest.MonkeyPatch,
):
    agora_fixo = datetime(2026, 10, 29, 12, tzinfo=UTC)
    monkeypatch.setattr("skyle.api.estatisticas_gerais.agora", lambda: agora_fixo)
    with Session(api.app.state.engine) as sessao:
        alvo = sessao.get(Projeto, projeto["id"])
        alvo.ultima_atividade_em = agora_fixo - timedelta(days=30)
        sessao.commit()

    exatos_trinta = _resumo(api, **_parametros())
    assert exatos_trinta["projetos"][0]["parado"] is False

    with Session(api.app.state.engine) as sessao:
        alvo = sessao.get(Projeto, projeto["id"])
        alvo.ultima_atividade_em = agora_fixo - timedelta(days=30, seconds=1)
        sessao.commit()

    mais_de_trinta = _resumo(api, **_parametros())
    assert mais_de_trinta["projetos"][0]["parado"] is True


def _criar_cards_concluidos(
    api: TestClient, projeto_id: int, novo_card: Callable[..., dict]
) -> None:
    for indice, segundos in enumerate((100, 200, 300, 400, 500), start=1):
        item = novo_card(f"Concluído {indice}")
        criado = ATE - timedelta(days=2, seconds=segundos)
        iniciado = ATE - timedelta(days=1, seconds=segundos)
        em_testes = ATE - timedelta(hours=1)
        concluido = ATE - timedelta(minutes=30)
        with Session(api.app.state.engine) as sessao:
            card = sessao.get(Card, item["id"])
            card.tipo = TipoCard.BUG if indice == 1 else TipoCard.FEATURE
            card.coluna = Coluna.DONE
            card.agente_atual = Ator.CLAUDE
            card.criado_em = criado
            card.iniciado_em = iniciado
            card.em_testes_em = em_testes
            card.concluido_em = concluido
            card.reaberto_vezes = 1 if indice == 1 else 0
            sessao.commit()
        _uso(
            api,
            projeto_id,
            ATE - timedelta(hours=2),
            card_id=item["id"],
            entrada=indice,
        )
        _tempo(
            api,
            projeto_id,
            item["id"],
            ATE - timedelta(minutes=10, seconds=indice * 10),
            ATE - timedelta(minutes=10),
        )


def _criar_cards_em_testes(
    api: TestClient, novo_card: Callable[..., dict]
) -> list[int]:
    aguardando = []
    for indice, segundos_espera in enumerate((10, 20, 30, 40, 50), start=1):
        item = novo_card(f"Aguardando {indice}")
        em_testes = ATE - timedelta(seconds=segundos_espera)
        with Session(api.app.state.engine) as sessao:
            card = sessao.get(Card, item["id"])
            card.coluna = Coluna.TESTING
            card.agente_atual = Ator.CLAUDE
            card.criado_em = ATE - timedelta(days=1)
            card.iniciado_em = em_testes - timedelta(minutes=indice)
            card.em_testes_em = em_testes
            sessao.commit()
        aguardando.append(item["id"])
    return aguardando


def _criar_trechos_recortados(
    api: TestClient, projeto_id: int, novo_card: Callable[..., dict]
) -> None:
    invertido = novo_card("Datas inconsistentes")
    with Session(api.app.state.engine) as sessao:
        card = sessao.get(Card, invertido["id"])
        card.coluna = Coluna.DONE
        card.agente_atual = Ator.CLAUDE
        card.criado_em = ATE - timedelta(minutes=10)
        card.iniciado_em = ATE - timedelta(minutes=10)
        card.em_testes_em = ATE - timedelta(minutes=20)
        card.concluido_em = ATE - timedelta(minutes=20)
        sessao.commit()

    crossing = novo_card("Trecho recortado")
    _tempo(
        api,
        projeto_id,
        crossing["id"],
        DESDE - timedelta(seconds=50),
        DESDE + timedelta(seconds=50),
    )
    _tempo(
        api,
        projeto_id,
        crossing["id"],
        ATE - timedelta(seconds=50),
        ATE + timedelta(seconds=50),
    )
    _tempo(
        api,
        projeto_id,
        crossing["id"],
        DESDE + timedelta(days=7, seconds=-50),
        DESDE + timedelta(days=7, seconds=50),
    )
    _tempo(
        api,
        projeto_id,
        crossing["id"],
        DESDE + timedelta(days=5, minutes=1),
        DESDE + timedelta(days=5, minutes=1, seconds=25),
    )


def test_mediana_minimo_cinco_lead_cycle_espera_e_trechos_recortados(
    api: TestClient,
    projeto: dict,
    novo_card: Callable[..., dict],
):
    projeto_id = projeto["id"]
    _criar_cards_concluidos(api, projeto_id, novo_card)
    aguardando = _criar_cards_em_testes(api, novo_card)
    _criar_trechos_recortados(api, projeto_id, novo_card)

    dados = _resumo(api, **_parametros())
    eficiencia = dados["projetos"][0]["eficiencia"]
    assert eficiencia["n_cards"] == 6
    assert eficiencia["minimo_amostra"] == 5
    assert eficiencia["n_tokens"] == 5
    assert eficiencia["aviso_amostra_tokens"] is False
    assert eficiencia["mediana_entrada"] == 3
    assert eficiencia["taxa_reabertura"] == pytest.approx(1 / 6)
    assert dados["entrega"]["lead_time"]["n"] == 5
    assert dados["entrega"]["lead_time"]["mediana_segundos"] == 171_300
    assert dados["entrega"]["cycle_time"]["n"] == 10
    assert dados["entrega"]["cycle_time"]["mediana_segundos"] == pytest.approx(41_600)
    assert dados["entrega"]["espera_em_testes"]["n"] == 10
    assert dados["entrega"]["espera_em_testes"]["mediana_segundos"] == pytest.approx(925)
    assert dados["totais"]["tempo"]["ativo"] == pytest.approx(375)
    total_semanal = sum(
        semana["tempo"]["ativo"] for semana in dados["benchmarks"]["semanal"]
    )
    assert total_semanal == pytest.approx(375)
    cards_em_testes = {
        card["id"] for card in dados["entrega"]["cycle_time"]["links"]["cards"]
    }
    assert set(aguardando).issubset(cards_em_testes)


def test_periodo_366_preserva_dados_recentes_e_trecho_que_cruza_semana(
    api: TestClient,
    projeto: dict,
    novo_card: Callable[..., dict],
):
    desde = ATE - timedelta(days=366)
    limite_semana = desde + timedelta(days=52 * 7)
    _uso(api, projeto["id"], limite_semana - timedelta(seconds=15), entrada=17)
    _uso(api, projeto["id"], limite_semana + timedelta(seconds=15), entrada=23)
    card = novo_card("Trecho entre semanas do período longo")
    _tempo(
        api,
        projeto["id"],
        card["id"],
        limite_semana - timedelta(seconds=30),
        limite_semana + timedelta(seconds=30),
    )

    dados = _resumo(api, **_parametros(desde, ATE))
    semanas = dados["benchmarks"]["semanal"]

    assert len(semanas) == 53
    assert dados["totais"]["tokens"]["entrada"] == 40
    assert sum(item["tokens"]["entrada"] for item in semanas) == 40
    assert semanas[51]["tokens"]["entrada"] == 17
    assert semanas[52]["tokens"]["entrada"] == 23
    assert dados["totais"]["tempo"]["ativo"] == pytest.approx(60, abs=0.1)
    assert semanas[51]["tempo"]["ativo"] == pytest.approx(30, abs=0.1)
    assert semanas[52]["tempo"]["ativo"] == pytest.approx(30, abs=0.1)


def test_benchmark_modelo_preserva_sessoes_com_modelo_desconhecido(
    api: TestClient, projeto: dict
):
    hash_desconhecido = "a" * 64
    hash_conhecido = "b" * 64
    instante = ATE - timedelta(hours=1)
    with Session(api.app.state.engine) as sessao:
        sessao.add_all(
            [
                UsoSessao(
                    sessao_hash=hash_desconhecido,
                    agente="claude",
                    projeto_id=projeto["id"],
                    modelo=None,
                    inicio_em=instante,
                    fim_em=instante + timedelta(minutes=1),
                    chamadas=1,
                ),
                UsoSessao(
                    sessao_hash=hash_conhecido,
                    agente="claude",
                    projeto_id=projeto["id"],
                    # A sessão pode alternar de modelo; o trecho mantém o modelo observado.
                    modelo="modelo-atual-da-sessao",
                    inicio_em=instante,
                    fim_em=instante + timedelta(minutes=1),
                    chamadas=1,
                ),
            ]
        )
        sessao.commit()

    _uso(
        api,
        projeto["id"],
        instante,
        modelo=None,
        sessao_hash=hash_desconhecido,
        entrada=11,
    )
    _uso(
        api,
        projeto["id"],
        instante,
        modelo="",
        sessao_hash=hash_desconhecido,
        entrada=17,
    )
    _uso(
        api,
        projeto["id"],
        instante,
        modelo="modelo-teste",
        sessao_hash=hash_conhecido,
        entrada=22,
    )

    benchmarks = _resumo(api, **_parametros())["benchmarks"]["por_modelo"]
    desconhecidos = [item for item in benchmarks if item["modelo"] is None]
    assert len(desconhecidos) == 1
    desconhecido = desconhecidos[0]
    assert desconhecido["tokens"]["entrada"] == 28
    assert desconhecido["sessoes"] == 1
    assert [item["hash"] for item in desconhecido["links"]["sessoes"]] == [
        hash_desconhecido
    ]


def test_benchmark_esforco_filtra_links_pela_sessao_do_esforco(
    api: TestClient, projeto: dict
):
    hashes = {"alto": "c" * 64, "baixo": "d" * 64}
    instante = ATE - timedelta(hours=1)
    with Session(api.app.state.engine) as sessao:
        sessao.add_all(
            [
                UsoSessao(
                    sessao_hash=hash_sessao,
                    agente="claude",
                    projeto_id=projeto["id"],
                    modelo="modelo-teste",
                    inicio_em=instante + timedelta(minutes=indice),
                    fim_em=instante + timedelta(minutes=indice, seconds=30),
                    chamadas=1,
                )
                for indice, hash_sessao in enumerate(hashes.values())
            ]
        )
        sessao.commit()

    for indice, (esforco, hash_sessao) in enumerate(hashes.items()):
        inicio = instante + timedelta(minutes=indice)
        gravar_uso_tempo(
            api,
            inicio,
            inicio + timedelta(seconds=30),
            agente="claude",
            projeto_id=projeto["id"],
            sessao_hash=hash_sessao,
            modelo="modelo-teste",
            esforco=esforco,
        )

    benchmarks = _resumo(api, **_parametros())["benchmarks"]["por_esforco"]
    for esforco, hash_sessao in hashes.items():
        item = next(
            linha
            for linha in benchmarks
            if linha["agente"] == "claude"
            and linha["modelo"] == "modelo-teste"
            and linha["esforco"] == esforco
        )
        assert item["sessoes"] == 1
        assert [sessao["hash"] for sessao in item["links"]["sessoes"]] == [hash_sessao]


def test_anterior_tem_comparacao_com_cards_sem_historico_de_tokens(
    api: TestClient, projeto: dict, novo_card: Callable[..., dict]
):
    card = novo_card("Concluído no período anterior")
    concluido = DESDE - timedelta(days=1)
    with Session(api.app.state.engine) as sessao:
        registro = sessao.get(Card, card["id"])
        registro.coluna = Coluna.DONE
        registro.criado_em = concluido - timedelta(hours=1)
        registro.concluido_em = concluido
        # A chamada espelha o teste do coletor, mas cobre um evento de conclusão.
        # pylint: disable=duplicate-code
        sessao.add(
            evento_teste(
                projeto["id"],
                card["id"],
                ator=Ator.CLAUDE,
                tipo="card_movido",
                texto="Card movido para Concluído",
                em=concluido,
            )
        )
        # pylint: enable=duplicate-code
        sessao.commit()

    dados = _resumo(api, **_parametros())
    assert dados["cobertura_anterior"]["cards"] is True
    assert dados["cobertura_anterior"]["uso_tokens"] is False
    assert dados["totais_anterior"]["cards_concluidos"] == 1
    assert dados["variacoes"]["cards_concluidos"]["valor_anterior"] == 1
    assert dados["variacoes"]["entrada"] is None


def test_amostras_menores_que_cinco_avisa_e_cobertura_por_fonte_independente(
    api: TestClient, novo_projeto: Callable[..., dict]
):
    projeto = novo_projeto("amostra-pequena")
    ids = []
    for indice in range(4):
        card = api.post(
            f"/api/projetos/{projeto['slug']}/cards", json={"titulo": f"Card {indice}"}
        ).json()
        ids.append(card["id"])
        with Session(api.app.state.engine) as sessao:
            registro = sessao.get(Card, card["id"])
            registro.coluna = Coluna.DONE
            registro.agente_atual = Ator.CLAUDE
            registro.criado_em = ATE - timedelta(days=1)
            registro.concluido_em = ATE - timedelta(hours=1)
            registro.em_testes_em = ATE - timedelta(minutes=30)
            sessao.commit()
        if indice < 2:
            _uso(
                api,
                projeto["id"],
                ATE - timedelta(hours=2),
                card_id=card["id"],
                entrada=indice + 1,
            )
        if indice < 3:
            _tempo(
                api,
                projeto["id"],
                card["id"],
                ATE - timedelta(minutes=10, seconds=indice + 1),
                ATE - timedelta(minutes=10),
            )

    linha = next(
        item for item in _resumo(api, **_parametros())["projetos"] if item["id"] == projeto["id"]
    )
    eficiencia = linha["eficiencia"]
    assert eficiencia["n_cards"] == 4
    assert eficiencia["n_tokens"] == 2
    assert eficiencia["aviso_amostra_tokens"] is True
    assert eficiencia["mediana_entrada"] is None
    assert eficiencia["n_tempo"] == 3
    assert eficiencia["aviso_amostra_tempo"] is True
    assert eficiencia["mediana_tempo_ativo_segundos"] is None


def test_endpoints_requerem_autenticacao(cliente: TestClient):
    assert cliente.get("/api/estatisticas-gerais").status_code == 401
    assert (
        cliente.get(
            "/api/estatisticas-gerais/exportar",
            params={"secao": "totais"},
        ).status_code
        == 401
    )


def test_isolamento_workspace_commits_deduplicados_e_versoes_observadas(
    api: TestClient,
    workspace: dict,
    novo_projeto: Callable[..., dict],
):
    projeto_local = novo_projeto("local")
    card_a = api.post(
        "/api/projetos/local/cards", json={"titulo": "Commit A"}
    ).json()
    card_b = api.post(
        "/api/projetos/local/cards", json={"titulo": "Commit B"}
    ).json()
    outro_workspace = api.post(
        "/api/workspaces", json={"nome": "Outro", "cor": "#2BB7A8"}
    ).json()
    outro_projeto = api.post(
        "/api/projetos",
        json={"workspace_id": outro_workspace["id"], "slug": "fora", "nome": "Fora"},
    ).json()
    _uso(api, projeto_local["id"], ATE - timedelta(hours=1), entrada=11)
    _uso(api, outro_projeto["id"], ATE - timedelta(hours=1), entrada=99)
    _uso(api, None, ATE - timedelta(hours=1), entrada=7)
    with Session(api.app.state.engine) as sessao:
        for card_id in (card_a["id"], card_b["id"]):
            sessao.add(
                CommitCard(
                    projeto_id=projeto_local["id"],
                    card_id=card_id,
                    componente_id=None,
                    hash="a" * 40,
                    hash_curto="a" * 8,
                    titulo="Mudança",
                    autor="teste",
                    em=ATE - timedelta(hours=1),
                )
            )
        sessao.add_all(
            [
                Evento(
                    projeto_id=projeto_local["id"],
                    card_id=None,
                    ator=Ator.CLAUDE,
                    tipo="versao_publicada",
                    texto="v1.2.3 publicada",
                    em=ATE - timedelta(hours=1),
                ),
                Evento(
                    projeto_id=projeto_local["id"],
                    card_id=None,
                    ator=Ator.CLAUDE,
                    tipo="tag_criada",
                    texto="tag v1.2.3",
                    em=ATE - timedelta(minutes=30),
                ),
            ]
        )
        sessao.commit()

    global_data = _resumo(api, **_parametros())
    local_data = _resumo(api, workspace_id=workspace["id"], **_parametros())
    assert global_data["escopo"] == "skyle"
    assert global_data["totais"]["tokens"]["entrada"] == 117
    assert global_data["saude"]["uso_fora_dos_projetos"]["entrada"] == 7
    assert local_data["escopo"] == "workspace"
    assert local_data["totais"]["tokens"]["entrada"] == 11
    assert local_data["totais"]["commits_ligados"] == 1
    assert local_data["totais"]["versoes_fechadas"] == 1


def test_export_csv_tem_colunas_numericas_seguras_e_zip_por_secao(
    api: TestClient, novo_projeto: Callable[..., dict]
):
    projeto = novo_projeto("formula", nome="=1+1")
    _uso(api, projeto["id"], ATE - timedelta(hours=1), entrada=123)
    with Session(api.app.state.engine) as sessao:
        reconstruir_diarios(sessao)
        sessao.commit()
    linhas_projetos = _ler_csv_secao(api, "projetos")
    assert len(linhas_projetos) == 1
    assert linhas_projetos[0]["tokens_entrada"] == "123"
    assert linhas_projetos[0]["nome"] == "'=1+1"
    assert "links" not in linhas_projetos[0]
    apos_csv = _resumo(api, **_parametros())
    assert linhas_projetos[0]["tokens_entrada"] == str(
        apos_csv["projetos"][0]["metricas"]["tokens"]["entrada"]
    )
    assert apos_csv["totais"]["links"]["projetos"][0]["slug"] == "formula"

    changelog = next(
        linha for linha in _ler_csv_secao(api, "saude")
        if linha["categoria"] == "changelog"
    )
    assert changelog["projeto"] == "'=1+1"
    assert "url" not in changelog

    anterior = next(
        linha for linha in _ler_csv_secao(api, "totais")
        if linha["categoria"] == "anterior"
    )
    assert anterior["desde"] == (DESDE - timedelta(days=14)).isoformat()
    assert anterior["ate"] == DESDE.isoformat()

    zip_response = api.get(
        "/api/estatisticas-gerais/exportar", params={"formato": "zip", **_parametros()}
    )
    assert zip_response.status_code == 200, zip_response.text
    with zipfile.ZipFile(io.BytesIO(zip_response.content)) as arquivo:
        assert set(arquivo.namelist()) == {
            "totais.csv",
            "projetos.csv",
            "workspaces.csv",
            "benchmarks.csv",
            "entrega.csv",
            "saude.csv",
        }
        totais = list(
            csv.DictReader(io.StringIO(arquivo.read("totais.csv").decode("utf-8-sig")))
        )
        assert "tokens_entrada" in totais[0]
        atual = next(linha for linha in totais if linha["categoria"] == "atual")
        assert atual["tokens_entrada"] == str(apos_csv["totais"]["tokens"]["entrada"])

    apos_zip = _resumo(api, **_parametros())
    assert apos_zip["totais"]["links"]["projetos"][0]["slug"] == "formula"


def test_lead_preserva_conclusao_observada_antes_de_reabertura(
    api: TestClient,
    projeto: dict,
    novo_card: Callable[..., dict],
):
    projeto_id = projeto["id"]
    concluido_em = ATE - timedelta(hours=1)
    for indice, duracao in enumerate((100, 200, 300, 400, 500), start=1):
        item = novo_card(f"Lead {indice}")
        with Session(api.app.state.engine) as sessao:
            card = sessao.get(Card, item["id"])
            card.criado_em = concluido_em - timedelta(seconds=duracao)
            if indice == 1:
                card.coluna = Coluna.TODO
                card.concluido_em = None
                card.reaberto_vezes = 1
            else:
                card.coluna = Coluna.DONE
                card.concluido_em = concluido_em
            sessao.add(
                Evento(
                    projeto_id=projeto_id,
                    card_id=card.id,
                    ator=Ator.VOCE,
                    tipo="card_movido",
                    texto=f"#{card.numero} movido para Concluído",
                    em=concluido_em,
                )
            )
            sessao.commit()

    dados = _resumo(api, **_parametros())
    lead = dados["entrega"]["lead_time"]
    assert lead["n"] == 5
    assert lead["mediana_segundos"] == 300


def test_resumo_visual_reconcilia_diario_modelos_e_oito_semanas(
    api: TestClient, projeto: dict, novo_card: Callable[..., dict]
):
    """As séries preservam somas, medianas reais e ausência de papel coletado."""
    _criar_cards_concluidos(api, projeto["id"], novo_card)
    dados = _resumo(api)
    diario = dados["visual"]["diario"]
    assert sum(d["tokens"]["entrada"] for d in diario) == dados["totais"]["tokens"]["entrada"]
    assert sum(d["cards_concluidos"] for d in diario) == 5
    assert sum(d["tempo_ativo_segundos"] for d in diario) == pytest.approx(150, abs=0.2)
    assert len(dados["visual"]["semanas"]) == 8
    modelo = dados["benchmarks"]["por_modelo"][0]
    assert modelo["medianas"]["n_cards"] == 5
    assert modelo["medianas"]["mediana_tempo_ativo_segundos"] == pytest.approx(30, abs=0.1)
    assert modelo["papel"] is None


def test_resumo_visual_recorta_trecho_entre_dias_e_exclui_outro_workspace(
    api: TestClient, projeto: dict, novo_projeto: Callable[..., dict]
):
    """Limites UTC diários e escopo também valem para as séries novas."""
    meia_noite = ATE.replace(hour=0, minute=0, second=0, microsecond=0)
    outro = api.post("/api/workspaces", json={"nome": "Outro", "cor": "#2BB7A8"}).json()
    projeto_fora = novo_projeto("fora", workspace_id=outro["id"])
    gravar_uso_tempo(api, meia_noite - timedelta(seconds=20),
                    meia_noite + timedelta(seconds=30), projeto_id=projeto["id"])
    _uso(api, projeto_fora["id"], meia_noite, entrada=999)
    dados = _resumo(api, **_parametros(meia_noite - timedelta(days=1),
                                     meia_noite + timedelta(hours=1)),
                    workspace_id=projeto["workspace_id"])
    assert [d["tempo_ativo_segundos"] for d in dados["visual"]["diario"]] == pytest.approx(
        [20, 30], abs=0.1)
    assert sum(d["tokens"]["entrada"] for d in dados["visual"]["diario"]) == 0


def test_ferramentas_recortadas_ciclo_e_csv(
    api: TestClient, projeto: dict, novo_card: Callable[..., dict]
):
    """Tempo recortado e ciclo por projeto também ficam disponíveis no CSV."""
    _criar_cards_concluidos(api, projeto["id"], novo_card)
    gravar_uso_tempo(api, DESDE - timedelta(seconds=30), DESDE + timedelta(seconds=60),
                    projeto_id=projeto["id"], parte="ferramenta", executavel="pytest")
    dados = _resumo(api)
    assert dados["visual"]["ferramentas"] == [{"nome": "pytest", "segundos": 60.0}]
    ciclo = dados["visual"]["ciclos"][0]
    assert ciclo["projeto_id"] == projeto["id"]
    assert ciclo["fila"]["n"] == 5
    assert ciclo["fila"]["mediana_segundos"] == 86400
    assert any(l["categoria"] == "ferramenta" for l in _ler_csv_secao(api, "benchmarks"))
    assert any(l["categoria"] == "ciclo_projeto" for l in _ler_csv_secao(api, "entrega"))
