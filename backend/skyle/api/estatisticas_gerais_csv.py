# SPDX-License-Identifier: AGPL-3.0-or-later
"""Exportação CSV e ZIP da visão geral de estatísticas (#89)."""

from __future__ import annotations

import csv
from datetime import datetime
from io import BytesIO, StringIO
from typing import Literal
from zipfile import ZIP_DEFLATED, ZipFile

from fastapi import APIRouter, Query, Request, Response
from pydantic import BaseModel

from skyle.api.dependencias import SessaoDep, invalido
from skyle.api.estatisticas import Periodo
from skyle.api.esquemas_estatisticas_gerais import EstatisticasGerais
from skyle.api.estatisticas_gerais import (
    _cachear_links,
    _construir,
    _validar_periodo,
)

router = APIRouter(tags=["estatísticas gerais"])
_SECOES_CSV = ("totais", "projetos", "workspaces", "benchmarks", "entrega", "saude")


def _csv_seguro(valor: str) -> str:
    if valor.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + valor
    return valor


def _valor_csv(valor):
    if isinstance(valor, dict):
        return "; ".join(f"{chave}={_valor_csv(item)}" for chave, item in valor.items())
    if isinstance(valor, list):
        return "; ".join(_valor_csv(item) for item in valor)
    if valor is None:
        return ""
    if isinstance(valor, str):
        return _csv_seguro(valor)
    if isinstance(valor, (int, float, bool)):
        return valor
    return _csv_seguro(str(valor))


def _achatar(valor, prefixo: str = "", saida: dict | None = None) -> dict:
    resultado = saida if saida is not None else {}
    if isinstance(valor, dict):
        for chave, item in valor.items():
            if chave in {"links", "url", "aba_estatisticas"}:
                continue
            if chave == "metricas" and isinstance(item, dict):
                _achatar(item, prefixo, resultado)
            elif chave in {"tokens", "tempo"} and isinstance(item, dict):
                novo = f"{prefixo}_{chave}" if prefixo else chave
                _achatar(item, novo, resultado)
            elif isinstance(item, dict):
                novo = f"{prefixo}_{chave}" if prefixo else chave
                _achatar(item, novo, resultado)
            elif isinstance(item, list):
                novo = f"{prefixo}_{chave}" if prefixo else chave
                resultado[novo] = "; ".join(
                    str(_valor_csv(parte)) for parte in item if not isinstance(parte, dict)
                )
            else:
                nome = f"{prefixo}_{chave}" if prefixo else chave
                resultado[nome] = _valor_csv(item)
        return resultado
    if prefixo:
        resultado[prefixo] = _valor_csv(valor)
    return resultado


def _dump_csv(valor):
    """Converte modelos em dados planos sem serializar links nem destinos web."""
    if isinstance(valor, BaseModel):
        return {
            nome: _dump_csv(getattr(valor, nome))
            for nome in type(valor).model_fields
            if nome not in {"links", "url", "aba_estatisticas"}
        }
    if isinstance(valor, list):
        return [_dump_csv(item) for item in valor]
    if isinstance(valor, dict):
        return {
            chave: _dump_csv(item)
            for chave, item in valor.items()
            if chave not in {"links", "url", "aba_estatisticas"}
        }
    return valor


def _linha_csv(
    categoria: str,
    valor: dict,
    dados: EstatisticasGerais,
    periodo: Periodo | None = None,
) -> dict:
    periodo = periodo or dados.periodo
    linha = {
        "categoria": categoria,
        "escopo": dados.escopo,
        "workspace_id": dados.workspace_id,
        "workspace_nome": dados.workspace_nome,
        "desde": periodo.desde.isoformat(),
        "ate": periodo.ate.isoformat(),
    }
    return _achatar(valor, saida=linha)


