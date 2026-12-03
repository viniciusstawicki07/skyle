# SPDX-License-Identifier: AGPL-3.0-or-later
"""Busca global por projetos, cards e bugs usando os índices FTS5."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Mapping, Sequence
from urllib.parse import quote

from sqlalchemy import bindparam, text
from sqlmodel import Session

_TOKEN_RE = re.compile(r"[^\W_]+", re.UNICODE)
_NUMERO_RE = re.compile(r"#?(\d+)")
_ALFABETO_VARIANTE = "abcdefghijklmnopqrstuvwxyz0123456789"
_MAXIMO_NUMERO_SQLITE = 2**63 - 1
_LIMITE_CANDIDATOS = 200
_LIMITE_VARIANTES = 64
_LIMITE_VARIANTES_SUBSTITUICAO = 512
_LIMITE_TRIGRAMAS = 64
_LIMITE_CACHE_FUZZY = 4096

def _normalizar(valor: str) -> str:
    decomposicao = unicodedata.normalize("NFKD", valor.casefold())
    return "".join(
        caractere
        for caractere in decomposicao
        if not unicodedata.combining(caractere)
    )


def _tokens(valor: str) -> list[str]:
    return _TOKEN_RE.findall(_normalizar(valor))


def _aspas_fts(token: str, prefixo: bool = False) -> str:
    literal = '"' + token.replace('"', '""') + '"'
    return literal + ("*" if prefixo else "")


def _expressao_exata(tokens: Sequence[str]) -> str:
    return " AND ".join(_aspas_fts(token, prefixo=True) for token in tokens)


def _variantes_transpostas(tokens: Sequence[str]) -> list[str]:
    variantes: list[str] = []
    vistas: set[str] = set()
    for token in tokens:
        if len(token) < 4 or len(token) > 32:
            continue
        for indice in range(len(token) - 1):
            if token[indice] == token[indice + 1]:
                continue
            variante = (
                token[:indice]
                + token[indice + 1]
                + token[indice]
                + token[indice + 2 :]
            )
            if variante not in vistas:
                vistas.add(variante)
                variantes.append(variante)
                if len(variantes) >= _LIMITE_VARIANTES:
                    return variantes
    return variantes


def _variantes_substituidas(tokens: Sequence[str]) -> list[str]:
    variantes: list[str] = []
    vistas: set[str] = set()
    for token in tokens:
        if len(token) < 3 or len(token) > 8:
            continue
        for indice, original in enumerate(token):
            for caractere in _ALFABETO_VARIANTE:
                if caractere == original:
                    continue
                variante = token[:indice] + caractere + token[indice + 1 :]
                if variante not in vistas:
                    vistas.add(variante)
                    variantes.append(variante)
                    if len(variantes) >= _LIMITE_VARIANTES_SUBSTITUICAO:
                        return variantes
    return variantes


def _trigramas(tokens: Sequence[str]) -> list[str]:
    trigramas: list[str] = []
    vistos: set[str] = set()
    for token in tokens:
        if len(token) < 3 or len(token) > 64:
            continue
        for inicio in range(len(token) - 2):
            trigrama = token[inicio : inicio + 3]
            if trigrama not in vistos:
                vistos.add(trigrama)
                trigramas.append(trigrama)
                if len(trigramas) >= _LIMITE_TRIGRAMAS:
                    return trigramas
    return trigramas


def _buscar_match(
    sessao: Session, expressao: str, limite: int
) -> list[Mapping[str, object]]:
    consulta = text(
        """SELECT d.tipo, d.registro_id, d.projeto_slug, d.projeto_nome, d.numero,
                   d.titulo, d.descricao, d.contexto
            FROM busca_fts
            JOIN busca_documentos AS d ON d.id = busca_fts.rowid
            WHERE busca_fts MATCH :expressao
            ORDER BY bm25(busca_fts, 8.0, 3.0, 1.0), d.titulo COLLATE NOCASE
            LIMIT :limite"""
    )
    return list(
        sessao.execute(consulta, {"expressao": expressao, "limite": limite}).mappings()
    )


def _buscar_numero(sessao: Session, numero: int, limite: int) -> list[Mapping[str, object]]:
    consulta = text(
        """SELECT d.tipo, d.registro_id, d.projeto_slug, d.projeto_nome, d.numero,
                   d.titulo, d.descricao, d.contexto
            FROM busca_fts
            JOIN busca_documentos AS d ON d.id = busca_fts.rowid
            WHERE busca_fts MATCH :expressao
              AND d.tipo IN ('card', 'bug')
              AND d.numero = :numero
            ORDER BY d.projeto_nome COLLATE NOCASE, d.titulo COLLATE NOCASE, d.id
            LIMIT :limite"""
    )
    return list(
        sessao.execute(
            consulta,
            {"expressao": _aspas_fts(str(numero)), "numero": numero, "limite": limite},
        ).mappings()
    )


def _candidatos_trigrama(sessao: Session, tokens: Sequence[str]) -> list[int]:
    trigramas = _trigramas(tokens)
    if not trigramas:
        return []
    expressao = " OR ".join(_aspas_fts(trigrama) for trigrama in trigramas)
    linhas = sessao.execute(
        text(
            """SELECT rowid
                FROM busca_trigramas
                WHERE busca_trigramas MATCH :expressao
                ORDER BY bm25(busca_trigramas)
                LIMIT :limite"""
        ),
        {"expressao": expressao, "limite": _LIMITE_CANDIDATOS},
    )
    return [int(linha[0]) for linha in linhas]


def _candidatos_transpostos(sessao: Session, tokens: Sequence[str]) -> list[int]:
    variantes = _variantes_transpostas(tokens)
    if not variantes:
        return []
    expressao = " OR ".join(_aspas_fts(variante) for variante in variantes)
    linhas = _buscar_match(sessao, expressao, _LIMITE_CANDIDATOS)
    return [
        int(linha["registro_id"])
        * (1 if linha["tipo"] == "projeto" else -1)
        for linha in linhas
    ]


def _candidatos_substituidos(sessao: Session, tokens: Sequence[str]) -> list[int]:
    variantes = _variantes_substituidas(tokens)
    if not variantes:
        return []
    expressao = " OR ".join(_aspas_fts(variante) for variante in variantes)
    linhas = _buscar_match(sessao, expressao, _LIMITE_CANDIDATOS)
    return [
        int(linha["registro_id"])
        * (1 if linha["tipo"] == "projeto" else -1)
        for linha in linhas
    ]


def _buscar_documentos(sessao: Session, ids: Sequence[int]) -> list[Mapping[str, object]]:
    if not ids:
        return []
    consulta = text(
        """SELECT d.tipo, d.registro_id, d.projeto_slug, d.projeto_nome, d.numero,
                   d.titulo, d.descricao, d.contexto
            FROM busca_documentos AS d
            WHERE d.id IN :ids"""
    ).bindparams(bindparam("ids", expanding=True))
    por_id = {
        int(linha["registro_id"]) * (1 if linha["tipo"] == "projeto" else -1): linha
        for linha in sessao.execute(consulta, {"ids": list(ids)}).mappings()
    }
    return [por_id[doc_id] for doc_id in ids if doc_id in por_id]


def _distancia_transposicao(esquerda: str, direita: str) -> int:
    """Distância de edição com uma transposição adjacente como uma operação."""
    anterior_anterior: list[int] = []
    anterior = list(range(len(direita) + 1))
    for linha, caractere_esquerda in enumerate(esquerda, start=1):
        atual = [linha] + [0] * len(direita)
        for coluna, caractere_direita in enumerate(direita, start=1):
            custo = 0 if caractere_esquerda == caractere_direita else 1
            atual[coluna] = min(
                atual[coluna - 1] + 1,
                anterior[coluna] + 1,
                anterior[coluna - 1] + custo,
            )
            if (
                linha > 1
                and coluna > 1
                and caractere_esquerda == direita[coluna - 2]
                and esquerda[linha - 2] == caractere_direita
            ):
                atual[coluna] = min(atual[coluna], anterior_anterior[coluna - 2] + 1)
        anterior_anterior, anterior = anterior, atual
    return anterior[-1]


def _similaridade(consulta: str, palavra: str) -> float:
    if consulta == palavra or (len(consulta) >= 3 and palavra.startswith(consulta)):
        return 1.0
    if len(consulta) < 3 or abs(len(consulta) - len(palavra)) > 2:
        return 0.0
    limite_edicoes = 1 if len(consulta) < 8 else 2
    distancia = _distancia_transposicao(consulta, palavra)
    if distancia > limite_edicoes:
        return 0.0
    proporcao = 1.0 - distancia / max(len(consulta), len(palavra))
    return proporcao if proporcao >= 0.67 else 0.0


def _similaridade_cacheada(
    consulta: str, palavra: str, cache: dict[tuple[str, str], float]
) -> float:
    chave = (consulta, palavra)
    if chave in cache:
        return cache[chave]
    pontuacao = _similaridade(consulta, palavra)
    if len(cache) < _LIMITE_CACHE_FUZZY:
        cache[chave] = pontuacao
    return pontuacao


def _pontuar_fuzzy(
    linha: Mapping[str, object],
    tokens: Sequence[str],
    cache: dict[tuple[str, str], float],
) -> float:
    palavras = set(
        _tokens(
            " ".join(
                str(linha.get(coluna) or "")
                for coluna in ("titulo", "descricao", "contexto")
            )
        )
    )
    pontuacoes: list[float] = []
    for token in tokens:
        melhores = (
            _similaridade_cacheada(token, palavra, cache)
            for palavra in palavras
            if len(palavra) <= 64 and abs(len(token) - len(palavra)) <= 2
        )
        melhor = max(melhores, default=0.0)
        if melhor == 0.0:
            return 0.0
        pontuacoes.append(melhor)
    return sum(pontuacoes) / len(pontuacoes) if pontuacoes else 0.0


def _buscar_aproximado(sessao: Session, tokens: Sequence[str]) -> list[Mapping[str, object]]:
    cache: dict[tuple[str, str], float] = {}
    ids = list(dict.fromkeys(_candidatos_transpostos(sessao, tokens)))
    for doc_id in _candidatos_substituidos(sessao, tokens):
        if doc_id not in ids:
            ids.append(doc_id)
        if len(ids) >= _LIMITE_CANDIDATOS:
            break
    documentos = _buscar_documentos(sessao, ids[:_LIMITE_CANDIDATOS])
    pontuados = [(_pontuar_fuzzy(item, tokens, cache), item) for item in documentos]
    pontuados = [(pontuacao, item) for pontuacao, item in pontuados if pontuacao > 0]
    if not pontuados and len(ids) < _LIMITE_CANDIDATOS:
        for doc_id in _candidatos_trigrama(sessao, tokens):
            if doc_id not in ids:
                ids.append(doc_id)
            if len(ids) >= _LIMITE_CANDIDATOS:
                break
        documentos = _buscar_documentos(sessao, ids[:_LIMITE_CANDIDATOS])
        pontuados = [(_pontuar_fuzzy(item, tokens, cache), item) for item in documentos]
        pontuados = [
            (pontuacao, item) for pontuacao, item in pontuados if pontuacao > 0
        ]
    pontuados.sort(
        key=lambda resultado: (
            -resultado[0],
            str(resultado[1]["projeto_nome"]).casefold(),
            str(resultado[1]["titulo"]).casefold(),
        )
    )
    return [item for _, item in pontuados]


def _url(linha: Mapping[str, object]) -> str:
    slug = quote(str(linha["projeto_slug"]), safe="")
    if linha["tipo"] == "projeto":
        return f"/projetos/{slug}"
    aba = "bugs" if linha["tipo"] == "bug" else "kanban"
    return f"/projetos/{slug}/{aba}?card_id={linha['registro_id']}"


def _formatar_item(linha: Mapping[str, object]) -> dict[str, object]:
    return {
        "tipo": linha["tipo"],
        "id": int(linha["registro_id"]),
        "titulo": str(linha["titulo"] or ""),
        "descricao": str(linha["descricao"] or ""),
        "projeto_slug": str(linha["projeto_slug"]),
        "projeto_nome": str(linha["projeto_nome"]),
        "numero": int(linha["numero"]) if linha["numero"] is not None else None,
        "url": _url(linha),
    }


def buscar(sessao: Session, consulta: str, limite: int = 20) -> dict[str, object]:
    """Retorna resultados relevantes sem percorrer os registros do projeto em Python."""
    consulta_limpa = consulta.strip()
    tokens = list(dict.fromkeys(_tokens(consulta_limpa)))
    if not tokens:
        return {"itens": [], "consulta": consulta_limpa}

    numero = _NUMERO_RE.fullmatch(consulta_limpa)
    if numero:
        numero_int = int(numero.group(1))
        if numero_int > _MAXIMO_NUMERO_SQLITE:
            return {"itens": [], "consulta": consulta_limpa}
        linhas = _buscar_numero(sessao, numero_int, limite)
        return {"itens": [_formatar_item(linha) for linha in linhas], "consulta": consulta_limpa}

    linhas = _buscar_match(sessao, _expressao_exata(tokens), limite)
    if not linhas:
        linhas = _buscar_aproximado(sessao, tokens)[:limite]
    return {"itens": [_formatar_item(linha) for linha in linhas], "consulta": consulta_limpa}
