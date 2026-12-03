# SPDX-License-Identifier: AGPL-3.0-or-later
"""Coleta de tokens com transcritos sintéticos (nunca copiados de arquivos reais)."""

# pylint: disable=redefined-outer-name  # padrão de fixtures do pytest

import json
import logging
import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlmodel import Session, select

from apoio_estatisticas import evento_teste
from skyle.app import criar_app
from skyle.config import Ambiente
from skyle.db import criar_engine, migrar
from skyle.models import Ator, UsoMensagem
from skyle.uso import hash_curto, ler_ai_memory, ler_claude, ler_codex

SEGREDO = "SEGREDO-NAO-PODE-SAIR"
SESSAO_CLAUDE = "11111111-2222-3333-4444-555555555555"
SESSAO_CODEX = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"
PASTA_HOST = "C:\\Projetos\\app"
AGORA = datetime.now(UTC).replace(microsecond=0)


def iso(instante: datetime) -> str:
    """Horário ISO com Z, como nos registros."""
    return instante.isoformat().replace("+00:00", "Z")


def linha_claude(id_mensagem: str, em: datetime, saida: int = 50, bloco: str = "text") -> dict:
    """Linha `assistant` com uso, no formato dos transcritos do Claude Code."""
    return {
        "type": "assistant",
        "sessionId": SESSAO_CLAUDE,
        "cwd": PASTA_HOST,
        "timestamp": iso(em),
        "uuid": "u-" + id_mensagem,
        "message": {
            "id": id_mensagem,
            "model": "claude-teste-1",
            "role": "assistant",
            "content": [{"type": bloco, "text": SEGREDO}],
            "usage": {
                "input_tokens": 10,
                "cache_creation_input_tokens": 100,
                "cache_read_input_tokens": 1000,
                "output_tokens": saida,
                "output_tokens_details": {"thinking_tokens": 7},
            },
        },
    }


def linhas_codex(em: datetime) -> list[dict]:
    """Sessão do Codex: meta, contexto do turno, conversa e três token_count (um repetido)."""

    def contagem(ordem: int, total: int, entrada: int, cache: int, saida: int) -> dict:
        return {
            "timestamp": iso(em + timedelta(seconds=ordem)),
            "ordinal": ordem,
            "type": "event_msg",
            "payload": {
                "type": "token_count",
                "info": {
                    "total_token_usage": {"total_tokens": total},
                    "last_token_usage": {
                        "input_tokens": entrada,
                        "cached_input_tokens": cache,
                        "cache_write_input_tokens": 0,
                        "output_tokens": saida,
                        "reasoning_output_tokens": 3,
                        "total_tokens": entrada + saida,
                    },
                },
            },
        }

    return [
        {
            "timestamp": iso(em),
            "ordinal": 0,
            "type": "session_meta",
            "payload": {
                "id": SESSAO_CODEX,
                "cwd": PASTA_HOST,
                "base_instructions": {"text": SEGREDO},
            },
        },
        {
            "timestamp": iso(em),
            "ordinal": 1,
            "type": "turn_context",
            "payload": {"cwd": PASTA_HOST, "model": "gpt-teste-1"},
        },
        {
            "timestamp": iso(em),
            "ordinal": 2,
            "type": "response_item",
            "payload": {"type": "function_call", "arguments": SEGREDO},
        },
        contagem(3, 300, 200, 150, 100),
        contagem(4, 300, 200, 150, 100),
        contagem(5, 700, 300, 100, 100),
    ]


def escrever_jsonl(caminho: Path, linhas: list[dict], modo: str = "w") -> None:
    """Grava as linhas como JSONL."""
    caminho.parent.mkdir(parents=True, exist_ok=True)
    with caminho.open(modo, encoding="utf-8", newline="\n") as arquivo:
        for linha in linhas:
            arquivo.write(json.dumps(linha) + "\n")


