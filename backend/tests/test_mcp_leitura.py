# SPDX-License-Identifier: AGPL-3.0-or-later
"""Leitura de cards pelos agentes no MCP (bug #84): skyle_start, skyle_card e skyle_anexo.

Roda nas duas eras do protocolo e com Claude Code e Codex como cliente.
"""

# pylint: disable=redefined-outer-name  # padrão de fixtures do pytest

import base64
import io
from collections.abc import Awaitable, Callable

import pytest
from fastapi.testclient import TestClient
from mcp import Client
from mcp.types import CallToolResult, Implementation
from PIL import Image
from sqlmodel import Session, func, select

from skyle.leitura_mcp import LADO_MAXIMO
from skyle.models import Anexo, Evento

Chamar = Callable[..., Awaitable[CallToolResult]]


@pytest.fixture
def anyio_backend() -> str:
    """Os testes assíncronos rodam no asyncio."""
    return "asyncio"


@pytest.fixture(params=[("legacy", "claude-code"), ("auto", "codex-mcp-client")])
def chamar(request: pytest.FixtureRequest, api: TestClient) -> Chamar:
    """Chama uma ferramenta e devolve o resultado inteiro do MCP."""
    modo, cliente = request.param

    async def chamar_ferramenta(ferramenta: str, **argumentos) -> CallToolResult:
        async with Client(
            api.app.state.servidor_mcp,
            client_info=Implementation(name=cliente, version="1.0"),
            mode=modo,
        ) as mcp:
            return await mcp.call_tool(ferramenta, argumentos)

    return chamar_ferramenta


def _texto(resultado: CallToolResult) -> str:
    return "".join(bloco.text for bloco in resultado.content)


def _png(largura: int = 4, altura: int = 3) -> bytes:
    saida = io.BytesIO()
    Image.new("RGB", (largura, altura), (43, 183, 168)).save(saida, format="PNG")
    return saida.getvalue()


def _anexar(api: TestClient, card_id: int, conteudo: bytes) -> dict:
    resposta = api.post(
        f"/api/cards/{card_id}/anexos", files={"arquivo": ("print.png", conteudo, "image/png")}
    )
    assert resposta.status_code == 201, resposta.text
    return resposta.json()


def _eventos(api: TestClient) -> int:
    with Session(api.app.state.engine) as sessao:
        return sessao.exec(select(func.count()).select_from(Evento)).one()


def _bug_completo(api: TestClient, slug: str) -> dict:
    return api.post(
        f"/api/projetos/{slug}/bugs",
        json={
            "titulo": "PDF em branco",
            "severidade": "alta",
            "descricao": "Acontece só com notas canceladas.",
            "passos": "1. Abrir nota\n2. Exportar PDF\n3. Abrir o arquivo",
            "esperado": "PDF com os itens",
            "obtido": "Página em branco",
        },
    ).json()


@pytest.mark.anyio
async def test_skyle_start_sem_descricao_responde_so_o_cabecalho(
    projeto, novo_card, chamar: Chamar
) -> None:
    novo_card("Exportar PDF")

    resultado = await chamar("skyle_start", projeto=projeto["slug"], card=1)

    assert (_texto(resultado), resultado.is_error) == ("ok #1 · tarefa · Exportar PDF", False)


@pytest.mark.anyio
async def test_skyle_start_pelo_titulo_continua_so_ok(projeto, chamar: Chamar) -> None:
    resultado = await chamar("skyle_start", projeto=projeto["slug"], titulo="Novo")

    assert _texto(resultado) == "ok #1"


@pytest.mark.anyio
async def test_skyle_start_devolve_descricao_checklist_e_anexos(
    api, projeto, novo_card, chamar: Chamar
) -> None:
    card = novo_card("Login", descricao="Validar o token.\nMostrar erro claro.")
    _anexar(api, card["id"], _png())

    resultado = await chamar(
        "skyle_start", projeto=projeto["slug"], card=1, passos=["Ler", "Corrigir"]
    )

    assert _texto(resultado) == (
        "ok #1 · tarefa · Login\n"
        "Validar o token.\nMostrar erro claro.\n"
        "checklist 0/2:\n[ ] 1. Ler\n[ ] 2. Corrigir\n"
        "anexos: 1 (skyle_anexo)"
    )


@pytest.mark.anyio
async def test_skyle_start_corta_descricao_longa(projeto, novo_card, chamar: Chamar) -> None:
    novo_card("Grande", descricao="a" * 1499 + " " + "b" * 600)

    texto = _texto(await chamar("skyle_start", projeto=projeto["slug"], card=1))

    descricao = texto.splitlines()[1]
    assert descricao == "a" * 1499 + "… (continua: skyle_card)"


@pytest.mark.anyio
async def test_skyle_start_de_bug_aponta_para_skyle_card(api, projeto, chamar: Chamar) -> None:
    _bug_completo(api, projeto["slug"])

    texto = _texto(await chamar("skyle_start", projeto=projeto["slug"], card=1))

    assert texto.splitlines() == [
        "ok #1 · bug · PDF em branco",
        "Acontece só com notas canceladas.",
        "bug alta: passos, esperado e obtido em skyle_card",
    ]


