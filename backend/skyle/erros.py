# SPDX-License-Identifier: AGPL-3.0-or-later
"""Erros de entrada em uma linha, em português, para a API e o MCP.

Entrada inválida, vazia, gigante, com Unicode estranho ou com tipo errado vira uma
mensagem curta (`campo: motivo`), nunca um 500 nem um traceback. Erros inesperados vão
para o log com o traceback e chegam a quem chamou só como "falha interna".
"""

from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.exception_handlers import http_exception_handler
from pydantic import ValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = logging.getLogger("skyle")

LIMITE_MENSAGEM = 300
# Maior texto aceito num campo da API (descrição de card, passos de bug...).
LIMITE_TEXTO = 20_000
# Prefixos de `loc` que só dizem de onde veio o valor.
_ORIGENS = {"body", "query", "path", "header", "cookie"}
_MOTIVOS = {
    "missing": "obrigatório",
    "int_parsing": "precisa ser um número inteiro",
    "int_type": "precisa ser um número inteiro",
    "int_from_float": "precisa ser um número inteiro",
    "float_parsing": "precisa ser um número",
    "float_type": "precisa ser um número",
    "string_type": "precisa ser texto",
    "string_unicode": "texto com caractere inválido",
    "list_type": "precisa ser uma lista",
    "dict_type": "precisa ser um objeto",
    "model_type": "precisa ser um objeto",
    "model_attributes_type": "precisa ser um objeto",
    "bool_parsing": "precisa ser verdadeiro ou falso",
    "bool_type": "precisa ser verdadeiro ou falso",
    "string_pattern_mismatch": "formato inválido",
    "extra_forbidden": "campo desconhecido",
    "json_invalid": "JSON inválido",
    "json_type": "JSON inválido",
    "datetime_parsing": "data inválida",
    "datetime_from_date_parsing": "data inválida",
    "date_parsing": "data inválida",
    "uuid_parsing": "identificador inválido",
    "url_parsing": "endereço inválido",
}


def _motivo(erro: dict) -> str:  # pylint: disable=too-many-return-statements
    tipo = erro.get("type", "")
    contexto = erro.get("ctx") or {}
    if tipo == "string_too_long":
        return f"aceita no máximo {contexto.get('max_length')} caracteres"
    if tipo == "string_too_short":
        minimo = contexto.get("min_length", 1)
        return "não pode ficar vazio" if minimo == 1 else f"precisa de {minimo} caracteres ou mais"
    if tipo == "too_long":
        return f"aceita no máximo {contexto.get('max_length')} itens"
    if tipo == "too_short":
        return f"precisa de pelo menos {contexto.get('min_length')} itens"
    if tipo in ("greater_than_equal", "greater_than", "less_than_equal", "less_than"):
        sinais = {"greater_than_equal": ("ge", "ou maior"), "greater_than": ("gt", "maior que"),
                  "less_than_equal": ("le", "ou menor"), "less_than": ("lt", "menor que")}
        chave, texto = sinais[tipo]
        valor = contexto.get(chave)
        if texto.endswith("que"):
            return f"precisa ser {texto} {valor}"
        return f"precisa ser {valor} {texto}"
    if tipo in ("literal_error", "enum"):
        return f"use um destes valores: {contexto.get('expected', '')}"
    if tipo == "value_error":
        return str(erro.get("msg", "")).removeprefix("Value error, ")
    return _MOTIVOS.get(tipo, str(erro.get("msg", "valor inválido")))


def uma_linha(texto: str) -> str:
    """Junta as linhas e corta no limite."""
    texto = " ".join(str(texto).split())
    return texto if len(texto) <= LIMITE_MENSAGEM else texto[: LIMITE_MENSAGEM - 1] + "…"


def mensagem_de_validacao(erros: list[dict]) -> str:
    """`campo: motivo; outro: motivo` (até três), numa linha só."""
    partes = []
    for erro in erros[:3]:
        local = [str(parte) for parte in erro.get("loc", ()) if str(parte) not in _ORIGENS]
        campo = ".".join(local)
        motivo = _motivo(erro)
        partes.append(f"{campo}: {motivo}" if campo else motivo)
    if len(erros) > 3:
        partes.append(f"e mais {len(erros) - 3}")
    return uma_linha("; ".join(partes) or "dados inválidos")


def mensagem_de_excecao(erro: BaseException) -> str | None:
    """Erros de entrada que só aparecem ao gravar no SQLite; None se não for um deles."""
    if isinstance(erro, OverflowError):
        return "número fora do intervalo aceito"
    if isinstance(erro, UnicodeError):
        return "texto com caractere inválido"
    if isinstance(erro, ValidationError):
        return mensagem_de_validacao(erro.errors())
    return None


def instalar(app: FastAPI) -> None:
    """Respostas de erro da API sempre em JSON, com `detail` numa linha."""

    @app.exception_handler(RequestValidationError)
    async def _validacao(_request: Request, erro: RequestValidationError) -> JSONResponse:
        return JSONResponse({"detail": mensagem_de_validacao(list(erro.errors()))}, status_code=422)

    @app.exception_handler(StarletteHTTPException)
    async def _http(request: Request, erro: StarletteHTTPException):
        # O detalhe pode repetir o que veio na requisição (um slug com quebra de linha).
        if isinstance(erro.detail, str):
            erro.detail = uma_linha(erro.detail)
        return await http_exception_handler(request, erro)

    async def _entrada(_request: Request, erro: Exception) -> JSONResponse:
        return JSONResponse({"detail": mensagem_de_excecao(erro)}, status_code=422)

    # Número grande demais para o SQLite e texto com surrogates só falham ao gravar.
    for tipo in (OverflowError, UnicodeError, ValidationError):
        app.add_exception_handler(tipo, _entrada)

    @app.exception_handler(Exception)
    async def _inesperado(request: Request, erro: Exception) -> JSONResponse:
        logger.error("Erro inesperado em %s %s", request.method, request.url.path, exc_info=erro)
        return JSONResponse(
            {"detail": "falha interna no Skyle; os detalhes ficaram no log"}, status_code=500
        )
