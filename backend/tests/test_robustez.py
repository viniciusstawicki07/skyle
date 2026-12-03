# SPDX-License-Identifier: AGPL-3.0-or-later
"""Robustez do MCP e da API com entradas geradas (Hypothesis).

Entradas inválidas, vazias, gigantes, com Unicode estranho ou com tipo errado precisam
voltar com um erro claro em uma linha: nunca um 500, um traceback ou uma exceção.
"""

# pylint: disable=redefined-outer-name  # padrão de fixtures do pytest

import json
import re
from collections.abc import Iterator
from urllib.parse import quote

import pytest
from fastapi.testclient import TestClient
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st
from mcp import Client
from mcp.types import Implementation

from skyle.app import criar_app
from skyle.config import Ambiente

AJUSTES = settings(
    max_examples=120,
    deadline=None,
    suppress_health_check=[HealthCheck.function_scoped_fixture, HealthCheck.too_slow],
)

# Texto estranho: controle, surrogates soltos, emoji, RTL, combinantes e muito longo.
TEXTO = st.one_of(
    st.text(max_size=40),
    st.text(alphabet=st.characters(min_codepoint=0, max_codepoint=0x1F), max_size=20),
    st.sampled_from(["", " ", "\x00", "\ud800", "a\udfffb", "\u202eabc", "e\u0301" * 50,
                     "\U0001F600" * 300, "../../etc/passwd", "'; DROP TABLE card; --", "%s%n{0}",
                     "x" * 100_000, "\r\n\r\n", "null", "skyle"]),
)
NUMERO = st.one_of(
    st.integers(min_value=-(2**70), max_value=2**70),
    st.sampled_from([0, -1, 1, 2**31, 2**63, -(2**63) - 1, 10**30]),
)
VALOR = st.one_of(
    st.none(), st.booleans(), NUMERO, st.floats(allow_nan=True, allow_infinity=True), TEXTO,
    st.lists(st.one_of(TEXTO, NUMERO, st.none()), max_size=30),
    st.dictionaries(st.text(max_size=5), st.one_of(TEXTO, NUMERO), max_size=3),
)

FERRAMENTAS = {
    "skyle_start": ["projeto", "card", "titulo", "agente", "passos", "componente"],
    "skyle_passo": ["projeto", "card", "n", "agente"],
    "skyle_done": ["projeto", "card", "resumo", "proximo", "changelog", "agente",
                   "componente", "testar"],
    "next_bug": ["projeto", "agente"],
    "skyle_card": ["projeto", "card", "agente"],
    "skyle_anexo": ["projeto", "card", "n", "agente"],
    "add_card": ["projeto", "titulo", "tipo", "agente"],
}


@pytest.fixture(scope="module")
def cliente_modulo(tmp_path_factory) -> Iterator[TestClient]:
    """Um Skyle só para o módulo, com um projeto e um card, para as chamadas acertarem às vezes."""
    pasta = tmp_path_factory.mktemp("robustez")
    ambiente = Ambiente(data_dir=pasta / "dados", static_dir=pasta / "interface", intervalo_git=0)
    with TestClient(criar_app(ambiente)) as cliente:
        cliente.headers["Authorization"] = f"Bearer {cliente.app.state.token}"
        espaco = cliente.post("/api/workspaces", json={"nome": "Teste", "cor": "#2BB7A8"}).json()
        cliente.post("/api/projetos", json={"workspace_id": espaco["id"], "slug": "skyle",
                                            "nome": "Skyle"})
        cliente.post("/api/projetos/skyle/cards", json={"titulo": "Card de teste"})
        yield cliente


def _argumentos(nomes: list[str]):
    """Parte dos parâmetros da ferramenta, com valores de qualquer tipo, e às vezes um a mais."""
    conhecidos = st.dictionaries(st.sampled_from(nomes), VALOR, max_size=len(nomes))
    certos = st.fixed_dictionaries({"projeto": st.just("skyle")}, optional={
        "card": st.integers(min_value=-2, max_value=3), "n": st.integers(-1, 3),
        "titulo": TEXTO, "resumo": TEXTO, "proximo": TEXTO, "passos": st.lists(TEXTO, max_size=9),
    })
    estranho = st.dictionaries(st.text(min_size=1, max_size=10), VALOR, max_size=2)
    return st.one_of(conhecidos, certos, st.builds(lambda a, b: a | b, conhecidos, estranho))