def log_ai_memory(em: datetime) -> str:
    """Duas linhas do log do ai-memory 2.6.0: o modelo e uma consolidação."""
    return (
        f"{iso(em)} INFO ai_memory_cli::commands::serve: memory_consolidate/PreCompact LLM "
        'checkpointing enabled provider="openai-teste" model="mini-teste" '
        "max_input_tokens=1000 max_output_tokens=100\n"
        f"{iso(em + timedelta(minutes=1))} INFO ai_memory_consolidate::consolidator: session "
        f"consolidated via LLM session={SESSAO_CLAUDE} page=99999999-0000-0000-0000-000000000000\n"
    )


@pytest.fixture
def fontes(tmp_path: Path) -> dict[str, Path]:
    """Pastas das três fontes com registros sintéticos."""
    pastas = {nome: tmp_path / "fontes" / nome for nome in ("claude", "codex", "ai-memory")}
    for pasta in pastas.values():
        pasta.mkdir(parents=True)
    em = AGORA - timedelta(hours=2)
    escrever_jsonl(
        pastas["claude"] / "C--Projetos-app" / f"{SESSAO_CLAUDE}.jsonl",
        [
            {"type": "user", "sessionId": SESSAO_CLAUDE, "message": {"content": SEGREDO}},
            # A mesma mensagem da API em duas linhas (dois blocos): conta uma vez.
            linha_claude("msg_1", em, saida=20, bloco="thinking"),
            linha_claude("msg_1", em, saida=50),
            linha_claude("msg_2", em + timedelta(minutes=5)),
        ],
    )
    escrever_jsonl(pastas["codex"] / "2026" / "10" / "rollout-teste.jsonl", linhas_codex(em))
    (pastas["ai-memory"] / "ai-memory.log.2026-10-13").write_text(
        log_ai_memory(em), encoding="utf-8"
    )
    return pastas


@pytest.fixture
def ambiente(tmp_path: Path, fontes: dict[str, Path]) -> Ambiente:
    """Ambiente com as três fontes ligadas e sem coleta periódica."""
    return Ambiente(
        data_dir=tmp_path / "dados",
        static_dir=tmp_path / "interface",
        intervalo_git=0,
        intervalo_uso=0,
        fonte_claude=fontes["claude"],
        fonte_codex=fontes["codex"],
        fonte_ai_memory=fontes["ai-memory"],
    )


def coletar(api: TestClient) -> None:
    """Uma rodada da coleta."""
    api.app.state.coletor_uso.coletar()


def mensagens(api: TestClient) -> list[UsoMensagem]:
    """Uso gravado, em ordem de horário."""
    with Session(api.app.state.engine) as sessao:
        return list(sessao.exec(select(UsoMensagem).order_by(UsoMensagem.em)))


def por_agente(api: TestClient) -> dict[str, dict]:
    """Totais dos últimos 7 dias por agente."""
    resposta = api.get("/api/uso/totais", params={"dias": 7})
    assert resposta.status_code == 200, resposta.text
    return {item["agente"]: item for item in resposta.json()["por_agente"]}


def test_claude_conta_cada_mensagem_uma_vez_com_o_maior_valor(api: TestClient):
    coletar(api)
    claude = [m for m in mensagens(api) if m.agente == "claude"]
    assert len(claude) == 2
    primeira = claude[0]
    assert (primeira.entrada, primeira.saida, primeira.cache_lido, primeira.cache_criado) == (
        10,
        50,
        1000,
        100,
    )
    assert primeira.raciocinio == 7
    assert primeira.modelo == "claude-teste-1"
    assert primeira.sessao_hash == hash_curto(SESSAO_CLAUDE)


def test_codex_ignora_token_count_repetido_e_separa_o_cache(api: TestClient):
    coletar(api)
    codex = [m for m in mensagens(api) if m.agente == "codex"]
    assert len(codex) == 2
    assert (codex[0].entrada, codex[0].cache_lido, codex[0].saida) == (50, 150, 100)
    assert codex[0].raciocinio == 3
    assert codex[0].modelo == "gpt-teste-1"


