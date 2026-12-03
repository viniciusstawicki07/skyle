# SPDX-License-Identifier: AGPL-3.0-or-later
"""Motor de insights com dados sintéticos: cada regra dispara e também deixa de disparar."""

# pylint: disable=redefined-outer-name  # padrão de fixtures do pytest

from collections.abc import Callable
from datetime import timedelta
from itertools import count

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from skyle.insights import Achado, calcular, recalcular
from skyle.models import (
    Card,
    Coluna,
    PrecoFaixa,
    PrecoModelo,
    UsoFerramenta,
    UsoMensagem,
    agora,
)
from skyle.sessoes import agregar_sessoes
from skyle.uso import hash_curto

AGORA = agora().replace(microsecond=0)
_SEQUENCIA = count()


@pytest.fixture
def banco(api: TestClient) -> Session:
    """Sessão do banco do app de teste."""
    with Session(api.app.state.engine) as sessao:
        yield sessao


def chamada(  # pylint: disable=too-many-arguments
    sessao: Session,
    sessao_id: str,
    horas_atras: float,
    contexto: int,
    saida: int = 500,
    *,
    agente: str = "claude",
    cache: float = 0.9,
    **campos,
) -> None:
    """Uma chamada sintética: `cache` é a fração do contexto que veio do cache lido."""
    cache_lido = int(contexto * cache)
    sessao.add(
        UsoMensagem(
            chave=hash_curto(f"teste:{next(_SEQUENCIA)}"),
            fonte=agente,
            agente=agente,
            sessao_hash=hash_curto(sessao_id),
            modelo=campos.pop("modelo", "modelo-teste"),
            em=AGORA - timedelta(hours=horas_atras, minutes=1),
            entrada=contexto - cache_lido,
            cache_lido=cache_lido,
            cache_criado=0,
            saida=saida,
            raciocinio=0,
            **campos,
        )
    )


def rodar(sessao: Session, tipo: str) -> list[Achado]:
    """Agrega as sessões e roda as regras, devolvendo só os achados do tipo."""
    sessao.commit()
    agregar_sessoes(sessao, saida_baixa=30, tudo=True)
    return [achado for achado in calcular(sessao, AGORA) if achado.tipo == tipo]


@pytest.fixture
def cards_concluidos(banco: Session, projeto: dict, novo_card) -> Callable[[int], list[int]]:
    """Fábrica de cards concluídos, cada um com 1.000 tokens de uso."""

    def criar(quantos: int) -> list[int]:
        banco.commit()
        ids = [novo_card(f"Concluído {indice}")["id"] for indice in range(quantos)]
        for indice, card_id in enumerate(ids):
            registro = banco.get(Card, card_id)
            registro.coluna = Coluna.DONE
            banco.add(registro)
            chamada(
                banco, f"c{indice}", 30, 900, 100, cache=0, projeto_id=projeto["id"],
                card_id=card_id,
            )
        banco.commit()
        return ids

    return criar


# ---------- 1. Contexto alto ----------


def test_contexto_alto_dispara_acima_do_limite_com_minimo_de_chamadas(
    banco: Session, projeto: dict, novo_projeto
) -> None:
    baixo = novo_projeto("baixo")
    poucas = novo_projeto("poucas")
    muito = novo_projeto("muito")
    for indice in range(25):
        chamada(banco, "a", indice / 10, 250_000, projeto_id=projeto["id"])
        chamada(banco, "b", indice / 10, 150_000, projeto_id=baixo["id"])
        chamada(banco, "d", indice / 10, 350_000, agente="codex", projeto_id=muito["id"])
    for indice in range(10):
        chamada(banco, "c", indice / 10, 400_000, projeto_id=poucas["id"])
    # Fora da janela de 7 dias: não conta.
    for indice in range(25):
        chamada(banco, "velha", 24 * 10 + indice, 900_000, projeto_id=baixo["id"])

    achados = {a.projeto_id: a for a in rodar(banco, "contexto_alto")}

    assert set(achados) == {projeto["id"], muito["id"]}
    assert achados[projeto["id"]].severidade == "atencao"
    assert achados[projeto["id"]].valor == "250 mil por chamada"
    assert achados[muito["id"]].severidade == "alerta"
    assert achados[muito["id"]].titulo == "Contexto alto no Codex"
    assert achados[projeto["id"]].link == {
        "tipo": "estatisticas", "projeto": projeto["slug"], "dias": 7,
    }


# ---------- 2. Possível loop ----------


