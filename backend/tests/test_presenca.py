# SPDX-License-Identifier: AGPL-3.0-or-later
"""Presença efêmera, atribuição segura a cards e intervalos sem histórico."""

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from skyle.models import Ator, Card, Coluna, Evento, IntervaloPresenca, Projeto, agora
from skyle.presenca import identidade_da_sessao


class RelogioFalso:
    """Relógio controlável para validar expiração sem esperas reais."""

    def __init__(self) -> None:
        """Começa num instante UTC fixo para os testes."""
        self.instante = datetime(2026, 10, 9, 12, tzinfo=UTC)

    def __call__(self) -> datetime:
        """Retorna o instante atual do relógio falso."""
        return self.instante

    def avancar(self, segundos: int) -> None:
        """Avança o relógio sem aguardar tempo real."""
        self.instante += timedelta(seconds=segundos)


def _card_em_andamento(
    api: TestClient, slug: str, agente: Ator, titulo: str = "Tarefa"
) -> dict:
    """Cria e atribui um card ao agente no projeto indicado."""
    resposta = api.post(f"/api/projetos/{slug}/cards", json={"titulo": titulo})
    assert resposta.status_code == 201, resposta.text
    card = resposta.json()
    with Session(api.app.state.engine) as sessao:
        registro = sessao.get(Card, card["id"])
        registro.coluna = Coluna.DOING
        registro.agente_atual = agente
        sessao.add(registro)
        sessao.commit()
    return card


def _hook(api: TestClient, agente: str, payload: dict) -> None:
    resposta = api.post(f"/api/presenca/{agente}", json=payload)
    assert resposta.status_code == 204, resposta.text


def _payload(
    sessao_id: str, cwd: str, evento: str = "PreToolUse", **campos
) -> dict:
    return {"session_id": sessao_id, "cwd": cwd, "hook_event_name": evento} | campos


def test_hook_sanitiza_payload_e_nao_cria_evento_historico(
    api: TestClient, workspace: dict, novo_projeto
) -> None:
    projeto = novo_projeto(
        "app", pasta_host=r"C:\Dev\App", pasta_container="/projetos/app"
    )
    card = _card_em_andamento(api, "app", Ator.CLAUDE)
    relogio = RelogioFalso()
    api.app.state.presencas.relogio = relogio
    with Session(api.app.state.engine) as sessao:
        eventos_antes = sessao.exec(
            select(Evento.id).where(Evento.projeto_id == projeto["id"])
        ).all()

    payload = _payload(
        "sessao-secreta-123",
        r"c:\dev\app\src",
        tool_name="Edit",
        tool_input={
            "file_path": r"C:\Dev\App\src\parser.py",
            "new_string": "PROMPT E CONTEUDO PRIVADOS",
        },
        prompt="NAO ARMAZENAR PROMPT",
    )
    _hook(api, "claude", payload)

    presencas = api.get(f"/api/workspaces/{workspace['id']}/presencas").json()
    assert presencas == [
        {
            "projeto_id": projeto["id"],
            "projeto_slug": "app",
            "agente": "claude",
            "card_id": card["id"],
            "evento": "PreToolUse",
            "ferramenta": "Edit",
            "arquivo": "parser.py",
            "em": relogio.instante.isoformat().replace("+00:00", "Z"),
            "ativa": True,
        }
    ]
    serializado = str(presencas)
    assert "PROMPT" not in serializado
    assert "CONTEUDO PRIVADOS" not in serializado
    assert "C:\\Dev\\App\\src\\parser.py" not in serializado
    assert "sessao-secreta-123" not in serializado
    hash_sessao = identidade_da_sessao(payload, Ator.CLAUDE)
    assert hash_sessao is not None and hash_sessao != "sessao-secreta-123"
    with Session(api.app.state.engine) as sessao:
        eventos_depois = sessao.exec(
            select(Evento.id).where(Evento.projeto_id == projeto["id"])
        ).all()
        intervalos = sessao.exec(
            select(IntervaloPresenca).where(IntervaloPresenca.projeto_id == projeto["id"])
        ).all()
    assert eventos_depois == eventos_antes
    assert len(intervalos) == 1
    assert intervalos[0].card_id == card["id"]
    assert intervalos[0].inicio_em == relogio.instante
    assert intervalos[0].fim_em == relogio.instante + timedelta(seconds=120)