def test_codex_sessao_derivada_fica_com_o_proprio_id(api: TestClient, fontes: dict[str, Path]):
    """Sessão derivada: o próprio session_meta e, em seguida, o da sessão de origem.

    Os ordinais repetem os da origem; com o id da origem, as chaves se fundiam.
    """
    meta, contexto, *resto = linhas_codex(AGORA)
    derivada = json.loads(json.dumps(meta))
    filha = "ffffffff-0000-0000-0000-000000000000"
    derivada["payload"].update(id=filha, forked_from_id=SESSAO_CODEX)
    destino = fontes["codex"] / "2026" / "10" / "rollout-derivada.jsonl"
    escrever_jsonl(destino, [derivada, meta, contexto, *resto])
    coletar(api)
    codex = [m for m in mensagens(api) if m.agente == "codex"]
    assert len(codex) == 4
    sessoes = {m.sessao_hash for m in codex}
    assert sessoes == {hash_curto(SESSAO_CODEX), hash_curto(filha)}
    assert sum(m.saida for m in codex) == 4 * 100


def test_codex_ignora_contagem_so_de_contexto_apos_compactacao():
    """Depois de uma compactação, o Codex repete o acumulado com um `last_token_usage`
    que só traz `total_tokens` (o tamanho do contexto): não é consumo e não conta."""
    meta, contexto, _, primeira, _, _ = linhas_codex(AGORA)
    so_contexto = json.loads(json.dumps(primeira))
    so_contexto["ordinal"] = 9
    so_contexto["payload"]["info"]["last_token_usage"] = {"total_tokens": 14431}
    estado: dict = {}
    lidos = [
        ler_codex(json.dumps(linha).encode() + b"\n", indice, estado)
        for indice, linha in enumerate((meta, contexto, primeira, so_contexto))
    ]
    assert [r.tokens["saida"] for r in lidos if r] == [100]


def test_ai_memory_conta_a_chamada_sem_tokens(api: TestClient):
    coletar(api)
    (chamada,) = [m for m in mensagens(api) if m.agente == "ai-memory"]
    assert chamada.entrada is None and chamada.saida is None
    assert chamada.modelo == "mini-teste"
    assert por_agente(api)["ai-memory"]["tokens_disponiveis"] is False
    assert por_agente(api)["ai-memory"]["mensagens"] == 1


def test_nada_da_conversa_vai_para_o_banco(api: TestClient, ambiente: Ambiente):
    coletar(api)
    api.app.state.engine.dispose()
    conteudo = ambiente.db_path.read_bytes()
    assert SEGREDO.encode() not in conteudo
    assert SESSAO_CLAUDE.encode() not in conteudo
    assert SESSAO_CODEX.encode() not in conteudo
    assert b"msg_1" not in conteudo


def test_leitura_incremental_sem_duplicar(api: TestClient, fontes: dict[str, Path]):
    coletar(api)
    coletar(api)
    assert len(mensagens(api)) == 5

    transcrito = fontes["claude"] / "C--Projetos-app" / f"{SESSAO_CLAUDE}.jsonl"
    escrever_jsonl(transcrito, [linha_claude("msg_3", AGORA - timedelta(minutes=30))], modo="a")
    # Linha ainda sendo escrita (sem quebra): fica para a próxima leitura.
    with transcrito.open("a", encoding="utf-8") as arquivo:
        arquivo.write(json.dumps(linha_claude("msg_4", AGORA))[:40])
    coletar(api)
    assert len(mensagens(api)) == 6


def test_reimportar_rele_tudo_sem_duplicar(api: TestClient):
    coletar(api)
    antes = por_agente(api)
    assert api.post("/api/uso/fontes/claude/reimportar").status_code == 202
    coletar(api)
    assert por_agente(api) == antes
    assert len(mensagens(api)) == 5