def test_loop_por_saida_quase_nula_seguida(banco: Session, projeto: dict) -> None:
    for indice in range(25):
        chamada(banco, "presa", 2 - indice / 100, 50_000, 10, projeto_id=projeto["id"])
    for indice in range(15):
        chamada(banco, "curta", 2 - indice / 100, 50_000, 10, projeto_id=projeto["id"])
    for indice in range(40):
        # Saída baixa intercalada com saída normal não forma sequência.
        chamada(banco, "normal", 2 - indice / 100, 50_000, 10 if indice % 2 else 800)

    achados = rodar(banco, "loop")

    assert [a.sessao_hash for a in achados] == [hash_curto("presa")]
    assert achados[0].severidade == "alerta"
    assert achados[0].link == {"tipo": "sessao", "sessao": hash_curto("presa")}
    assert "25 chamadas seguidas" in achados[0].valor


def test_loop_por_mesma_ferramenta_no_mesmo_arquivo(banco: Session) -> None:
    def passos(sessao_id: str, ferramenta: str, arquivo: str | None, minutos: float) -> None:
        for indice in range(12):
            banco.add(
                UsoFerramenta(
                    agente="codex",
                    sessao_hash=hash_curto(sessao_id),
                    em=AGORA - timedelta(hours=1) + timedelta(minutes=indice * minutos),
                    ferramenta=ferramenta,
                    arquivo=arquivo,
                )
            )

    passos("repete", "apply_patch", "app.py", 0.5)
    passos("espalhada", "apply_patch", "app.py", 10)
    passos("sem-arquivo", "shell", None, 0.1)

    achados = rodar(banco, "loop")

    assert [a.sessao_hash for a in achados] == [hash_curto("repete")]
    assert achados[0].valor == "apply_patch em app.py 12 vezes em 10 min"
    assert achados[0].agente == "codex"


# ---------- 3. Card caro ----------


def test_card_caro_contra_a_mediana_dos_concluidos(
    banco: Session, projeto: dict, novo_card, cards_concluidos
) -> None:
    cards_concluidos(5)
    caro = novo_card("Caro")
    barato = novo_card("Dentro do normal")
    antigo = novo_card("Caro, mas parado")
    chamada(banco, "x", 1, 4_900, 100, cache=0, projeto_id=projeto["id"], card_id=caro["id"])
    chamada(banco, "y", 1, 2_400, 100, cache=0, projeto_id=projeto["id"], card_id=barato["id"])
    chamada(
        banco, "z", 24 * 20, 9_900, 100, cache=0, projeto_id=projeto["id"], card_id=antigo["id"]
    )

    achados = rodar(banco, "card_caro")

    assert [a.card_id for a in achados] == [caro["id"]]
    assert achados[0].valor == "5,0× a mediana"
    assert achados[0].severidade == "atencao"
    assert achados[0].link["tipo"] == "card"


def test_card_caro_exige_minimo_de_concluidos(
    banco: Session, projeto: dict, novo_card, cards_concluidos
) -> None:
    cards_concluidos(4)
    caro = novo_card("Caro")
    chamada(banco, "x", 1, 49_900, 100, cache=0, projeto_id=projeto["id"], card_id=caro["id"])

    assert rodar(banco, "card_caro") == []


# ---------- 4. Queda de cache ----------


def _semanas(banco: Session, projeto_id: int, taxas: list[float | None], modelo_atual: str):
    for semana, taxa in enumerate(taxas):
        if taxa is None:
            continue
        for indice in range(60):
            chamada(
                banco, f"s{semana}", semana * 24 * 7 + 1 + indice / 10, 10_000, cache=taxa,
                projeto_id=projeto_id, modelo=modelo_atual if semana == 0 else "modelo-antigo",
            )


def test_queda_de_cache_contra_as_quatro_semanas_anteriores(
    banco: Session, projeto: dict, novo_projeto
) -> None:
    estavel = novo_projeto("estavel")
    sem_historico = novo_projeto("sem-historico")
    _semanas(banco, projeto["id"], [0.70, 0.90, 0.90, 0.90, 0.90], "modelo-novo")
    _semanas(banco, estavel["id"], [0.82, 0.90, 0.92, 0.90, 0.88], "modelo-antigo")
    _semanas(banco, sem_historico["id"], [0.20, 0.90, None, None, None], "modelo-antigo")

    achados = rodar(banco, "queda_cache")

    assert [a.projeto_id for a in achados] == [projeto["id"]]
    assert achados[0].valor == "−20 pontos"
    assert "Modelo novo nesta semana: modelo-novo" in achados[0].explicacao


# ---------- 5. Faixa longa da OpenAI ----------


