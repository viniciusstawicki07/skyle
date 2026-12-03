# SPDX-License-Identifier: AGPL-3.0-or-later
"""Tempo das tarefas (fase 15) com transcritos sintéticos (nunca copiados de arquivos reais)."""

# pylint: disable=redefined-outer-name  # padrão de fixtures do pytest

import json
import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from skyle.app import criar_app
from skyle.config import Ambiente
from skyle.db import criar_engine, migrar
from skyle.models import Card, UsoSessao, UsoTempo
from skyle.tempo import Partes, executavel, partes_por, tempo_claude, tempo_codex
from skyle.uso import hash_curto, ler_codex

SEGREDO = "SEGREDO-NAO-PODE-SAIR"
SESSAO = "11111111-2222-3333-4444-555555555555"
PASTA = "C:\\Projetos\\app"
RESP = "response_item"
REGRA = "rule"
INICIO = datetime(2026, 10, 1, 12, 0, tzinfo=UTC)


def iso(instante: datetime) -> str:
    """Horário ISO com Z, como nos registros."""
    return instante.isoformat().replace("+00:00", "Z")


def em(segundos: float) -> datetime:
    """Instante a `segundos` do início do teste."""
    return INICIO + timedelta(seconds=segundos)


def pedido(segundos: float, texto: str = SEGREDO) -> dict:
    """Pedido seu, linha `user` com texto."""
    return {
        "type": "user", "sessionId": SESSAO, "cwd": PASTA, "timestamp": iso(em(segundos)),
        "message": {"role": "user", "content": texto},
    }


def resposta(segundos: float, blocos: list[dict], fim: str = "tool_use") -> dict:
    """Linha `assistant` com os blocos dados."""
    return {
        "type": "assistant", "sessionId": SESSAO, "cwd": PASTA, "timestamp": iso(em(segundos)),
        "effort": "high",
        "message": {
            "id": f"msg-{segundos}", "model": "claude-teste-1", "role": "assistant",
            "content": blocos, "stop_reason": fim,
        },
    }


def chamada(id_: str, nome: str, comando: str | None = None) -> dict:
    """Bloco `tool_use`."""
    entrada = {"command": comando} if comando else {"file_path": SEGREDO}
    return {"type": "tool_use", "id": id_, "name": nome, "input": entrada}


def resultado(segundos: float, id_: str, decisao: dict | None = None) -> dict:
    """Linha `user` com o resultado da ferramenta e a decisão de permissão."""
    linha = {
        "type": "user", "sessionId": SESSAO, "cwd": PASTA, "timestamp": iso(em(segundos)),
        "message": {
            "role": "user",
            "content": [{"type": "tool_result", "tool_use_id": id_, "content": SEGREDO}],
        },
    }
    if decisao:
        linha["permissionDecision"] = decisao
    return linha


def trechos_de(linhas: list[dict], leitor=tempo_claude, estado: dict | None = None) -> list:
    """Passa as linhas pelo leitor, como a coleta faz."""
    estado = {} if estado is None else estado
    saida = []
    for numero, linha in enumerate(linhas):
        bruta = (json.dumps(linha) + "\n").encode()
        if leitor is tempo_codex:
            ler_codex(bruta, numero, estado)
        saida.extend(leitor(bruta, numero, estado))
    return saida


def somas(trechos: list) -> dict:
    """Segundos por (parte, motivo)."""
    resultado_ = {}
    for trecho in trechos:
        chave = (trecho.parte, trecho.motivo)
        resultado_[chave] = resultado_.get(chave, 0) + trecho.segundos
    return resultado_


def sessao_claude() -> list[dict]:
    """Pedido, modelo 10 s, Bash 30 s, modelo 5 s, pergunta 60 s, fim de turno, resposta 120 s."""
    return [
        pedido(0),
        resposta(4, [{"type": "thinking", "thinking": SEGREDO}]),
        resposta(10, [chamada("t1", "Bash", f"cd x && pytest -q {SEGREDO}")]),
        resultado(40, "t1", {"decision": "accept", "source": "config", "reasonType": "classifier"}),
        resposta(45, [chamada("t2", "AskUserQuestion")]),
        resultado(105, "t2"),
        resposta(110, [{"type": "text", "text": SEGREDO}], fim="end_turn"),
        pedido(230),
        resposta(232, [{"type": "text", "text": SEGREDO}], fim="end_turn"),
    ]