def test_linha_ilegivel_nao_vai_para_o_log(
    api: TestClient, fontes: dict[str, Path], caplog: pytest.LogCaptureFixture
):
    transcrito = fontes["claude"] / "C--Projetos-app" / "quebrado.jsonl"
    transcrito.write_text(
        '{"type": "assistant", "usage": "' + SEGREDO + '", "message": [1, 2\n', encoding="utf-8"
    )
    with caplog.at_level(logging.DEBUG):
        coletar(api)
    assert SEGREDO not in caplog.text
    fontes_api = {f["fonte"]: f for f in api.get("/api/uso/fontes").json()["fontes"]}
    assert fontes_api["claude"]["erro"] == "1 linhas ilegíveis ignoradas"


def test_liga_projeto_pelo_cwd_e_card_pelo_skyle_start(api: TestClient, novo_projeto):
    projeto = novo_projeto("app", pasta_host="C:/Projetos/app")
    card = api.post("/api/projetos/app/cards", json={"titulo": "Exportar"}).json()
    with Session(api.app.state.engine) as sessao:
        inicio = AGORA - timedelta(hours=3)
        for tipo, em in (("skyle_start", inicio), ("skyle_done", inicio + timedelta(minutes=62))):
            sessao.add(
                evento_teste(
                    projeto["id"],
                    card["id"],
                    ator=Ator.CLAUDE,
                    tipo=tipo,
                    texto="#1",
                    em=em,
                )
            )
        sessao.commit()
    coletar(api)

    claude = [m for m in mensagens(api) if m.agente == "claude"]
    assert {m.projeto_id for m in claude} == {projeto["id"]}
    # msg_1 (2 h atrás) cai na janela; msg_2 (5 min depois) fica "sem card".
    assert [m.card_id for m in claude] == [card["id"], None]
    (chamada,) = [m for m in mensagens(api) if m.agente == "ai-memory"]
    assert chamada.projeto_id == projeto["id"]

    totais = api.get("/api/uso/totais").json()["por_projeto"]
    (do_app,) = [t for t in totais if t["slug"] == "app"]
    assert do_app["chamadas_sem_tokens"] == 1
    assert "total" not in do_app["tokens"]
    assert 0 < do_app["sem_card"]["saida"] < do_app["tokens"]["saida"]


def test_sem_projeto_fica_fora_dos_projetos(api: TestClient):
    coletar(api)
    totais = api.get("/api/uso/totais").json()["por_projeto"]
    assert [t["nome"] for t in totais] == ["fora dos projetos"]


def test_precos_comecam_vazios_e_o_custo_so_aparece_com_preco(api: TestClient):
    coletar(api)
    precos = {p["modelo"]: p for p in api.get("/api/uso/precos").json()}
    assert precos["claude-teste-1"] == {
        "modelo": "claude-teste-1",
        "entrada": None,
        "saida": None,
        "cache_lido": None,
        "cache_criado": None,
        "cache_criado_1h": None,
        "raciocinio_como_saida": True,
        "sem_preco_publico": False,
        "fonte": None,
        "consultado_em": None,
        "faixas": [],
        "em_uso": True,
    }
    assert por_agente(api)["claude"]["custo"] is None
    assert por_agente(api)["claude"]["modelos_sem_preco"] == ["claude-teste-1"]

    resposta = api.put(
        "/api/uso/precos/claude-teste-1",
        json={"entrada": 1, "saida": 10, "cache_lido": 0.5, "cache_criado": 2},
    )
    assert resposta.status_code == 200, resposta.text
    claude = por_agente(api)["claude"]
    # 2 mensagens: (10*1 + 50*10 + 1000*0.5 + 100*2) / 1e6 cada.
    assert claude["custo"] == pytest.approx(2 * 1210 / 1_000_000)
    assert claude["modelos_sem_preco"] == []
    assert api.put("/api/uso/precos/x", json={"entrada": -1}).status_code == 422
    assert api.delete("/api/uso/precos/claude-teste-1").status_code == 204
    assert por_agente(api)["claude"]["custo"] is None