def _linhas_secao(
    dados: EstatisticasGerais, secao: str, conteudo: dict | None = None
) -> list[dict]:
    conteudo = conteudo or _dump_csv(dados)
    if secao == "totais":
        linhas = [
            _linha_csv("atual", conteudo["totais"], dados),
            _linha_csv(
                "anterior",
                conteudo["totais_anterior"],
                dados,
                dados.periodo_anterior,
            ),
        ]
        linhas.extend(
            _linha_csv(
                f"variacao_{nome}",
                {"valor": item},
                dados,
            )
            for nome, item in conteudo["variacoes"].items()
        )
        return linhas
    if secao == "projetos":
        return [_linha_csv("projeto", item, dados) for item in conteudo["projetos"]]
    if secao == "workspaces":
        return [_linha_csv("workspace", item, dados) for item in conteudo["workspaces"]]
    if secao == "benchmarks":
        benchmarks = conteudo["benchmarks"]
        return [*[_linha_csv("ferramenta", item, dados)
                  for item in conteudo["visual"]["ferramentas"]], *[
            _linha_csv(f"benchmarks_{categoria}", linha, dados)
            for categoria in (
                "agentes",
                "por_tipo_card",
                "por_modelo",
                "por_esforco",
                "semanal",
            )
            for linha in benchmarks[categoria]
        ]]
    if secao == "entrega":
        entrega = conteudo["entrega"]
        return [
            *[_linha_csv("ciclo_projeto", item, dados) for item in conteudo["visual"]["ciclos"]],
            *[
                _linha_csv("concluidos_por_semana", linha, dados)
                for linha in entrega["concluidos_por_semana"]
            ],
            *[
                _linha_csv(nome, entrega[nome], dados)
                for nome in ("lead_time", "cycle_time", "espera_em_testes")
            ],
        ]
    saude = conteudo["saude"]
    return [
        *[_linha_csv("changelog", linha, dados) for linha in saude["changelog"]],
        *[_linha_csv("insight", linha, dados) for linha in saude["insights_abertos"]],
        _linha_csv("backup", saude["backup"], dados),
        *(
            [_linha_csv("uso_fora_dos_projetos", saude["uso_fora_dos_projetos"], dados)]
            if saude["uso_fora_dos_projetos"] is not None
            else []
        ),
    ]


def _csv_secao(
    dados: EstatisticasGerais, secao: str, conteudo: dict | None = None
) -> bytes:
    linhas = _linhas_secao(dados, secao, conteudo)
    buffer = StringIO(newline="")
    colunas = list(dict.fromkeys(chave for linha in linhas for chave in linha)) or ["secao"]
    gravador = csv.DictWriter(buffer, fieldnames=colunas, extrasaction="ignore")
    gravador.writeheader()
    for linha in linhas:
        gravador.writerow({coluna: _valor_csv(linha.get(coluna)) for coluna in colunas})
    return buffer.getvalue().encode("utf-8-sig")


@router.get("/estatisticas-gerais/exportar")
def exportar_estatisticas_gerais(  # pylint: disable=too-many-arguments
    sessao: SessaoDep,
    request: Request,
    *,
    workspace_id: int | None = Query(default=None, ge=1),
    desde: datetime | None = Query(default=None),
    ate: datetime | None = Query(default=None),
    dias: int | None = Query(default=None, ge=1),
    todo: bool = Query(default=False),
    secao: str | None = Query(default=None),
    formato: Literal["csv", "zip"] = Query(default="csv"),
) -> Response:
    """Exporta uma seção CSV ou todas as seções dentro de um ZIP."""
    if formato == "csv" and secao not in _SECOES_CSV:
        raise invalido(f"secao deve ser uma destas: {', '.join(_SECOES_CSV)}")
    if formato == "zip" and secao is not None:
        raise invalido("secao não deve ser informada junto com formato=zip")
    periodo = _validar_periodo(desde, ate, dias, todo, sessao)
    with _cachear_links(incluir_links=False):
        dados = _construir(sessao, request, periodo, workspace_id)
    conteudo_csv = _dump_csv(dados)
    if formato == "csv":
        return Response(
            content=_csv_secao(dados, secao, conteudo_csv),
            media_type="text/csv; charset=utf-8",
            headers={
                "Content-Disposition": f'attachment; filename="estatisticas-{secao}.csv"'
            },
        )
    arquivo = BytesIO()
    with ZipFile(arquivo, mode="w", compression=ZIP_DEFLATED) as pacote:
        for nome in _SECOES_CSV:
            pacote.writestr(f"{nome}.csv", _csv_secao(dados, nome, conteudo_csv))
    return Response(
        content=arquivo.getvalue(),
        media_type="application/zip",
        headers={"Content-Disposition": 'attachment; filename="estatisticas-gerais.zip"'},
    )