def test_claude_divide_o_tempo_em_quatro_partes():
    trechos = trechos_de(sessao_claude())
    assert somas(trechos) == {
        ("modelo", None): 10 + 5 + 5 + 2,
        ("ferramenta", None): 30,
        ("usuario", "pergunta"): 60,
        ("usuario", "resposta"): 120,
    }
    bash = next(t for t in trechos if t.parte == "ferramenta")
    assert (bash.ferramenta, bash.executavel) == ("Bash", "pytest")
    assert {(t.modelo, t.esforco) for t in trechos} == {("claude-teste-1", "high")}
    assert all(t.sessao_hash == hash_curto(SESSAO) for t in trechos)


def test_claude_aprovacao_sua_conta_como_espera_e_a_automatica_como_ferramenta():
    linhas = [
        pedido(0),
        resposta(2, [chamada("a", "Edit")]),
        resultado(32, "a", {"decision": "accept", "source": "user", "reasonType": "user_prompt"}),
        resposta(34, [chamada("b", "Edit")]),
        resultado(35, "b", {"decision": "accept", "source": "user_temporary", "reasonType": REGRA}),
    ]
    assert somas(trechos_de(linhas)) == {
        ("modelo", None): 4,
        ("usuario", "aprovacao"): 30,
        ("ferramenta", None): 1,
    }


def test_intervalo_acima_de_30_min_vira_pausa_e_subagente_nao_soma():
    linhas = sessao_claude()[:7] + [
        {**pedido(500), "isSidechain": True},
        pedido(110 + 45 * 60),
        resposta(110 + 45 * 60 + 3, [{"type": "text", "text": SEGREDO}], fim="end_turn"),
    ]
    resultado_ = somas(trechos_de(linhas))
    assert resultado_[("pausa", None)] == 45 * 60
    assert ("usuario", "resposta") not in resultado_


def test_ferramentas_em_paralelo_cada_trecho_fica_com_a_que_terminou():
    linhas = [
        pedido(0),
        resposta(1, [chamada("r", "Read"), chamada("b", "Bash", "npm run build")]),
        resultado(2, "r"),
        resultado(20, "b"),
    ]
    trechos = [t for t in trechos_de(linhas) if t.parte == "ferramenta"]
    assert [(t.ferramenta, t.segundos) for t in trechos] == [("Read", 1), ("Bash", 18)]
    assert trechos[1].executavel == "npm"


def test_nada_da_conversa_entra_nos_trechos():
    for trecho in trechos_de(sessao_claude()):
        assert SEGREDO not in json.dumps(trecho.linha("claude"), default=str)


@pytest.mark.parametrize(
    ("comando", "esperado"),
    [
        ("cd x && pytest -q", "pytest"),
        ('& "C:/Program Files/nodejs/npm.cmd" run build', "npm"),
        ("$saida = 1; docker compose up -d", "docker"),
        ("python -m pytest tests", "pytest"),
        ("npx vitest run", "vitest"),
        ("FOO=1 npm test", "npm"),
        ("for f in a b; do pytest $f; done", "pytest"),
        (["pwsh.exe", "-Command", "Get-Content x | Select -First 3"], "get-content"),
        ('"C:/x/.venv/Scripts/python.exe" -m pylint skyle', "pylint"),
        ("timeout 300 python -m pylint skyle", "pylint"),
        ("cd pasta", None),
        ("$x = 2", None),
        (None, None),
    ],
)
def test_executavel_so_o_nome_sem_argumentos(comando, esperado):
    assert executavel(comando) == esperado


def linhas_codex() -> list[dict]:
    """Sessão do Codex: turno com comando de 20 s, MCP de 2 s, pergunta de 50 s e fim."""
    def ms(segundos: float) -> int:
        return int(em(segundos).timestamp() * 1000)

    def evento(segundos: float, carga: dict, tipo: str = "event_msg") -> dict:
        return {"timestamp": iso(em(segundos)), "type": tipo, "payload": carga}

    def item(inicio: float, fim: float, conteudo: dict) -> dict:
        return evento(fim, {
            "type": "item_completed", "started_at_ms": ms(inicio), "completed_at_ms": ms(fim),
            "item": conteudo,
        })

    return [
        evento(0, {"id": "sessao-codex", "cwd": PASTA}, "session_meta"),
        evento(0, {"model": "gpt-teste", "effort": "xhigh", "cwd": PASTA}, "turn_context"),
        evento(0, {"type": "task_started"}),
        item(5, 25, {"type": "CommandExecution", "command": ["pwsh", "-c", f"pytest {SEGREDO}"]}),
        item(26, 28, {"type": "McpToolCall", "server": "skyle", "tool": "skyle_done"}),
        evento(30, {"type": "function_call", "name": "request_user_input", "call_id": "q1"}, RESP),
        evento(80, {"type": "function_call_output", "call_id": "q1", "output": SEGREDO}, RESP),
        evento(90, {"type": "task_complete"}),
        evento(150, {"type": "task_started"}),
        evento(151, {"type": "task_complete"}),
    ]