def test_faixa_longa_do_codex_com_custo_extra(banco: Session, projeto: dict) -> None:
    banco.add(PrecoModelo(modelo="gpt-teste", entrada=2, saida=10, cache_lido=0.2, cache_criado=2))
    banco.commit()
    banco.add(
        PrecoFaixa(
            modelo="gpt-teste", acima_de=272_000, entrada=4, saida=15, cache_lido=0.4,
            cache_criado=4,
        )
    )
    for indice in range(100):
        tamanho = 300_000 if indice < 10 else 100_000
        chamada(
            banco, "codex", indice / 10, tamanho, agente="codex", modelo="gpt-teste",
            projeto_id=projeto["id"],
        )
    for indice in range(100):
        # Poucas chamadas longas noutro grupo e chamadas longas do Claude: não disparam.
        chamada(banco, "codex2", indice / 10, 300_000 if indice < 3 else 1_000, agente="codex")
        chamada(banco, "claude", indice / 10, 400_000)

    achados = rodar(banco, "faixa_longa")

    assert [a.projeto_id for a in achados] == [projeto["id"]]
    assert (achados[0].valor, achados[0].severidade) == ("10% das chamadas", "info")
    assert "US$" in achados[0].explicacao


# ---------- 6. Uso sem card ----------


def test_uso_sem_card_acima_do_limite(
    banco: Session, projeto: dict, novo_projeto, novo_card
) -> None:
    com_card = novo_projeto("com-card")
    poucas = novo_projeto("poucas-chamadas")
    card = novo_card()
    for indice in range(60):
        sem = indice < 40
        chamada(banco, "p", indice / 10, 1_000, projeto_id=projeto["id"],
                card_id=None if sem else card["id"])
        chamada(banco, "q", indice / 10, 1_000, projeto_id=com_card["id"],
                card_id=None if indice < 12 else card["id"])
    for indice in range(30):
        chamada(banco, "r", indice / 10, 1_000, projeto_id=poucas["id"])

    achados = rodar(banco, "sem_card")

    assert [a.projeto_id for a in achados] == [projeto["id"]]
    assert (achados[0].valor, achados[0].severidade) == ("67% dos tokens", "atencao")


# ---------- 7. Fora dos projetos ----------


def test_pasta_fora_dos_projetos_mostra_so_o_nome_da_ultima_pasta(
    banco: Session, projeto: dict
) -> None:
    for indice in range(150):
        chamada(banco, "fora", indice / 30, 10_000, cwd=r"C:\Users\pessoa\privado\pasta-x")
    for indice in range(50):
        chamada(banco, "pouca", indice / 30, 10_000, cwd=r"C:\Outra\pasta-y")
    for indice in range(150):
        chamada(banco, "dentro", indice / 30, 10_000, projeto_id=projeto["id"], cwd="C:/Proj")

    achados = rodar(banco, "fora_dos_projetos")

    assert len(achados) == 1
    achado = achados[0]
    assert achado.titulo == "Pasta “pasta-x” fora dos projetos"
    assert achado.link == {"tipo": "adicionar_projeto"}
    texto = f"{achado.titulo} {achado.valor} {achado.explicacao} {achado.chave}"
    assert "privado" not in texto and "pessoa" not in texto


# ---------- 8. Sessão muito longa ----------


def test_sessao_longa_por_duracao_ou_chamadas_sem_compactacao(banco: Session) -> None:
    for indice in range(61):
        # Uma chamada a cada 5 min por 5 h: 5 h de tempo ativo.
        chamada(banco, "cinco-horas", 6 - indice * 5 / 60, 10_000)
    for indice in range(10):
        # Retomada a cada 2 dias: muitos dias do início ao fim, quase nada de tempo ativo.
        chamada(banco, "retomada", 48 * indice / 10 + 1, 10_000)
    for indice in range(350):
        chamada(banco, "muitas", 2 - indice / 200, 10_000 + indice)
    for indice in range(350):
        chamada(banco, "as-duas", 30 - indice / 70, 10_000 + indice)
    for indice in range(350):
        # Compacta a cada 100 chamadas: nenhum trecho passa de 300.
        tamanho = 100_000 + (indice % 100) * 1_000
        chamada(banco, "compacta", 2 - indice / 200, tamanho if indice % 100 else 10_000)
    for indice in range(100):
        chamada(banco, "normal", 3 - indice / 40, 10_000)

    achados = {a.sessao_hash: a for a in rodar(banco, "sessao_longa")}

    assert set(achados) == {
        hash_curto("cinco-horas"), hash_curto("muitas"), hash_curto("as-duas")
    }
    assert achados[hash_curto("cinco-horas")].valor == "5,0 h"
    assert achados[hash_curto("muitas")].valor == "350 chamadas"
    assert achados[hash_curto("as-duas")].severidade == "atencao"


# ---------- Gravação, "entendi", ignorar e limiares ----------