def test_hook_do_antigravity_em_camel_case_vira_presenca_sanitizada(
    api: TestClient, workspace: dict, novo_projeto
) -> None:
    projeto = novo_projeto("app", pasta_host=r"C:\Dev\App", pasta_container="/projetos/app")
    card = _card_em_andamento(api, "app", Ator.ANTIGRAVITY)
    payload = {
        "conversationId": "conversa-secreta-1",
        "cwd": r"c:\dev\app",
        "workspacePaths": [r"c:\dev\app"],
        "transcriptPath": "/home/exemplo/.gemini/antigravity-ide/brain/x/transcript.jsonl",
        "modelName": "modelo-exemplo",
        "lastUserInput": "NAO ARMAZENAR PROMPT",
        "hookEventName": "PostToolUse",
        "toolCall": {
            "id": "1",
            "name": "write_to_file",
            "args": {"TargetFile": r"C:\Dev\App\src\tela.tsx", "CodeContent": "CONTEUDO PRIVADO"},
        },
        "stepIdx": 3,
    }
    _hook(api, "antigravity", payload)

    presencas = api.get(f"/api/workspaces/{workspace['id']}/presencas").json()
    assert [
        (p["projeto_id"], p["agente"], p["card_id"], p["evento"], p["ferramenta"], p["arquivo"])
        for p in presencas
    ] == [(projeto["id"], "antigravity", card["id"], "PostToolUse", "write_to_file", "tela.tsx")]
    serializado = str(presencas)
    for segredo in ("PROMPT", "CONTEUDO", "conversa-secreta-1", "transcript", "modelo-exemplo"):
        assert segredo not in serializado
    assert api.post("/api/presenca/gemini", json=payload).status_code == 422


def test_cwd_host_e_container_escolhem_raiz_mais_especifica_e_respeitam_segmentos(
    api: TestClient, workspace: dict, novo_projeto
) -> None:
    novo_projeto("pai", pasta_host=r"C:\Dev\Repo", pasta_container="/projetos/repo")
    novo_projeto(
        "filho",
        pasta_host=r"C:\Dev\Repo\Frontend",
        pasta_container="/projetos/repo/frontend",
    )
    tentativas = [
        ("windows-filho", r"c:\dev\repo\frontend\src", "filho"),
        ("container-filho", "/projetos/repo/frontend/src", "filho"),
        ("container-pai", "/projetos/repo/backend", "pai"),
    ]
    for sessao_id, cwd, _ in tentativas:
        _hook(api, "codex", _payload(sessao_id, cwd, tool_name="exec_command"))
    _hook(api, "codex", _payload("colisao-windows", r"C:\Dev\Repository"))
    _hook(api, "codex", _payload("colisao-posix", "/projetos/repository"))

    presencas = api.get(f"/api/workspaces/{workspace['id']}/presencas").json()

    assert [p["projeto_slug"] for p in presencas] == [alvo for _, _, alvo in tentativas]
    with Session(api.app.state.engine) as sessao:
        assert len(sessao.exec(select(Projeto)).all()) == 2
    outro = api.post("/api/workspaces", json={"nome": "Outro", "cor": "#3B78E7"}).json()
    assert api.get(f"/api/workspaces/{outro['id']}/presencas").json() == []


def test_raizes_empatadas_sao_ignoradas_para_nao_escolher_projeto_ao_acaso(
    api: TestClient, workspace: dict, novo_projeto
) -> None:
    novo_projeto("um", pasta_container="/projetos/mesma-raiz")
    novo_projeto("dois", pasta_container="/projetos/mesma-raiz")

    _hook(api, "codex", _payload("ambigua", "/projetos/mesma-raiz/src"))

    assert api.get(f"/api/workspaces/{workspace['id']}/presencas").json() == []


def test_sessoes_sem_id_nao_criam_estado_e_memoria_tem_limite(
    api: TestClient, workspace: dict, novo_projeto
) -> None:
    projeto = novo_projeto("app", pasta_container="/projetos/app")
    relogio = RelogioFalso()
    registry = api.app.state.presencas
    registry.relogio = relogio
    registry.limite = 1
    _hook(api, "codex", {"cwd": "/projetos/app", "hook_event_name": "PreToolUse"})
    _hook(api, "codex", _payload("primeira", "/projetos/app", tool_name="Bash"))
    relogio.avancar(5)
    _hook(api, "codex", _payload("segunda", "/projetos/app", tool_name="Bash"))

    presencas = api.get(f"/api/workspaces/{workspace['id']}/presencas").json()
    with Session(api.app.state.engine) as sessao:
        intervalos = sessao.exec(
            select(IntervaloPresenca)
            .where(IntervaloPresenca.projeto_id == projeto["id"])
            .order_by(IntervaloPresenca.id)
        ).all()

    assert registry.quantidade == 1
    assert len(presencas) == 1 and presencas[0]["ativa"] is True
    assert len(intervalos) == 2
    assert intervalos[0].fim_em == datetime(2026, 10, 9, 12, 0, 5, tzinfo=UTC)
    assert intervalos[1].inicio_em == datetime(2026, 10, 9, 12, 0, 5, tzinfo=UTC)