def test_codex_usa_inicio_e_fim_dos_itens():
    trechos = trechos_de(linhas_codex(), tempo_codex)
    assert somas(trechos) == {
        ("modelo", None): 5 + 1 + 2 + 10 + 1,
        ("ferramenta", None): 20 + 2,
        ("usuario", "pergunta"): 50,
        ("usuario", "resposta"): 60,
    }
    nomes = [(t.ferramenta, t.executavel) for t in trechos if t.parte == "ferramenta"]
    assert nomes == [("shell", "pytest"), ("mcp__skyle__skyle_done", None)]
    assert {(t.modelo, t.esforco) for t in trechos} == {("gpt-teste", "xhigh")}


def test_codex_sessao_derivada_ignora_o_historico_copiado():
    linhas = linhas_codex()
    copiado = {"timestamp": iso(em(-600)), "type": "event_msg", "payload": {"type": "task_started"}}
    linhas.insert(1, copiado)
    linhas.insert(2, {**copiado, "payload": {"type": "task_complete"}, "timestamp": iso(em(-500))})
    assert somas(trechos_de(linhas, tempo_codex)) == somas(trechos_de(linhas_codex(), tempo_codex))


def test_codex_subagente_nao_soma_tempo():
    linhas = linhas_codex()
    linhas[0] = {**linhas[0], "payload": {"id": "sub", "cwd": PASTA, "source": {"subagent": "x"}}}
    assert not trechos_de(linhas, tempo_codex)


def test_partes_ativo_e_juntar():
    partes = Partes()
    partes.somar("modelo", None, 10)
    partes.somar("usuario", "aprovacao", 5)
    partes.somar("pausa", None, 3600)
    outra = Partes(ferramenta=7)
    partes.juntar(outra)
    assert (partes.ativo, partes.aprovacao, partes.pausa) == (22, 5, 3600)


# ---------- Coleta ----------


@pytest.fixture
def fontes(tmp_path: Path) -> dict[str, Path]:
    """Pastas de fontes com uma sessão de cada agente."""
    pastas = {nome: tmp_path / nome for nome in ("claude", "codex")}
    for pasta in pastas.values():
        pasta.mkdir()
    escrever(pastas["claude"] / "C--Projetos-app" / f"{SESSAO}.jsonl", sessao_claude())
    escrever(pastas["codex"] / "2026" / "10" / "01" / "rollout.jsonl", linhas_codex())
    return pastas


def escrever(caminho: Path, linhas: list[dict]) -> None:
    """JSONL de teste."""
    caminho.parent.mkdir(parents=True, exist_ok=True)
    caminho.write_text("".join(json.dumps(linha) + "\n" for linha in linhas), encoding="utf-8")


@pytest.fixture
def ambiente(tmp_path: Path, fontes: dict[str, Path]) -> Ambiente:
    """Ambiente com as fontes montadas e o coletor só manual."""
    return Ambiente(
        data_dir=tmp_path / "dados", static_dir=tmp_path / "interface", intervalo_git=0,
        intervalo_uso=0, fonte_claude=fontes["claude"], fonte_codex=fontes["codex"],
    )


def coletar(api: TestClient) -> None:
    """Uma rodada do coletor."""
    api.app.state.coletor_uso.coletar()


def test_coleta_grava_trechos_sem_duplicar_e_liga_ao_projeto(api: TestClient, novo_projeto):
    novo_projeto("app", modo="pasta", pasta_host=PASTA)
    coletar(api)
    coletar(api)
    api.app.state.coletor_uso.reimportar("claude")
    coletar(api)
    with Session(api.app.state.engine) as sessao:
        linhas = sessao.exec(select(UsoTempo)).all()
        esperado = len(trechos_de(sessao_claude())) + len(trechos_de(linhas_codex(), tempo_codex))
        assert len(linhas) == esperado
        assert {linha.projeto_id for linha in linhas} != {None}
        por_agente = partes_por(sessao, [], [UsoTempo.agente])
    assert por_agente[("claude",)].ferramenta == 30
    assert por_agente[("codex",)].pergunta == 50