def _contexto_alto(banco: Session, projeto_id: int, tamanho: int) -> None:
    for indice in range(25):
        chamada(banco, f"alto-{tamanho}", indice / 10, tamanho, projeto_id=projeto_id)
    banco.commit()


def tipos(api: TestClient, **filtros) -> list[str]:
    """Tipos dos insights visíveis."""
    return [i["tipo"] for i in api.get("/api/insights", params=filtros).json()]


def test_entendi_esconde_ate_piorar_e_ignorar_tipo_vale_por_projeto(
    api: TestClient, banco: Session, projeto: dict, workspace: dict
) -> None:
    # Só o contexto alto interessa aqui: o uso sem card fica fora pelo mínimo de chamadas.
    api.put("/api/insights/limiares", json={"valores": {"sem_card_min_chamadas": 1_000}})
    _contexto_alto(banco, projeto["id"], 250_000)
    recalcular(banco)
    lista = api.get("/api/insights", params={"workspace_id": workspace["id"]}).json()
    assert [i["tipo"] for i in lista] == ["contexto_alto"]
    insight = lista[0]
    assert insight["projeto_slug"] == projeto["slug"]

    assert api.post(f"/api/insights/{insight['id']}/entendi").status_code == 204
    recalcular(banco)
    assert tipos(api, projeto=projeto["slug"]) == []
    assert tipos(api, incluir_entendidos=True) == ["contexto_alto"]

    # A condição piora (média sobe bem mais de 20%): volta a aparecer.
    _contexto_alto(banco, projeto["id"], 500_000)
    recalcular(banco)
    assert tipos(api) == ["contexto_alto"]

    assert api.post(f"/api/insights/{insight['id']}/ignorar").status_code == 204
    recalcular(banco)
    assert tipos(api) == []
    ignorados = api.get("/api/insights/ignorados").json()
    assert [(i["tipo"], i["projeto_slug"]) for i in ignorados] == [
        ("contexto_alto", "catalogo-livros")
    ]

    assert api.delete(f"/api/insights/ignorados/{ignorados[0]['id']}").status_code == 204
    assert tipos(api) == ["contexto_alto"]


def test_condicao_que_some_desativa_o_insight(api: TestClient, banco: Session, projeto: dict):
    _contexto_alto(banco, projeto["id"], 250_000)
    recalcular(banco)
    assert tipos(api) == ["contexto_alto"]
    for linha in banco.exec(select(UsoMensagem)):
        banco.delete(linha)
    banco.commit()
    recalcular(banco)
    assert api.get("/api/insights").json() == []


def test_limiares_ajustaveis_recalculam_e_validam(
    api: TestClient, banco: Session, projeto: dict
) -> None:
    _contexto_alto(banco, projeto["id"], 150_000)
    recalcular(banco)
    assert tipos(api) == []

    limiares = {item["chave"]: item for item in api.get("/api/insights/limiares").json()}
    assert limiares["contexto_medio"]["padrao"] == 200_000
    resposta = api.put("/api/insights/limiares", json={"valores": {"contexto_medio": 100_000}})
    assert resposta.status_code == 200
    assert {i["chave"]: i["valor"] for i in resposta.json()}["contexto_medio"] == 100_000
    assert tipos(api) == ["contexto_alto"]

    assert api.put("/api/insights/limiares", json={"valores": {"x": 1}}).status_code == 422
    assert api.put(
        "/api/insights/limiares", json={"valores": {"contexto_medio": 0}}
    ).status_code == 422
    api.put("/api/insights/limiares", json={"valores": {"contexto_medio": 200_000}})
    assert tipos(api) == []


def test_card_com_insight_e_resumo_para_analise_so_com_numeros(
    api: TestClient, banco: Session, projeto: dict, novo_card, cards_concluidos
) -> None:
    cards_concluidos(5)
    caro = novo_card("Caro")
    chamada(
        banco, "sessao-secreta", 1, 4_900, 100, cache=0, projeto_id=projeto["id"],
        card_id=caro["id"], cwd=r"C:\Users\pessoa\privado",
    )
    banco.commit()
    recalcular(banco)

    do_card = api.get("/api/insights", params={"card_id": caro["id"]}).json()
    assert [(i["tipo"], i["card_numero"]) for i in do_card] == [("card_caro", caro["numero"])]

    texto = api.get("/api/insights/resumo", params={"projeto": projeto["slug"]}).json()["texto"]
    assert "Claude Code: 6 chamadas" in texto
    assert "[atencao] Card #" in texto
    assert "privado" not in texto
    assert hash_curto("sessao-secreta") not in texto
    assert api.get("/api/insights/resumo", params={"projeto": "nao-existe"}).status_code == 404