def test_apply_patch_codex_e_sessoes_concorrentes_nao_se_sobrescrevem(
    api: TestClient, workspace: dict, novo_projeto
) -> None:
    projeto = novo_projeto(
        "app", pasta_host=r"C:\Dev\App", pasta_container="/projetos/app"
    )
    _card_em_andamento(api, "app", Ator.CLAUDE)
    relogio = RelogioFalso()
    api.app.state.presencas.relogio = relogio
    _hook(
        api,
        "claude",
        _payload(
            "claude-session-private",
            r"C:\Dev\App",
            tool_name="Read",
            tool_input={"file_path": r"C:\Dev\App\README.md"},
        ),
    )
    _hook(
        api,
        "codex",
        _payload(
            "codex-session-private",
            "/projetos/app",
            tool_name="apply_patch",
            tool_input={
                "command": (
                    "*** Begin Patch\n*** Update File: src/auth.py\n"
                    "+SEGREDO DO PATCH\n*** End Patch"
                )
            },
        ),
    )

    presencas = api.get(f"/api/workspaces/{workspace['id']}/presencas").json()

    assert len(presencas) == 2
    claude = next(p for p in presencas if p["agente"] == "claude")
    codex = next(p for p in presencas if p["agente"] == "codex")
    assert claude["card_id"] is not None
    assert codex["card_id"] is None
    assert codex["arquivo"] == "auth.py"
    assert "SEGREDO" not in str(presencas)
    assert "codex-session-private" not in str(presencas)

    _hook(api, "claude", _payload("claude-session-private", "", "Stop"))
    atualizadas = api.get(f"/api/workspaces/{workspace['id']}/presencas").json()
    assert {p["agente"]: p["ativa"] for p in atualizadas} == {
        "claude": False,
        "codex": True,
    }
    with Session(api.app.state.engine) as sessao:
        intervalos = sessao.exec(
            select(IntervaloPresenca).where(IntervaloPresenca.projeto_id == projeto["id"])
        ).all()
    assert len(intervalos) == 2


def test_atribuicao_ambigua_e_transicoes_abrem_intervalos_sem_retroagir(
    api: TestClient, workspace: dict, novo_projeto
) -> None:
    projeto = novo_projeto("app", pasta_container="/projetos/app")
    primeiro = _card_em_andamento(api, "app", Ator.CODEX, "Um")
    segundo = _card_em_andamento(api, "app", Ator.CODEX, "Dois")
    relogio = RelogioFalso()
    api.app.state.presencas.relogio = relogio
    payload = _payload("sessao", "/projetos/app", tool_name="Bash")
    _hook(api, "codex", payload)

    ambigua = api.get(f"/api/workspaces/{workspace['id']}/presencas").json()[0]
    assert ambigua["card_id"] is None
    with Session(api.app.state.engine) as sessao:
        segundo_db = sessao.get(Card, segundo["id"])
        segundo_db.coluna = Coluna.TESTING
        sessao.add(segundo_db)
        sessao.commit()
    relogio.avancar(5)
    _hook(api, "codex", _payload("sessao", "/projetos/app", "PostToolUse", tool_name="Bash"))

    vinculada = api.get(f"/api/workspaces/{workspace['id']}/presencas").json()[0]
    assert vinculada["card_id"] == primeiro["id"]
    with Session(api.app.state.engine) as sessao:
        intervalos = sessao.exec(
            select(IntervaloPresenca)
            .where(IntervaloPresenca.projeto_id == projeto["id"])
            .order_by(IntervaloPresenca.id)
        ).all()
    assert len(intervalos) == 2
    assert intervalos[0].card_id is None
    assert intervalos[0].fim_em == relogio.instante
    assert intervalos[1].card_id == primeiro["id"]
    assert intervalos[1].inicio_em == relogio.instante

    with Session(api.app.state.engine) as sessao:
        primeiro_db = sessao.get(Card, primeiro["id"])
        primeiro_db.coluna = Coluna.TESTING
        sessao.add(primeiro_db)
        sessao.commit()
    relogio.avancar(5)
    _hook(api, "codex", _payload("sessao", "/projetos/app", "PostToolUse", tool_name="Bash"))
    sem_card = api.get(f"/api/workspaces/{workspace['id']}/presencas").json()[0]
    assert sem_card["card_id"] is None