def test_faixa_por_tamanho_da_entrada_e_modelo_sem_preco_publico(api: TestClient):
    coletar(api)
    # Cada mensagem do Claude tem 10 + 1000 + 100 = 1110 tokens de entrada.
    resposta = api.put(
        "/api/uso/precos/claude-teste-1",
        json={
            "entrada": 1,
            "saida": 10,
            "cache_lido": 0.5,
            "cache_criado": 2,
            "cache_criado_1h": 4,
            "fonte": "https://exemplo.test/precos",
            "consultado_em": "2026-10-13",
            "faixas": [
                {"acima_de": 1000, "entrada": 2, "saida": 20, "cache_lido": 1, "cache_criado": 4}
            ],
        },
    )
    assert resposta.status_code == 200, resposta.text
    assert resposta.json()["faixas"][0]["acima_de"] == 1000
    assert por_agente(api)["claude"]["custo"] == pytest.approx(2 * 2420 / 1_000_000)
    api.put(
        "/api/uso/precos/claude-teste-1",
        json={
            "entrada": 1,
            "saida": 10,
            "cache_lido": 0.5,
            "cache_criado": 2,
            "faixas": [
                {"acima_de": 5000, "entrada": 9, "saida": 9, "cache_lido": 9, "cache_criado": 9}
            ],
        },
    )
    assert por_agente(api)["claude"]["custo"] == pytest.approx(2 * 1210 / 1_000_000)

    resposta = api.put("/api/uso/precos/gpt-teste-1", json={"sem_preco_publico": True})
    assert resposta.status_code == 200, resposta.text
    codex = por_agente(api)["codex"]
    assert codex["custo"] is None
    assert codex["modelos_sem_preco"] == ["gpt-teste-1"]
    assert codex["tokens_sem_preco"] == codex["entrada"] + codex["saida"] + codex["cache_lido"]
    assert api.put(
        "/api/uso/precos/gpt-teste-1", json={"sem_preco_publico": True, "entrada": 1}
    ).status_code == 422
    assert api.put("/api/uso/precos/x", json={"fonte": "http://inseguro"}).status_code == 422


def test_consulta_de_precos_mostra_a_ultima_data_e_as_fontes(api: TestClient):
    assert api.get("/api/uso/precos/consulta").json() == {"consultado_em": None, "fontes": []}
    consultas = (("a", "https://b.test/p", "2026-10-01"), ("b", "https://a.test/p", "2026-10-13"))
    for modelo, fonte, data in consultas:
        corpo = {"entrada": 1, "fonte": fonte, "consultado_em": data}
        api.put(f"/api/uso/precos/{modelo}", json=corpo)
    api.put("/api/uso/precos/c", json={"sem_preco_publico": True, "fonte": "https://a.test/p"})
    assert api.get("/api/uso/precos/consulta").json() == {
        "consultado_em": "2026-10-13",
        "fontes": ["https://a.test/p", "https://b.test/p"],
    }


def test_fontes_mostram_estado_e_total_de_7_dias(api: TestClient):
    coletar(api)
    dados = api.get("/api/uso/fontes").json()
    fontes = {f["fonte"]: f for f in dados["fontes"]}
    assert fontes["claude"]["ligada"] is True
    assert fontes["claude"]["sessoes"] == 1
    assert fontes["claude"]["mensagens"] == 2
    assert fontes["claude"]["ultimo_arquivo"] == (
        f"C--Projetos-app · sessão {hash_curto(SESSAO_CLAUDE + '.jsonl')[:8]}"
    )
    assert fontes["codex"]["arquivos"] == 1
    assert {a["agente"] for a in dados["por_agente"]} == {"claude", "codex", "ai-memory"}
    claude = next(a for a in dados["por_agente"] if a["agente"] == "claude")
    assert "total" not in claude
    assert (claude["entrada"], claude["saida"], claude["cache_lido"], claude["cache_criado"]) == (
        20,
        100,
        2000,
        200,
    )
    assert claude["raciocinio"] == 14