def _chamar(cliente: TestClient, ferramenta: str, argumentos: dict):
    async def chamar():
        async with Client(
            cliente.app.state.servidor_mcp,
            client_info=Implementation(name="claude-code", version="1.0"),
        ) as mcp:
            return await mcp.call_tool(ferramenta, argumentos)

    return cliente.portal.call(chamar)


def _erro_em_uma_linha(texto: str) -> None:
    assert texto.startswith("erro: "), texto[:200]
    assert "\n" not in texto
    assert len(texto) <= 400
    for proibido in ("Traceback", "pydantic", "errors.pydantic.dev", "Error executing tool"):
        assert proibido not in texto, texto[:200]


@pytest.mark.parametrize("ferramenta", sorted(FERRAMENTAS))
def test_ferramentas_do_mcp_nunca_quebram(cliente_modulo: TestClient, ferramenta: str):
    @AJUSTES
    @given(argumentos=_argumentos(FERRAMENTAS[ferramenta]))
    def caso(argumentos):
        resultado = _chamar(cliente_modulo, ferramenta, argumentos)
        texto = "".join(getattr(bloco, "text", "") for bloco in resultado.content)
        if resultado.is_error:
            _erro_em_uma_linha(texto)

    caso()  # pylint: disable=no-value-for-parameter


@AJUSTES
@given(nome=TEXTO)
def test_ferramenta_desconhecida_explica_em_uma_linha(cliente_modulo: TestClient, nome: str):
    # O cliente do MCP não consegue nem mandar um nome com surrogate solto (vai num cabeçalho).
    if nome in FERRAMENTAS or any(0xD800 <= ord(letra) <= 0xDFFF for letra in nome):
        return
    resultado = _chamar(cliente_modulo, nome, {})
    assert resultado.is_error
    _erro_em_uma_linha("".join(getattr(bloco, "text", "") for bloco in resultado.content))


# ---------- API ----------

# Rotas que falam com a rede, trocam o token, reiniciam ou fazem backup de verdade.
FORA = re.compile(
    r"^/api/(token|integracoes|atualizacao|desktop|backup|avisos/teste|uso/fontes)"
)
JSON = st.recursive(
    st.one_of(st.none(), st.booleans(), NUMERO, st.floats(allow_nan=False), TEXTO),
    lambda filhos: st.one_of(
        st.lists(filhos, max_size=5), st.dictionaries(st.text(max_size=12), filhos, max_size=6)
    ),
    max_leaves=12,
)


def _rotas_com_corpo(app) -> list[tuple[str, str]]:
    rotas = []
    for caminho, operacoes in app.openapi()["paths"].items():
        if not caminho.startswith("/api") or FORA.match(caminho):
            continue
        rotas += [(metodo, caminho) for metodo in operacoes if metodo in ("post", "patch", "put")]
    return sorted(rotas)


ROTAS_COM_CORPO = None


def test_ha_rotas_para_testar(cliente_modulo: TestClient):
    assert len(_rotas_com_corpo(cliente_modulo.app)) > 25


@pytest.mark.parametrize("indice", range(40))
def test_api_nunca_responde_500(cliente_modulo: TestClient, indice: int):
    rotas = _rotas_com_corpo(cliente_modulo.app)
    if indice >= len(rotas):
        pytest.skip("menos rotas que índices")
    metodo, modelo = rotas[indice]

    @settings(max_examples=40, deadline=None,
              suppress_health_check=[HealthCheck.function_scoped_fixture, HealthCheck.too_slow])
    @given(corpo=JSON, parametro=st.one_of(st.integers(-5, 5), st.just("skyle"), TEXTO))
    def caso(corpo, parametro):
        # URL com mais de 64 KB o próprio cliente HTTP recusa: corta o parâmetro.
        valor = quote(str(parametro)[:2000].encode("utf-8", "surrogatepass"), safe="") or "x"
        rota = re.sub(r"\{[^}]+\}", valor, modelo)
        if metodo == "post" and rota.endswith("/anexos"):
            resposta = cliente_modulo.post(rota, files={"arquivo": ("x", str(corpo).encode())})
        else:
            # ensure_ascii: surrogates soltos vão escapados (\ud800), como JSON válido.
            resposta = cliente_modulo.request(
                metodo, rota, content=json.dumps(corpo, ensure_ascii=True),
                headers={"Content-Type": "application/json"},
            )
        assert resposta.status_code != 500, (metodo, rota, resposta.text[:300])
        if resposta.status_code >= 400:
            detalhe = resposta.json().get("detail")
            assert isinstance(detalhe, str) and "\n" not in detalhe, (rota, detalhe)

    caso()  # pylint: disable=no-value-for-parameter