@pytest.mark.parametrize("encerramento", ["Stop", "Interrupt", "SessionEnd"])
def test_encerramento_fecha_sessao_e_reinicio_nao_conta_pausa(
    api: TestClient,
    workspace: dict,
    novo_projeto,
    encerramento: str,
) -> None:
    novo_projeto("app", pasta_container="/projetos/app")
    relogio = RelogioFalso()
    api.app.state.presencas.relogio = relogio
    _hook(api, "claude", _payload("sessao-reutilizada", "/projetos/app", "SessionStart"))
    relogio.avancar(5)
    _hook(api, "claude", _payload("sessao-reutilizada", "", encerramento))
    parada = api.get(f"/api/workspaces/{workspace['id']}/presencas").json()[0]
    assert parada["ativa"] is False
    assert parada["evento"] == encerramento
    relogio.avancar(30)
    _hook(api, "claude", _payload("sessao-reutilizada", "/projetos/app", "UserPromptSubmit"))

    with Session(api.app.state.engine) as sessao:
        intervalos = sessao.exec(
            select(IntervaloPresenca).order_by(IntervaloPresenca.id)
        ).all()
    assert len(intervalos) == 2
    assert intervalos[0].fim_em == datetime(2026, 10, 9, 12, 0, 5, tzinfo=UTC)
    assert intervalos[1].inicio_em == datetime(2026, 10, 9, 12, 0, 35, tzinfo=UTC)


def test_silencio_expira_no_prazo_exato_e_remove_estado_parado(
    api: TestClient, workspace: dict, novo_projeto
) -> None:
    projeto = novo_projeto("app", pasta_container="/projetos/app")
    relogio = RelogioFalso()
    api.app.state.presencas.relogio = relogio
    _hook(api, "claude", _payload("silencio", "/projetos/app", tool_name="Read"))
    relogio.avancar(120)

    parada = api.get(f"/api/workspaces/{workspace['id']}/presencas").json()

    assert parada[0]["ativa"] is False
    with Session(api.app.state.engine) as sessao:
        intervalo = sessao.exec(
            select(IntervaloPresenca).where(IntervaloPresenca.projeto_id == projeto["id"])
        ).one()
    assert intervalo.fim_em == datetime(2026, 10, 9, 12, 2, tzinfo=UTC)
    relogio.avancar(120)
    assert api.get(f"/api/workspaces/{workspace['id']}/presencas").json() == []


def test_card_sem_hook_usa_a_ultima_chamada_mcp(api: TestClient, workspace: dict, novo_card):
    """Sem hooks configurados, o card em andamento mostra o sinal do MCP (#24)."""
    recente = novo_card("Com MCP recente")
    antigo = novo_card("Com MCP antigo")
    sem_sinal = novo_card("Sem chamada")
    with Session(api.app.state.engine) as sessao:
        for card_id, minutos in ((recente["id"], 2), (antigo["id"], 90), (sem_sinal["id"], None)):
            card = sessao.get(Card, card_id)
            card.coluna = Coluna.DOING
            card.agente_atual = Ator.CLAUDE
            sessao.add(card)
            if minutos is not None:
                sessao.add(
                    Evento(
                        projeto_id=card.projeto_id,
                        card_id=card_id,
                        ator=Ator.CLAUDE,
                        tipo="skyle_passo",
                        texto="passo",
                        em=agora() - timedelta(minutes=minutos),
                    )
                )
        sessao.commit()
    resposta = api.get(f"/api/workspaces/{workspace['id']}/presencas")
    assert resposta.status_code == 200, resposta.text
    por_card = {item["card_id"]: item for item in resposta.json()}
    assert por_card[recente["id"]]["ativa"] is True
    assert por_card[recente["id"]]["evento"] == "MCP"
    assert por_card[recente["id"]]["ferramenta"] == "skyle_passo"
    assert por_card[antigo["id"]]["ativa"] is False
    assert sem_sinal["id"] not in por_card