@pytest.mark.anyio
async def test_skyle_card_le_bug_completo_sem_gerar_evento(
    api, projeto, chamar: Chamar
) -> None:
    slug = projeto["slug"]
    api.post(f"/api/projetos/{slug}/marcos", json={"nome": "v1"})
    bug = _bug_completo(api, slug)
    api.patch(f"/api/bugs/{bug['card']['id']}", json={"causa": "Fonte ausente"})
    anexo = _anexar(api, bug["card"]["id"], _png())
    await chamar("skyle_start", projeto=slug, card=1, passos=["Reproduzir", "Corrigir"])
    await chamar("skyle_passo", projeto=slug, card=1, n=1)
    antes = _eventos(api)

    resultado = await chamar("skyle_card", projeto=slug, card=1)

    assert _eventos(api) == antes
    with Session(api.app.state.engine) as sessao:
        arquivo = sessao.get(Anexo, anexo["id"]).arquivo
    assert (_texto(resultado), resultado.is_error) == (
        "#1 · bug · PDF em branco\n"
        "coluna: Em andamento · marco: v1\n"
        "descrição: Acontece só com notas canceladas.\n"
        "severidade: alta\n"
        "passos:\n1. Abrir nota\n2. Exportar PDF\n3. Abrir o arquivo\n"
        "esperado: PDF com os itens\n"
        "obtido: Página em branco\n"
        "causa: Fonte ausente\n"
        "checklist 1/2:\n[x] 1. Reproduzir\n[ ] 2. Corrigir\n"
        f"anexos (skyle_anexo):\n1. {arquivo} · {len(_png())} B",
        False,
    )


@pytest.mark.anyio
async def test_skyle_card_de_tarefa_simples(projeto, novo_card, chamar: Chamar) -> None:
    novo_card("Sem nada", marco_id=None)

    resultado = await chamar("skyle_card", projeto=projeto["slug"], card=1)

    assert _texto(resultado) == "#1 · tarefa · Sem nada\ncoluna: A fazer"


@pytest.mark.anyio
@pytest.mark.parametrize("ferramenta", ["skyle_card", "skyle_start"])
async def test_card_inexistente_e_erro_em_uma_linha(
    projeto, ferramenta, chamar: Chamar
) -> None:
    resultado = await chamar(ferramenta, projeto=projeto["slug"], card=9)

    assert (_texto(resultado), resultado.is_error) == ("erro: card #9 não existe", True)


@pytest.mark.anyio
async def test_skyle_anexo_devolve_imagem_sem_gerar_evento(
    api, projeto, novo_card, chamar: Chamar
) -> None:
    card = novo_card("Com print")
    conteudo = _png()
    _anexar(api, card["id"], conteudo)
    antes = _eventos(api)

    resultado = await chamar("skyle_anexo", projeto=projeto["slug"], card=1, n=1)

    assert not resultado.is_error
    (imagem,) = resultado.content
    assert (imagem.type, imagem.mime_type) == ("image", "image/png")
    assert base64.b64decode(imagem.data) == conteudo
    assert _eventos(api) == antes


@pytest.mark.anyio
async def test_skyle_anexo_reduz_imagem_grande(api, projeto, novo_card, chamar: Chamar) -> None:
    card = novo_card("Print enorme")
    _anexar(api, card["id"], _png(3000, 1000))

    (imagem,) = (await chamar("skyle_anexo", projeto=projeto["slug"], card=1, n=1)).content

    with Image.open(io.BytesIO(base64.b64decode(imagem.data))) as reduzida:
        assert reduzida.size == (LADO_MAXIMO, 523)


@pytest.mark.anyio
async def test_skyle_anexo_recusa_o_que_nao_e_imagem(
    api, ambiente, projeto, novo_card, chamar: Chamar
) -> None:
    card = novo_card("Com PDF")
    pasta = ambiente.data_dir / "anexos"
    pasta.mkdir(parents=True, exist_ok=True)
    (pasta / "nota.pdf").write_bytes(b"%PDF-1.7")
    (pasta / "falso.png").write_bytes(b"%PDF-1.7")
    with Session(api.app.state.engine) as sessao:
        sessao.add(Anexo(card_id=card["id"], arquivo="nota.pdf", mime="application/pdf"))
        sessao.add(Anexo(card_id=card["id"], arquivo="falso.png", mime="image/png"))
        sessao.commit()
    slug = projeto["slug"]

    pdf = await chamar("skyle_anexo", projeto=slug, card=1, n=1)
    falso = await chamar("skyle_anexo", projeto=slug, card=1, n=2)
    fora = await chamar("skyle_anexo", projeto=slug, card=1, n=3)

    assert (_texto(pdf), pdf.is_error) == ("erro: anexo do tipo application/pdf não é imagem", True)
    assert _texto(falso) == "erro: arquivo do anexo não é imagem PNG, JPEG, GIF ou WebP"
    assert _texto(fora) == "erro: anexo 3 não existe no #1"


@pytest.mark.anyio
async def test_next_bug_traz_esperado_obtido_e_anexos(api, projeto, chamar: Chamar) -> None:
    bug = _bug_completo(api, projeto["slug"])
    _anexar(api, bug["card"]["id"], _png())

    texto = _texto(await chamar("next_bug", projeto=projeto["slug"]))

    assert texto.splitlines() == [
        "#1 alta · PDF em branco",
        "1. Abrir nota",
        "2. Exportar PDF",
        "esperado: PDF com os itens",
        "obtido: Página em branco",
        "anexos: 1 (skyle_anexo)",
    ]