def test_migracao_0016_guarda_copia_e_rele_o_historico(tmp_path: Path):
    ambiente = Ambiente(data_dir=tmp_path / "dados", static_dir=tmp_path / "interface")
    engine = criar_engine(ambiente)
    migrar(engine, "0015")
    with engine.begin() as conexao:
        conexao.exec_driver_sql(
            "INSERT INTO uso_arquivo"
            " (fonte, caminho, tamanho, posicao, modificado, estado, lido_em)"
            " VALUES ('claude', 'x', 10, 10, 1, '{}', '2026-10-01'),"
            " ('ai-memory', 'y', 10, 10, 1, '{}', '2026-10-01')"
        )
    migrar(engine)
    engine.dispose()
    copias = list((tmp_path / "dados" / "backups").glob("antes-0015-*.sqlite"))
    assert copias
    banco = sqlite3.connect(tmp_path / "dados" / "skyle.db")
    try:
        fontes_ = [linha[0] for linha in banco.execute("SELECT fonte FROM uso_arquivo")]
        assert fontes_ == ["ai-memory"]
        assert banco.execute("SELECT count(*) FROM uso_tempo").fetchone() == (0,)
    finally:
        banco.close()


def test_api_do_app_sobe_com_a_tabela_nova(tmp_path: Path):
    ambiente = Ambiente(data_dir=tmp_path / "d", static_dir=tmp_path / "i", intervalo_git=0)
    with TestClient(criar_app(ambiente)) as cliente:
        assert cliente.get("/health").status_code == 200


# ---------- API ----------


def _trecho(card_id, projeto_id, inicio, segundos, parte, **campos) -> UsoTempo:
    return UsoTempo(
        chave=hash_curto(f"{card_id}:{inicio.isoformat()}:{parte}"),
        fonte="claude",
        agente=campos.pop("agente", "claude"),
        sessao_hash=campos.pop("sessao_hash", hash_curto("s1")),
        inicio_em=inicio,
        fim_em=inicio + timedelta(seconds=segundos),
        segundos=segundos,
        parte=parte,
        projeto_id=projeto_id,
        card_id=card_id,
        **campos,
    )


def test_api_mostra_o_tempo_do_card_das_estatisticas_e_da_sessao(api: TestClient, novo_projeto):
    projeto = novo_projeto("app")
    card = api.post("/api/projetos/app/cards", json={"titulo": "Com tempo"}).json()
    agora_ = datetime.now(UTC).replace(microsecond=0)
    inicio = agora_ - timedelta(hours=3)
    with Session(api.app.state.engine) as sessao:
        registro = sessao.get(Card, card["id"])
        registro.iniciado_em, registro.em_testes_em = inicio, agora_ - timedelta(hours=1)
        registro.agente_atual = "claude"
        sessao.add(registro)
        trechos = [
            _trecho(card["id"], projeto["id"], inicio, 600, "modelo", modelo="m1", esforco="high"),
            _trecho(card["id"], projeto["id"], inicio + timedelta(minutes=10), 300, "ferramenta",
                    ferramenta="Bash", executavel="pytest", modelo="m1", esforco="high"),
            _trecho(card["id"], projeto["id"], inicio + timedelta(minutes=15), 120, "usuario",
                    motivo="aprovacao", modelo="m1", esforco="high"),
            _trecho(card["id"], projeto["id"], inicio + timedelta(minutes=17), 3600, "pausa"),
        ]
        sessao.add_all(trechos)
        sessao.add(UsoSessao(
            sessao_hash=hash_curto("s1"), agente="claude", inicio_em=inicio, fim_em=agora_,
        ))
        sessao.commit()
    tempo = api.get(f"/api/cards/{card['id']}/uso").json()["tempo"]
    assert tempo["relogio"] == 7200
    assert (tempo["partes"]["ativo"], tempo["partes"]["pausa"]) == (1020, 3600)
    assert tempo["partes"]["aprovacao"] == 120
    assert tempo["ferramentas"] == [
        {"ferramenta": "Bash", "executavel": "pytest", "segundos": 300, "vezes": 1}
    ]
    estatisticas = api.get("/api/projetos/app/estatisticas?dias=7").json()
    assert estatisticas["tempo"]["mediana_ativo_card"] == 1020
    assert estatisticas["tempo"]["modelos"][0]["esforco"] == "high"
    claude = next(x for x in estatisticas["benchmark"]["lados"] if x["agente"] == "claude")
    assert claude["mediana_minutos_ativos"] is None  # o card ainda não foi concluído
    sessao_ = api.get(f"/api/sessoes/{hash_curto('s1')}").json()
    assert sessao_["tempo"]["ferramenta"] == 300
    assert [t["parte"] for t in sessao_["trechos"]] == ["modelo", "ferramenta", "usuario", "pausa"]