def test_fonte_sem_variavel_fica_desligada(tmp_path: Path):
    ambiente = Ambiente(data_dir=tmp_path / "d", static_dir=tmp_path / "i", intervalo_git=0)
    with TestClient(criar_app(ambiente)) as cliente:
        cliente.headers["Authorization"] = f"Bearer {cliente.app.state.token}"
        fontes = {f["fonte"]: f for f in cliente.get("/api/uso/fontes").json()["fontes"]}
        assert fontes["codex"] == fontes["codex"] | {
            "ligada": False,
            "motivo": "defina SKYLE_FONTE_CODEX no .env",
        }
        assert cliente.post("/api/uso/fontes/codex/reimportar").status_code == 409
        assert cliente.post("/api/uso/fontes/outra/reimportar").status_code == 404


def test_uso_exige_token(cliente: TestClient):
    assert cliente.get("/api/uso/fontes").status_code == 401


def test_leitores_ignoram_o_que_nao_e_uso():
    estado: dict = {}
    assert ler_claude(b'{"type": "user", "message": {"content": "oi"}}\n', 0, estado) is None
    assert ler_codex(b'{"type": "response_item", "payload": {}}\n', 0, estado) is None
    # token_count antes do session_meta: sem sessão, não há como guardar.
    contagem = json.dumps(linhas_codex(AGORA)[3]).encode() + b"\n"
    assert ler_codex(contagem, 0, estado) is None
    assert ler_ai_memory(b"2026-10-13T00:00:00Z INFO outra coisa\n", 0, estado) is None


def test_migracao_0012_guarda_copia_e_apaga_o_uso(tmp_path: Path):
    ambiente = Ambiente(data_dir=tmp_path / "migracao-uso", static_dir=tmp_path)
    engine = criar_engine(ambiente)
    migrar(engine, "0011")
    with engine.begin() as conexao:
        conexao.execute(
            text(
                "INSERT INTO uso_mensagem (chave, fonte, agente, sessao_hash, em, entrada) "
                "VALUES ('k', 'codex', 'codex', 's', '2026-10-13 00:00:00', 10)"
            )
        )
        conexao.execute(
            text(
                "INSERT INTO uso_arquivo (fonte, caminho, tamanho, posicao, modificado, estado,"
                " lido_em) VALUES ('codex', 'c', 1, 1, 1, '{}', '2026-10-13 00:00:00')"
            )
        )
        conexao.execute(
            text("INSERT INTO uso_fonte (fonte, estado, erro) VALUES ('codex', '{\"x\": 1}', 'e')")
        )
        conexao.execute(text("INSERT INTO preco_modelo (modelo, entrada) VALUES ('m', 1.5)"))
    migrar(engine)
    with engine.connect() as conexao:
        assert conexao.execute(text("SELECT COUNT(*) FROM uso_mensagem")).scalar() == 0
        assert conexao.execute(text("SELECT COUNT(*) FROM uso_arquivo")).scalar() == 0
        assert conexao.execute(text("SELECT estado, erro FROM uso_fonte")).one() == ("{}", None)
        assert conexao.execute(text("SELECT entrada FROM preco_modelo")).scalar() == 1.5
    engine.dispose()
    (copia,) = (ambiente.data_dir / "backups").glob("antes-0011-*.sqlite")
    with sqlite3.connect(copia) as antiga:
        assert antiga.execute("PRAGMA integrity_check").fetchone() == ("ok",)
        assert antiga.execute("PRAGMA foreign_key_check").fetchall() == []
        assert antiga.execute("SELECT COUNT(*) FROM uso_mensagem").fetchone() == (1,)
        assert antiga.execute("SELECT COUNT(*) FROM uso_arquivo").fetchone() == (1,)
        assert antiga.execute("SELECT estado, erro FROM uso_fonte").fetchone() == ('{"x": 1}', "e")
        assert antiga.execute("SELECT entrada FROM preco_modelo").fetchone() == (1.5,)
